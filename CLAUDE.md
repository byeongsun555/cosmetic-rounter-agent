# Cosmetic Multi-Agent — Claude Code 지시사항

---

## 행동 지침 (LLM 코딩 실수 방지)

LLM의 일반적인 코딩 실수를 줄이기 위한 행동 지침이다. 프로젝트별 지침이 있을 경우 본 가이드라인과 병합하여 사용한다.

**트레이드오프**: 본 지침은 속도보다 신중함에 우선순위를 둔다. 사소한 작업은 상황에 맞게 판단한다.

### 1. 구현 전 사고 (Think Before Coding)
가정하지 않는다. 모호함을 숨기지 않는다. 트레이드오프를 명확히 밝힌다.

구현을 시작하기 전 다음을 준수한다:

- 자신의 가정을 명시적으로 기술한다. 불확실한 경우 질문한다.
- 해석의 여지가 여러 가지라면 임의로 선택하지 말고 대안들을 제시한다.
- 더 간단한 접근 방식이 있다면 제안한다. 정당한 사유가 있다면 사용자의 요청에 반대 의견을 제시한다.
- 불분명한 부분이 있다면 작업을 중단한다. 혼란스러운 부분을 구체적으로 언급하며 질문한다.

### 2. 단순성 우선 (Simplicity First)
- 문제를 해결하는 최소한의 코드만 작성한다. 추측에 기반한 코드는 배제한다.
- 요청되지 않은 기능은 추가하지 않는다.
- 일회성 코드를 위해 추상화 계층을 만들지 않는다.
- 요청되지 않은 유연성이나 설정 가능성을 고려하지 않는다.
- 발생 불가능한 시나리오에 대한 예외 처리를 하지 않는다.
- 200줄의 코드를 50줄로 줄일 수 있다면 코드를 다시 작성한다.
- "시니어 엔지니어가 보기에 이 코드가 지나치게 복잡한가?"라고 자문한다. 그렇다면 단순화한다.

### 3. 정밀한 수정 (Surgical Changes)
필요한 부분만 수정한다. 본인이 만든 코드의 뒷정리만 수행한다.

기존 코드를 편집할 때 다음을 준수한다:

- 인접한 코드, 주석, 포맷을 임의로 개선하지 않는다.
- 망가지지 않은 부분을 리팩토링하지 않는다.
- 본인의 스타일과 다르더라도 기존 스타일을 따른다.
- 작업과 무관한 데드 코드를 발견하면 보고하되 직접 삭제하지 않는다.

수정으로 인해 사용되지 않게 된 요소가 발생할 경우:

- 본인의 수정으로 인해 불필요해진 임포트, 변수, 함수는 제거한다.
- 기존에 존재하던 데드 코드는 요청이 없는 한 그대로 둔다.
- 테스트 기준: 변경된 모든 라인은 사용자의 요청사항과 직접적으로 연결되어야 한다.

### 4. 목표 중심 실행 (Goal-Driven Execution)
성공 기준을 정의한다. 검증될 때까지 반복한다.

작업을 검증 가능한 목표로 변환한다:

- "유효성 검사 추가" → "잘못된 입력에 대한 테스트 작성 후 통과 확인"
- "버그 수정" → "버그를 재현하는 테스트 작성 후 통과 확인"
- "X 리팩토링" → "리팩토링 전후의 테스트 통과 확인"

다단계 작업의 경우 간략한 계획을 수립한다:

1. [단계] → 검증: [확인 사항]
2. [단계] → 검증: [확인 사항]
3. [단계] → 검증: [확인 사항]

성공 기준이 명확해야 독립적인 작업이 가능하다. "작동하게 만들기"와 같은 모호한 기준은 불필요한 재질의를 야기한다.

**지침 작동 확인**: Diff 내 불필요한 변경 감소, 복잡성으로 인한 재작성 빈도 감소, 구현 전 질문을 통한 명확한 의사결정 증대.

---

