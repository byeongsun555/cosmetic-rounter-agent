# 프론트엔드 구현 문서

**마지막 업데이트**: 2026-06-11  
**기반 코드**: `/mnt/volume3/cosmetic-multi-agent/frontend/`

실제 구현된 프론트엔드 코드의 상세 구조와 구현 내용을 문서화합니다.

---

## 기술 스택

| 분류 | 기술 | 버전 | 용도 |
|------|------|------|------|
| **Framework** | React | 19.0.0 | UI 라이브러리 |
| **Language** | TypeScript | 5.7.2 | 타입 안전성 |
| **Build Tool** | Vite | 6.0.3 | 빌드 및 개발 서버 |
| **UI Library** | Shadcn/ui v4 | @base-ui/react | 컴포넌트 라이브러리 (Radix 대신 Base UI 사용) |
| **Styling** | TailwindCSS | 4.1.0 | CSS 프레임워크 |
| **State** | React Hooks | - | useState, useEffect, useCallback |
| **Storage** | localStorage | - | 세션 영구 저장 (Backend DB 없음) |
| **HTTP** | Fetch API | - | API 통신 (네이티브) |
| **SSE** | ReadableStream | - | 서버 전송 이벤트 (스트리밍) |

---

## 프로젝트 구조

```
frontend/src/
├── api/                          # API 통신 레이어
│   ├── client.ts                 # API 클라이언트 (fetch, SSE, AbortController)
│   ├── types.ts                  # TypeScript 타입 정의 (41개 interface)
│   └── errors.ts                 # 에러 처리 (ApiError, 네트워크 오류 분류)
│
├── hooks/                        # Custom React Hooks
│   └── use-chat.ts               # 채팅 로직 (스트리밍, 세션 관리, 취소 처리)
│
├── stores/                       # 상태 관리
│   └── session-store.ts          # localStorage 세션 CRUD
│
├── components/
│   ├── analysis/                 # 피부 분석 UI (5개)
│   │   ├── analysis-panel.tsx
│   │   ├── condition-badge.tsx
│   │   ├── product-analysis-panel.tsx
│   │   ├── severity-bar.tsx
│   │   └── skin-score-card.tsx
│   ├── chat/                     # 채팅 UI (5개)
│   │   ├── chat-container.tsx
│   │   ├── chat-input.tsx
│   │   ├── chat-message.tsx
│   │   ├── consultation-survey.tsx
│   │   └── typing-indicator.tsx
│   ├── layout/                   # 레이아웃 (3개)
│   │   ├── header.tsx
│   │   ├── main-layout.tsx
│   │   └── sidebar.tsx
│   ├── recommendations/          # 추천 UI (3개)
│   │   ├── category-selector.tsx
│   │   ├── recommendation-card.tsx
│   │   └── recommendation-list.tsx
│   ├── session/                  # 세션 관리 UI (2개)
│   │   ├── session-item.tsx
│   │   └── session-list.tsx
│   └── ui/                       # Shadcn UI 컴포넌트 (11개)
│       └── (button, card, badge, select, input, tooltip, ...)
│
├── pages/                        # 페이지
│   ├── chat-page.tsx             # 메인 채팅 페이지
│   └── landing-page.tsx          # 랜딩 페이지
│
├── lib/utils.ts                  # cn() 헬퍼 (clsx + tailwind-merge)
├── App.tsx                       # 루트 컴포넌트
├── main.tsx                      # Entry point
└── index.css                     # TailwindCSS globals
```

**총 파일 수**: 40개 (컴포넌트 29개 + API 3개 + hooks 1개 + stores 1개 + 기타 6개)

---

## 핵심 구현

### 1. TypeScript 타입 시스템 (`api/types.ts`)

**41개 interface로 전체 타입 안전성 확보**. Backend API 응답과 1:1 매핑.

