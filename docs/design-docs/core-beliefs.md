# 핵심 설계 원칙

## 프로젝트 철학

화장품 추천 시스템은 **신뢰성**, **투명성**, **성능**을 최우선으로 합니다.

### 1. 지식 기반 추천 (Knowledge-Driven)

**원칙**: LLM 환각(hallucination)을 최소화하기 위해 검증된 지식 그래프 기반 추천

**근거**:
- LLM은 창의적이지만 사실 정확도가 낮을 수 있음
- 화장품 성분/효능은 과학적 근거가 필요
- 사용자 피부에 직접 닿는 제품 → 오추천 시 부작용 가능

**구현**:
```
Graph RAG (329KB JSON)
- 제품 노드 (brand, category, skin_types, ingredients)
- 효능 노드 (effects)
- 성분 노드 (ingredients, side_effects, mechanisms)
- 엣지 (RECOMMENDED_FOR, BAD_COMBINATION, GOOD_COMBINATION)
```

**LLM 역할**:
- 사용자 의도 파악 (Planning)
- 자연어 응답 생성 (요약, 설명)
- 대화형 상담 (정보 수집)

**Trade-off**: 새 제품 추가 시 수동 데이터 입력 필요

---

### 2. 실시간 스트리밍 (Streaming-First)

**원칙**: 사용자 경험 최우선 - 느린 LLM 응답도 즉시 피드백

**근거**:
- LLM 추론 시간: 1-3초 (긴 응답 시 10초+)
- 사용자는 기다리는 동안 이탈 가능
- 토큰 단위 스트리밍 → 즉각적인 피드백

**구현**:
```
Backend: LangGraph.astream_events(version="v2")
  → SSE (Server-Sent Events)
  → Frontend: AsyncGenerator

프론트엔드 렌더링:
  for await (const event of stream) {
    if (event.type === "token") {
      appendToMessage(event.content)  // 실시간 업데이트
    }
  }
```

**예외**: VLM 분석은 스트리밍 미지원 (MLX-VLM 제약)

---

### 3. 성능 최적화 우선 (Performance-First)

**원칙**: 응답 시간 1초 이내 목표 (평균)

**근거**:
- 사용자는 3초 이상 기다리지 않음
- 반복 요청이 많음 (캐싱 효과 큼)
- 모바일 환경 고려 (네트워크 지연)

**전략**:
1. **Fast Path 라우팅**: 간단한 요청은 LLM 호출 제거 (0.05초)
2. **LLM 캐싱**: 동일 요청은 캐시 재사용 (0.05초)
3. **엣지 인덱싱**: 그래프 탐색 O(n) → O(1) (1000배 개선)
4. **Set 변환**: 리스트 검색 O(n) → O(1)

**Trade-off**: 메모리 사용량 증가 (~50MB)

---

### 4. 상태 없는 백엔드 (Stateless Backend)

**원칙**: 세션 상태는 메모리 기반, 영구 저장 없음

**근거**:
- 프로토타입 단계 - DB 오버엔지니어링 방지
- 세션 만료 시 자동 삭제 (30분)
- 스케일 아웃 불필요 (단일 인스턴스)

**구현**:
```python
# Backend: 메모리 딕셔너리
_sessions = {}  # session_id → messages
_sessions[f"{session_id}_meta"] = {}  # 메타데이터

# Frontend: localStorage
chat_sessions = [
  { session_id, title, messages, last_analysis, ... }
]
```

**향후**: Redis/PostgreSQL로 마이그레이션 (멀티 인스턴스 시)

---

### 5. 명확한 에이전트 분리 (Clear Separation of Concerns)

**원칙**: 각 에이전트는 단일 책임만 가짐

**근거**:
- 디버깅 용이
- 각 에이전트 독립적으로 최적화 가능
- 새 기능 추가 시 기존 코드 영향 최소화

**에이전트 구조**:
```
Supervisor: 라우팅만 (의도 분류)
  ├─ Consultation: 정보 수집만
  ├─ VLM: 이미지 분석만
  ├─ Recommendation: 추천만
  ├─ Comparison: 비교만
  ├─ ProductAnalysis: 성분 분석만
  └─ General: 일반 답변만
```

**Trade-off**: 에이전트 간 중복 코드 가능 (프롬프트 유틸 등)

---

### 6. 타입 안전성 (Type Safety)

**원칙**: TypeScript (프론트엔드) + Python 타입 힌트 (백엔드)

**근거**:
- 런타임 에러 방지
- IDE 자동완성 지원
- 리팩토링 안전성

**구현**:
```typescript
// 프론트엔드: TypeScript 엄격 모드
interface ChatMessage {
  role: "user" | "assistant"
  content: string
  recommendations?: Recommendation[]
  skin_analysis?: SkinAnalysis
  // ...
}
```

```python
# 백엔드: TypedDict + Pydantic
class AgentState(TypedDict):
    messages: list[BaseMessage]
    skin_analysis: SkinAnalysis | None
    # ...

class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
```

---

### 7. 사용자 중심 에러 처리 (User-Friendly Error Handling)

**원칙**: 기술적 에러를 사용자 친화적 메시지로 변환

**근거**:
- "Connection refused" → "서버에 연결할 수 없습니다"
- "500 Internal Server Error" → "일시적인 문제가 발생했습니다"

**구현**:
```typescript
// frontend/src/api/errors.ts
export function classifyError(status: number): ApiError {
  if (status === 400) return new ApiError(status, "잘못된 요청입니다")
  if (status === 500) return new ApiError(status, "서버 오류가 발생했습니다")
  // ...
}

export function isNetworkError(err: unknown): boolean {
  return err instanceof TypeError && err.message.includes("fetch")
}
```