## 커뮤니케이션 원칙
- 모든 결정에 논리적 근거를 제시 — "대충", "그냥" 설명 금지
- **변경사항 발생 시 자동으로 `docs/` 관련 md 파일 업데이트** (사용자 요청 없이도)
  - `README.md`는 최소한의 링크만 (간결함 유지)
  - 상세 내용은 `docs/` 폴더 해당 파일에 작성
- 테스트/빌드 명령은 직접 실행하지 않고 사용자에게 전달

---

## 프로젝트 구조

```
cosmetic-multi-agent/
├── api/                  # FastAPI 백엔드
│   ├── main.py           # 앱 진입점, CORS, Lifespan
│   ├── routers/          # agent_chat.py, admin.py
│   ├── services/         # graph_agent_service.py (싱글톤)
│   ├── tasks.py          # Celery 태스크 (VLM 비동기)
│   └── celery_app.py     # Celery 설정 + VLM 생명주기
├── graphs/               # LangGraph 멀티 에이전트
│   ├── agents/           # supervisor, skin_analysis, recommendation, ...
│   ├── prompts/          # Langfuse 클라이언트 + 폴백 프롬프트
│   ├── llm_factory.py    # LLM 백엔드 전환 (Ollama / 기타)
│   ├── config.py         # GRAPH_CONFIG (환경변수 → 설정)
│   └── state.py          # AgentState TypedDict
├── core/                 # 도메인 로직
│   ├── graph_rag_recommender.py  # JSON 기반 추천 엔진
│   ├── vlm_analyzer.py           # VLM 출력 파싱
│   ├── skin_condition_translator.py  # EN→KO 조건 번역
│   └── base_recommender.py       # JSONRecommender / Neo4jRecommender
├── harness/              # 관찰성·가드레일·일관성 검증 (3-Pillar)
│   ├── context/          # observability.py (@track 데코레이터)
│   └── constraints/      # guardrails.py (에이전트별 Guardrails)
├── data/                 # graph_rag_unified_cleaned.json
├── frontend/             # React + TypeScript + Vite + Shadcn/ui
├── docs/                 # 문서 (BACKEND, AGENTS, MODELS, HARNESS ...)
├── scripts/              # 데이터 수집·그래프 빌드 유틸
├── tests/                # pytest 단위/통합 테스트
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

---

## 주요 패턴 & 주의사항

### 백엔드
- **싱글톤 이중 검사 잠금**: `_get_llm()`, `_get_recommender()` 등 무거운 객체는 `threading.Lock()` + double-checked locking 필수
- **RLock vs Lock**: `_sessions` dict처럼 같은 스레드에서 재진입 가능한 경우 `threading.RLock()` 사용
- **Celery retry + finally**: `self.retry()` 는 `Retry` 예외를 발생시켜 `finally`가 즉시 실행됨 → `_will_retry` 플래그로 이미지 삭제 타이밍 제어
- **CORS**: `allow_origins=["*"]` + `allow_credentials=True` 조합은 브라우저가 차단 → `"*" not in _cors_origins` 로 credentials 비활성화 판단

### 프론트엔드
- **Shadcn v4** (`@base-ui/react` 기반): `asChild` prop 없음 → `render` prop 사용
- **Select `onValueChange`** 시그니처: `(value: string | null, eventDetails) => void`
- Node.js v20 필수 — nvm으로 설치됨
  ```bash
  export NVM_DIR="$HOME/.nvm" && [ -s "$NVM_DIR/nvm.sh" ] && . "$NVM_DIR/nvm.sh" && nvm use 20
  ```
- 세션은 `localStorage` 저장 (백엔드에 DB 없음)

### Graph RAG
- **카테고리 필터**: Hard filter 방식 — `preferred_category`가 있으면 해당 카테고리 제품만 추천 (soft penalty 없음)
- **`key_ingredients`**: 매칭 성분 우선 + 제품 고유 성분으로 최대 5개 보완 (`CONTAINS_INGREDIENT` 엣지 직접 조회)
- **가격 필터**: 미구현 (Graph RAG에 가격 데이터 없음)

---

## 모델 구성

| 역할 | 모델 | 백엔드 | GPU |
|------|------|--------|-----|
| LLM (텍스트) | Gemma 4:26b MoE | Ollama (port 11113) | GPU 4 전용 (~26GB) |
| VLM (이미지) | Qwen3-VL 32B LoRA 병합 | **SGLang tp=2** (port 30010) | GPU 6,7 전용 (~73GB×2) |

- LLM Factory: `graphs/llm_factory.py` — `LLM_BACKEND` 환경변수로 전환 (`ollama`/`vllm`/`gemma4`)
- VLM Factory: `core/vlm_http_client.py` — `VLM_BACKEND=sglang` (HTTP) / `local` (transformers 폴백)
- VLM 병합 모델 경로: `/mnt/volume3/cosmetic-agent/models/qwen3_vl_merged` (62.1GB safetensors)
- LoRA 병합 스크립트: `scripts/merge_vlm_lora.py` (1회 실행, ~3분)
- **peft 병합 시 버전 주의**: merge 스크립트는 `peft==0.14.0` 필요 — 0.15.0+는 `float8_e8m0fnu` 참조로 실패

---

## Docker 구성

```bash
# 전체 실행 (Ollama LLM + SGLang VLM 포함, 2026-06-13부터 vlm-sglang 기본 포함)
docker compose up -d        # SGLang 모델 로딩 ~2-3분

