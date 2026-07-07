import { v4 as uuidv4 } from "uuid"
import type { ChatMessage, SessionRecord, SkinAnalysis, VlmInput } from "@/api/types"
import { fetchSessions, putSession, deleteSessionRemote } from "@/api/client"

/**
 * 세션 저장소 — 서버(SQLite)를 진짜 저장소로, localStorage는 오프라인 캐시로 사용.
 *
 * - 사용자 코드(user_code)별로 서버에 저장 → 어느 기기에서든 같은 코드로 대화 복원
 * - 읽기(getAllSessions/getSession): 인메모리 캐시에서 동기 반환 (호출부 변경 최소화)
 * - 쓰기(save/delete/addMessage): 캐시 갱신 + 서버 비동기 동기화(fire-and-forget)
 * - 코드 미설정 시: 서버 동기화 없이 localStorage만 사용 (기존 동작 호환)
 */

const CODE_KEY = "cosmetic-user-code"
const MAX_SESSIONS = 50

let _cache: SessionRecord[] = []
let _userCode = ""

// ── 사용자 코드 ────────────────────────────────────────────────
export function getUserCode(): string {
  if (!_userCode) _userCode = localStorage.getItem(CODE_KEY) || ""
  return _userCode
}

export function hasUserCode(): boolean {
  return getUserCode().length > 0
}

export function setUserCode(code: string) {
  _userCode = code.trim()
  localStorage.setItem(CODE_KEY, _userCode)
}

export function clearUserCode() {
  _userCode = ""
  _cache = []
  localStorage.removeItem(CODE_KEY)
}

// ── 로컬 캐시 (코드별로 분리 저장) ──────────────────────────────
function localKey(): string {
  return `cosmetic-sessions-${getUserCode() || "anon"}`
}

function readLocal(): SessionRecord[] {
  try {
    const raw = localStorage.getItem(localKey())
    return raw ? JSON.parse(raw) : []
  } catch {
    return []
  }
}

function writeLocal(sessions: SessionRecord[]) {
  try {
    localStorage.setItem(localKey(), JSON.stringify(sessions))
  } catch (e) {
    // 용량 초과 시 이미지 썸네일 제거 후 재시도
    if (e instanceof DOMException && e.name === "QuotaExceededError") {
      const stripped = sessions.map((s) => ({
        ...s,
        messages: s.messages.map((m) =>
          m.image_data_url ? { ...m, image_data_url: undefined } : m
        ),
      }))
      try {
        localStorage.setItem(localKey(), JSON.stringify(stripped))
      } catch {
        /* 로컬 캐시 실패는 무시 — 서버가 진짜 저장소 */
      }
    }
  }
}

// ── 서버 동기화 ────────────────────────────────────────────────
/** 앱 시작/코드 입력 시 서버에서 세션을 로드해 캐시 채움 */
export async function loadSessionsFromServer(): Promise<void> {
  const code = getUserCode()
  if (!code) {
    _cache = []
    return
  }
  // 1차: 로컬 캐시로 즉시 표시
  _cache = readLocal()
  // 2차: 서버에서 최신 데이터로 갱신
  try {
    const remote = await fetchSessions(code)
    _cache = remote
    writeLocal(remote)
  } catch {
    /* 서버 실패 시 로컬 캐시 유지 */
  }
}

function syncToServer(session: SessionRecord) {
  const code = getUserCode()
  if (!code) return
  putSession(code, session).catch(() => {
    /* 동기화 실패는 조용히 무시 — 다음 저장 시 재시도됨 */
  })
}

// ── 읽기 (동기, 캐시) ──────────────────────────────────────────
export function getAllSessions(): SessionRecord[] {
  return [..._cache].sort(
    (a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime()
  )
}

export function getSession(sessionId: string): SessionRecord | null {
  return _cache.find((s) => s.session_id === sessionId) ?? null
}

// ── 쓰기 (캐시 + 서버) ─────────────────────────────────────────
export function createNewSession(): SessionRecord {
  const session: SessionRecord = {
    session_id: uuidv4(),
    title: "새 대화",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    messages: [],
  }
  _cache.unshift(session)
  if (_cache.length > MAX_SESSIONS) _cache.splice(MAX_SESSIONS)
  writeLocal(_cache)
  syncToServer(session)
  return session
}

export function saveSession(session: SessionRecord) {
  const idx = _cache.findIndex((s) => s.session_id === session.session_id)
  if (idx >= 0) {
    _cache[idx] = session
  } else {
    _cache.unshift(session)
    if (_cache.length > MAX_SESSIONS) _cache.splice(MAX_SESSIONS)
  }
  writeLocal(_cache)
  syncToServer(session)
}

export function deleteSession(sessionId: string) {
  _cache = _cache.filter((s) => s.session_id !== sessionId)
  writeLocal(_cache)
  const code = getUserCode()
  if (code) {
    deleteSessionRemote(code, sessionId).catch(() => {})
  }
}

export function addMessageToSession(
  sessionId: string,
  message: ChatMessage,
  analysis?: SkinAnalysis,
  vlmInput?: VlmInput
) {
  const session = _cache.find((s) => s.session_id === sessionId)
  if (!session) return

  session.messages.push(message)
  session.updated_at = new Date().toISOString()

  if (message.role === "user" && session.messages.length === 1) {
    session.title = message.content.slice(0, 40) || "새 대화"
  }
  if (analysis) session.last_analysis = analysis
  if (vlmInput) session.last_vlm_input = vlmInput

  writeLocal(_cache)
  syncToServer(session)
}