```typescript
// === 메인 통신 타입 ===
export interface ChatRequest {
  message: string
  session_id?: string
  image_path?: string
  skin_type?: string
  concerns?: string[]
  sensitivity?: string
  comparison_products?: string[]
}

export interface ChatResponse {
  session_id: string
  response: string
  agent_used: string
  recommendations?: Recommendation[]
  comparison_result?: ComparisonResult
  consultation_active: boolean
  skin_analysis?: SkinAnalysis
  vlm_input?: VlmInput
  product_analysis?: ProductAnalysis
}

// === 에이전트 응답 타입 ===
export interface SkinAnalysis {
  conditions_en: string[]           // ["acne", "enlarged_pores"]
  severity: string                   // "Moderate"
  recommended_ingredients_en: string[]
  condition_details?: ConditionDetail[]  // 조건별 심각도
}

export interface ConditionDetail {
  condition: string                  // "acne"
  severity: "Mild" | "Moderate" | "Severe"
}

export interface VlmInput {
  skin_type: string                  // "oily", "dry", "combination", "normal"
  conditions: string[]               // ["여드름", "모공"]
  sensitivity: string                // "low", "normal", "high"
}

export interface Recommendation {
  rank: number
  product: string
  brand: string
  score: number                      // 0.0 ~ 10.0 (Min-Max 정규화)
  category: string
  reason: string
  key_ingredients: string[]
  matched_effects: string[]
  cautions: string[]
}

export interface ProductAnalysis {
  product_name: string
  extracted_ingredients: string[]    // VLM 추출 성분
  matched_ingredients: MatchedIngredient[]  // 지식그래프 매칭 결과
  combinations: {
    warnings: CombinationInfo[]      // 성분 충돌
    synergies: CombinationInfo[]     // 성분 시너지
  }
  skin_suitability: string
  similar_products?: SimilarProduct[]
  cross_product_conflicts?: {        // 추천 제품과의 충돌/시너지
    conflicts: CrossProductConflict[]
    synergies: CrossProductSynergy[]
  }
}

// === 세션 타입 ===
export interface SessionRecord {
  session_id: string
  title: string
  created_at: string
  updated_at: string
  messages: ChatMessage[]
  last_analysis?: SkinAnalysis       # 마지막 피부 분석 (우측 패널 표시용)
  last_vlm_input?: VlmInput          # 마지막 VLM 입력 (카테고리 선택 표시용)
}

export interface ChatMessage {
  role: "user" | "assistant"
  content: string
  timestamp: string
  recommendations?: Recommendation[]
  comparison_result?: ComparisonResult
  skin_analysis?: SkinAnalysis
  vlm_input?: VlmInput
  product_analysis?: ProductAnalysis
  agent_used?: string
  image_data_url?: string            # 이미지 미리보기용
  isStreaming?: boolean              # 스트리밍 중 여부
}
```

**핵심 인사이트**: 모든 타입이 Backend와 동기화되어 있어 API 변경 시 컴파일 에러로 즉시 감지 가능.

---

### 2. Custom Hook: `useChat` (`hooks/use-chat.ts`)

**채팅 로직의 핵심**. 스트리밍 지원, AbortController를 사용한 요청 취소 처리.

