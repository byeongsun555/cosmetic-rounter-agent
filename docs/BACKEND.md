# Backend 구현 문서

> **작성 목적**: 실제 코드 기반 문서화로 AI 개발 효율 향상
>
> **마지막 업데이트**: 2026-06-04
> **분석 대상**: api/, core/, graphs/, harness/ (총 22개 파일)

---

## 📑 목차

1. [개요](#개요)
2. [API 레이어 (FastAPI)](#api-레이어-fastapi)
3. [Core 레이어 (추천 엔진)](#core-레이어-추천-엔진)
4. [Graphs 레이어 (LangGraph 멀티 에이전트)](#graphs-레이어-langgraph-멀티-에이전트)
5. [데이터 흐름](#데이터-흐름)
6. [주요 패턴](#주요-패턴)

---

## 개요

### 아키텍처 레이어

```
┌──────────────────────────────────────────┐
│  API Layer (FastAPI)                     │
│  - 5개 엔드포인트 (chat, stream, image,  │
│    tasks, session)                       │
│  - 세션 관리 (TTL + LRU)                  │
└──────────────────┬───────────────────────┘
                   │ 이미지 요청
┌──────────────────▼───────────────────────┐
│  Celery + Redis (비동기 큐)               │
│  - image_analysis 전용 큐                │
│  - GPU 직렬화 (concurrency=1)            │
└──────────────────┬───────────────────────┘
                   │
┌──────────────────▼───────────────────────┐
│  Graphs Layer (LangGraph)                │
│  - 8개 에이전트 (Supervisor 패턴)        │
│  - StateGraph + 조건부 라우팅             │
│  - Routine Agent 추가 (2026-04-14)       │
└──────────────────┬───────────────────────┘
                   │
┌──────────────────▼───────────────────────┐
│  Core Layer (추천 엔진)                   │
│  - Graph RAG (JSON/Neo4j)                │
│  - VLM (Qwen3-VL 30B LoRA)              │
│  - 영어↔한국어 변환기                    │
└──────────────────────────────────────────┘
```

### 기술 스택

| 레이어 | 기술 | 버전 | 용도 |
|--------|------|------|------|
| **API** | FastAPI | 최신 | REST API + SSE 스트리밍 |
| **Graphs** | LangGraph | 최신 | 멀티 에이전트 오케스트레이션 |
| **LLM** | Ollama | 최신 | LLM 추론 (Planning, 상담, 비교) |
| **VLM** | Qwen2/Qwen3-VL | 7B/30B | 피부 이미지 분석 |
| **추천** | Graph RAG | - | 지식 그래프 기반 추천 |

---

## API 레이어 (FastAPI)

### 1. 앱 구조 ([api/main.py](../api/main.py))

#### 1.1 FastAPI 앱 초기화

```python
app = FastAPI(
    title="AI 피부 분석 & 화장품 추천 멀티 에이전트 API",
    version="2.0.0",
    description="LangGraph 기반 멀티 에이전트 시스템",
    lifespan=lifespan,  # lifespan 컨텍스트 매니저
)
```

**핵심 설정**:
- **Port**: 8014 (Docker: 8000 → 8014 매핑)
- **CORS**: 환경변수 `CORS_ORIGINS` (기본값: `http://localhost:5173,3000`)
- **Lifespan**: VLM 사전 로딩 + 세션 정리 스레드

#### 1.2 Lifespan 관리

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Gemma 4 웜업 (gemma4 백엔드 전용, 백그라운드)
    t_gemma = threading.Thread(target=_preload_gemma4, daemon=True)
    t_gemma.start()

    # 2. Ollama 웜업 (ollama 백엔드 전용, 백그라운드)
    t_ollama = threading.Thread(target=_preload_ollama, daemon=True)
    t_ollama.start()

    # 3. 세션 정리 스레드 (SESSION_TTL_MINUTES/2 주기)
    cleanup = threading.Thread(target=_session_cleanup_loop, daemon=True)
    cleanup.start()

    yield  # 앱 실행
```

**역할**:
1. **Ollama 웜업** (`_preload_ollama`):
   - `LLM_BACKEND=ollama` 시 서버 시작 시점에 모델에 더미 요청을 보내 GPU 예열
   - Cold start 제거: 미적용 시 첫 요청이 ~57초 model reload를 맞음 (실측)
2. **세션 정리** (`_session_cleanup_loop`):
   - `SESSION_TTL_MINUTES / 2` 주기 (최소 300초)로 만료 세션 삭제
   - `GraphAgentService.cleanup_expired_sessions()` 호출
   - 예외 발생 시 `logger.exception()`으로 기록 후 동일 주기 후 재시도 (무음 실패 방지)

#### 1.3 CORS 설정

```python
_cors_raw = os.environ.get("CORS_ORIGINS", "")
if _cors_raw:
    _cors_origins = [o.strip() for o in _cors_raw.split(",") if o.strip()]
else:
    _cors_origins = ["http://localhost:5173", "http://localhost:3000"]

_allow_creds = "*" not in _cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_allow_creds,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

**규칙**:
- `CORS_ORIGINS="*"` 시 credentials 비활성화
- 개발 환경 기본값: Vite(5173) + CRA(3000)

---

### 2. 라우터 ([api/routers/agent_chat.py](../api/routers/agent_chat.py))

#### 2.1 엔드포인트 5개

| 엔드포인트 | HTTP | 용도 | 응답 타입 |
|-----------|------|------|----------|
| **`/chat`** | POST | 텍스트 채팅 (동기) | JSON |
| **`/chat/stream`** | POST | 텍스트 채팅 (스트리밍) | SSE |
| **`/chat/image`** | POST | 이미지 업로드 → Celery 태스크 제출 | JSON (`task_id`) |
| **`/tasks/{task_id}`** | GET | 이미지 분석 태스크 상태 폴링 | JSON |
| **`/session/{id}`** | DELETE | 세션 초기화 | JSON |

> **`/chat/image` 변경 (2026-04-14)**: 동기 블로킹 → Celery 비동기 큐로 전환. 이미지 제출 시 즉시 `task_id` 반환, 결과는 `/tasks/{id}` 폴링으로 수신.
>
> **이미지 태스크 안정성 (2026-06-04)**: `analyze_image_task`에 `reject_on_worker_lost=True`(SIGKILL 시 재배달) + idempotency 가드(`image_path` 부재 = 이미 완료된 실행 → 즉시 반환)를 추가해 워커 손실 시 GPU 중복 처리를 방지. 상세: [RELIABILITY.md §2.1](RELIABILITY.md).
>
> **VLM SGLang 전환 (2026-06-10)**: `VLM_BACKEND=sglang` 시 Celery 워커가 GPU를 점유하지 않고 SGLang HTTP API(`core/vlm_http_client.py`)에 위임. 이미지 분석 시간 **~106초 → ~8초** (실측). `VLM_BACKEND=local`로 transformers 폴백 가능. 상세: [MODELS.md §VLM](MODELS.md).

#### 2.2 텍스트 채팅 (`POST /api/v1/agent/chat`)

```python
@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    logger.info("채팅 요청 session=%s", request.session_id)
    service = GraphAgentService.get_instance()  # 싱글톤
    result = service.process_message(
        message=request.message,
        session_id=request.session_id,
        image_path=request.image_path,
        skin_type=request.skin_type,
        concerns=request.concerns,
        sensitivity=request.sensitivity,
        comparison_products=request.comparison_products,
    )
    return ChatResponse(**result)
```

**요청 스키마** ([api/schemas/chat.py](../api/schemas/chat.py)):
```python
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    image_path: Optional[str] = None
    skin_type: Optional[str] = None
    concerns: Optional[list[str]] = None
    sensitivity: Optional[str] = None
    comparison_products: Optional[list[str]] = None
```

**응답 스키마**:
```python
class ChatResponse(BaseModel):
    session_id: str
    response: str
    agent_used: str
    recommendations: Optional[list[dict]] = None
    comparison_result: Optional[dict] = None
    consultation_active: bool = False
    skin_analysis: Optional[dict] = None
    vlm_input: Optional[dict] = None
    product_analysis: Optional[dict] = None
```

#### 2.3 스트리밍 채팅 (`POST /api/v1/agent/chat/stream`)

```python
@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    logger.info("채팅 스트리밍 요청 session=%s", request.session_id)
    service = GraphAgentService.get_instance()

    return StreamingResponse(
        service.process_message_stream(...),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Nginx 버퍼링 비활성화
        },
    )
```

> **Disconnect 안정성 (2026-06-04)**: 클라이언트가 스트림 중 연결을 끊으면 `astream` yield 지점에서 `GeneratorExit`이 발생한다. `process_message_stream`은 부수 상태 정리(langfuse flush·히스토리 갱신/롤백·세션 저장)를 `finally`로 처리해 disconnect 시에도 세션이 stuck되거나 오염되지 않는다. 상세: [RELIABILITY.md §2.1](RELIABILITY.md).

**SSE 이벤트 타입** (5가지):
```typescript
type SSEEvent =
  | { type: "node_start", node: string }
  | { type: "token", content: string }
  | { type: "node_end", node: string }
  | { type: "complete", session_id: string, agent_used: string, ... }
  | { type: "error", message: string }
```

#### 2.4 이미지 업로드 (`POST /api/v1/agent/chat/image`) — 비동기 전환

> **변경일**: 2026-04-14 — 동기 블로킹에서 Celery 비동기 큐로 전환

```python
@router.post("/chat/image", response_model=ImageTaskSubmit)
def chat_with_image(...):
    # 1. 이미지 검증 + 저장 (기존과 동일)
    validate_image_upload(image)
    save_path = UPLOAD_DIR / f"{uuid.uuid4()}{ext}"

    # 2. Celery 태스크 제출 → 즉시 반환 (블로킹 없음)
    task = analyze_image_task.delay(
        session_id=session_id,
        message=message,
        image_path=str(save_path),
        ...
    )
    return ImageTaskSubmit(task_id=task.id, status="pending", session_id=session_id)
```

**응답 스키마**:
```python
class ImageTaskSubmit(BaseModel):
    task_id: str       # Celery task UUID
    status: str        # "pending"
    session_id: str

class ImageTaskResult(BaseModel):
    task_id: str
    status: str        # pending | running | done | error
    result: Optional[dict] = None   # ChatResponse 데이터
    error: Optional[str] = None
```

**이미지 검증** ([api/utils/upload_validation.py](../api/utils/upload_validation.py)):
- **허용 타입**: `image/jpeg`, `image/png`, `image/jpg`, `image/webp`
- **최대 크기**: 10MB (환경변수 `MAX_IMAGE_SIZE_MB`)
- **매직 바이트 검증**: Content-Type 스푸핑 방지 — JPEG(`\xff\xd8\xff`), PNG(`\x89PNG\r\n\x1a\n`), WebP(`RIFF????WEBP`) 시그니처 확인

#### 2.5 태스크 폴링 (`GET /api/v1/agent/tasks/{task_id}`)

```python
@router.get("/tasks/{task_id}", response_model=ImageTaskResult)
def get_task_result(task_id: str):
    result = AsyncResult(task_id, app=celery_app)
    if result.state == "SUCCESS":
        return ImageTaskResult(task_id=task_id, status="done", result=result.get())
    elif result.state == "FAILURE":
        return ImageTaskResult(task_id=task_id, status="error", error=str(result.info))
    return ImageTaskResult(task_id=task_id, status=result.state.lower())
```

**프론트엔드 폴링 전략** ([frontend/src/api/client.ts](../frontend/src/api/client.ts)):
- 제출 후 2초 간격 폴링
- 최대 대기: 120초 (VLM 처리 한계)
- `AbortSignal` 지원 (사용자 취소 가능)

---

### 3. 서비스 레이어 ([api/services/graph_agent_service.py](../api/services/graph_agent_service.py))

#### 3.1 싱글톤 패턴

```python
class GraphAgentService:
    _instance = None
    _lock = threading.Lock()

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance
```

**이유**: LangGraph 컴파일 비용이 크므로 앱 전체에서 하나의 인스턴스 공유

#### 3.2 세션 관리

```python
def __init__(self):
    self._graph = None
    self._sessions: dict[str, list] = {}  # session_id → message history
    self._last_activity: dict[str, float] = {}  # session_id → epoch timestamp
    self._session_ttl = int(os.environ.get("SESSION_TTL_MINUTES", "60")) * 60
    self._max_sessions = int(os.environ.get("MAX_SESSIONS", "1000"))
```

**세션 정책**:
1. **TTL 관리**: 60분 (환경변수 `SESSION_TTL_MINUTES`)
2. **용량 제한**: 최대 1000개 (환경변수 `MAX_SESSIONS`)
3. **LRU 제거**: 용량 초과 시 가장 오래된 세션 삭제

#### 3.3 세션 TTL 구현

```python
def _touch_session(self, session_id: str):
    """세션 활동 시간 갱신"""
    self._last_activity[session_id] = time.time()

def _is_expired(self, session_id: str) -> bool:
    """TTL 초과 여부"""
    last = self._last_activity.get(session_id)
    if last is None:
        return False
    return (time.time() - last) > self._session_ttl

def _evict_oldest_if_full(self):
    """최대 세션 수 초과 시 가장 오래된 세션 제거"""
    real_sessions = [k for k in self._sessions if not k.endswith("_meta")]
    if len(real_sessions) < self._max_sessions:
        return
    oldest = min(real_sessions, key=lambda sid: self._last_activity.get(sid, 0))
    self.clear_session(oldest)
    logger.info(f"세션 용량 초과로 가장 오래된 세션 제거: {oldest[:8]}...")
```

#### 3.4 동기 처리 (`process_message`)

```python
def process_message(
    self, message: str, session_id: Optional[str] = None, ...
) -> dict:
    if not session_id:
        session_id = str(uuid.uuid4())

    # 만료 세션 처리
    if self._is_expired(session_id):
        self.clear_session(session_id)

    # 용량 초과 시 가장 오래된 세션 제거
    self._evict_oldest_if_full()

    # 활동 시간 갱신
    self._touch_session(session_id)

    # 세션 히스토리
    history = self._sessions.setdefault(session_id, [])
    history.append(HumanMessage(content=message))

    # 초기 상태 구성
    state = self._build_initial_state(history, ...)

    # 그래프 실행
    graph = self._get_graph()
    result = graph.invoke(state)

    # AI 응답을 히스토리에 추가
    final_response = result.get("final_response", "")
    if final_response:
        history.append(AIMessage(content=final_response))

    # 세션 상태 저장
    self._save_session_meta(session_id, result)

    return {
        "session_id": session_id,
        "response": final_response,
        "agent_used": result.get("current_agent", "supervisor"),
        ...
    }
```

#### 3.5 스트리밍 처리 (`process_message_stream`)

```python
async def process_message_stream(self, message: str, ...) -> AsyncGenerator:
    # ... 동일한 세션 관리 로직 ...

    # 그래프 스트리밍 실행
    graph = self._get_graph()
    result = {}

    async for event in graph.astream_events(state, version="v2"):
        event_type = event.get("event")

        # 노드 시작
        if event_type == "on_chain_start" and "node" in event.get("metadata", {}):
            current_node = event["metadata"]["langgraph_node"]
            yield f"data: {json.dumps({'type': 'node_start', 'node': current_node})}\n\n"

        # LLM 스트리밍 토큰
        elif event_type == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk")
            if chunk and hasattr(chunk, "content") and chunk.content:
                yield f"data: {json.dumps({'type': 'token', 'content': chunk.content})}\n\n"

        # 노드 종료
        elif event_type == "on_chain_end" and "node" in event.get("metadata", {}):
            node = event["metadata"]["langgraph_node"]
            output = event.get("data", {}).get("output", {})
            if isinstance(output, dict):
                result.update(output)
            yield f"data: {json.dumps({'type': 'node_end', 'node': node})}\n\n"

    # 최종 결과 전송
    final_data = {"type": "complete", "session_id": session_id, ...}
    yield f"data: {json.dumps(final_data)}\n\n"
```

**LangGraph 이벤트 종류**:
- `on_chain_start`: 노드 시작
- `on_chat_model_stream`: LLM 토큰 스트리밍
- `on_chain_end`: 노드 종료

#### 3.6 세션 상태 저장 (`_save_session_meta`)

```python
def _save_session_meta(self, session_id: str, result: dict):
    """세션 메타데이터 저장"""
    consultation_active = not result.get("consultation_complete", True)
    prev_meta = self._sessions.get(f"{session_id}_meta", {})
    new_recs = result.get("recommendations")
    self._sessions[f"{session_id}_meta"] = {
        "consultation_active": consultation_active,
        "vlm_input": result.get("vlm_input") or prev_meta.get("vlm_input"),
        "skin_analysis": result.get("skin_analysis") or prev_meta.get("skin_analysis"),
        "recommendations": new_recs if new_recs else prev_meta.get("recommendations"),
    }
```

**세션 메타** (`{session_id}_meta` 키):
- `consultation_active`: 상담 진행 중 여부
- `vlm_input`: 피부 분석 결과 (한국어)
- `skin_analysis`: VLM 원본 결과 (영어)
- `recommendations`: 최근 추천 결과

---

## Core 레이어 (추천 엔진)

### 1. Graph RAG 추천 엔진 ([core/graph_rag_recommender.py](../core/graph_rag_recommender.py))

#### 1.1 GraphIndex (그래프 로더 + 인덱스)

```python
class GraphIndex:
    def __init__(self, graph_path):
        with open(graph_path, "r", encoding="utf-8") as f:
            self.g = json.load(f)
        self.nodes = self.g.get("nodes", {})
        self.edges = self.g.get("edges", [])
        self._build_index()
```

**그래프 구조** (`data/graph_rag_unified_cleaned.json`):
```json
{
  "nodes": {
    "ingredients": [{"id": "ing_1", "name": "레티놀", ...}],
    "effects": [{"id": "eff_1", "name": "주름개선", ...}],
    "skin_types": [{"id": "st_1", "name": "지성", ...}],
    "review_products": [{"id": "prod_1", "name": "...", "price": 7500, "image_url": "...", "product_link": "...", "volume": "30ml", ...}],
    "side_effects": [...]
  },
  "edges": [
    {"source": "ing_1", "target": "eff_1", "type": "HAS_EFFECT"},
    {"source": "prod_1", "target": "ing_1", "type": "CONTAINS_INGREDIENT"},
    ...
  ]
}
```

**현재 데이터 현황** (2026-06-11 기준):
- 제품: **154개** (중복 31개 제거 — 동일 이름·다른 ID 쌍, 엣지 병합 후 삭제)
- 성분: **91개** / 엣지: **1,107개** (부형제·의약품·OCR 복합 단편 34개 추가 제거)
- HAS_EFFECT 커버리지: **100%** / 효능 설명 커버리지: **100%** (91/91 성분이 효과·효능 보유)
- 고아 엣지: **0개**
- 소스: checklist 112개 + collection_targets 신규 64개 + 수동 수집 9개 (네이버 쇼핑 기반)
- 데이터 수집 상세: [ingredient_collection_workflow.md](ingredient_collection_workflow.md)
- 백업: `.bak`(중복 제거) / `.bak2`(부형제 6개) / `.bak3`(쓰레기 28개) 단계별 보존

#### 1.2 인덱스 구조 (`_build_index`)

```python
def _build_index(self):
    # 1. 노드 ID → 노드 객체
    self.node_by_id = {}
    for cat, nlist in self.nodes.items():
        for n in nlist:
            self.node_by_id[n["id"]] = n

    # 2. 효능명 → 효능 ID
    self.eff_by_name = {n["name"]: n["id"] for n in self.nodes.get("effects", [])}

    # 3. 성분명 → 성분 ID (대소문자 무시)
    self.ing_by_name = {}
    for n in self.nodes.get("ingredients", []):
        self.ing_by_name[n["name"]] = n["id"]
        self.ing_by_name[n["name"].lower()] = n["id"]

    # 4. 피부타입명 → 피부타입 ID
    self.st_by_name = {n["name"]: n["id"] for n in self.nodes.get("skin_types", [])}

    # 5. 엣지 인덱스 (방향별)
    self.out_edges = defaultdict(list)  # src → [(type, tgt_id)]
    self.in_edges = defaultdict(list)   # tgt → [(type, src_id)]

    # 6. 엣지 속성 인덱스 (O(1) 조회)
    self.edge_props = {}  # (src_id, tgt_id, type) → {prop: value}

    for e in self.edges:
        self.out_edges[e["source"]].append((e["type"], e["target"]))
        self.in_edges[e["target"]].append((e["type"], e["source"]))

        # 엣지 속성 캐싱
        src, tgt, etype = e["source"], e["target"], e["type"]
        props = {k: v for k, v in e.items() if k not in ("source", "target", "type")}
        if props:
            self.edge_props[(src, tgt, etype)] = props
```

**성능 최적화**: 엣지 속성 인덱싱 (O(n) → O(1))
- 기존: 976개 엣지를 순회하며 검색 (2-4초)
- 개선: 해시맵 조회 (2-4ms, **1000배 빠름**)

#### 1.3 Recommender (추천 로직)

```python
class Recommender:
    def __init__(self, graph_path: str):
        self.idx = GraphIndex(graph_path)

    def recommend(self, vlm_input: dict, top_k: int = 10) -> dict:
        """
        VLM 입력 → 제품 추천

        Args:
            vlm_input: {
                "skin_type": "지성",
                "conditions": ["여드름", "모공"],
                "concerns": ["피부결개선"],
                "current_ingredients": ["레티놀"],
                "sensitivity": "낮음"
            }

        Returns:
            {
                "input": vlm_input,
                "needed_effects": ["여드름개선", "항염", "피지조절", ...],
                "recommendations": [추천 제품 10개],
                "ingredient_knowledge": [성분 지식 8개]
            }
        """
```

**추천 알고리즘** (6단계):

**Step 1**: 피부 상태 → 필요 효능 매핑
```python
conditions = ["여드름", "모공"]
needed_effects = map_condition_to_effects(conditions)
# → ["여드름개선", "항염", "피지조절", "각질제거", "모공축소"]
```

**Step 2**: 효능 → 성분 탐색
```python
ing_score = defaultdict(float)
for eff_name in needed_effects:
    eff_id = idx.eff_by_name.get(eff_name)
    for _, ing_node in idx.neighbors_in(eff_id, "HAS_EFFECT"):
        ing_score[ing_node["id"]] += 1.0  # 효능 매칭 횟수
```

**Step 3**: 피부타입 필터링
```python
# 부적합 성분 페널티
for _, ing_node in idx.neighbors_in(skin_type_id, "NOT_RECOMMENDED_FOR"):
    ing_score[ing_node["id"]] -= 10.0

# 추천 성분 보너스
for _, ing_node in idx.neighbors_in(skin_type_id, "RECOMMENDED_FOR"):
    ing_score[ing_node["id"]] += 0.5
```

**Step 4**: 민감도 처리
```python
if sensitivity == "높음":
    caution_names = SKIN_TYPE_CAUTIONS.get(skin_type, [])
    # 예: 민감성 피부 → ["레티놀", "AHA", "BHA"] 페널티
    for name in caution_names:
        ing_id = idx.ing_by_name.get(name)
        if ing_id:
            ing_score[ing_id] -= 2.0
```

**Step 5**: 성분 → 제품 탐색
```python
top_ings = sorted(ing_score.items(), key=lambda x: -x[1])[:20]
prod_score = defaultdict(float)

for ing_id, ing_score_val in top_ings:
    # CONTAINS_INGREDIENT 엣지
    for _, prod_node in idx.neighbors_in(ing_id, "CONTAINS_INGREDIENT"):
        prod_score[prod_node["id"]] += ing_score_val

    # FOUND_IN_PRODUCT 엣지 (약한 연결)
    for _, prod_node in idx.neighbors_out(ing_id, "FOUND_IN_PRODUCT"):
        prod_score[prod_node["id"]] += ing_score_val * 0.8
```

**Step 6**: 제품 직접 효능 보너스
```python
for eff_name in needed_effects:
    eff_id = idx.eff_by_name.get(eff_name)
    for _, prod_node in idx.neighbors_in(eff_id, "PRODUCT_HAS_EFFECT"):
        prod_score[prod_node["id"]] += 0.5
```

---

### 2. VLM 피부 분석기 ([core/vlm_analyzer.py](../core/vlm_analyzer.py))

#### 2.1 VLMSkinAnalyzer 클래스

```python
class VLMSkinAnalyzer:
    def __init__(
        self,
        model_path: str = "training/qwen3_vl_skin_finetune_v10.2",
        base_model: str = None,  # None이면 adapter_config.json에서 자동 감지
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        self.model_path = model_path
        self.base_model = base_model
        self.device = device
        self.model = None
        self.processor = None
```

#### 2.2 모델 로딩 (Qwen2/Qwen3 자동 감지)

```python
def load_model(self):
    # 1. 베이스 모델 결정
    base_model_id = self.base_model or self._detect_base_model()
    is_qwen3 = "qwen3" in base_model_id.lower()

    # 2. 모델 클래스 선택
    if is_qwen3:
        from transformers import Qwen3VLForConditionalGeneration as ModelClass
        from transformers import Qwen3VLProcessor as ProcessorClass
    else:
        from transformers import Qwen2VLForConditionalGeneration as ModelClass
        from transformers import Qwen2VLProcessor as ProcessorClass

    # 3. 베이스 모델 로드
    base_model = ModelClass.from_pretrained(
        base_model_id,
        torch_dtype=torch.bfloat16 if self.device == "cuda" else torch.float32,
        device_map="auto" if self.device == "cuda" else None,
        trust_remote_code=True
    )

    # 4. LoRA 어댑터 적용
    adapter_config_path = os.path.join(self.model_path, "adapter_config.json")
    if os.path.exists(adapter_config_path):
        from peft import PeftModel
        self.model = PeftModel.from_pretrained(base_model, self.model_path)
    else:
        self.model = base_model

    # 5. 프로세서 로드
    self.processor = ProcessorClass.from_pretrained(proc_path, trust_remote_code=True)
```

**베이스 모델 자동 감지**:
```python
def _detect_base_model(self) -> str:
    adapter_config_path = os.path.join(self.model_path, "adapter_config.json")
    if os.path.exists(adapter_config_path):
        with open(adapter_config_path, 'r') as f:
            config = json.load(f)
        return config.get("base_model_name_or_path", "Qwen/Qwen2-VL-7B-Instruct")
    return "Qwen/Qwen2-VL-7B-Instruct"
```

#### 2.3 피부 분석 (`analyze_skin`)

```python
def analyze_skin(self, image_path: str, prompt: str = "Analyze the skin condition in detail.") -> Dict:
    if self.model is None:
        self.load_model()

    # 1. 이미지 로드
    image = Image.open(image_path).convert("RGB")

    # 2. 입력 준비
    messages = [{
        "role": "user",
        "content": [
            {"type": "image", "image": image},
            {"type": "text", "text": prompt}
        ]
    }]

    # 3. 텍스트 생성
    text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = self.processor(text=[text], images=[image], padding=True, return_tensors="pt").to(self.device)

    # 4. 추론
    with torch.no_grad():
        generated_ids = self.model.generate(
            **inputs,
            max_new_tokens=2048,
            temperature=0.7,
            top_p=0.9,
            do_sample=True
        )

    # 5. 디코딩
    response = self.processor.batch_decode(generated_ids_trimmed, ...)[0]

    # 6. 응답 파싱
    parsed = self._parse_response(response)
    parsed['raw_response'] = response

    # 7. 한국어 변환
    parsed['vlm_input'] = translate_vlm_output(parsed)

    return parsed
```

#### 2.4 응답 파싱 (`_parse_response`)

**VLM 출력 형식**:
```
**Observation:**
The patient's skin shows visible issues on the forehead and cheeks.

**Diagnosis:**
- **Acne Vulgaris** (Moderate)
- **Hyperpigmentation** (Mild)
- **Enlarged Pores** (Moderate)

**Severity:** Moderate

**Recommendation Basis:**
The conditions suggest the need for anti-inflammatory and pore-refining ingredients.
Recommended ingredients: **niacinamide, salicylic acid, retinol**.
```

**파싱 로직**:
```python
def _parse_response(self, response: str) -> Dict:
    result = {
        'conditions': [],
        'severity': 'Unknown',
        'recommendations': [],
        'raw_sections': {},
        'condition_details': []  # 개별 조건별 심각도
    }

    # 1. Severity 추출 (여러 패턴 지원)
    severity_match = re.search(r'\*\*Severity:\*\*\s*(Mild|Moderate|Severe)', response, re.IGNORECASE)
    if severity_match:
        result['severity'] = severity_match.group(1).capitalize()

    # 2. Diagnosis 섹션에서 조건 추출
    diagnosis_section = re.search(
        r'\*\*(?:Diagnosis|Observation):\*\*(.*?)(?:\*\*(?:Severity|Recommendation)|$)',
        response, re.DOTALL | re.IGNORECASE
    )

    if diagnosis_section:
        diagnosis_text = diagnosis_section.group(1)

        # 패턴 A: - **Condition Name** (Mild|Moderate|Severe)
        condition_details = re.findall(
            r'-\s*\*\*(.+?)\*\*\s*\((Mild|Moderate|Severe)\)',
            diagnosis_text
        )
        result['condition_details'] = [
            {"condition": name.strip(), "severity": sev.capitalize()}
            for name, sev in condition_details
        ]

        result['conditions'] = [c["condition"] for c in result['condition_details']]

    # 3. Recommendation 섹션에서 성분 추출
    recommendation_section = re.search(
        r'\*\*Recommendation(?:\s+Basis)?[:\*]\*?(.*?)$',
        response, re.DOTALL | re.IGNORECASE
    )

    if recommendation_section:
        rec_text = recommendation_section.group(1)

        # 볼드체 성분: **ingredient1, ingredient2**
        bold_ings = re.findall(r'\*\*([^*]+)\*\*', rec_text)
        ingredients = []
        for bi in bold_ings:
            ingredients.extend([i.strip() for i in bi.split(',')])

        # 일반 성분명 (정규식)
        plain_ings = re.findall(
            r'\b(retinol|niacinamide|salicylic acid|hyaluronic acid|...)\b',
            rec_text.lower()
        )
        ingredients.extend(plain_ings)

        result['recommendations'] = list(set(ingredients))[:8]

    return result
```

---

### 3. 영어-한국어 변환기 ([core/skin_condition_translator.py](../core/skin_condition_translator.py))

#### 3.1 변환 사전

```python
# 영어 피부 조건 → 한국어 (101개 매핑)
CONDITION_EN_TO_KO: Dict[str, str] = {
    "acne": "여드름",
    "acne vulgaris": "여드름",
    "wrinkle": "주름",
    "fine lines": "주름",
    "hyperpigmentation": "색소침착",
    "dark spots": "잡티",
    "enlarged pores": "모공",
    "dryness": "건조",
    "redness": "홍조",
    "rosacea": "홍조",
    "sensitive skin": "민감성",
    ...
}

# 영어 피부 타입 → 한국어
SKIN_TYPE_EN_TO_KO: Dict[str, str] = {
    "oily": "지성",
    "dry": "건성",
    "sensitive": "민감성",
    "combination": "복합성",
    "normal": "정상",
    "acne-prone": "여드름성",
    "mature": "노화",
}

# Severity → 민감도
SEVERITY_TO_SENSITIVITY: Dict[str, str] = {
    "mild": "낮음",
    "moderate": "보통",
    "severe": "높음",
}
```

#### 3.2 변환 함수 (`translate_vlm_output`)

```python
def translate_vlm_output(parsed_vlm: Dict) -> Dict:
    """
    VLM 파싱 결과 → Recommender 입력 형식 변환

    입력: {
        'conditions': ["Acne Vulgaris", "Hyperpigmentation"],
        'severity': "Moderate",
        'recommendations': ["niacinamide", "salicylic acid"],
        'raw_response': "..."
    }

    출력: {
        'skin_type': "지성",
        'conditions': ["여드름", "색소침착"],
        'concerns': [],
        'current_ingredients': [],
        'sensitivity': "보통"
    }
    """
    en_conditions = parsed_vlm.get("conditions", [])
    severity = parsed_vlm.get("severity", "Unknown")
    raw_text = parsed_vlm.get("raw_response", "")

    # 1. 조건 변환 (영어 → 한국어)
    ko_conditions = []
    seen = set()
    for en_cond in en_conditions:
        ko = translate_condition(en_cond)  # fuzzy matching
        if ko and ko not in seen:
            ko_conditions.append(ko)
            seen.add(ko)

    # 2. 피부 타입 추론 (조건 + raw_text에서)
    skin_type_ko = infer_skin_type_from_conditions(en_conditions, raw_text)

    # 3. 심각도 → 민감도 변환
    sensitivity = SEVERITY_TO_SENSITIVITY.get(severity.lower(), "보통")

    return {
        "skin_type": skin_type_ko,
        "conditions": ko_conditions,
        "concerns": [],
        "current_ingredients": [],
        "sensitivity": sensitivity,
        "_original_conditions_en": en_conditions,  # 메타 정보
        "_severity": severity,
    }
```

**피부 타입 추론 로직**:
```python
def infer_skin_type_from_conditions(conditions_en: List[str], raw_text: str = "") -> str:
    combined = " ".join(conditions_en).lower() + " " + raw_text.lower()

    if "oily" in combined or "sebum" in combined:
        return "지성"
    elif "sensitive" in combined or "rosacea" in combined:
        return "민감성"
    elif "dry" in combined or "flak" in combined:
        return "건성"
    elif "combination" in combined:
        return "복합성"
    elif "acne" in combined and ("oily" in combined or "sebum" in combined):
        return "여드름성"

    return "정상"
```

---

### 4. BaseRecommender (추상 인터페이스) ([core/base_recommender.py](../core/base_recommender.py))

#### 4.1 추상 클래스

```python
class BaseRecommender(ABC):
    @abstractmethod
    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        ...

    @abstractmethod
    def is_ready(self) -> bool:
        ...

    @abstractmethod
    def close(self):
        ...
```

#### 4.2 JSONRecommender (현재 기본값)

```python
class JSONRecommender(BaseRecommender):
    def __init__(self, graph_path: Optional[str] = None):
        if graph_path is None:
            graph_path = "data/graph_rag_unified_cleaned.json"

        self._recommender = Recommender(graph_path)

    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        clean_input = {k: v for k, v in vlm_input.items() if not k.startswith("_")}
        return self._recommender.recommend(clean_input, top_k=top_k)

    def reload(self):
        """GraphIndex 리로드 (JSON 재읽기 + 인덱스 재구축)"""
        if self._recommender:
            self._recommender.reload()
```

#### 4.3 Neo4jRecommender (선택적)

```python
class Neo4jRecommender(BaseRecommender):
    def __init__(self, uri: str = None, username: str = None, password: str = None):
        self.uri = uri or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.username = username or os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "")
        self._driver = None
        self._connect()

    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        # Cypher 쿼리로 동일한 추천 로직 구현
        # Step 1: 필요 효능 도출
        needed_effects = map_condition_to_effects(vlm_input.get("conditions", []))

        # Step 2: 효능 → 성분 (Cypher)
        rows = self._run("""
            UNWIND $effects AS eff_name
            MATCH (i:Ingredient)-[:HAS_EFFECT]->(e:Effect {name: eff_name})
            RETURN i.id AS ing_id, i.name AS ing_name, eff_name
        """, effects=needed_effects)

        # ... (JSONRecommender와 동일한 로직을 Cypher로 변환)

        return {"recommendations": [...], ...}
```

**팩토리 함수**:
```python
def create_recommender(backend: str = "json", **kwargs) -> BaseRecommender:
    if backend == "json":
        return JSONRecommender(graph_path=kwargs.get("graph_path"))
    elif backend == "neo4j":
        return Neo4jRecommender(uri=kwargs.get("uri"), ...)
    else:
        raise ValueError(f"지원하지 않는 backend: '{backend}'")
```

---

## Graphs 레이어 (LangGraph 멀티 에이전트)

### 1. 그래프 구조 ([graphs/graph.py](../graphs/graph.py))

#### 1.1 StateGraph 빌드

```python
def build_graph() -> StateGraph:
    graph = StateGraph(AgentState)

    # 노드 등록 (7개)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("skin_analysis", skin_analysis_node)
    graph.add_node("recommendation", recommendation_node)
    graph.add_node("consultation", consultation_node)
    graph.add_node("comparison", comparison_node)
    graph.add_node("product_analysis", product_analysis_node)
    graph.add_node("synthesize", synthesize_node)

    # 엣지
    graph.add_edge(START, "supervisor")

    # Supervisor → 조건부 라우팅
    graph.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "skin_analysis": "skin_analysis",
            "recommendation": "recommendation",
            "consultation": "consultation",
            "comparison": "comparison",
            "product_analysis": "product_analysis",
            "synthesize": "synthesize",
        },
    )

    # 피부분석 → 합성
    graph.add_edge("skin_analysis", "synthesize")

    # 추천 → 합성
    graph.add_edge("recommendation", "synthesize")

    # 상담 → 조건부 (완료면 추천, 아니면 합성)
    graph.add_conditional_edges(
        "consultation",
        _route_from_consultation,
        {
            "recommendation": "recommendation",
            "synthesize": "synthesize",
        },
    )

    # 비교 → END (자체 응답 생성)
    graph.add_edge("comparison", END)

    # 제품 분석 → END (자체 응답 생성)
    graph.add_edge("product_analysis", END)

    # 합성 → END
    graph.add_edge("synthesize", END)

    return graph.compile()
```

**라우팅 함수**:
```python
def _route_from_supervisor(state: AgentState) -> str:
    next_agent = state.get("next_agent", "general")
    if next_agent in ("skin_analysis", "recommendation", "consultation", "comparison", "product_analysis"):
        return next_agent
    return "synthesize"

def _route_from_consultation(state: AgentState) -> str:
    if state.get("consultation_complete"):
        return "recommendation"
    return "synthesize"
```

#### 1.2 그래프 흐름도

```mermaid
graph TD
    START --> supervisor[Supervisor<br/>Planning]

    supervisor -->|이미지 분석| skin_analysis[피부분석]
    supervisor -->|제품 추천| recommendation[추천]
    supervisor -->|상담 필요| consultation[상담]
    supervisor -->|제품 비교| comparison[비교]
    supervisor -->|성분 분석| product_analysis[제품분석]
    supervisor -->|일반 질문| synthesize[합성]

    skin_analysis --> synthesize
    recommendation --> synthesize
    consultation -->|완료| recommendation
    consultation -->|계속| synthesize
    comparison --> END
    product_analysis --> END
    synthesize --> END
```

---

### 2. AgentState 공유 상태 ([graphs/state.py](../graphs/state.py))

```python
class AgentState(TypedDict):
    """모든 에이전트가 공유하는 상태 (61개 필드)"""

    # -- 대화 --
    messages: Annotated[list[BaseMessage], add_messages]

    # -- 사용자 입력 --
    image_path: Optional[str]
    user_skin_type: Optional[str]
    user_concerns: Optional[list[str]]
    user_sensitivity: Optional[str]
    comparison_products: Optional[list[str]]

    # -- 라우팅 --
    next_agent: Optional[str]
    current_agent: Optional[str]

    # -- 피부분석 Agent 출력 --
    vlm_raw: Optional[str]
    skin_analysis: Optional[dict]  # {conditions_en, severity, recommended_ingredients_en, condition_details}
    vlm_input: Optional[dict]      # {skin_type, conditions, sensitivity} (한국어)

    # -- 추천 Agent 출력 --
    recommendations: Optional[list[dict]]
    ingredient_knowledge: Optional[list[dict]]
    needed_effects: Optional[list[str]]
    cross_product_warnings: Optional[list[dict]]
    cross_product_synergies: Optional[list[dict]]

    # -- 상담 Agent 출력 --
    consultation_complete: bool
    consultation_summary: Optional[str]
    derived_conditions: Optional[list[str]]
    derived_skin_type: Optional[str]
    preferred_category: Optional[str]
    current_routine: Optional[str]

    # -- 비교 Agent 출력 --
    comparison_result: Optional[dict]  # {products, comparison_text}

    # -- 제품 분석 Agent 출력 --
    product_analysis: Optional[dict]

    # -- Planning --
    plan_reasoning: Optional[str]          # supervisor의 planning 사고 과정
    suggested_next_step: Optional[str]     # 사용자에게 제안할 다음 단계

    # -- 최종 --
    final_response: Optional[str]
    error: Optional[str]
```

**중요 필드**:
- `messages`: LangChain의 `add_messages` reducer로 자동 병합
- `vlm_input`: Recommender에 전달할 한국어 입력
- `skin_analysis`: 프론트엔드에 표시할 VLM 원본 결과 (영어)
- `consultation_complete`: 상담 완료 여부 (라우팅 결정)

---

### 3. 설정 ([graphs/config.py](../graphs/config.py))

```python
GRAPH_CONFIG = {
    # Ollama 설정
    "ollama_host": os.getenv("OLLAMA_HOST", "http://192.168.240.1:11113"),
    "ollama_model": os.getenv("OLLAMA_MODEL", "qwen3-vl:30b-a3b"),

    # VLM 설정 (파인튜닝 모델)
    "vlm_model_path": os.getenv(
        "VLM_MODEL_PATH",
        "/mnt/volume3/cosmetic-agent/training/qwen3_vl_skin_finetune_v10.2",
    ),

    # Graph RAG 설정
    "graph_rag_path": str(PROJECT_ROOT / "data" / "graph_rag_unified_cleaned.json"),
    "products_image_path": str(PROJECT_ROOT / "data" / "products_with_images.json"),
    "recommender_backend": "json",  # "json" or "neo4j"

    # Neo4j (backend="neo4j"일 때)
    "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
    "neo4j_username": os.getenv("NEO4J_USERNAME", "neo4j"),
    "neo4j_password": os.getenv("NEO4J_PASSWORD", ""),

    # 세션 설정
    "session_timeout_minutes": 30,
    "max_consultation_turns": 10,

    # 에이전트별 temperature
    "supervisor_temperature": 0.1,
    "consultation_temperature": 0.7,
    "comparison_temperature": 0.3,

    # 추천 설정
    "max_recommendations": 10,

    # LLM 타임아웃 설정 (초)
    "llm_timeout": 30,
}
```

**환경변수 우선순위**:
- `OLLAMA_HOST`, `OLLAMA_MODEL`
- `VLM_MODEL_PATH`
- `NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`

---

### 4. 에이전트 구현

#### 4.1 Supervisor Agent ([graphs/agents/supervisor.py](../graphs/agents/supervisor.py))

**역할**: Planning (Reason-Observe-Correct) + Fast Path 라우팅

**구조**:
```python
@get_observer().track("supervisor")
def supervisor_node(state: AgentState) -> dict:
    # ── Fast Path 처리 ──
    # 1. 이미지 업로드 → skin_analysis
    if state.get("image_path"):
        if _has_product_keywords(last_msg):
            return {"next_agent": "product_analysis", ...}
        else:
            return {"next_agent": "skin_analysis", ...}

    # 2. 상담 진행 중 → consultation
    if not state.get("consultation_complete"):
        return {"next_agent": "consultation", ...}

    # ── Planning (Reason-Observe-Correct) ──
    # Step 1: Reason (의도 분류)
    context = _build_context(state)
    prompt = PLANNING_PROMPT.format(**context)
    response = llm.invoke([
        {"role": "system", "content": prompt},
        {"role": "user", "content": last_msg}
    ])
    parsed = extract_json(response.content)
    intent = parsed.get("intent", "general")
    reasoning = parsed.get("reasoning", "")

    # Step 2: Observe (가드레일 검증)
    guardrails = _get_supervisor_guardrails()
    try:
        guardrails.validate(next_agent=intent, state=state)
    except GuardrailViolation as e:
        # 실패 시 폴백 처리
        if "image_required" in e.rule:
            intent = "general"
            followup_suggestion = "해당 기능을 사용하려면 이미지를 업로드해주세요."
        elif "data_required" in e.rule:
            intent = "consultation"
            followup_suggestion = "먼저 피부 상태를 파악하기 위해 상담을 진행하겠습니다."

    # Step 3: Correct (최종 라우팅)
    return {
        "next_agent": intent,
        "current_agent": "supervisor",
        "plan_reasoning": reasoning,
        "suggested_next_step": followup_suggestion,
    }
```

**Planning 프롬프트** (일부):
```
당신은 피부 분석 및 화장품 추천 시스템의 라우팅 에이전트입니다.

사용자 메시지를 분석하여 적절한 에이전트로 라우팅하세요.

가능한 에이전트:
- skin_analysis: 피부 이미지 분석
- recommendation: 제품 추천
- consultation: 피부 상담 (멀티턴 대화)
- comparison: 제품 비교
- product_analysis: 제품 성분 분석
- general: 일반 질문

컨텍스트:
- 이미지 업로드: {has_image}
- 피부 정보: {has_skin_info}
- 상담 진행 중: {consultation_active}

출력 형식 (JSON):
{{
  "intent": "에이전트명",
  "reasoning": "라우팅 근거"
}}
```

**가드레일 통합**:
```python
from harness.constraints import SupervisorGuardrails, GuardrailViolation

_supervisor_guardrails = None

def _get_supervisor_guardrails():
    global _supervisor_guardrails
    if _supervisor_guardrails is None:
        _supervisor_guardrails = SupervisorGuardrails()
    return _supervisor_guardrails
```

---

#### 4.2 피부분석 Agent ([graphs/agents/skin_analysis.py](../graphs/agents/skin_analysis.py))

**역할**: VLM 래핑 + GPU 락 관리 + 폴백 처리

**구조**:
```python
# GPU 추론 직렬화 락
_gpu_lock = threading.Lock()
_GPU_TIMEOUT = int(os.environ.get("GPU_LOCK_TIMEOUT", "120"))

@get_observer().track("skin_analysis")
def skin_analysis_node(state: AgentState) -> dict:
    image_path = state.get("image_path")
    if not image_path:
        return {"error": "분석할 이미지가 제공되지 않았습니다.", ...}

    vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])

    # GPU 추론 직렬화 + 예외 처리
    try:
        _acquire_gpu()  # 타임아웃 120초
        try:
            result = vlm.analyze_skin(image_path)
        finally:
            _gpu_lock.release()

        if "error" in result:
            raise RuntimeError(result["error"])

    except Exception as e:
        # VLM 실패 → Consultation으로 폴백
        logger.error("피부 분석 실패, Consultation으로 폴백: %s", e)

        fallback_message = (
            "이미지 분석에 일시적인 문제가 발생했습니다. 😊\n\n"
            "대신 몇 가지 질문을 통해 피부 상태를 파악하고 맞춤 제품을 추천해드리겠습니다. "
            "피부 타입(지성/건성/복합성 등)과 주요 고민(여드름/주름/건조 등)을 알려주세요."
        )

        return {
            "final_response": fallback_message,
            "messages": [AIMessage(content=fallback_message)],
            "next_agent": "consultation",
            "current_agent": "skin_analysis",
            "consultation_active": True,
            "consultation_complete": False,
        }

    # vlm_input에 사용자 입력 우선 적용
    vlm_input = result.get("vlm_input", {})
    if state.get("user_skin_type"):
        vlm_input["skin_type"] = state["user_skin_type"]
    if state.get("user_concerns"):
        vlm_input["concerns"] = state["user_concerns"]
    if state.get("user_sensitivity"):
        vlm_input["sensitivity"] = state["user_sensitivity"]

    return {
        "vlm_raw": result.get("raw_response", ""),
        "skin_analysis": {
            "conditions_en": result.get("conditions", []),
            "severity": result.get("severity", "Unknown"),
            "recommended_ingredients_en": result.get("recommendations", []),
            "condition_details": result.get("condition_details", []),
        },
        "vlm_input": vlm_input,
        "current_agent": "skin_analysis",
    }
```

**GPU 락 획득**:
```python
def _acquire_gpu(timeout: int = None):
    t = timeout or _GPU_TIMEOUT
    logger.debug("GPU 락 대기 (timeout=%ds)...", t)
    acquired = _gpu_lock.acquire(timeout=t)
    if not acquired:
        logger.error("GPU 락 타임아웃 (%ds)", t)
        raise RuntimeError(f"GPU 락 획득 실패 (타임아웃 {t}초)")
    logger.debug("GPU 락 획득 완료")
```

**VLM 싱글톤**:
```python
_vlm_instance = None
_vlm_lock = threading.Lock()

def _get_vlm(model_path: str):
    global _vlm_instance
    if _vlm_instance is None:
        with _vlm_lock:
            if _vlm_instance is None:
                from core.vlm_analyzer import VLMSkinAnalyzer
                _vlm_instance = VLMSkinAnalyzer(model_path=model_path)
    return _vlm_instance
```

---

#### 4.3 추천 Agent ([graphs/agents/recommendation.py](../graphs/agents/recommendation.py))

**역할**: Graph RAG 추천 + 가드레일 검증

**구조**:
```python
@get_observer().track("recommendation")
def recommendation_node(state: AgentState) -> dict:
    # 1. vlm_input 준비 (피부 분석 또는 상담 결과)
    vlm_input = state.get("vlm_input")
    if not vlm_input:
        vlm_input = _build_vlm_input_from_consultation(state)

    # 2. Graph RAG 추천
    recommender = _get_recommender()
    result = recommender.recommend(vlm_input, top_k=GRAPH_CONFIG["max_recommendations"])

    recommendations = result.get("recommendations", [])
    preferred_category = state.get("preferred_category", "")

    # 3. 가드레일 검증
    guardrails = _get_guardrails()
    try:
        guardrails.validate(
            recommendations=recommendations,
            vlm_input=vlm_input,
            requested_category=preferred_category,
        )
    except GuardrailViolation as e:
        logger.error(f"가드레일 위반: {e.message}")
        return {"error": f"추천 제품 검증 중 문제가 발견되었습니다: {e.message}..."}

    # 4. 교차 제품 경고/시너지 계산
    current_routine = state.get("current_routine", "")
    if current_routine:
        warnings, synergies = _check_cross_product_interactions(
            recommendations, current_routine, idx
        )
    else:
        warnings, synergies = [], []

    return {
        "recommendations": recommendations,
        "ingredient_knowledge": result.get("ingredient_knowledge", []),
        "needed_effects": result.get("needed_effects", []),
        "cross_product_warnings": warnings,
        "cross_product_synergies": synergies,
        "current_agent": "recommendation",
    }
```

**가드레일 통합**:
```python
from harness.constraints import RecommendationGuardrails, GuardrailViolation

_guardrails = None

def _get_guardrails():
    global _guardrails
    if _guardrails is None:
        _guardrails = RecommendationGuardrails()
    return _guardrails
```

---

#### 4.4 상담 Agent ([graphs/agents/consultation.py](../graphs/agents/consultation.py))

**역할**: 멀티턴 대화로 피부 정보 수집 + 정보 추출

**구조**:
```python
@get_observer().track("consultation")
def consultation_node(state: AgentState) -> dict:
    llm = _get_llm()
    messages = state.get("messages", [])

    # 1) 상담 대화 생성
    chat_msgs = [{"role": "system", "content": CONSULTATION_SYSTEM_PROMPT}]
    for msg in messages[-10:]:  # 최근 10개 메시지
        if isinstance(msg, HumanMessage):
            chat_msgs.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            chat_msgs.append({"role": "assistant", "content": msg.content})

    response = llm.invoke(chat_msgs)
    consultation_msg = response.content

    # 2) 정보 추출 시도
    conversation_text = _build_conversation_text(messages)
    conversation_text += f"\n사용자: {last_user}\n상담사: {consultation_msg}"

    extraction_prompt = EXTRACTION_PROMPT.format(conversation=conversation_text)
    extract_response = llm.invoke([{"role": "user", "content": extraction_prompt}])
    extracted = extract_json(extract_response.content)

    is_complete = extracted.get("is_complete", False)
    conditions = extracted.get("conditions", [])
    skin_type = extracted.get("skin_type", "정상")
    sensitivity = extracted.get("sensitivity", "보통")

    if is_complete and conditions:
        # 상담 완료 → 조건 도출 성공
        return {
            "messages": [AIMessage(content=consultation_msg)],
            "consultation_complete": True,
            "derived_conditions": conditions,
            "derived_skin_type": skin_type,
            "user_sensitivity": sensitivity,
            "consultation_summary": summary,
            "current_agent": "consultation",
        }

    # 상담 계속
    return {
        "messages": [AIMessage(content=consultation_msg)],
        "consultation_complete": False,
        "current_agent": "consultation",
    }
```

**상담 프롬프트**:
```
당신은 피부 전문 상담사입니다.

사용자와 대화를 통해 다음 정보를 파악하세요:
1. 피부 타입 (지성/건성/복합성/민감성)
2. 피부 고민 (여드름/주름/건조/색소침착 등)
3. 민감도 (낮음/보통/높음)
4. 선호 제품 카테고리 (세럼/크림/토너 등)
5. 현재 사용 중인 제품/성분

친절하고 자연스럽게 질문하세요. 한 번에 1-2개 질문만 하세요.
```

**정보 추출 프롬프트**:
```
대화에서 다음 정보를 추출하세요:

출력 형식 (JSON):
{{
  "is_complete": true/false,
  "conditions": ["여드름", "모공"],
  "skin_type": "지성",
  "sensitivity": "보통",
  "preferred_category": "세럼",
  "current_routine": "레티놀 세럼 사용 중"
}}
```

---

#### 4.5 비교 Agent ([graphs/agents/comparison.py](../graphs/agents/comparison.py))

**역할**: 2-3개 제품 비교 분석

**구조**:
```python
@get_observer().track("comparison")
def comparison_node(state: AgentState) -> dict:
    llm = _get_llm()
    idx = _get_graph_index()

    # 1) 사용자 메시지에서 제품명 추출
    product_names = state.get("comparison_products", [])

    if not product_names:
        prompt = PRODUCT_SEARCH_PROMPT.format(user_message=last_msg)
        response = llm.invoke([{"role": "user", "content": prompt}])
        parsed = extract_json(response.content)
        product_names = parsed.get("products", [])

    if len(product_names) < 2:
        return {"final_response": "비교할 제품을 2개 이상 지정해주세요.", ...}

    # 2) Graph RAG에서 제품 조회 (fuzzy matching)
    products = []
    for name in product_names[:3]:
        prod = _lookup_product(idx, name)
        if prod:
            products.append(prod)

    if len(products) < 2:
        return {"final_response": "비교할 제품을 충분히 찾지 못했습니다.", ...}

    # 3) 비교 분석 생성
    product_details = "\n\n".join([_format_product_detail(p) for p in products])

    prompt = COMPARISON_PROMPT.format(
        skin_type=vlm_input.get("skin_type", "정상"),
        conditions=", ".join(vlm_input.get("conditions", [])),
        product_details=product_details,
    )

    response = llm.invoke([{"role": "user", "content": prompt}])

    comparison_result = {
        "products": [p.get("name", "") for p in products],
        "comparison_text": response.content,
    }

    return {
        "comparison_result": comparison_result,
        "final_response": response.content,
        "messages": [AIMessage(content=response.content)],
        "current_agent": "comparison",
    }
```

**제품 조회 (fuzzy matching)**:
```python
def _lookup_product(idx, product_name: str) -> dict:
    query = product_name.lower().strip()
    best_match = None
    best_score = 0

    for prod_node in idx.nodes.get("review_products", []):
        name = prod_node.get("name", "")
        name_lower = name.lower()

        # 정확 매칭
        if query == name_lower:
            best_match = prod_node
            break

        # 부분 매칭
        if query in name_lower or name_lower in query:
            score = len(query) / max(len(name_lower), 1)
            if score > best_score:
                best_score = score
                best_match = prod_node

    if not best_match:
        return {}

    # 성분 정보 수집
    pid = best_match["id"]
    ingredients = []
    for _, ing_node in idx.neighbors_in(pid, "CONTAINS_INGREDIENT"):
        effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_node["id"], "HAS_EFFECT")]
        ingredients.append({"name": ing_node.get("name", ""), "effects": effects, ...})

    return {**best_match, "ingredients_detail": ingredients, ...}
```

---

#### 4.6 제품분석 Agent ([graphs/agents/product_analysis.py](../graphs/agents/product_analysis.py))

**역할**: 제품 이미지에서 성분 추출 + Graph RAG 매칭

**구조**:
```python
@get_observer().track("product_analysis")
def product_analysis_node(state: AgentState) -> dict:
    image_path = state.get("image_path")
    if not image_path:
        return {"error": "분석할 이미지가 제공되지 않았습니다.", ...}

    llm = _get_llm()
    idx = _get_graph_index()

    # 1) VLM으로 성분 추출
    vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])

    _acquire_gpu()
    try:
        result = vlm.analyze_skin(
            image_path,
            prompt=PRODUCT_INGREDIENT_EXTRACTION_PROMPT
        )
    finally:
        _gpu_lock.release()

    raw_text = result.get("raw_response", "")
    product_name, ingredients = _extract_ingredients_from_text(raw_text)

    # 2) Graph RAG 성분 매칭
    matched_ingredients = _match_ingredients_to_graph(ingredients, idx)

    # 3) 성분 간 조합 감지 (시너지/충돌)
    combinations = _check_ingredient_combinations(matched_ingredients, idx)

    # 4) 피부 적합도 평가 (vlm_input 있으면)
    vlm_input = state.get("vlm_input", {})
    skin_suitability = _evaluate_skin_suitability(matched_ingredients, vlm_input)

    # 5) 유사 제품 탐색
    similar_products = _find_similar_products(matched_ingredients, idx, top_k=5)

    # 6) 교차 제품 경고/시너지
    recommendations = state.get("recommendations", [])
    if recommendations:
        cross_warnings, cross_synergies = _check_cross_product_interactions(
            matched_ingredients, recommendations, idx
        )
    else:
        cross_warnings, cross_synergies = [], []

    # 7) LLM으로 최종 합성
    prompt = PRODUCT_ANALYSIS_SYNTHESIS_PROMPT.format(
        product_name=product_name,
        matched_ingredients=json.dumps(matched_ingredients, ensure_ascii=False, indent=2),
        combinations=json.dumps(combinations, ensure_ascii=False, indent=2),
        skin_suitability=skin_suitability,
    )

    response = llm.invoke([{"role": "user", "content": prompt}])

    product_analysis = {
        "product_name": product_name,
        "extracted_ingredients": ingredients,
        "matched_ingredients": matched_ingredients,
        "combinations": combinations,
        "skin_suitability": skin_suitability,
        "similar_products": similar_products,
        "cross_product_conflicts": {"conflicts": cross_warnings, "synergies": cross_synergies},
    }

    return {
        "product_analysis": product_analysis,
        "final_response": response.content,
        "messages": [AIMessage(content=response.content)],
        "current_agent": "product_analysis",
    }
```

**성분 매칭**:
```python
def _match_ingredients_to_graph(ingredients: list[str], idx) -> list[dict]:
    matched = []

    for ing_name in ingredients:
        ing_lower = ing_name.lower().strip()

        # 정확 매칭
        ing_id = idx.ing_by_name.get(ing_name) or idx.ing_by_name.get(ing_lower)

        # 부분 매칭
        if not ing_id:
            for graph_name, gid in idx.ing_by_name.items():
                if ing_lower in graph_name.lower() or graph_name.lower() in ing_lower:
                    ing_id = gid
                    break

        if ing_id:
            node = idx.node_by_id.get(ing_id, {})
            effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_id, "HAS_EFFECT")]
            side_effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_id, "HAS_SIDE_EFFECT")]

            matched.append({
                "name": node.get("name", ing_name),
                "original_text": ing_name,
                "matched": True,
                "effects": effects,
                "side_effects": side_effects,
                ...
            })
        else:
            matched.append({
                "name": ing_name,
                "original_text": ing_name,
                "matched": False,
            })

    return matched
```

---

#### 4.7 합성 Agent ([graphs/agents/supervisor.py](../graphs/agents/supervisor.py) 내 `synthesize_node`)

**역할**: 에이전트 결과를 사용자 친화적 응답으로 합성

```python
@get_observer().track("synthesize")
def synthesize_node(state: AgentState) -> dict:
    llm = _get_llm()

    # 현재 에이전트 결과 수집
    current_agent = state.get("current_agent", "supervisor")

    if current_agent == "skin_analysis":
        skin_analysis = state.get("skin_analysis", {})
        vlm_input = state.get("vlm_input", {})

        prompt = f"""
피부 분석이 완료되었습니다.

**분석 결과:**
- 피부 타입: {vlm_input.get("skin_type", "미지정")}
- 피부 상태: {", ".join(vlm_input.get("conditions", []))}
- 민감도: {vlm_input.get("sensitivity", "보통")}

다음 단계를 안내해주세요:
1. 카테고리 선택 후 제품 추천 요청 (예: "세럼 추천해줘")
2. 바로 추천 요청 (예: "추천해줘")
"""
        response = llm.invoke([{"role": "user", "content": prompt}])

    elif current_agent == "recommendation":
        recommendations = state.get("recommendations", [])

        prompt = f"""
제품 추천이 완료되었습니다.

**추천 제품 {len(recommendations)}개:**
{json.dumps(recommendations[:5], ensure_ascii=False, indent=2)}

사용자에게 추천 결과를 친절하게 설명해주세요.
"""
        response = llm.invoke([{"role": "user", "content": prompt}])

    else:
        # 일반 질문
        messages = state.get("messages", [])
        chat_msgs = []
        for msg in messages[-5:]:
            if isinstance(msg, HumanMessage):
                chat_msgs.append({"role": "user", "content": msg.content})
            elif isinstance(msg, AIMessage):
                chat_msgs.append({"role": "assistant", "content": msg.content})

        response = llm.invoke(chat_msgs)

    return {
        "final_response": response.content,
        "messages": [AIMessage(content=response.content)],
        "current_agent": "synthesize",
    }
```

---

## 데이터 흐름

### 전체 흐름도

```
[User Request] → [FastAPI]
                     ↓
              [GraphAgentService]
                     ↓
              [LangGraph Graph]
                     ↓
        ┌────────────┴────────────┐
        │      Supervisor         │
        └────────────┬────────────┘
                     ↓
        ┌────────────┴────────────┐
        │ 이미지?                  │
        └─────┬──────────────┬────┘
          YES │              │ NO
              ↓              ↓
     ┌──────────────┐   ┌─────────┐
     │ skin_analysis│   │Planning │
     └───────┬──────┘   └────┬────┘
             ↓               ↓
     ┌──────────────┐   ┌─────────────┐
     │ VLMAnalyzer  │   │ Intent 분류 │
     └───────┬──────┘   └────┬────────┘
             ↓               ↓
     ┌──────────────┐   ┌────────────────────┐
     │translate_vlm │   │recommendation      │
     │    _output   │   │consultation        │
     └───────┬──────┘   │comparison          │
             ↓          │product_analysis    │
     ┌──────────────┐   │general             │
     │  vlm_input   │   └────┬───────────────┘
     └───────┬──────┘        ↓
             │         ┌──────────────┐
             └────────→│ Recommender  │
                       └──────┬───────┘
                              ↓
                       ┌──────────────┐
                       │ GraphIndex   │
                       └──────┬───────┘
                              ↓
                       ┌──────────────┐
                       │recommendations│
                       └──────┬───────┘
                              ↓
                       ┌──────────────┐
                       │  synthesize  │
                       └──────┬───────┘
                              ↓
                       [Final Response]
```

### 예시: 이미지 업로드 → 추천

**1단계**: 사용자가 피부 이미지 업로드
```bash
curl -X POST http://localhost:8014/api/v1/agent/chat/image \
  -F "image=@face.jpg" \
  -F "message=피부 분석해주세요"
```

**2단계**: FastAPI → GraphAgentService
```python
# api/routers/agent_chat.py
result = service.process_message(
    message="피부 분석해주세요",
    image_path="uploads/abc123.jpg",
)
```

**3단계**: LangGraph 실행
```python
# api/services/graph_agent_service.py
state = {
    "messages": [HumanMessage(content="피부 분석해주세요")],
    "image_path": "uploads/abc123.jpg",
    ...
}
graph = self._get_graph()
result = graph.invoke(state)
```

**4단계**: Supervisor → skin_analysis 라우팅
```python
# graphs/agents/supervisor.py
if state.get("image_path"):
    if _has_product_keywords(last_msg):
        return {"next_agent": "product_analysis"}
    else:
        return {"next_agent": "skin_analysis"}
```

**5단계**: VLM 피부 분석
```python
# graphs/agents/skin_analysis.py
vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])
result = vlm.analyze_skin("uploads/abc123.jpg")
# → {
#   "conditions": ["Acne Vulgaris", "Enlarged Pores"],
#   "severity": "Moderate",
#   "recommendations": ["niacinamide", "salicylic acid"],
# }
```

**6단계**: 영어 → 한국어 변환
```python
# core/skin_condition_translator.py
vlm_input = translate_vlm_output(result)
# → {
#   "skin_type": "지성",
#   "conditions": ["여드름", "모공"],
#   "sensitivity": "보통"
# }
```

**7단계**: synthesize 노드 → 안내 메시지
```python
# graphs/agents/supervisor.py (synthesize_node)
final_response = """
피부 분석이 완료되었습니다! 😊

**분석 결과:**
- 피부 타입: 지성
- 피부 상태: 여드름, 모공
- 민감도: 보통

다음 중 원하시는 서비스를 선택해주세요:
1. "세럼 추천해줘" - 세럼 카테고리 추천
2. "추천해줘" - 전체 카테고리 추천
"""
```

**8단계**: 응답 반환
```json
{
  "session_id": "abc123",
  "response": "피부 분석이 완료되었습니다...",
  "agent_used": "skin_analysis",
  "skin_analysis": {
    "conditions_en": ["Acne Vulgaris", "Enlarged Pores"],
    "severity": "Moderate",
    "condition_details": [
      {"condition": "Acne Vulgaris", "severity": "Moderate"},
      {"condition": "Enlarged Pores", "severity": "Moderate"}
    ]
  },
  "vlm_input": {
    "skin_type": "지성",
    "conditions": ["여드름", "모공"],
    "sensitivity": "보통"
  }
}
```

**9단계**: 사용자가 "세럼 추천해줘" 요청
```bash
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "세럼 추천해줘", "session_id": "abc123"}'
```

**10단계**: Supervisor → recommendation 라우팅
```python
# graphs/agents/supervisor.py
if state.get("vlm_input") and "추천" in last_msg:
    return {"next_agent": "recommendation"}
```

**11단계**: Graph RAG 추천
```python
# graphs/agents/recommendation.py
vlm_input = state.get("vlm_input")
# → {"skin_type": "지성", "conditions": ["여드름", "모공"], ...}

recommender = _get_recommender()
result = recommender.recommend(vlm_input, top_k=10)
# → {
#   "recommendations": [
#     {"rank": 1, "product": "닥터지 레드 블레미쉬", "score": 8.5, ...},
#     {"rank": 2, "product": "이니스프리 그린티 씨드 세럼", "score": 7.2, ...},
#     ...
#   ],
#   "ingredient_knowledge": [...]
# }
```

**12단계**: 가드레일 검증
```python
# graphs/agents/recommendation.py
guardrails = _get_guardrails()
guardrails.validate(
    recommendations=recommendations,
    vlm_input=vlm_input,
    requested_category="세럼",
)
# ✅ 통과 (피부 타입 적합, 금지 성분 없음)
```

**13단계**: synthesize 노드 → 추천 응답 생성
```python
# graphs/agents/supervisor.py (synthesize_node)
final_response = """
피부 상태에 맞는 세럼 10개를 추천해드립니다! 😊

**1위: 닥터지 레드 블레미쉬 세럼** (점수: 8.5)
- 핵심 성분: 나이아신아마이드, 판테놀
- 효능: 여드름개선, 항염, 피부진정
- 이유: 지성 피부에 적합하며 여드름과 모공 개선에 효과적입니다.

**2위: 이니스프리 그린티 씨드 세럼** (점수: 7.2)
- 핵심 성분: 녹차추출물, 히알루론산
- 효능: 보습, 피부진정, 항산화
...
"""
```

---

## 주요 패턴

### 1. 싱글톤 패턴

**사용 위치**:
- `GraphAgentService` (API 레이어)
- `_get_llm()` (모든 에이전트)
- `_get_recommender()` (추천 에이전트)
- `_get_vlm()` (피부분석 에이전트)
- `_get_guardrails()` (추천/Supervisor 에이전트)

**이유**:
- LangGraph 컴파일 비용 절감
- LLM 인스턴스 재사용 (Ollama 연결)
- VLM 모델 로딩 한 번만 (30초 → 0초)

**구현 예시**:
```python
_llm = None

def _get_llm():
    global _llm
    if _llm is None:
        _llm = ChatOllama(model=GRAPH_CONFIG["ollama_model"], ...)
    return _llm
```

---

### 2. 세션 TTL + LRU

**구현**: `GraphAgentService._evict_oldest_if_full()`

**정책**:
- TTL: 60분 (환경변수 `SESSION_TTL_MINUTES`)
- 용량: 최대 1000개 (환경변수 `MAX_SESSIONS`)
- 제거: 가장 오래된 세션 (LRU)

**효과**:
- 메모리 사용량 제한
- 만료 세션 자동 정리 (백그라운드 스레드, 5분 주기)

---

### 3. GPU 락 (Threading Lock)

**구현**: `graphs/agents/skin_analysis.py`

**문제**: VLM 추론 시 GPU 메모리 경합 → OOM 에러

**해결**:
```python
_gpu_lock = threading.Lock()

_acquire_gpu(timeout=120)  # 2분 대기
try:
    result = vlm.analyze_skin(image_path)
finally:
    _gpu_lock.release()
```

**효과**: 동시 요청 시 순차 처리로 안정성 확보

> **연계**: Celery Worker가 `concurrency=1`로 GPU 큐를 직렬화하여 HTTP 타임아웃 문제 근본 해결 (2026-04-14)

---

### 5. Celery 비동기 이미지 큐 *(신규, 2026-04-14)*

**문제**: `/chat/image` 동기 블로킹 → 5명 동시 접속 시 마지막 사용자 20초+ 대기

**구성 파일**:
- [api/celery_app.py](../api/celery_app.py) — Celery 앱 설정
- [api/tasks.py](../api/tasks.py) — `analyze_image_task` 태스크 정의

**흐름**:
```
POST /chat/image
  → 이미지 저장
  → analyze_image_task.delay(...)  ← 즉시 task_id 반환 (0.3초)
  → [Redis 큐]
  → [Celery Worker] GPU 처리 (5-30초)
  → Redis result 저장

GET /tasks/{task_id}  ← 2초 간격 폴링
  → AsyncResult(task_id).get()
  → ChatResponse 반환
```

**설정 주요값**:
```python
celery_app.conf.update(
    task_routes={"api.tasks.*": {"queue": "image_analysis"}},
    result_expires=7200,          # 결과 2시간 보존
    worker_prefetch_multiplier=1, # GPU 큐잉 방지
    task_acks_late=True,          # 완료 후 ack (재시작 안전성)
)
```

**Docker 서비스**:
- `redis`: redis:7-alpine, 포트 6380:6379
- `celery-worker`: 동일 Dockerfile, GPU 4,5,6,7, `concurrency=1`

**재시도 정책**: 실패 시 5초 간격 최대 2회 자동 재시도

---

### 4. 가드레일 (Validation)

**구현**: `harness/constraints/guardrails.py`

**종류**:
1. **SupervisorGuardrails**: 라우팅 전제조건 검증
   - 이미지 필수 (`skin_analysis`, `product_analysis`)
   - 피부 정보 필수 (`recommendation`)

2. **RecommendationGuardrails**: 추천 결과 검증
   - 피부 타입 부적합 제품 차단
   - 금지 성분 차단 (수은, 파라벤)
   - 낮은 품질 필터링 (점수 < 0.3)

**통합**:
```python
from harness.constraints import RecommendationGuardrails, GuardrailViolation

guardrails = RecommendationGuardrails()
try:
    guardrails.validate(recommendations=..., vlm_input=...)
except GuardrailViolation as e:
    logger.error(f"가드레일 위반: {e.message}")
    return {"error": f"추천 제품 검증 중 문제: {e.message}"}
```

---

### 5. 관찰성 (Observability)

**구현**: `harness/context/observability.py`

**사용**: 모든 에이전트 노드에 데코레이터 추가
```python
from harness.context import get_observer

@get_observer().track("recommendation")
def recommendation_node(state: AgentState) -> dict:
    ...
```

**수집 메트릭**:
- `calls`: 호출 횟수
- `avg_duration_ms`: 평균 응답 시간
- `errors`: 에러 횟수
- `error_rate`: 에러율
- `cache_hit_rate`: 캐시 히트율

**조회**:
```python
from harness.context import get_observer

metrics = get_observer().get_metrics()
print(metrics)
# {
#   "recommendation": {
#     "calls": 1234,
#     "avg_duration_ms": 1500.5,
#     "errors": 12,
#     "error_rate": 0.01
#   }
# }
```

---

### 6. Fast Path (조기 라우팅)

**구현**: `graphs/agents/supervisor.py`

**패턴**:
```python
# Fast Path 1: 이미지 업로드
if state.get("image_path"):
    return {"next_agent": "skin_analysis", ...}

# Fast Path 2: 상담 진행 중
if not state.get("consultation_complete"):
    return {"next_agent": "consultation", ...}

# 그 외: Planning LLM 호출
```

**효과**: Planning LLM 호출 15% → 25-35% 감소 (1.5초 → 0.05초)

---

### 7. Planning (Reason-Observe-Correct)

**구현**: `graphs/agents/supervisor.py`

**단계**:
1. **Reason**: LLM으로 의도 분류
2. **Observe**: 가드레일 검증
3. **Correct**: 실패 시 폴백 처리

**예시**:
```python
# Step 1: Reason
response = llm.invoke([{"role": "system", "content": PLANNING_PROMPT}, ...])
parsed = extract_json(response.content)
intent = parsed.get("intent", "general")

# Step 2: Observe
guardrails = _get_supervisor_guardrails()
try:
    guardrails.validate(next_agent=intent, state=state)
except GuardrailViolation as e:
    # Step 3: Correct
    if "image_required" in e.rule:
        intent = "general"
        followup_suggestion = "이미지를 업로드해주세요."

return {"next_agent": intent, ...}
```

---

### 8. SSE 스트리밍

**구현**: `api/services/graph_agent_service.py`

**이벤트 타입**:
```python
async for event in graph.astream_events(state, version="v2"):
    event_type = event.get("event")

    if event_type == "on_chain_start":
        yield f"data: {json.dumps({'type': 'node_start', 'node': ...})}\n\n"

    elif event_type == "on_chat_model_stream":
        yield f"data: {json.dumps({'type': 'token', 'content': ...})}\n\n"

    elif event_type == "on_chain_end":
        yield f"data: {json.dumps({'type': 'node_end', 'node': ...})}\n\n"
```

**프론트엔드 수신**:
```typescript
const response = await fetch('/api/v1/agent/chat/stream', {...})
const reader = response.body.getReader()
const decoder = new TextDecoder()

while (true) {
  const { value, done } = await reader.read()
  if (done) break

  const text = decoder.decode(value)
  const lines = text.split('\n')

  for (const line of lines) {
    if (line.startsWith('data: ')) {
      const event = JSON.parse(line.slice(6))

      if (event.type === 'token') {
        setMessages(prev => [...prev.slice(0, -1), {
          ...prev[prev.length - 1],
          content: prev[prev.length - 1].content + event.content
        }])
      }
    }
  }
}
```

---

## 성능 최적화

### 1. 엣지 속성 인덱싱 (✅ 구현 완료)

**파일**: `core/graph_rag_recommender.py`

**Before**:
```python
def _get_edge_prop(self, src_id, tgt_id, etype, prop):
    for e in self.idx.edges:  # O(976) 순회
        if e["source"] == src_id and e["target"] == tgt_id and e["type"] == etype:
            return e.get(prop, "")
    return ""
```

**After**:
```python
def _build_index(self):
    self.edge_props = {}  # (src_id, tgt_id, type) → {prop: value}

    for e in self.edges:
        src, tgt, etype = e["source"], e["target"], e["type"]
        props = {k: v for k, v in e.items() if k not in ("source", "target", "type")}
        if props:
            self.edge_props[(src, tgt, etype)] = props

def _get_edge_prop(self, src_id, tgt_id, etype, prop):
    key = (src, tgt, etype)
    return self.edge_props.get(key, {}).get(prop, "")
```

**효과**: 2-4초 → 2-4ms (1000배 빠름)

---

### 2. VLM 사전 로딩 (✅ 구현 완료)

**파일**: `api/main.py`

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # VLM 사전 로딩 (백그라운드)
    t = threading.Thread(target=_preload_vlm, daemon=True)
    t.start()
    yield

def _preload_vlm():
    from graphs.config import GRAPH_CONFIG
    from graphs.agents.skin_analysis import _get_vlm

    vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])
    vlm.load_model()
```

**효과**: 첫 요청 응답 시간 30초 → 3초

---

## 환경변수

| 환경변수 | 기본값 | 설명 |
|---------|--------|------|
| **CORS_ORIGINS** | `http://localhost:5173,3000` | CORS 허용 오리진 (쉼표 구분) |
| **OLLAMA_HOST** | `http://192.168.240.1:11113` | Ollama API 주소 |
| **OLLAMA_MODEL** | `qwen3-vl:30b-a3b` | Ollama 모델명 |
| **VLM_MODEL_PATH** | `/mnt/volume3/.../qwen3_vl_skin_finetune_v10.2` | VLM 모델 경로 |
| **SESSION_TTL_MINUTES** | `60` | 세션 만료 시간 (분) |
| **MAX_SESSIONS** | `1000` | 최대 세션 수 |
| **GPU_LOCK_TIMEOUT** | `120` | GPU 락 타임아웃 (초) |
| **MAX_IMAGE_SIZE_MB** | `10` | 최대 이미지 크기 (MB) |

---

## 테스트

### API 테스트

```bash
# 1. Health check
curl http://localhost:8014/health

# 2. 텍스트 채팅
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "안녕하세요"}'

# 3. 이미지 업로드
curl -X POST http://localhost:8014/api/v1/agent/chat/image \
  -F "image=@face.jpg" \
  -F "message=피부 분석해주세요"

# 4. 스트리밍 (curl로는 제한적, 프론트엔드 권장)
curl -X POST http://localhost:8014/api/v1/agent/chat/stream \
  -H "Content-Type: application/json" \
  -d '{"message": "세럼 추천해줘"}' \
  --no-buffer
```

### Core 테스트

```bash
# VLM 피부 분석
python -m core.vlm_analyzer uploads/face.jpg

# Graph RAG 추천
python -m core.graph_rag_recommender \
  --skin-type 지성 \
  --conditions 여드름 모공

# 영어-한국어 변환
python -m core.skin_condition_translator
```

### Graphs 테스트

```python
# LangGraph 실행
from graphs.graph import create_agent
from graphs.state import AgentState
from langchain_core.messages import HumanMessage

graph = create_agent()

state: AgentState = {
    "messages": [HumanMessage(content="안녕하세요")],
    "image_path": None,
    ...
}

result = graph.invoke(state)
print(result.get("final_response"))
```

---

## 문제 해결

### 1. VLM 추론 실패

**증상**: `GPU 락 타임아웃 (120초)`

**원인**: 다른 프로세스가 GPU 사용 중

**해결**:
```bash
# GPU 사용 확인
nvidia-smi

# 프로세스 종료
kill -9 <PID>
```

---

### 2. Ollama 연결 실패

**증상**: `Connection refused (http://192.168.240.1:11113)`

**원인**: Ollama 서버 미실행

**해결**:
```bash
# Ollama 실행
ollama serve

# 모델 확인
ollama list
```

---

### 3. 세션 복원 실패

**증상**: 이전 대화 내용이 사라짐

**원인**:
- 서버 재시작 (메모리 세션 초기화)
- 세션 TTL 만료 (60분)

**해결**:
- 백엔드 TTL 연장 (환경변수 `SESSION_TTL_MINUTES`)

---

### 4. 이미지 업로드 시 VLM 로드 실패 (unhashable type: 'set')

**증상**: `❌ 모델 로드 실패: unhashable type: 'set'` 에러와 함께 즉시 상담(Consultation)으로 폴백

**원인**: 
- `api` 컨테이너가 켜질 때 `main.py`의 `lifespan`에서 VLM 모델을 미리 GPU에 로딩(Preloading)하여 VRAM 공간 점유.
- 실제 이미지 처리를 담당하는 비동기 `celery-worker` 컨테이너가 태스크를 받아 VLM 모델을 로딩하려고 할 때, 가용 VRAM이 부족하여 `device_map="auto"`가 모델을 강제로 CPU로 오프로딩(Offload) 시도.
- PEFT 라이브러리가 CPU 오프로딩된 파라미터를 처리하는 과정에서 내부 버그(`unhashable type: 'set'`) 발생.

**해결**:
- `api` 서버(웹서버)의 불필요한 VLM 사전 로딩 로직(`_preload_vlm`) 비활성화.
- 약 16GB~20GB의 VRAM을 온전히 `celery-worker`가 독점 사용할 수 있도록 아키텍처 역할 분리 (API 컨테이너는 HTTP 트래픽만, Celery는 무거운 모델 추론만 전담).

---

## Changelog

### 2026-06-13 - 세션 영구 저장(멀티 기기) + SGLang compose 통합

#### 💾 대화 세션 서버 영구 저장 ([api/services/session_db.py](../api/services/session_db.py), [api/routers/sessions.py](../api/routers/sessions.py) 신규)
- **문제**: 대화 기록이 브라우저 localStorage에만 저장 → 다른 기기·브라우저에서 안 보임
- **해결**: SQLite(`data/sessions.db`)에 **사용자 코드(user_code)별로 세션 저장** → 같은 코드로 어느 기기에서든 대화 복원
- API: `GET/PUT/DELETE /api/v1/sessions` (user_code 기반, 코드별 완전 격리)
- 프론트: localStorage는 캐시로 유지하되 **서버를 진짜 저장소**로 사용 (인메모리 캐시 + 서버 동기화). 첫 접속 시 코드 입력 화면([user-code-dialog.tsx](../frontend/src/components/session/user-code-dialog.tsx))
- 저장소는 SQLite(파일 1개, 의존성 0) — 향후 동시 사용자 증가 시 `session_db.py`만 PostgreSQL로 교체 가능

#### 🐳 SGLang VLM을 docker compose 기본 서비스로 통합
- **문제**: SGLang을 `docker run --restart=unless-stopped`로 별도 실행 → `docker compose down`으로 안 내려감
- **해결**: [docker-compose.yml](../docker-compose.yml)의 `vlm-sglang` 서비스를 실제 동작 옵션으로 수정 + profile 제거 → `docker compose up/down`에 포함
- 수정 내역: tp-size 3→2, GPU 5,6,7→6,7(`CUDA_VISIBLE_DEVICES=0,1`), `--disable-log-requests`·`--enable-multimodal` 제거(v0.5.12 미지원), `python`→`python3`, 볼륨 참조 `hf-cache`

---

### 2026-06-11 - VLM 한국어 출력 + 성분 효능 + 제품 이미지 + 추천 안정성

#### 🌏 VLM 한국어 출력 + 표준 카테고리
- 프롬프트([core/vlm_http_client.py](../core/vlm_http_client.py) `_SKIN_ANALYSIS_PROMPT`)가 VLM에게 **한국어로만** 답변하고 진단명을 표준 카테고리 12종(주름·색소침착·모공·건조·홍조·여드름·잡티·탄력저하·각질·칙칙함·민감성·피지과다)에서만 선택하도록 제약
- 효과: ① 진단명·설명·성분 모두 한글 → 영어/한글 혼재 해소, ② 표준 카테고리가 `CONDITION_TO_EFFECTS` 키와 직접 매핑 → 번역 레이어 불필요
- `_parse_vlm_response()` 한국어 파싱(진단명+심각도+설명), severity는 호환을 위해 영어(Mild/Moderate/Severe)로 정규화
- `graph_rag_recommender.CONDITION_TO_EFFECTS`에 "피지과다" 추가

#### 💊 성분 효능 조회 ([core/ingredient_efficacy.py](../core/ingredient_efficacy.py) 신규)
- RAG `mechanisms` + 보강 사전 병합, 표기/오타 정규화(니아신아마이드→나이아신아마이드, 알로에→알로에 베라, 여성초→어성초 등)
- `skin_analysis_node`·recommender가 성분에서 부형제·방부제 제외 후 효능 매핑(`ingredient_efficacy`)을 응답에 포함 → 프론트 hover 툴팁
- **효능 보강 + 데이터 정리**: 기능성 성분 50여 종 효능 문구 추가 + 부형제 6개(부틸렌글라이콜 등) + 의약품/OCR 복합 단편 28개 제거 → **성분 127 → 91개, 효능 커버리지 32% → 100%**

#### 🖼️ 제품 로컬 이미지 ([core/product_images.py](../core/product_images.py) 신규)
- `all_processed_products.json`의 image_url로 graph RAG 제품 ↔ 로컬 사진(`data/new/{id}.jpg`) 매핑 (154개 중 78개)
- 추천 결과 `image_url`을 로컬 경로(`/product-images/{id}.jpg`) 우선, 없으면 네이버 CDN 폴백
- [api/main.py](../api/main.py): `data/new`를 `/product-images`로 정적 서빙(StaticFiles)
- 추천 결과에 `image_url`·`product_link`·`price`·`ingredient_efficacy` 필드 추가

#### 🎯 추천 변별력 개선 ([core/graph_rag_recommender.py](../core/graph_rag_recommender.py))
- **문제**: 매칭 성분이 같은 상위 제품들이 점수 10.0 동점 + 추천 이유 텍스트가 완전 동일 → 제품 구분 불가
- **B (점수 변별력)**: 정규화 직전 보조 점수 추가 — 매칭 효과 다양성 × 0.25 + 제품 보유 기능성 성분 수 × 0.12 → 동점 해소 (10.0 → 9.7 → 9.5 …)
- **A (이유 차별화)**: `_build_reason`을 매칭 성분(왜 추천) + 제품 고유 성분(차별점)으로 분리. `_EXTRA_HINT`로 고유 성분 효과 강조("히알루론산로 깊은 수분까지 보완")
- **추천 개수 5개 통일**: `max_recommendations` 10 → 5. 요약문 숫자·화면 표시(`slice(0,5)`)·실제 데이터 일치 (이전엔 백엔드 10 vs 화면 5 불일치)

#### 🔗 추천 안정성 — 세션 휘발 + 격리
- **세션 휘발 대응**: `ChatRequest`에 `conditions` 필드 추가. `_build_initial_state`가 세션 메타에 vlm_input이 없으면 request의 conditions로 복원
- **세션 간 간섭 방지**: 프론트가 conditions를 **카테고리 추천 메시지에만** 동봉(자유 텍스트 상담 제외) → 이전 이미지 분석 결과가 새 상담을 오염하지 않음

#### 💬 상담 흐름 결정화 ([graphs/agents/consultation.py](../graphs/agents/consultation.py))
- **문제**: Langfuse 프롬프트의 다단계 질문(설문→루틴→제품종류)이 무한 질문 루프 유발
- **해결**: LLM/프롬프트 의존 없이 결정적 2단계 — ① 설문 제출 → `_parse_survey`로 고민 파싱 → **제품 종류 선택 버튼**(`question_options`), ② 카테고리 선택 → 히스토리 설문 재파싱 + 카테고리 → 추천 라우팅

---

### 2026-04-14 - VRAM 충돌 해결 및 아키텍처 역할 분리

#### 🐛 버그 수정

**1. Celery Worker의 VLM 모델 오프로딩 에러 해결**
- **문제**: 이미지 분석 시 `unhashable type: 'set'` 에러 발생 및 분석 강제 종료
- **해결**: `api/main.py`에서 `_preload_vlm()` 스레드 시작 부분을 비활성화하여 API 서버와 Celery Worker 간의 GPU 병목 및 VRAM 쟁탈전 해결.

**2. Supervisor Synthesize 노드 폴백 로직 통일**
- **문제**: `skin_analysis`에서 에러 발생 시 생성한 친절한 폴백 메시지가 무시되고 "분석 결과가 없습니다"라는 기본 에러 텍스트로 덮어씌워짐.
- **해결**: `synthesize_node`의 조건문에서 `agent == "consultation"` 필터를 제거하여, 어떤 에이전트든 상담으로 폴백 상태(`not state.get("consultation_complete")`)를 넘기면 이전 메시지를 유지하도록 수정.

### 2026-04-14 - 분산 컨테이너간 세션 동기화 및 VRAM 최적화

#### 🐛 버그 수정

**1. Celery Worker와 API 서버간의 기억 상실 (Session State Loss) 해결**
- **문제**: 이미지 분석을 비동기 Worker(Celery)에서 처리함에 따라 발생한 사이드 이펙트. API 서버의 인메모리 `GraphAgentService._sessions`에 분석 결과(`vlm_input`, `skin_analysis`)가 공유되지 않아, 사용자가 후속 메시지(예: "크림 추천해줘")를 보낼 때 API 서버가 백지 상태로 인식하여 자꾸 `consultation` 노드로 라우팅되는 무한 상담 루프 버그 발생.
- **해결**: 프론트엔드가 비동기 작업 결과를 폴링(`GET /tasks/{task_id}`)하여 성공(`SUCCESS`) 상태를 받았을 때, 반환된 데이터를 API 서버의 `GraphAgentService` 글로벌 인스턴스에 수동으로 직접 주입(`_save_session_meta()`)함으로써 세션 기억을 동기화.
- **파일**: [api/routers/agent_chat.py](../api/routers/agent_chat.py)

**2. 추천 카테고리 즉시 추출 필터링 추가**
- **문제**: 세션 동기화 문제 해결 후, "크림 추천해줘" 메시지가 `recommendation` 노드로 올바르게 직행했으나 `preferred_category` 변수가 할당되지 않아 전체군에서 무작위 추천이 반환되는 현상 발생.
- **해결**: `recommendation_node` 상단에 사용자의 최근 메시지에서 "크림", "세럼" 등의 핵심 키워드를 단순 추출하여 동적으로 `preferred_category`를 주입하는 로직 추가.
- **파일**: [graphs/agents/recommendation.py](../graphs/agents/recommendation.py)

**3. VLM 모델 즉시 메모리 해제 (LLM 오프로딩 속도 저하 방지)**
- **문제**: Celery Worker가 이미지 분석이 끝난 이후에도 VLM(`Qwen3-VL 32B`) 모델을 VRAM에 상주시켜두어, Ollama의 메인 텍스트 추론 모델(`Gemma4 26b`)이 구동될 때 VRAM 부족으로 파라미터가 CPU로 쫓겨나면서(오프로딩) 응답 속도가 70초 가까이 늘어지는 현상 심화.
- **해결**: `VLMSkinAnalyzer`에 `unload_model()` 메서드를 구현하여 PyTorch 참조 해제 및 `torch.cuda.empty_cache()`를 실행. `skin_analysis_node` 블록의 `finally` 구문에 배치하여 VLM이 단 1장 분석 직후 바로 스스로 VRAM을 100% 반납(퇴실)하도록 구조적 최적화 완료.
- **파일**: [core/vlm_analyzer.py](../core/vlm_analyzer.py), [graphs/agents/skin_analysis.py](../graphs/agents/skin_analysis.py)

### 2026-04-14 - 잠재적 버그 수정 (코드 리뷰)

#### 🐛 버그 수정

**1. GPU 락 데드락 방지 (`skin_analysis.py`)**
- **문제**: `unload_model()`이 예외를 던지면 `_gpu_lock.release()`가 건너뛰어 이후 모든 VLM 요청이 120초 타임아웃 후 실패하는 잠재적 데드락 존재.
  ```python
  # 수정 전 — unload_model() 예외 시 release() 미호출
  try:
      result = vlm.analyze_skin(image_path)
  finally:
      vlm.unload_model()   # ← 여기서 예외 발생 시
      _gpu_lock.release()  # ← 이 줄 실행 안 됨 → 데드락
  ```
  ```python
  # 수정 후 — 중첩 try/finally로 release() 무조건 실행 보장
  try:
      result = vlm.analyze_skin(image_path)
  finally:
      try:
          vlm.unload_model()
      finally:
          _gpu_lock.release()  # 항상 실행
  ```
- **파일**: [graphs/agents/skin_analysis.py](../graphs/agents/skin_analysis.py)

**2. 세션 상태 동기화 키 불일치 수정 (`graph_agent_service.py`)**
- **문제**: Celery 태스크 완료 후 API 서버가 `_save_session_meta()`를 호출할 때 키 불일치로 상담 활성 상태가 항상 `False`로 저장되는 버그.
  - `graph.invoke()` 결과(AgentState): `consultation_complete` 키 사용
  - `process_message()` 반환값(Celery 결과): `consultation_active` 키 사용
  - `_save_session_meta()`가 `consultation_complete`만 참조 → Celery 결과 처리 시 기본값 `True` → `not True = False`로 고정
  - VLM 실패 → Consultation 폴백 케이스에서 API 서버가 상담 진행 중임을 인식 못함
- **해결**: 두 형식 모두 처리하도록 분기 추가.
  ```python
  # 수정 후
  if "consultation_complete" in result:
      consultation_active = not result["consultation_complete"]
  else:
      consultation_active = result.get("consultation_active", False)
  ```
- **파일**: [api/services/graph_agent_service.py](../api/services/graph_agent_service.py)

#### 🧪 테스트 추가

- `tests/test_bug_fixes.py` — 위 두 버그에 대한 단위 테스트 9개 추가 (GPU/Ollama 없이 mock 실행)
  - `TestGpuLockDeadlock`: unload 예외, analyze 예외, 정상 실행 3케이스
  - `TestSaveSessionMeta`: AgentState 형식, process_message 형식, 키 누락, 이전 meta 보존 6케이스

### 2026-04-14 - GPU 분리 및 컨텍스트 압축

#### ⚡ 성능 최적화

**1. Ollama KV 캐시 축소 — num_ctx 262144 → 16384**
- **문제**: Ollama가 Gemma4 최대 컨텍스트(262,144 토큰) 전체에 대한 KV 캐시를 시작 시 선점. 모델 가중치는 14.5GB(Q4_K_M)이지만 KV 캐시가 234GB를 추가로 차지해 4개 GPU(총 248GB) 전부 점유.
- **해결**: `num_ctx=16384`로 축소. 화장품 상담에 실제 필요한 컨텍스트는 ~16K 토큰이며, 이로써 Gemma4 전체 VRAM 사용량이 ~26GB로 감소.
- **설정 위치**: `docker-compose.yml` ollama 서비스 `OLLAMA_NUM_CTX: 16384`, `graphs/config.py` `ollama_num_ctx`, `graphs/llm_factory.py` `ChatOllama(num_ctx=...)`

**2. GPU 서비스별 전용 분리**
- **문제**: `api`, `celery-worker`, `ollama` 세 서비스가 GPU 4,5,6,7을 공유 → VRAM 쟁탈, VLM 매번 로드/언로드 필요.
- **해결**: KV 캐시 축소로 Gemma4가 GPU 1장(~26GB)에 수용되면서 GPU 전용 분리 가능.
  ```
  GPU 4 (80GB) : ollama 전용 — Gemma4 ~26GB 사용
  GPU 5,6,7    : celery-worker 전용 — VLM Qwen3-VL 30B ~60GB 상주
  api 서버     : GPU 불필요 (제거)
  ```
- **파일**: `docker-compose.yml`

**3. VLM 상주 (unload 제거) + 워커 시작 시 워밍업**
- **문제**: 이미지 업로드 시마다 VLM(30B)을 디스크에서 로드 → 30~60초 대기.
- **해결**: 전용 GPU(5,6,7) 확보로 Ollama와 VRAM 쟁탈 없음 → `unload_model()` 제거, VLM 상주 유지. Celery 워커 시작 시 `worker_ready` 시그널로 VLM 사전 로딩(첫 요청 대기 제거).
- **효과**: 첫 이미지 분석부터 즉시 처리, 이후 요청도 모델 로딩 없이 처리.
- **파일**: `graphs/agents/skin_analysis.py`, `api/celery_app.py`

#### 🧠 히스토리 압축 (컨텍스트 요약)

**`_compress_history()` — 슬라이딩 윈도우 + LLM 요약**
- **문제**: `num_ctx=16384` 환경에서 대화가 길어지면(20턴+) 히스토리가 16K 토큰을 초과하여 Ollama 오류 발생 가능.
- **해결**: 단순 트리밍(정보 손실) 대신 LLM 요약 방식 채택. 임계값 초과 시 오래된 메시지를 Gemma4로 요약해 `SystemMessage("[이전 대화 요약]")`으로 교체, 최근 N개는 원본 유지. 이후 다시 임계값 초과 시 이전 요약을 포함해 누적 재요약.
  ```
  1~20턴   : [H][A][H][A]...[H][A]  그대로 유지
  21턴 초과 : [SystemMessage(요약)] + [최근 8개]  ← LLM 요약
  29턴 초과 : [SystemMessage(누적 요약)] + [최근 8개]  ← 재요약
  ```
- **폴백**: LLM 요약 실패 시 단순 트리밍으로 자동 전환 (서비스 중단 없음).
- **환경변수**: `SESSION_MAX_MESSAGES` (기본 20), `SESSION_KEEP_RECENT` (기본 8).
- **파일**: `api/services/graph_agent_service.py`

#### 🧪 테스트 추가

- `tests/test_history_compression.py` — `_compress_history()` 단위 테스트 8개
  - 임계값 미만/초과, LLM 호출 검증, 누적 압축, LLM 오류 폴백, 환경변수 커스텀

---

### 2026-04-16 - Langfuse 트레이싱 수정 및 상담 플로우 개선

#### 🐛 버그 수정

**1. Langfuse 트레이스 미동작 — 3단계 연쇄 문제 해결**

3개의 독립된 호환성 오류가 연쇄적으로 발생하여 트레이싱이 전혀 동작하지 않았다.

| 단계 | 오류 | 원인 | 해결 |
|------|------|------|------|
| 1 | `No module named 'langfuse.callback'` | langfuse SDK 업그레이드 시 import 경로 변경 | `langfuse.langchain.CallbackHandler` 로 수정 |
| 2 | OTLP 404 Not Found | langfuse SDK v4는 OpenTelemetry 사용, 자체호스팅 v2 서버는 REST API만 지원 | Dockerfile에서 `langfuse>=2.0.0,<3.0.0` 으로 SDK 버전 고정 |
| 3 | `No module named 'langchain.callbacks'` | langfuse v2 SDK가 `langchain.callbacks.base` 에 의존하나, langchain v1.x에서 해당 경로가 `langchain_core` 로 이동됨 | Dockerfile에서 `langchain.callbacks` → `langchain_core.callbacks` 리다이렉트 심(shim) 생성 |

- **파일**: `Dockerfile`, `api/services/graph_agent_service.py`

```dockerfile
# Dockerfile — SDK 버전 고정
RUN pip install --no-cache-dir "langfuse>=2.0.0,<3.0.0"

# langchain v1.x 호환성 심
RUN python -c "os.makedirs(lc+'/callbacks'); open('.../callbacks/base.py','w').write('from langchain_core.callbacks.base import *')"
```

> **핵심 원칙**: langfuse SDK 버전과 서버 버전을 반드시 맞춰야 한다.
> - SDK v2.x ↔ Server v2 (REST API)
> - SDK v3/v4 ↔ Server v3 (OTLP, ClickHouse+Redis 필요)

**2. 상담 플로우 순서 오류 — 설문 폼과 AI 질문 동시 표시 문제 해결**

- **문제**: 사용자가 "여드름에 좋은 제품 추천해줘" 입력 시, 피부 정보 설문 폼과 "지금 루틴이 있으신가요?" 질문이 동시에 표시됨
- **원인**: 프롬프트가 "1단계(설문)는 이미 완료됨"으로 가정하여 AI가 첫 응답에서 바로 루틴 질문을 생성. 프론트엔드는 첫 consultation 메시지와 함께 설문 폼을 보여주는 구조라 충돌 발생
- **해결**: `consultation_node`에서 `[피부 정보]` 태그 포함 메시지 여부로 설문 제출 감지. 미제출 시 LLM 호출 없이 환영 메시지만 반환. 설문 제출 후에만 LLM이 루틴 → 제품 종류 순서로 진행
- **파일**: `graphs/agents/consultation.py`, `graphs/prompts/consultation_prompts.py`

```
[수정 전 플로우]
사용자 입력 → AI: "루틴 있으신가요?" + 설문 폼 동시 표시 (충돌)

[수정 후 플로우]
사용자 입력
→ AI: "안녕하세요! 설문 작성해주세요" + 설문 폼 표시
→ 사용자: [피부 정보] 피부 타입: 지성, 주요 고민: 여드름 (설문 제출)
→ AI: "지금 사용하고 계신 루틴이 있으신가요?"
→ 사용자: 루틴 답변
→ AI: "어떤 제품을 찾고 계신가요? [OPTIONS:PRODUCT_CATEGORY]"
→ 선택 → 추천
```

### 2026-04-17 - Langfuse 프롬프트 관리 이관

#### 🔧 구조 개선

**전체 에이전트 프롬프트 → Langfuse Prompt Management 이관**

- **배경**: 프롬프트 수정마다 코드 변경 + 재배포가 필요했고, 버전 비교/롤백이 불편했음
- **해결**: 14개 프롬프트를 Langfuse에 등록하고, 에이전트에서 SDK로 fetch하도록 전환
- **효과**: 대시보드에서 프롬프트 수정 → 5분 내 자동 반영 (재배포 불필요), 버전 관리 및 롤백 가능

| 파일 | 변경 내용 |
|------|---------|
| `graphs/prompts/langfuse_client.py` | 신규 — `fetch_prompt()`, `fetch_prompt_template()` 헬퍼 |
| `scripts/register_langfuse_prompts.py` | 신규 — 최초 1회 14개 프롬프트 Langfuse 등록 스크립트 |
| `graphs/prompts/supervisor_prompts.py` | 기존 상수 주석 처리 (긴급 폴백용 보존) |
| `graphs/prompts/consultation_prompts.py` | 기존 상수 주석 처리 |
| `graphs/prompts/comparison_prompts.py` | 기존 상수 주석 처리 |
| `graphs/prompts/product_analysis_prompts.py` | 기존 상수 주석 처리 |
| `graphs/prompts/routine_prompts.py` | 기존 상수 주석 처리 |
| `graphs/agents/supervisor.py` | import 제거 → `fetch_prompt()` 호출 (5곳) |
| `graphs/agents/consultation.py` | import 제거 → `fetch_prompt()` 호출 (3곳) |
| `graphs/agents/comparison.py` | import 제거 → `fetch_prompt()` 호출 (2곳) |
| `graphs/agents/product_analysis.py` | import 제거 → `fetch_prompt()` 호출 (2곳) |
| `graphs/agents/routine.py` | import 제거 → `fetch_prompt()` 호출 (1곳) |

**핵심 설계**:
- `fetch_prompt(name, **vars)` — Langfuse fetch + 변수 치환 → 완성 문자열 반환
- `fetch_prompt_template(name)` — `{{var}}` → `{var}` 변환 후 반환 (`compress_messages` 유틸 전달용)
- SDK 캐시 `cache_ttl_seconds=300` — 매 요청마다 Langfuse 호출 없음
- 코드 폴백 없음 (self-hosting이라 Langfuse 다운 = 전체 시스템 영향) → Langfuse 버전 관리로 롤백
- 긴급 시 `graphs/prompts/*.py` 주석 해제 + import 복구로 코드 버전 즉시 복구 가능

---

### 2026-04-17 - Guardrails 확장 + API 테스트 추가

**Guardrails 전체 에이전트 적용** (`harness/constraints/guardrails.py`)

| 추가 클래스 | 대상 에이전트 | 검증 내용 |
|------------|-------------|---------|
| `ComparisonGuardrails` | comparison | 제품 2개 미만 차단, 중복 제품명 감지 |
| `ProductAnalysisGuardrails` | product_analysis | VLM 성분 추출 실패 시 명확한 에러 반환 |
| `ConsultationGuardrails` | consultation | 의료 처방/진단 키워드 감지 → 전문의 안내 문구 자동 추가 |
| `RoutineGuardrails` | routine | 추천 결과 없이 루틴 생성 시도 차단 |

기존 `RecommendationGuardrails`, `SupervisorGuardrails` 포함 총 6개 에이전트 전체 커버 완료.

**API 테스트 추가** (`tests/test_api.py`)

| 테스트 그룹 | 케이스 수 | 커버 범위 |
|-----------|---------|---------|
| Health | 1 | `/health` 응답 |
| `/chat` | 8 | 정상·파라미터·유효성 오류 |
| `/chat/stream` | 2 | SSE Content-Type, 422 |
| `/chat/image` | 6 | JPEG/PNG/WebP 허용, PDF·gif 거부, 413 초과 |
| `/tasks/{id}` | 4 | pending/running/done/error 상태 |
| `/session` | 4 | status 조회, 삭제 (멱등성 포함) |
| **합계** | **25** | GPU/Ollama 없이 실행 (0.66초) |

**핵심 설계**:
- 이미지 업로드 테스트: `api.tasks.analyze_image_task`를 mock (lazy import 대응)
- task 상태 테스트: `celery.result.AsyncResult`를 mock
- `GraphAgentService` 싱글톤을 module 스코프 fixture로 공유 → 테스트 간 독립성 유지

---

### 2026-05-12 - 코드 품질 개선 (스레드 안전성 · 리소스 누수 · 버그 수정)

#### 🐛 버그 수정

**1. CORS 와일드카드 + credentials 브라우저 차단 수정 (`api/main.py`)**
- **문제**: `_allow_creds = _cors_origins != ["*"]` 조건이 `["*"]`이 아닌 다른 리스트 구성(예: `["*", "http://localhost:5173"]`)에서 `True`를 반환 → 브라우저가 `Access-Control-Allow-Origin: *` + `credentials: true` 조합을 거부.
- **해결**: `_allow_creds = "*" not in _cors_origins` 로 수정. 리스트에 `"*"`가 하나라도 있으면 credentials 비활성화.
- **파일**: `api/main.py`

**2. 스트리밍 완료 이벤트 미전송 수정 (`api/services/graph_agent_service.py`)**
- **문제**: `astream()` 중 예외 발생 시 `return`으로 조기 종료 → `complete` SSE 이벤트가 클라이언트에 전달되지 않아 프론트엔드 상태 머신이 "loading" 상태에서 무한 대기.
- **해결**: `stream_error` 플래그 패턴으로 교체. 예외를 플래그에 저장 후 error 이벤트 전송, Langfuse `cb.flush()` 및 `complete` 이벤트는 항상 전송.
  ```python
  stream_error = None
  try:
      async for chunk in graph.astream(...):
          ...
  except Exception as e:
      stream_error = e
      yield error_event
  # 항상 실행
  cb.flush()
  if stream_error:
      final_data["error"] = str(stream_error)
  yield f"data: {json.dumps(final_data)}\n\n"  # complete 이벤트
  ```
- **파일**: `api/services/graph_agent_service.py`

**3. 이미지 파일 누적 방지 — 재시도 인식 cleanup (`api/tasks.py`)**
- **문제**: Celery `self.retry()` 호출 시 `Retry` 예외가 발생해 `finally` 블록이 실행되며 파일이 삭제됨 → 재시도 워커가 같은 경로를 찾지 못해 `FileNotFoundError`.
- **해결**: `_will_retry` 플래그로 재시도 예정 여부 판단, 재시도가 없을 때만 파일 삭제.
  ```python
  _will_retry = False
  try:
      ...
  except Exception as exc:
      _will_retry = self.request.retries < self.max_retries
      raise self.retry(exc=exc)
  finally:
      if not _will_retry:
          os.remove(image_path)
  ```
- **파일**: `api/tasks.py`

**4. Admin 이미지 파일 누수 수정 (`api/routers/admin.py`)**
- **문제**: `/ingest/images` 엔드포인트에서 VLM 추출 또는 그래프 적재 중 예외 발생 시 `uploads/` 내 임시 파일이 삭제되지 않고 남음.
- **해결**: VLM 추출 + 그래프 적재 블록 전체를 `try/finally`로 감싸 성공·실패 모두에서 `os.remove()` 호출 보장.
- **파일**: `api/routers/admin.py`

**5. 세션 정리 루프 무음 실패 수정 (`api/main.py`)**
- **문제**: `_session_cleanup_loop()`의 `except Exception: pass` → 예외 발생 시 어떤 로그도 남지 않아 세션 메모리 누수가 조용히 진행됨.
- **해결**: `logger.exception("세션 cleanup 실패 (300초 후 재시도)")` 로 교체.
- **파일**: `api/main.py`

#### ⚡ 스레드 안전성 강화

**6. Supervisor LLM / Guardrails 싱글톤 이중 검사 잠금 (`graphs/agents/supervisor.py`)**
- **문제**: `_get_llm()`, `_get_supervisor_guardrails()` 모두 잠금 없이 `if X is None: X = ...` 패턴 사용 → 동시 요청 시 중복 초기화 가능.
- **해결**: `threading.Lock()` + 이중 검사 잠금(double-checked locking) 적용.
  ```python
  if _llm is None:
      with _llm_lock:
          if _llm is None:
              _llm = get_llm(...)
  ```
- **파일**: `graphs/agents/supervisor.py`

**7. PlanningCache 스레드 안전성 (`graphs/agents/supervisor.py`)**
- **문제**: `PlanningCache.get()` / `set()` 이 잠금 없이 공유 딕셔너리에 접근 → 멀티스레드 환경에서 race condition.
- **해결**: `self._lock = threading.Lock()` 추가, `get()`/`set()` 모두 `with self._lock:` 으로 보호.
- **파일**: `graphs/agents/supervisor.py`

**8. GraphAgentService 세션/그래프 스레드 안전성 (`api/services/graph_agent_service.py`)**
- **문제**: `_graph`, `_sessions`, `_last_activity` 딕셔너리 접근에 잠금 없음 → concurrent uvicorn 요청 시 race condition.
- **해결**:
  - `_graph_lock = threading.Lock()` + 이중 검사 잠금으로 그래프 싱글톤 보호
  - `_sessions_lock = threading.RLock()` 으로 세션 딕셔너리 모든 접근 보호 (RLock: `cleanup_expired_sessions` 재진입 허용)
- **파일**: `api/services/graph_agent_service.py`

#### 🔒 보안

**9. 스크립트 API 키 하드코딩 제거 (`scripts/collect_mfds_api.py`)**
- **문제**: `MFDS_API_KEY = os.getenv("MFDS_API_KEY", "13c3580...hardcoded...")` — 실제 API 키가 코드에 포함됨.
- **해결**: 기본값 제거, 키 없으면 `ValueError` 발생.
- **파일**: `scripts/collect_mfds_api.py`

#### 📦 의존성 관리

**10. 패키지 버전 전수 고정 (`Dockerfile`, `requirements.txt`)**
- **배경**: `>=` 형태의 하한 버전 지정으로 `docker compose up --build` 시마다 최신 버전이 설치되어 호환성 파괴 발생 (peft 0.19.0 → `float8_e8m0fnu` 에러).
- **해결**: 실행 중인 컨테이너에서 `pip freeze`로 확인한 버전을 `==` 으로 고정.

| 패키지 | 고정 버전 |
|--------|---------|
| `peft` | 0.14.0 |
| `transformers` | 5.5.4 |
| `accelerate` | 1.13.0 |
| `fastapi` | 0.135.3 |
| `langgraph` | 1.1.6 |
| `langchain` | 1.2.15 |
| `celery[redis]` | 5.6.3 |
| `pydantic` | 2.13.1 |

- **파일**: `Dockerfile`, `requirements.txt`

**11. Langfuse Docker 이미지 버전 고정 (`docker-compose.yml`)**
- `langfuse/langfuse:2` → `langfuse/langfuse:2.95.11` (검증된 버전 고정)
- **파일**: `docker-compose.yml`

---

## 참고 자료

- [LangGraph 공식 문서](https://langchain-ai.github.io/langgraph/)
- [FastAPI 공식 문서](https://fastapi.tiangolo.com/)
- [Qwen2-VL 모델 카드](https://huggingface.co/Qwen/Qwen2-VL-7B-Instruct)
- [Harness Engineering](https://openai.com/index/harness-engineering/)

---

**문서 버전**: 1.5.0
**마지막 업데이트**: 2026-06-13
**작성 기준 코드**: api/ (4 파일), core/ (6 파일), graphs/ (10 파일), harness/ (3 파일), tests/ (8 파일)
