import { useRef, useEffect, useMemo, useState } from "react"
import { ScrollArea } from "@/components/ui/scroll-area"
import { ChatMessage } from "./chat-message"
import { ChatInput } from "./chat-input"
import { TypingIndicator } from "./typing-indicator"
import { CategorySelector } from "@/components/recommendations/category-selector"
import { ConsultationSurvey } from "./consultation-survey"
import type { ChatMessage as ChatMessageType } from "@/api/types"

interface ChatContainerProps {
  messages: ChatMessageType[]
  isLoading: boolean
  consultationActive: boolean
  onSend: (text: string, image?: File) => void
}

export function ChatContainer({
  messages,
  isLoading,
  consultationActive,
  onSend,
}: ChatContainerProps) {
  const bottomRef = useRef<HTMLDivElement>(null)
  const [surveySubmitted, setSurveySubmitted] = useState(false)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages, isLoading])

  // 세션 변경 시 설문 제출 상태 초기화
  useEffect(() => {
    setSurveySubmitted(false)
  }, [messages.length === 0])

  // 피부 분석 완료 후 카테고리 선택이 필요한지 판단
  const showCategorySelector = useMemo(() => {
    if (isLoading || messages.length === 0) return false
    const lastMsg = messages[messages.length - 1]
    if (lastMsg.role !== "assistant" || !lastMsg.skin_analysis) return false
    if (lastMsg.recommendations && lastMsg.recommendations.length > 0) return false
    const hasRecommendation = messages.some(
      (m) => m.role === "assistant" && m.recommendations && m.recommendations.length > 0
    )
    return !hasRecommendation
  }, [messages, isLoading])

  // 상담 진입 시 설문을 표시할지 판단
  // 조건: 상담 활성 + 피부 분석 결과 없음 + 설문 미제출 + 상담 첫 턴
  const showSurvey = useMemo(() => {
    if (!consultationActive || isLoading || surveySubmitted) return false
    // 피부 분석이 이미 있으면 설문 불필요 (이미지 기반 분석 결과 존재)
    const hasSkinAnalysis = messages.some((m) => m.role === "assistant" && m.skin_analysis)
    if (hasSkinAnalysis) return false
    // 상담 에이전트의 첫 응답 직후에만 표시
    // (사용자가 아직 상담에서 두 번째 응답을 하지 않았을 때)
    const consultationMessages = messages.filter(
      (m) => m.role === "assistant" && m.agent_used === "consultation"
    )
    return consultationMessages.length <= 1
  }, [messages, isLoading, consultationActive, surveySubmitted])

  function handleCategorySelect(category: string) {
    onSend(`${category} 추천해줘`)
  }

  function handleSurveySubmit(text: string) {
    setSurveySubmitted(true)
    onSend(text)
  }

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <ScrollArea className="min-h-0 flex-1 px-4">
        <div className="mx-auto w-full max-w-[1600px] space-y-4 py-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center gap-3 py-20 text-muted-foreground">
              <div className="text-4xl">&#x1F9F4;</div>
              <p className="text-center text-lg font-medium">
                피부 고민이나 질문을 입력해보세요
              </p>
              <div className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-2">
                <span className="rounded-lg border px-3 py-2">
                  &#x1F4AC; 텍스트로 피부 고민 상담
                </span>
                <span className="rounded-lg border px-3 py-2">
                  &#x1F4F8; 이미지 업로드 후 "분석해줘"
                </span>
                <span className="rounded-lg border px-3 py-2">
                  &#x1F50D; "A제품과 B제품 비교해줘"
                </span>
                <span className="rounded-lg border px-3 py-2">
                  &#x1F48A; "여드름에 좋은 제품 추천해줘"
                </span>
              </div>
            </div>
          )}
          {messages.map((msg, i) => (
            <ChatMessage key={i} message={msg} onSend={onSend} />
          ))}
          {showCategorySelector && (
            <CategorySelector onSelect={handleCategorySelect} disabled={isLoading} />
          )}
          {showSurvey && (
            <ConsultationSurvey onSubmit={handleSurveySubmit} disabled={isLoading} />
          )}
          {isLoading && <TypingIndicator />}
          {consultationActive && !isLoading && !showSurvey && (
            <div className="rounded-lg border border-blue-200 bg-blue-50 px-4 py-2 text-sm text-blue-700">
              &#x1F4AC; 상담이 진행 중입니다. 질문에 답변해주세요.
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </ScrollArea>
      <ChatInput onSend={onSend} isLoading={isLoading} />
    </div>
  )
}
