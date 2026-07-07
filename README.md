# AI 피부 분석 & 화장품 추천 멀티 에이전트 시스템

LangGraph 기반 멀티 에이전트 아키텍처로 피부 이미지 분석, 맞춤형 화장품 추천, 상담, 제품 비교, 화장품 성분 분석을 수행하는 AI 시스템입니다.

---

## 최근 업데이트

### 2026-03-31
- 🔍 **[크롤링 시스템 개선](docs/CRAWLING_GUIDE.md)** - Graph RAG 적재 품질 향상
  - `ingredients` (성분) 필수 검증 추가
  - `skin_type`, `features` 중 최소 1개 필수 조건 추가
  - 검증 통과율: 72% → 52% (퀄리티 우선)

### 2026-04-07
- 🚀 **[Gemma 4 LLM 전환 완료](docs/MODELS.md)** - Ollama 통해 Gemma 4:26b 사용 중
  - LLM/VLM 분리: Gemma 4 (텍스트) + Qwen3-VL (이미지)
  - transformers 제약 우회 (Ollama 자체 지원)
  - 내부 Docker Compose로 통합 관리

### 2026-04-02
- ✅ **[성능 최적화 완료](docs/design-docs/performance-optimization.md#구현-상태)** - 응답 시간 평균 40-60% 단축 (2.5초 → 1.3초)
  - Graph RAG 엣지 인덱싱: O(976) → O(1) 조회 (99.9% 개선)
  - Supervisor Fast Path 확대: LLM 호출 30% 감소
  - Planning LLM 캐싱: 반복 질문 97% 속도 향상
- 🎨 **[프론트엔드 UI 개선](docs/FRONTEND.md#changelog)** - 로딩 UX 개선 및 타입 안정성 강화

---

## 빠른 시작

### 실행

```bash
# 전체 서비스 시작 (Ollama 모델 자동 다운로드)
./START_SERVICES.sh

# 또는 수동 시작
docker compose up --build -d
docker logs -f cosmetic-multi-agent-api
```

### 접속

| 서비스 | URL | 설명 |
|--------|-----|------|
| React UI | `http://host:8502` | 프론트엔드 |
| FastAPI | `http://host:8014` | 백엔드 API |
| Ollama | `http://host:11113` | LLM 서버 (내부) |
| API Docs | `http://host:8014/docs` | Swagger UI |

---

## 아키텍처 개요

```
사용자 (Browser) → React UI (Nginx:8502) → FastAPI (8014)
                                              ↓
                                    LangGraph Supervisor
                                    (Planning + ReAct)
                                              ↓
          ┌──────────┬──────────┬──────────┬──────────┬──────────┐
          ↓          ↓          ↓          ↓          ↓          ↓
    Skin Analysis  Recommendation  Consultation  Comparison  Product Analysis  General
    (VLM 피부분석)  (Graph RAG)    (상담)        (비교)      (VLM 성분추출)    (LLM)
```

**📚 상세 문서**: [AGENTS.md](AGENTS.md) | [ARCHITECTURE.md](ARCHITECTURE.md)

---

## 핵심 기능

| 기능 | 설명 | 문서 |
|------|------|------|
| **피부 분석** | VLM 기반 이미지 분석 (주름, 모공, 여드름 등) | [AGENTS.md](AGENTS.md#skin-analysis) |
| **맞춤 추천** | Graph RAG 성분-효과-제품 지식 그래프 기반 추천 | [AGENTS.md](AGENTS.md#recommendation) |
| **성분 분석** | 화장품 사진 → VLM 성분 추출 → 지식그래프 매칭 | [AGENTS.md](AGENTS.md#product-analysis) |
| **제품 비교** | 2~3개 제품 성분/효능 비교 분석 | [AGENTS.md](AGENTS.md#comparison) |
| **피부 상담** | 다회차 대화형 상담 → 자동 추천 연결 | [AGENTS.md](AGENTS.md#consultation) |
| **SSE 스트리밍** | 노드별 진행 상황 실시간 표시 | [docs/FRONTEND.md](docs/FRONTEND.md) |
| **Admin API** | 제품 수동/VLM 자동 적재, 그래프 리로드 | [docs/BACKEND.md](docs/BACKEND.md) |
| **Harness Engineering** | 관찰성, 가드레일, 일관성 검증 (OpenAI 패턴) | [docs/HARNESS.md](docs/HARNESS.md) |

---

## 기술 스택

| 구분 | 기술 |
|------|------|
| **멀티 에이전트** | LangGraph (Supervisor + Planning + ReAct) |
| **LLM (텍스트)** | Gemma 4:26b MoE (Ollama 통해) |
| **VLM (피부 분석)** | Qwen3-VL 30B (LoRA 파인튜닝) |
| **추천 엔진** | Graph RAG (성분-효과-제품 지식 그래프) |
| **백엔드** | FastAPI + Uvicorn (GPU, SSE 스트리밍) |
| **프론트엔드** | React 19 + TypeScript + Vite + Shadcn/ui |
| **컨테이너** | Docker Compose (API + Ollama + UI) |

---

## 프로젝트 구조

```
cosmetic-multi-agent/
├── api/                    # FastAPI 백엔드
│   ├── main.py             # 앱 초기화, CORS, VLM 사전 로딩
│   ├── routers/            # 채팅, Admin 엔드포인트
│   └── services/           # 그래프 실행 + 세션 관리
├── graphs/                 # LangGraph 멀티 에이전트
│   ├── graph.py            # 그래프 빌더 + 라우팅
│   ├── state.py            # AgentState 스키마
│   ├── agents/             # 6개 에이전트 (supervisor, skin, reco, ...)
│   └── prompts/            # 프롬프트 템플릿
├── core/                   # AI/ML 핵심 모듈
│   ├── vlm_analyzer.py     # Qwen VLM 피부 분석
│   ├── graph_rag_recommender.py  # 지식 그래프 추천 엔진
│   └── graph_mutator.py    # 그래프 변경 (제품/성분 추가)
├── frontend/               # React 프론트엔드
│   ├── src/pages/chat-page.tsx
│   ├── src/components/     # 채팅, 분석, 추천 UI
│   └── src/hooks/use-chat.ts  # 채팅 상태 관리
├── data/
│   ├── graph_rag_unified_cleaned.json  # 지식 그래프 (112성분, 199제품)
│   └── naver_products/     # 네이버 크롤링 데이터
├── scripts/                # 데이터 수집 & 통합
│   ├── crawl_naver_products.py  # 네이버 쇼핑 크롤러 + 리뷰
│   ├── process_product_images_fast.py  # OCR + 오타 교정
│   └── integrate_to_graph_rag.py  # Graph RAG 통합
├── docs/                   # 📚 상세 문서
│   ├── AGENTS.md           # 에이전트 상세
│   ├── FRONTEND.md         # 프론트엔드 구현
│   ├── BACKEND.md          # 백엔드 API
│   ├── CRAWLING_GUIDE.md   # 크롤링 가이드
│   └── design-docs/        # 설계 문서
├── harness/                # AI 에이전트 작동 환경 (Harness Engineering)
├── tests/                  # pytest 단위 테스트
└── docker-compose.yml
```

---

## 주요 API 엔드포인트

| Method | Endpoint | 설명 |
|--------|----------|------|
| `POST` | `/api/v1/agent/chat` | 텍스트 채팅 |
| `POST` | `/api/v1/agent/chat/stream` | 스트리밍 채팅 (SSE) |
| `POST` | `/api/v1/agent/chat/image` | 이미지 + 텍스트 |
| `DELETE` | `/api/v1/agent/session/{id}` | 세션 초기화 |
| `POST` | `/api/v1/admin/ingest/manual` | 제품 수동 적재 (Admin) |
| `POST` | `/api/v1/admin/ingest/images` | VLM 자동 적재 (Admin) |
| `POST` | `/api/v1/admin/graph/reload` | 그래프 리로드 (Admin) |

**📚 상세**: [Swagger UI](http://localhost:8014/docs) | [docs/BACKEND.md](docs/BACKEND.md)

---

## 데이터

### 지식 그래프 (`graph_rag_unified_cleaned.json`)

| 노드 타입 | 개수 | 설명 |
|-----------|------|------|
| 성분 (Ingredients) | 112 | 나이아신아마이드, 레티놀 등 + 네이버 쇼핑 신규 37개 |
| 효과 (Effects) | 17 | 미백, 보습, 항산화 등 |
| 제품 (Products) | 199 | 리뷰 기반 75개 + 네이버 쇼핑 OCR 124개 |
| 피부 상태 (Conditions) | 12 | 여드름, 주름, 모공, 색소침착 등 |
| 엣지 (Relations) | 1,247 | 성분→효과, 제품→성분 등 |

**v2.1 업데이트** (2026-04-02): 네이버 쇼핑 OCR 통합 → 124개 제품, 37개 성분, 271개 엣지 추가

### 데이터 수집 파이프라인

| 스크립트 | 용도 | 특징 |
|---------|------|------|
| `crawl_naver_products.py` | 네이버 쇼핑 API + 스마트스토어 크롤링 | ✅ 제품 정보 + 리뷰, 로봇 감지 우회 ([가이드](docs/CRAWLING_GUIDE.md)) |
| `process_product_images_fast.py` | OCR + 규칙 기반 처리 | ✅ 60개 오타 패턴 교정 |
| `integrate_to_graph_rag.py` | Graph RAG 통합 | 성분 매칭 + 자동 생성 |

---

## 테스트

```bash
# 단위 테스트 (GPU 불필요)
pytest tests/ -v

# 커버리지 포함
pytest tests/ --cov=core --cov=api
```

| 테스트 모듈 | 대상 | 테스트 수 |
|------------|------|----------|
| `test_graph_index.py` | GraphIndex 로딩/쿼리 | 9 |
| `test_recommender.py` | 추천 엔진 | 6 |
| `test_graph_mutator.py` | 그래프 변경 | 10 |
| `test_admin_vlm_extractor.py` | VLM 파싱 | 7 |
| `test_product_analysis.py` | 성분 분석 | 8 |

---

## 환경 변수

### 백엔드 (`.env`)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `LLM_BACKEND` | `ollama` | LLM 백엔드 선택 (`ollama` 또는 `gemma4`) |
| `OLLAMA_HOST` | `http://ollama_bs1004:11434` | Ollama 서버 주소 |
| `OLLAMA_MODEL` | `qwen3-vl:30b-a3b` | Ollama LLM 모델명 |
| `GEMMA4_MODEL_PATH` | `/mnt/volume3/cosmetic-agent/models/gemma4-26b` | Gemma 모델 경로 (transformers 지원 후 사용) |
| `VLM_MODEL_PATH` | `/models/qwen3_vl_skin_finetune_v10.2` | VLM 모델 경로 (피부 분석 전용) |
| `ADMIN_API_KEY` | *(미설정 시 비활성화)* | Admin API 인증 키 |
| `SESSION_TTL_MINUTES` | `60` | 세션 만료 시간 |

### 프론트엔드 (`frontend/.env`)

| 변수 | 기본값 | 설명 |
|------|--------|------|
| `VITE_API_URL` | `` (빈 문자열) | API 베이스 URL |
| `VITE_ENABLE_STREAMING` | `true` | SSE 스트리밍 활성화 |

---

## 📚 문서

| 문서 | 설명 |
|------|------|
| [AGENTS.md](AGENTS.md) | 에이전트 상세 (Supervisor, Planning, ReAct) |
| [ARCHITECTURE.md](ARCHITECTURE.md) | 시스템 아키텍처 |
| [docs/FRONTEND.md](docs/FRONTEND.md) | 프론트엔드 구현 (React, Shadcn/ui, SSE) |
| [docs/BACKEND.md](docs/BACKEND.md) | 백엔드 API (FastAPI, VLM, Admin) |
| [docs/LANGSMITH.md](docs/LANGSMITH.md) | LangSmith 모니터링 (Trace, 성능 분석, 에러 추적) |
| [docs/CRAWLING_GUIDE.md](docs/CRAWLING_GUIDE.md) | 네이버 쇼핑 크롤링 가이드 |
| [docs/design-docs/performance-optimization.md](docs/design-docs/performance-optimization.md) | 성능 최적화 전략 |
| [harness/README.md](harness/README.md) | Harness Engineering (관찰성, 가드레일) |

---

## 🔧 Harness: AI 에이전트 작동 환경

**OpenAI Harness Engineering** 방식 적용 - AI 에이전트의 신뢰성과 안전성 확보

| 요소 | 역할 | 상태 |
|------|------|------|
| **문맥 엔지니어링** | 에이전트 호출 추적, 메트릭 수집 | ✅ 7개 노드 통합 |
| **아키텍처 제약** | 추천 검증, 가드레일 | ⚠️ 구현됨 |
| **엔트로피 관리** | 문서-코드 일치성 검증 | ✅ CLI 사용 가능 |

**📚 상세**: [harness/README.md](harness/README.md)

---

## 라이선스

MIT License

---

**개발**: Claude + Human Collaboration | **최종 업데이트**: 2026-03-31
