import { useState, useEffect, useCallback, useRef } from "react"
import type { ChatMessage, SkinAnalysis, VlmInput } from "@/api/types"
import {
  sendChatMessage,
  sendImageMessage,
  sendChatMessageStream,
  type SSEEvent,
} from "@/api/client"
import { ApiError, isNetworkError, getNetworkErrorMessage } from "@/api/errors"
import {
  getSession,
  addMessageToSession,
  saveSession,
  createNewSession,
} from "@/stores/session-store"
import { createImageThumbnail } from "@/lib/image-thumbnail"

// 스트리밍 비활성화 (백엔드 astream은 노드 단위로 완료 이벤트만 제공하므로 비스트리밍이 더 효율적)
const ENABLE_STREAMING = false

interface SendOptions {
  image?: File
  skinType?: string
  sensitivity?: string
}

export function useChat(sessionId: string) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [lastAnalysis, setLastAnalysis] = useState<SkinAnalysis | null>(null)
  const [lastVlmInput, setLastVlmInput] = useState<VlmInput | null>(null)
  const [consultationActive, setConsultationActive] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    // 세션 전환 시 이전 요청 취소
    abortRef.current?.abort()
    abortRef.current = null

    const session = getSession(sessionId)
    if (session) {
      setMessages(session.messages)
      // last_analysis가 없으면 메시지에서 마지막 분석 결과를 찾아 복원 (옛날 세션 호환)
      const reversed = [...session.messages].reverse()
      setLastAnalysis(
        session.last_analysis ??
          reversed.find((m) => m.skin_analysis)?.skin_analysis ??
          null
      )
      setLastVlmInput(
        session.last_vlm_input ??
          reversed.find((m) => m.vlm_input)?.vlm_input ??
          null
      )
    } else {
      setMessages([])
      setLastAnalysis(null)
      setLastVlmInput(null)
    }
  }, [sessionId])

  const sendMessage = useCallback(
    async (text: string, options?: SendOptions) => {
      // 이전 요청 취소 후 새 controller 생성
      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      let session = getSession(sessionId)
      if (!session) {
        session = createNewSession()
        session.session_id = sessionId
        saveSession(session)
      }

      const userMsg: ChatMessage = {
        role: "user",
        content: text,
        timestamp: new Date().toISOString(),
      }

      if (options?.image) {
        // 원본(1~5MB) 대신 썸네일(수십 KB)을 저장 — localStorage 용량 초과 방지
        userMsg.image_data_url = await createImageThumbnail(options.image)
      }

      // 분석 조건(conditions)은 "카테고리 추천" 메시지에만 동봉한다.
      // 자유 텍스트 상담(예: "민감성 홍조 추천")에까지 보내면 이전 이미지 분석
      // 결과가 새 상담을 가로채 엉뚱한 추천을 하므로 제한한다.
      const CATEGORY_KW = ["세럼", "크림", "앰플", "토너", "에센스", "로션", "마스크", "팩", "클렌저", "클렌징"]
      const isCategoryRecommend =
        text.includes("추천") && CATEGORY_KW.some((c) => text.includes(c))
      const recoConditions = isCategoryRecommend ? lastVlmInput?.conditions : undefined
      const recoSkinType = isCategoryRecommend ? lastVlmInput?.skin_type : undefined
      const recoSensitivity = isCategoryRecommend ? lastVlmInput?.sensitivity : undefined

      setMessages((prev) => [...prev, userMsg])
      addMessageToSession(sessionId, userMsg)

      try {
        // 이미지 업로드는 스트리밍 미지원 (VLM은 스트리밍 불가)
        if (options?.image || !ENABLE_STREAMING) {
          setIsLoading(true)
          let result
          if (options?.image) {
            result = await sendImageMessage(
              text,
              options.image,
              sessionId,
              options.skinType || undefined,
              undefined,
              options.sensitivity || undefined,
              controller.signal,
            )
          } else {
            // 보관 중인 피부 분석 결과를 함께 전송 — 백엔드 세션이 휘발돼도
            // (API 재시작·TTL 만료) 추천이 상담으로 빠지지 않고 정상 동작
            result = await sendChatMessage(
              {
                message: text,
                session_id: sessionId,
                skin_type: options?.skinType || recoSkinType || undefined,
                sensitivity: options?.sensitivity || recoSensitivity || undefined,
                conditions: recoConditions || undefined,
              },
              controller.signal,
            )
          }

          const assistantMsg: ChatMessage = {
            role: "assistant",
            content: result.response,
            timestamp: new Date().toISOString(),
            recommendations: result.recommendations,
            comparison_result: result.comparison_result,
            skin_analysis: result.skin_analysis,
            vlm_input: result.vlm_input,
            product_analysis: result.product_analysis,
            agent_used: result.agent_used,
            question_options: result.question_options,
          }

          setMessages((prev) => [...prev, assistantMsg])
          addMessageToSession(
            sessionId,
            assistantMsg,
            result.skin_analysis,
            result.vlm_input,
          )

          if (result.skin_analysis) setLastAnalysis(result.skin_analysis)
          if (result.vlm_input) setLastVlmInput(result.vlm_input)
          setConsultationActive(result.consultation_active)
        } else {
          // 스트리밍 모드 (노드별 진행 상황만 표시, 토큰 스트리밍 없음)
          // 근거: 백엔드 astream()은 토큰 스트리밍을 제공하지 않으므로 complete 이벤트만 사용
          setIsLoading(true)

          let completeData: SSEEvent & { type: "complete" } | null = null

          for await (const event of sendChatMessageStream(
            {
              message: text,
              session_id: sessionId,
              skin_type: options?.skinType || recoSkinType || undefined,
              sensitivity: options?.sensitivity || recoSensitivity || undefined,
              conditions: recoConditions || undefined,
            },
            controller.signal,
          )) {
            if (event.type === "complete") {
              completeData = event
            } else if (event.type === "error") {
              throw new Error(event.message)
            }
            // node_start, node_end는 무시 (필요 시 로깅/UI 표시)
          }

          // complete 이벤트 수신 후 최종 메시지 생성
          const finalContent = completeData?.response || ""

          // 디버깅: 빈 응답 발생 시 로깅
          if (!finalContent) {
            console.error("[use-chat] 빈 응답 발생", {
              hasCompleteData: !!completeData,
              completeDataResponse: completeData?.response,
              agentUsed: completeData?.agent_used,
            })
          }

          const assistantMsg: ChatMessage = {
            role: "assistant",
            content: finalContent || "응답을 생성하지 못했습니다. 다시 시도해주세요.",
            timestamp: new Date().toISOString(),
            recommendations: completeData?.recommendations,
            comparison_result: completeData?.comparison_result,
            skin_analysis: completeData?.skin_analysis,
            vlm_input: completeData?.vlm_input,
            product_analysis: completeData?.product_analysis,
            agent_used: completeData?.agent_used,
            question_options: completeData?.question_options,
          }

          setMessages((prev) => [...prev, assistantMsg])
          addMessageToSession(
            sessionId,
            assistantMsg,
            completeData?.skin_analysis,
            completeData?.vlm_input,
          )

          if (completeData?.skin_analysis) setLastAnalysis(completeData.skin_analysis)
          if (completeData?.vlm_input) setLastVlmInput(completeData.vlm_input)
          setConsultationActive(completeData?.consultation_active ?? false)
        }
      } catch (err) {
        // AbortError는 무시 (세션 전환으로 인한 정상 취소)
        if (err instanceof DOMException && err.name === "AbortError") return

        let errorContent: string
        if (err instanceof ApiError) {
          errorContent = err.userMessage
        } else if (isNetworkError(err)) {
          errorContent = getNetworkErrorMessage()
        } else {
          errorContent = "오류가 발생했습니다. 다시 시도해주세요."
        }

        const errorMsg: ChatMessage = {
          role: "assistant",
          content: errorContent,
          timestamp: new Date().toISOString(),
        }
        setMessages((prev) => [...prev, errorMsg])
        addMessageToSession(sessionId, errorMsg)
      } finally {
        // 현재 controller와 일치할 때만 로딩 해제
        if (abortRef.current === controller) {
          setIsLoading(false)
        }
      }
    },
    [sessionId]
  )

  return {
    messages,
    isLoading,
    lastAnalysis,
    lastVlmInput,
    consultationActive,
    sendMessage,
  }
}