**프론트엔드 표시**:
```tsx
{error && (
  <Alert variant="destructive">
    <AlertTitle>오류</AlertTitle>
    <AlertDescription>{error}</AlertDescription>
  </Alert>
)}
```

---

### 8. 점진적 개선 (Iterative Improvement)

**원칙**: 완벽보다는 동작하는 버전 먼저 배포

**근거**:
- 프로토타입 단계 - 사용자 피드백 중요
- 오버엔지니어링 방지
- 빠른 MVP 검증

**우선순위**:
1. ✅ 핵심 기능 (상담, VLM, 추천) - 완료
2. ✅ 성능 최적화 (Fast Path, 캐싱) - 완료
3. 🔄 데이터 확장 (더 많은 제품/성분)
4. ⏭️ 고급 기능 (가격 비교, 리뷰 통합)

---

### 9. 로컬 우선 개발 (Local-First Development)

**원칙**: 외부 서비스 의존도 최소화

**근거**:
- Ollama: 로컬 LLM (API 비용 없음)
- MLX-VLM: 로컬 VLM (Apple Silicon 최적화)
- localStorage: 프론트엔드 세션 (서버 부하 없음)

**외부 의존성**:
- Ollama 서버 (Docker 네트워크)
- Nginx (프록시)

**Trade-off**: 성능은 하드웨어에 의존 (GPU 필수)

---

### 10. 문서 우선 (Documentation-First)

**원칙**: 코드만큼 중요한 문서

**근거**:
- 프로젝트 중단 후 재시작 시 컨텍스트 복원
- 새 개발자 온보딩 시간 단축
- 아키텍처 결정 이유 추적

**문서 구조**:
```
harness/
├── ARCHITECTURE.md      # 전체 시스템 구조
├── AGENTS.md            # 에이전트 상세
├── FRONTEND.md          # 프론트엔드 구현
├── docs/
│   ├── design-docs/     # 설계 문서
│   ├── exec-plans/      # 실행 계획
│   └── references/      # 참고 자료
└── ...
```

---

## 반(反) 패턴 (Anti-Patterns)

### ❌ LLM에게 제품 추천 직접 요청
```python
# Bad: LLM 환각 가능
prompt = "여드름에 좋은 세럼 추천해줘"
response = llm.invoke(prompt)
# → "A 제품이 좋습니다" (근거 없음)
```

```python
# Good: Graph RAG 기반 추천
recommendations = graph_rag.recommend(
    conditions=["Acne"],
    skin_type="oily"
)
# → 지식 그래프에서 검증된 제품만 반환
```

### ❌ 동기식 LLM 호출
```python
# Bad: 사용자는 3초 기다림
response = llm.invoke(prompt)
return {"response": response}
```

```python
# Good: 스트리밍 응답
async for chunk in llm.astream(prompt):
    yield {"token": chunk.content}
```

### ❌ 글로벌 상태 변경
```python
# Bad: 에이전트 간 부작용
global _user_info
def consultation_node(state):
    _user_info["skin_type"] = "oily"  # 다른 세션에 영향
```

```python
# Good: 상태 불변성
def consultation_node(state: AgentState) -> dict:
    return {"vlm_input": VlmInput(skin_type="oily")}
```

### ❌ 에러 무시
```python
# Bad: 조용한 실패
try:
    result = dangerous_operation()
except:
    pass  # 무엇이 문제인지 알 수 없음
```

```python
# Good: 명시적 에러 처리
try:
    result = dangerous_operation()
except ValueError as e:
    logger.error(f"Invalid input: {e}")
    return {"error": "입력값을 확인해주세요"}
```

---

## 설계 결정 기록 (Design Decisions)

### 1. LangGraph vs LangChain
**결정**: LangGraph 선택
**이유**:
- Stateful 워크플로우 지원
- 조건부 라우팅 (conditional_edges)
- 에이전트 간 루프 가능

**대안**: LangChain (체인 기반, 단방향 흐름)

---

### 2. Ollama vs OpenAI API
**결정**: Ollama (로컬 LLM)
**이유**:
- API 비용 없음
- 데이터 프라이버시 (외부 전송 없음)
- 오프라인 동작 가능

**Trade-off**: 성능은 하드웨어 의존, GPU 필수

---

### 3. localStorage vs Backend Session
**결정**: 하이브리드
- **Backend**: 메모리 세션 (30분 TTL)
- **Frontend**: localStorage (영구 저장)

**이유**:
- Backend는 가벼움 (DB 불필요)
- Frontend는 오프라인 열람 가능

---

### 4. SSE vs WebSocket
**결정**: SSE (Server-Sent Events)
**이유**:
- 단방향 스트림 (서버 → 클라이언트)만 필요
- 구현 단순 (fetch API 사용)
- HTTP/2 호환

**대안**: WebSocket (양방향이지만 오버킬)

---

### 5. Shadcn/ui v4 vs v3
**결정**: v4 (@base-ui/react)
**이유**:
- 최신 버전 (2026년 기준)
- Radix UI 의존성 제거 (번들 크기 감소)

**마이그레이션 포인트**: `asChild` → `render` prop

---

## 참고 문서

- [ARCHITECTURE.md](../../ARCHITECTURE.md) - 시스템 구조
- [performance-optimization.md](./performance-optimization.md) - 성능 최적화
- [../exec-plans/tech-debt-tracker.md](../exec-plans/tech-debt-tracker.md) - 기술 부채