```typescript
export function useChat(sessionId: string) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [lastAnalysis, setLastAnalysis] = useState<SkinAnalysis | null>(null)
  const [lastVlmInput, setLastVlmInput] = useState<VlmInput | null>(null)
  const [consultationActive, setConsultationActive] = useState(false)
  const abortRef = useRef<AbortController | null>(null)

  // 세션 전환 시 이전 요청 취소 + 세션 복원
  useEffect(() => {
    abortRef.current?.abort()  // 이전 요청 취소
    abortRef.current = null
    
    const session = getSession(sessionId)
    if (session) {
      setMessages(session.messages)
      setLastAnalysis(session.last_analysis ?? null)
      setLastVlmInput(session.last_vlm_input ?? null)
    } else {
      setMessages([])
      setLastAnalysis(null)
      setLastVlmInput(null)
    }
  }, [sessionId])

  const sendMessage = useCallback(async (text: string, options?: SendOptions) => {
    // 이전 요청 취소 후 새 controller 생성
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    // 사용자 메시지 추가
    const userMsg: ChatMessage = {
      role: "user",
      content: text,
      timestamp: new Date().toISOString(),
    }

    if (options?.image) {
      // 이미지 → Data URL 변환 (미리보기용)
      const reader = new FileReader()
      const dataUrl = await new Promise<string>((resolve) => {
        reader.onload = () => resolve(reader.result as string)
        reader.readAsDataURL(options.image!)
      })
      userMsg.image_data_url = dataUrl
    }

    setMessages(prev => [...prev, userMsg])
    addMessageToSession(sessionId, userMsg)
    setIsLoading(true)

    try {
      // 이미지 업로드는 스트리밍 미지원 (VLM은 한 번에 응답)
      if (options?.image || !ENABLE_STREAMING) {
        let result
        if (options?.image) {
          result = await sendImageMessage(text, options.image, sessionId, ...)
        } else {
          result = await sendChatMessage(text, sessionId, controller.signal)
        }
        
        // AI 응답 추가
        const assistantMsg: ChatMessage = {
          role: "assistant",
          content: result.response,
          timestamp: new Date().toISOString(),
          recommendations: result.recommendations,
          skin_analysis: result.skin_analysis,
          ...
        }
        setMessages(prev => [...prev, assistantMsg])
        addMessageToSession(sessionId, assistantMsg)

        // 분석 결과 업데이트 (우측 패널 표시용)
        if (result.skin_analysis) setLastAnalysis(result.skin_analysis)
        if (result.vlm_input) setLastVlmInput(result.vlm_input)
        
      } else {
        // === SSE 스트리밍 ===
        let streamingMsg: ChatMessage = {
          role: "assistant",
          content: "",
          timestamp: new Date().toISOString(),
          isStreaming: true,
        }
        setMessages(prev => [...prev, streamingMsg])

        await sendChatMessageStream(
          text, sessionId, controller.signal,
          (event: SSEEvent) => {
            if (event.type === "token") {
              // 토큰 추가
              streamingMsg.content += event.data
              setMessages(prev => [...prev.slice(0, -1), { ...streamingMsg }])
            } else if (event.type === "complete") {
              // 스트리밍 완료, 메타데이터 추가
              streamingMsg.isStreaming = false
              streamingMsg.recommendations = event.data.recommendations
              streamingMsg.skin_analysis = event.data.skin_analysis
              streamingMsg.agent_used = event.data.agent_used
              ...
              setMessages(prev => [...prev.slice(0, -1), { ...streamingMsg }])
              addMessageToSession(sessionId, streamingMsg)

              if (event.data.skin_analysis) setLastAnalysis(event.data.skin_analysis)
              if (event.data.vlm_input) setLastVlmInput(event.data.vlm_input)
            }
          }
        )
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        // 요청 취소됨 (세션 전환)
        return
      }
      // 에러 메시지 추가
      const errorMsg: ChatMessage = {
        role: "assistant",
        content: getNetworkErrorMessage(error),
        timestamp: new Date().toISOString(),
      }
      setMessages(prev => [...prev, errorMsg])
    } finally {
      setIsLoading(false)
    }
  }, [sessionId])

  return {
    messages,
    isLoading,
    lastAnalysis,
    lastVlmInput,
    consultationActive,
    sendMessage,
  }
}
```

**주요 기능**:
- **스트리밍**: `sendChatMessageStream`으로 실시간 토큰 렌더링
- **요청 취소**: `AbortController`로 세션 전환 시 이전 요청 자동 취소
- **세션 복원**: localStorage에서 세션 자동 로드
- **이미지 미리보기**: FileReader로 Data URL 변환
- **에러 처리**: 네트워크 오류 분류 및 사용자 친화적 메시지

---

### 3. localStorage 세션 관리 (`stores/session-store.ts`)

**Backend에 DB가 없으므로 Frontend에서 세션 영구 저장**.

```typescript
const SESSION_KEY_PREFIX = "cosmetic_session_"

export function getAllSessions(): SessionRecord[] {
  const keys = Object.keys(localStorage).filter(k => k.startsWith(SESSION_KEY_PREFIX))
  return keys
    .map(key => JSON.parse(localStorage.getItem(key) || "{}"))
    .sort((a, b) => new Date(b.updated_at).getTime() - new Date(a.updated_at).getTime())
}

export function getSession(id: string): SessionRecord | null {
  const data = localStorage.getItem(SESSION_KEY_PREFIX + id)
  return data ? JSON.parse(data) : null
}

export function saveSession(session: SessionRecord) {
  session.updated_at = new Date().toISOString()
  localStorage.setItem(SESSION_KEY_PREFIX + session.session_id, JSON.stringify(session))
}

export function createNewSession(): SessionRecord {
  const session: SessionRecord = {
    session_id: crypto.randomUUID(),
    title: "새 대화",
    created_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
    messages: [],
  }
  saveSession(session)
  return session
}

export function addMessageToSession(sessionId: string, message: ChatMessage) {
  const session = getSession(sessionId)
  if (session) {
    session.messages.push(message)
    // 세션 제목 자동 생성 (첫 메시지 기준)
    if (session.messages.length === 2) {  // user + assistant
      const firstUserMsg = session.messages.find(m => m.role === "user")
      if (firstUserMsg) {
        session.title = firstUserMsg.content.slice(0, 30) + "..."
      }
    }
    saveSession(session)
  }
}

export function deleteSession(id: string) {
  localStorage.removeItem(SESSION_KEY_PREFIX + id)
}
```

