/** API 에러 분류 및 사용자 친화적 메시지 */

export class ApiError extends Error {
  status: number
  userMessage: string
  retryable: boolean

  constructor(status: number, userMessage: string, retryable: boolean) {
    super(userMessage)
    this.name = "ApiError"
    this.status = status
    this.userMessage = userMessage
    this.retryable = retryable
  }
}

const STATUS_MESSAGES: Record<number, { msg: string; retry: boolean }> = {
  400: { msg: "잘못된 요청입니다.", retry: false },
  401: { msg: "인증이 필요합니다.", retry: false },
  413: { msg: "파일이 너무 큽니다 (최대 10MB).", retry: false },
  415: { msg: "지원하지 않는 파일 형식입니다 (JPG, PNG, WebP만 가능).", retry: false },
  429: { msg: "요청이 너무 많습니다. 잠시 후 다시 시도해주세요.", retry: true },
  500: { msg: "서버 오류가 발생했습니다. 잠시 후 다시 시도해주세요.", retry: true },
  502: { msg: "서버에 연결할 수 없습니다.", retry: true },
  503: { msg: "서버가 일시적으로 사용 불가합니다.", retry: true },
}

export function classifyError(status: number): ApiError {
  const info = STATUS_MESSAGES[status] ?? {
    msg: `알 수 없는 오류가 발생했습니다 (${status}).`,
    retry: status >= 500,
  }
  return new ApiError(status, info.msg, info.retry)
}

export function isNetworkError(err: unknown): boolean {
  return err instanceof TypeError && !navigator.onLine
}

export function getNetworkErrorMessage(): string {
  return "인터넷 연결을 확인해주세요."
}
