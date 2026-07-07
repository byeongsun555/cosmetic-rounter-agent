import type {
  ChatRequest,
  ChatResponse,
  Recommendation,
  ComparisonResult,
  SkinAnalysis,
  VlmInput,
  ProductAnalysis,
  QuestionOption,
  ImageTaskSubmit,
  ImageTaskResult,
} from "./types"
import { classifyError } from "./errors"

const API_BASE = import.meta.env.VITE_API_URL || ""

const TIMEOUT_MS = { chat: 180_000, image: 600_000 }
const IMAGE_POLL_INTERVAL_MS = 2_000   // 2초 간격 폴링
const IMAGE_POLL_MAX_MS = 600_000      // 최대 10분 대기 (VLM 분석 소요 시간 고려)

// SSE 이벤트 타입
export type SSEEvent =
  | { type: "node_start"; node: string }
  | { type: "token"; content: string }
  | { type: "node_end"; node: string }
  | { type: "error"; message: string }
  | {
      type: "complete"
      session_id: string
      response: string
      agent_used: string
      recommendations?: Recommendation[]
      comparison_result?: ComparisonResult
      consultation_active: boolean
      skin_analysis?: SkinAnalysis
      vlm_input?: VlmInput
      product_analysis?: ProductAnalysis
      question_options?: QuestionOption[]
    }

function withTimeout(ms: number, signal?: AbortSignal): AbortSignal {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), ms)
  signal?.addEventListener("abort", () => controller.abort())
  controller.signal.addEventListener("abort", () => clearTimeout(timer))
  return controller.signal
}

// Exponential backoff 재시도 로직
async function withRetry<T>(
  fn: () => Promise<T>,
  maxAttempts: number = 3,
  baseDelay: number = 1000,
): Promise<T> {
  for (let attempt = 0; attempt < maxAttempts; attempt++) {
    try {
      return await fn()
    } catch (err) {
      // 마지막 시도이거나 재시도 불가능한 에러면 throw
      if (attempt === maxAttempts - 1) {
        throw err
      }

      // AbortError는 재시도하지 않음 (사용자가 취소)
      if (err instanceof DOMException && err.name === "AbortError") {
        throw err
      }

      // ApiError 타입이면 재시도 여부 확인
      if (err instanceof Error && "retryable" in err) {
        const apiError = err as { retryable: boolean }
        if (!apiError.retryable) {
          throw err
        }
      }

      // Exponential backoff: 1초 → 2초 → 4초
      const delay = baseDelay * Math.pow(2, attempt)
      await new Promise((resolve) => setTimeout(resolve, delay))
    }
  }

  // TypeScript 컴파일러를 위한 코드 (실제로는 도달 불가)
  throw new Error("재시도 실패")
}

export async function sendChatMessage(
  request: ChatRequest,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  return withRetry(async () => {
    const res = await fetch(`${API_BASE}/api/v1/agent/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal: withTimeout(TIMEOUT_MS.chat, signal),
    })
    if (!res.ok) throw classifyError(res.status)
    return res.json()
  })
}

export async function* sendChatMessageStream(
  request: ChatRequest,
  signal?: AbortSignal,
): AsyncGenerator<SSEEvent> {
  const res = await fetch(`${API_BASE}/api/v1/agent/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(request),
    signal: signal,
  })

  if (!res.ok) throw classifyError(res.status)
  if (!res.body) throw new Error("응답 스트림이 없습니다")

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""

  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break

      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split("\n\n")
      buffer = lines.pop() || ""

      for (const line of lines) {
        if (line.startsWith("data: ")) {
          const data = line.slice(6)
          try {
            const event = JSON.parse(data) as SSEEvent
            yield event
          } catch (e) {
            // SSE 파싱 오류 발생 시 error 이벤트로 전달
            yield {
              type: "error",
              message: "스트리밍 데이터 파싱 실패",
            }
          }
        }
      }
    }
  } finally {
    reader.releaseLock()
  }
}

export async function sendImageMessage(
  message: string,
  image: File,
  sessionId?: string,
  skinType?: string,
  concerns?: string,
  sensitivity?: string,
  signal?: AbortSignal,
): Promise<ChatResponse> {
  // 1단계: 이미지 제출 → task_id 수신 (즉시 반환)
  const form = new FormData()
  form.append("message", message)
  form.append("image", image)
  if (sessionId) form.append("session_id", sessionId)
  if (skinType) form.append("skin_type", skinType)
  if (concerns) form.append("concerns", concerns)
  if (sensitivity) form.append("sensitivity", sensitivity)

  const submitRes = await fetch(`${API_BASE}/api/v1/agent/chat/image`, {
    method: "POST",
    body: form,
    signal: withTimeout(10_000, signal),  // 제출은 10초 타임아웃
  })
  if (!submitRes.ok) throw classifyError(submitRes.status)

  const taskSubmit: ImageTaskSubmit = await submitRes.json()
  const taskId = taskSubmit.task_id

  // 2단계: 폴링 (2초 간격, 최대 2분)
  const deadline = Date.now() + IMAGE_POLL_MAX_MS

  while (Date.now() < deadline) {
    // AbortSignal 체크
    if (signal?.aborted) {
      throw new DOMException("사용자가 요청을 취소했습니다", "AbortError")
    }

    await new Promise((resolve) => setTimeout(resolve, IMAGE_POLL_INTERVAL_MS))

    const pollRes = await fetch(`${API_BASE}/api/v1/agent/tasks/${taskId}`, {
      signal: withTimeout(5_000, signal),
    })
    if (!pollRes.ok) {
      if (pollRes.status === 404) {
        throw new Error("분석 결과를 찾을 수 없습니다. 다시 시도해주세요.")
      }
      continue  // 5xx 등 일시적 오류는 계속 폴링
    }

    const taskResult: ImageTaskResult = await pollRes.json()

    if (taskResult.status === "done" && taskResult.result) {
      return taskResult.result
    }

    if (taskResult.status === "error") {
      throw new Error(taskResult.error ?? "이미지 분석 중 오류가 발생했습니다")
    }

    // pending | running → 계속 폴링
  }

  throw new Error("이미지 분석 시간이 초과되었습니다. 잠시 후 다시 시도해주세요.")
}

export async function clearSession(sessionId: string): Promise<void> {
  await fetch(`${API_BASE}/api/v1/agent/session/${sessionId}`, {
    method: "DELETE",
  })
}

export async function healthCheck(): Promise<boolean> {
  try {
    const res = await fetch(`${API_BASE}/health`)
    return res.ok
  } catch {
    return false
  }
}

// ── 세션 서버 동기화 (사용자 코드 기반) ──────────────────────────
import type { SessionRecord } from "./types"

export async function fetchSessions(userCode: string): Promise<SessionRecord[]> {
  const res = await fetch(
    `${API_BASE}/api/v1/sessions?user_code=${encodeURIComponent(userCode)}`
  )
  if (!res.ok) throw new Error("세션 목록을 불러오지 못했습니다")
  const data = await res.json()
  return data.sessions ?? []
}

export async function putSession(
  userCode: string,
  session: SessionRecord
): Promise<void> {
  await fetch(
    `${API_BASE}/api/v1/sessions/${session.session_id}`,
    {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ user_code: userCode, session }),
    }
  )
}

export async function deleteSessionRemote(
  userCode: string,
  sessionId: string
): Promise<void> {
  await fetch(
    `${API_BASE}/api/v1/sessions/${sessionId}?user_code=${encodeURIComponent(userCode)}`,
    { method: "DELETE" }
  )
}