**핵심 인사이트**: Backend에 DB가 없어도 localStorage로 완전한 세션 관리 가능. 새로고침 시 모든 대화 복원.

---

## API 통신 (`api/client.ts`)

**3가지 통신 방식 지원**: 일반 요청, 이미지 업로드, SSE 스트리밍.

```typescript
const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8014"

// 1. 일반 채팅 요청
export async function sendChatMessage(
  message: string,
  sessionId: string,
  signal?: AbortSignal
): Promise<ChatResponse> {
  const response = await fetch(`${API_BASE}/api/v1/agent/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
    signal,
  })
  if (!response.ok) throw new ApiError(response.status, response.statusText)
  return response.json()
}

// 2. 이미지 업로드 (multipart/form-data)
export async function sendImageMessage(
  message: string,
  image: File,
  sessionId: string,
  skinType?: string,
  concerns?: string[],
  sensitivity?: string,
  signal?: AbortSignal
): Promise<ChatResponse> {
  const formData = new FormData()
  formData.append("message", message)
  formData.append("image", image)
  formData.append("session_id", sessionId)
  if (skinType) formData.append("skin_type", skinType)
  if (concerns) concerns.forEach(c => formData.append("concerns", c))
  if (sensitivity) formData.append("sensitivity", sensitivity)

  const response = await fetch(`${API_BASE}/api/v1/agent/chat/image`, {
    method: "POST",
    body: formData,
    signal,
  })
  if (!response.ok) throw new ApiError(response.status, response.statusText)
  return response.json()
}

// 3. SSE 스트리밍
export type SSEEvent =
  | { type: "token"; data: string }
  | { type: "complete"; data: Partial<ChatResponse> }