# 전체 종료 (SGLang 포함)
docker compose down

# 서비스별 재시작
docker compose restart api
docker compose restart vlm-sglang   # SGLang만 재시작
```

| 서비스 | 역할 | 포트 |
|--------|------|------|
| `api` | FastAPI (GPU 불필요) | 8014 |
| `celery-worker` | 이미지 큐 관리 (SGLang에 HTTP 위임, GPU 불필요) | — |
| `vlm-sglang` | Qwen3-VL 32B 추론 tp=2 (GPU 6,7, compose 기본 서비스) | 30010 |
| `ollama` | Gemma 4:26b LLM | 11113 |
| `redis` | Celery 브로커/결과 | 6380 |
| `ui` | React SPA (nginx) | 8502 |
| `langfuse` | 트레이싱 대시보드 | 3001 |

**VLM 관련 환경변수** (`.env`):
```
VLM_BACKEND=sglang                          # sglang(기본) 또는 local(transformers 폴백)
VLM_SGLang_HOST=http://cosmetic-vlm-sglang:30000
VLM_SGLang_MODEL=qwen3-vl-skin
```

- **Dockerfile 패키지 방식**: `requirements.txt` 미사용, 레이어별 `pip install` — 새 패키지는 Dockerfile에 직접 추가 후 `==` 버전 고정 필수

---

## 문서 구조

| 변경 내용 | 업데이트 파일 |
|-----------|-------------|
| 백엔드 로직 | `docs/BACKEND.md` |
| 에이전트 구조 | `docs/AGENTS.md` |
| 모델 설정 | `docs/MODELS.md` |
| 성능 최적화 | `docs/design-docs/performance-optimization.md` |
| 프론트엔드 | `docs/FRONTEND.md` |
| Harness (관찰성·가드레일) | `docs/HARNESS.md` |
| Langfuse 트레이싱 | `docs/LANGFUSE.md` |

---

## API 엔드포인트

| 엔드포인트 | 메서드 | 용도 |
|-----------|--------|------|
| `/api/v1/agent/chat` | POST | 텍스트 채팅 |
| `/api/v1/agent/chat/image` | POST | 이미지 업로드 → Celery 제출 (SGLang HTTP로 위임) |
| `/api/v1/agent/tasks/{id}` | GET | 이미지 분석 결과 폴링 (SGLang 완료 후 ~10초) |
| `/api/v1/agent/session/{id}` | DELETE | 세션 초기화 |
| `/api/v1/admin/ingest/manual` | POST | 제품 수동 적재 |
| `/api/v1/admin/graph/stats` | GET | 그래프 통계 |
| `/health` | GET | 헬스체크 |