export async function sendChatMessageStream(
  message: string,
  sessionId: string,
  signal: AbortSignal,
  onEvent: (event: SSEEvent) => void
): Promise<void> {
  const response = await fetch(`${API_BASE}/api/v1/agent/chat/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, session_id: sessionId }),
    signal,
  })

  if (!response.ok) throw new ApiError(response.status, response.statusText)

  const reader = response.body!.getReader()
  const decoder = new TextDecoder()
  let buffer = ""

  while (true) {
    const { done, value } = await reader.read()
    if (done) break

    buffer += decoder.decode(value, { stream: true })
    const lines = buffer.split("

")
    buffer = lines.pop() || ""

    for (const line of lines) {
      if (!line.trim() || !line.startsWith("data: ")) continue
      const data = line.slice(6)
      if (data === "[DONE]") return

      try {
        const parsed = JSON.parse(data)
        if (parsed.token) {
          onEvent({ type: "token", data: parsed.token })
        } else if (parsed.complete) {
          onEvent({ type: "complete", data: parsed })
        }
      } catch (e) {
        console.error("SSE parse error:", e, data)
      }
    }
  }
}
```

**핵심 인사이트**:
- `EventSource` 대신 `fetch` + `ReadableStream` 사용 (POST 요청 지원)
- `AbortController`로 요청 취소 지원
- SSE 형식: `data: {"token": "안녕"}

` 또는 `data: {"complete": true, ...}

`

---

## 주요 컴포넌트

### ChatPage (`pages/chat-page.tsx`)

**메인 페이지**. 세션 관리 + 채팅 UI + 분석 패널.

```typescript
export function ChatPage() {
  const [sessions, setSessions] = useState<SessionRecord[]>(() => getAllSessions())
  const [currentSessionId, setCurrentSessionId] = useState<string>(...)

  const { messages, isLoading, lastAnalysis, lastVlmInput, consultationActive, sendMessage } = useChat(currentSessionId)

  const handleNewSession = () => { const session = createNewSession(); setCurrentSessionId(session.session_id) }
  const handleSelectSession = (id: string) => { setCurrentSessionId(id) }
  const handleDeleteSession = (id: string) => { /* 세션 삭제 + 자동 전환 */ }
  const handleSend = (text: string, image?: File) => { sendMessage(text, { image }) }

  return (
    <MainLayout
      sidebar={<Sidebar sessions={sessions} onNewSession={handleNewSession} onSelectSession={handleSelectSession} onDeleteSession={handleDeleteSession} />}
      header={<Header onNewSession={handleNewSession} />}
    >
      <div className="flex gap-4">
        <ChatContainer messages={messages} isLoading={isLoading} onSend={handleSend} consultationActive={consultationActive} />
        {(lastAnalysis || lastVlmInput) && <AnalysisPanel analysis={lastAnalysis} vlmInput={lastVlmInput} />}
      </div>
    </MainLayout>
  )
}
```

### CategorySelector (`components/recommendations/category-selector.tsx`)

**피부 분석 후 6개 카테고리 버튼 표시**.

```typescript
const CATEGORIES = [
  { id: "serum", label: "세럼", icon: "💧" },
  { id: "cream", label: "크림", icon: "🧴" },
  { id: "toner", label: "토너", icon: "💦" },
  { id: "ampoule", label: "앰플", icon: "💉" },
  { id: "mask", label: "마스크/팩", icon: "😷" },
  { id: "cleansing", label: "클렌징", icon: "🧼" },
]

export function CategorySelector({ skinType, onSelectCategory }: Props) {
  return (
    <div className="grid grid-cols-2 gap-2">
      {CATEGORIES.map(cat => (
        <Button key={cat.id} onClick={() => onSelectCategory(cat.label)} variant="outline">
          {cat.icon} {cat.label}
        </Button>
      ))}
    </div>
  )
}
```

---

## 환경변수

```env
# frontend/.env
VITE_API_URL=http://localhost:8014
VITE_ENABLE_STREAMING=true
```

---

---

## Changelog

### 2026-06-11 - 피부 분석 UI 고도화 + 제품 이미지 + 효능 툴팁

#### 🎨 피부 분석 결과 — 마크다운 표 → 전용 카드
- **문제**: 백엔드 마크다운 표가 한글/이모지 컬럼 폭 제어 불가로 "탄력저\n하", "중\n간"처럼 글자 단위로 깨짐
- **해결**: [SkinAnalysisCard](../frontend/src/components/analysis/skin-analysis-card.tsx) 신규 — `condition_details`를 진행바(SeverityBar)·배지·설명으로 렌더링. 마크다운 표 제거, 백엔드는 간결 요약 텍스트만 전송
- 본문에 표가 남은 이전 세션 호환: 카드 렌더 시 본문의 `| ... |` 표 라인 자동 제거
- `remark-gfm` 설치 — 일반 마크다운 표도 렌더 가능하도록 (`ChatMessage`)

#### 🐛 스크롤 고정 / 추천 개수 / reason 중복 수정
- **채팅 스크롤 고정**: resizable 패널 도입 후 `ChatContainer`가 `flex-1`로 부모 높이를 못 받아 ScrollArea가 안 늘어남 → `h-full`로 수정. 추천 카드가 많아도 스크롤 정상
- **추천 개수 불일치**: 요약문 "10가지" vs 화면 5개(`slice(0,5)`) → `max_recommendations=5`로 통일 (요약·화면·데이터 일치)
- **추천 이유 중복**: `_build_reason`이 공통 매칭 성분만 써서 제품마다 이유 동일 → 제품 고유 성분 강조로 차별화 (백엔드)

#### 💊 추천 성분 hover 효능 툴팁
- 성분에 마우스를 올리면 효능 설명 표시 ([SkinAnalysisCard](../frontend/src/components/analysis/skin-analysis-card.tsx), [SkinScoreCard](../frontend/src/components/analysis/skin-score-card.tsx), [RecommendationCard](../frontend/src/components/recommendations/recommendation-card.tsx))
- 효능 소스: 백엔드 `ingredient_efficacy`(RAG + 보강 사전, 91종 100% 커버) 우선, 없으면 프론트 폴백 사전
- 효능 소스: 백엔드 `ingredient_efficacy`(RAG mechanisms 24개 + 보강 9개) 우선, 없으면 프론트 폴백 사전([ingredient-efficacy.ts](../frontend/src/lib/ingredient-efficacy.ts)) — 옛날 세션도 표시
- 효능 있는 성분만 점선 밑줄 + `cursor-help`

#### 🖼️ 추천 카드 제품 이미지 + 구매 링크
- [RecommendationCard](../frontend/src/components/recommendations/recommendation-card.tsx): 로컬 수집 제품 사진(`/product-images/{id}.jpg`) 우선, 없으면 네이버 CDN 폴백
- "제품 보러가기" 링크 → 네이버 스마트스토어, 이미지 로드 실패 시 `onError`로 영역 숨김

#### 🧩 레이아웃 — 넓힘 + 패널 리사이즈
- 채팅 영역 `max-w-3xl`(768px) → `max-w-[1600px]`, 입력창도 동일하게 정렬
- `react-resizable-panels` 도입 — 분석 결과 존재 시 채팅 ↔ 분석 패널 경계 드래그로 너비 조절 ([resizable.tsx](../frontend/src/components/ui/resizable.tsx))
- 옛날 세션 복원 시 메시지에서 마지막 분석 결과를 찾아 `lastAnalysis` 복원 → 사이드 패널·리사이즈 표시

#### 🗂️ localStorage 용량 문제 해결
- **문제**: 원본 이미지 base64(1~5MB)를 그대로 저장 → 1~2장으로 5MB 한도 초과 → 대화 저장 실패
- **해결**: [image-thumbnail.ts](../frontend/src/lib/image-thumbnail.ts) — canvas로 512px JPEG 썸네일(~20KB)만 저장. **분석은 원본 File로 진행**(품질 영향 없음)
- 용량 초과 시 단계적 정리(이미지 먼저 제거 → 오래된 세션 삭제)

#### 🔗 추천 안정성 — 세션 휘발 대응
- 추천 요청 시 localStorage의 분석 조건(conditions·skin_type·sensitivity)을 함께 전송 → 백엔드 세션이 휘발(API 재시작·TTL)돼도 추천이 상담/설문으로 빠지지 않음 ([use-chat.ts](../frontend/src/hooks/use-chat.ts))

---

### 2026-04-02 - UI/UX 개선 및 타입 안정성 강화

#### 🐛 버그 수정

**1. 로딩 아이콘 중복 표시 문제 해결**
- **문제**: 스트리밍 응답 시 TypingIndicator와 커서 애니메이션이 동시에 표시되는 타이밍 이슈
- **원인**: `setIsLoading(true)` 호출 시점과 `isStreaming: true` 메시지 추가 시점 불일치
- **해결**:
  - 비스트리밍 모드: 요청 시작 즉시 `setIsLoading(true)` 호출
  - 스트리밍 모드: placeholder 메시지 추가 **후** `setIsLoading(true)` 호출
- **파일**: [use-chat.ts:83-153](../frontend/src/hooks/use-chat.ts#L83-L153)
- **근거**: placeholder 메시지가 state에 추가된 후 로딩 상태를 설정하여, chat-container.tsx의 조건부 렌더링이 정확히 작동하도록 보장

**2. "응답이 비어있습니다" 메시지 개선**
- **문제**: 스트리밍 응답이 비어있을 때 사용자 친화적이지 않은 폴백 메시지
- **해결**:
  - 빈 응답 발생 시 디버깅 로그 추가 (브라우저 콘솔)
  - 더 명확한 에러 메시지: "응답을 생성하지 못했습니다. 다시 시도해주세요."
  - 빈 응답 원인 추적용 로깅:
    ```typescript
    console.error("[use-chat] 빈 응답 발생", {
      hasStreamingContent: !!streamingContent,
      hasCompleteData: !!completeData,
      completeDataResponse: completeData?.response,
      agentUsed: completeData?.agent_used,
    })
    ```
- **파일**: [use-chat.ts:184-205](../frontend/src/hooks/use-chat.ts#L184-L205)

#### 🔧 타입 안정성 강화

**SSEEvent 타입 정의 보완**
- **문제**: `complete` 이벤트 타입에 `response` 필드 누락으로 TypeScript 에러 발생
- **해결**: SSEEvent union 타입에 `response: string` 필드 추가
- **파일**: [client.ts:25](../frontend/src/api/client.ts#L25)
- **근거**: 백엔드 graph_agent_service.py는 `response` 필드를 전송하지만, 프론트엔드 타입 정의에 없어 타입 불일치 발생. 타입 추가로 백엔드-프론트엔드 계약 일치

#### 📊 변경 사항 요약

| 파일 | 변경 내용 | 줄 수 |
|------|----------|-------|
| `use-chat.ts` | 로딩 상태 관리 타이밍 조정 | ~5줄 |
| `use-chat.ts` | 빈 응답 디버깅 로그 추가 | ~10줄 |
| `client.ts` | SSEEvent 타입 `response` 필드 추가 | ~1줄 |
| `client.ts` | VLM 분석 시간 고려 이미지 폴링 타임아웃 10분으로 연장 | ~1줄 |

### 2026-04-14 - 대용량 VLM 인퍼런스 타임아웃 해결

#### 🐛 버그 수정

**이미지 분석 타임아웃 오류 (폴링 한계 초과) 해결**
- **문제**: 백엔드에서 이미지 분석(약 4분 소요) 중 프론트엔드에서 2분 만에 "이미지 분석 시간이 초과되었습니다" 오류 발생 후 상담 폼으로 폴백
- **원인**: 백엔드의 VLM + Gemma 추론 처리 시간이 길어졌으나, UI 폴링 제한 시간이 120,000ms(2분)으로 하드코딩되어 강제 에러 처리
- **해결**: `IMAGE_POLL_MAX_MS` 값을 120_000에서 600_000(10분)으로 확장하여 대용량 모델 분석 시간 확보
- **파일**: [client.ts:19](../frontend/src/api/client.ts#L19)

**텍스트 채팅 (LLM) 타임아웃 오류 해결**
- **문제**: 대형 언어 모델(`Gemma4:26b`)이 `synthesize` 노드에서 추천 결과를 요약하고 생성하는 데 60초 이상이 소요되었을 때 프론트엔드가 응답을 강제 중단(빈 응답)하는 현상 발생
- **해결**: 프론트엔드의 텍스트 채팅 타임아웃(`TIMEOUT_MS.chat`)을 60,000ms(1분)에서 180,000ms(3분)으로 3배 확장하여 긴 생성 시간을 안정적으로 대기하도록 수정
- **파일**: [client.ts:17](../frontend/src/api/client.ts#L17)

#### 🧪 테스트 방법

```bash
# 프론트엔드 빌드
export NVM_DIR="$HOME/.nvm" && [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh" && nvm use 20
cd frontend && npm run build

# 브라우저 개발자 도구에서 확인
# 1. 텍스트 메시지 전송 → 로딩 아이콘 1개만 표시
# 2. 빈 응답 발생 시 Console에 디버깅 로그 출력
```

#### 📚 관련 문서
- [성능 최적화 완료](design-docs/performance-optimization.md#구현-상태)
- [Backend API 스펙](BACKEND.md)

---

### 2026-04-02 (오후) - 스트리밍 아키텍처 개선

#### 🔧 백엔드 스트리밍 로직 변경

**"응답이 비어있습니다" 근본 원인 해결**
- **문제**: `astream_events()`의 `on_chain_end` 이벤트가 부분적인 output만 반환 → `final_response` 누락
- **근거**:
  - 비스트리밍 모드 `invoke()`는 전체 state 반환 → 정상 동작
  - 스트리밍 모드 `astream_events()`는 이벤트만 반환 → `result.update(output)` 병합 시 final_response 누락
- **해결**: `astream_events()` → `astream()` 변경
  - `astream(stream_mode="updates")`는 각 노드 실행 후 **전체 state** 반환
  - `result.update(node_output)`로 final_response 보장
- **파일**: [graph_agent_service.py:119-137](../../api/services/graph_agent_service.py#L119-L137)

#### ⚠️ Trade-off: LLM 토큰 스트리밍 제거

**변경 전 (astream_events)**:
```
사용자 입력 → LLM 토큰 실시간 스트리밍 ("안", "녕", "하", "세", "요") → 완료
효과: ChatGPT 스타일 글자가 순차적으로 나타남
```

**변경 후 (astream)**:
```
사용자 입력 → TypingIndicator 표시 → 노드 완료 대기 → 전체 응답 한 번에 표시
효과: 노드 진행 상황만 표시, 응답은 완료 후 즉시 표시
```

**제거된 프론트엔드 코드**:
- `streamingContent` 변수 (토큰 누적)
- `isStreaming` 플래그 (커서 애니메이션)
- `type: "token"` 이벤트 처리 로직
- placeholder 메시지 + 실시간 업데이트
- 커서 애니메이션 (`|` 깜빡임)

**영향**:
- ✅ 응답 보장 (final_response 100% 전달)
- ❌ 토큰별 타이핑 효과 없음 (노드 완료 후 즉시 표시)
- ✅ 코드 복잡도 감소 (~40줄 제거)
- ✅ 노드별 진행 상황 표시 유지 (node_start, node_end)

#### 📊 변경 사항 요약

| 레이어 | 파일 | 변경 내용 | 줄 수 |
|--------|------|----------|-------|
| **Backend** | `graph_agent_service.py` | astream_events → astream 변경 | ~20줄 |
| **Frontend** | `use-chat.ts` | 토큰 스트리밍 로직 제거 | -40줄 |
| **Frontend** | `chat-message.tsx` | isStreaming 커서 애니메이션 제거 | -3줄 |
| **Frontend** | `chat-container.tsx` | isStreaming 조건 제거 | -1줄 |
| **Frontend** | `types.ts` | isStreaming 타입 제거 | -1줄 |

#### 🧪 테스트 결과

```bash
# 백엔드 스트리밍 테스트
curl -X POST http://localhost:8014/api/v1/agent/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "안녕", "session_id": "test"}'

# 결과: response 필드에 정상 응답 포함
{"type": "complete", "response": "안녕하세요! 어떤 피부 고민이 있으신가요?", ...}
```

#### 💡 향후 개선 방향

토큰 스트리밍을 복원하려면 **Hybrid 접근** 필요:
1. `astream_events`로 LLM 토큰 수신 (on_chat_model_stream)
2. `astream` 또는 최종 `invoke()`로 final_response 보장
3. 두 스트림 병합 (복잡도 증가, 그래프 중복 실행 위험)

**권장**: 현재 방식 유지 (응답 보장 우선, UX는 노드 진행 상황으로 충분)

#### 📚 관련 문서
- [Backend 스트리밍 구현](BACKEND.md)
- [LangGraph astream vs astream_events](https://langchain-ai.github.io/langgraph/)

---

### 2026-04-02 (저녁) - 추천 점수 정규화 및 크롤링 통합

#### 🔧 추천 점수 0~10점 정규화

**문제**: 점수가 무제한 범위 (10.5점 등 발생)
- **원인**: 성분별 점수 누적 + 보너스로 10점 이상 가능
- **해결**: Min-Max 정규화 적용
  ```python
  # 1위 제품 = 10.0점
  # 최하위 제품 = 0.0점
  normalized_score = ((score - min_score) / (max_score - min_score)) * 10
  ```
- **파일**: [graph_rag_recommender.py:391-408](../../core/graph_rag_recommender.py#L391-L408)
- **효과**:
  - 모든 추천 제품이 0~10점 범위로 표시
  - 1위는 항상 10점, 상대적 점수 비교 가능
  - 프론트엔드 색상 기준 (8점 이상 초록색) 정상 작동

**타입 정의 업데이트**:
```typescript
export interface Recommendation {
  score: number  // 0.0 ~ 10.0 (Min-Max 정규화)
}
```

#### 🕷️ 네이버 제품 크롤링 통합

**신규 스크립트**: [crawl_naver_products.py](../../scripts/crawl_naver_products.py)
- **기능**:
  1. 네이버 쇼핑 API로 제품 검색
  2. 스마트스토어 **상품정보제공고시 표** 크롤링
  3. **고객 리뷰** 크롤링 (별점, 텍스트, 작성일)
  4. 로봇 감지 우회 (selenium-stealth, 랜덤 대기, User-Agent)
- **필터링**: 상품정보제공고시 표가 있는 제품만 수집
- **출력**: `data/naver_products/products_with_reviews.json`

**삭제된 파일**:
- ~~`scripts/collect_naver_shopping.py`~~ (API 전용)
- ~~`scripts/crawl_smartstore_product_info.py`~~ (제품 정보만)

**추가 패키지** (`requirements.txt`):
```
selenium>=4.15.0
beautifulsoup4>=4.12.0
selenium-stealth>=1.0.6
```

#### 📊 변경 사항 요약

| 레이어 | 파일 | 변경 내용 | 줄 수 |
|--------|------|----------|-------|
| **Backend** | `graph_rag_recommender.py` | Min-Max 점수 정규화 추가 | +13줄 |
| **Frontend** | `FRONTEND.md` | 타입 주석 수정 (0~10점) | ~1줄 |
| **Scripts** | `crawl_naver_products.py` | 통합 크롤러 신규 작성 | +560줄 |
| **Scripts** | 기존 2개 스크립트 삭제 | - | -540줄 |
| **Docs** | `CRAWLING_GUIDE.md` | 크롤링 가이드 신규 작성 | +320줄 |

#### 🧪 테스트 방법

**점수 정규화 확인**:
```bash
# 백엔드 재시작
docker compose restart api

# 프론트엔드에서 추천 요청 → 점수 10점 이하 확인
```

**크롤링 테스트**:
```bash
# 패키지 설치
pip install selenium beautifulsoup4 selenium-stealth

# 테스트 실행 (5개 제품만)
python scripts/crawl_naver_products.py --limit 5 --max-reviews 30 --dry-run

# 결과 확인
cat data/naver_products/products_with_reviews.json | jq '.[0]'
```

#### 📚 관련 문서
- [크롤링 가이드](../CRAWLING_GUIDE.md)
- [성능 최적화](design-docs/performance-optimization.md)

---

**참고**:
- [ARCHITECTURE.md](../ARCHITECTURE.md) - 전체 시스템 아키텍처
- [AGENTS.md](../AGENTS.md) - 에이전트 상세
- [React 공식 문서](https://react.dev)
- [Shadcn UI](https://ui.shadcn.com)
