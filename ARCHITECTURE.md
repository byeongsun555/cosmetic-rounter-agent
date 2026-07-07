# 시스템 아키텍처

> **최종 업데이트**: 2026-03-31
> **버전**: 2.0.0
> **문서 기반**: 실제 코드 분석 (api/, core/, graphs/, frontend/)

---

## 개요

**화장품 추천 멀티 에이전트 시스템** - AI 기반 피부 분석, 맞춤 제품 추천, 성분 분석을 제공하는 LangGraph 멀티 에이전트 플랫폼

### 핵심 기능
1. **피부 분석** (Qwen2/Qwen3-VL): 이미지 기반 피부 상태 진단 (여드름, 주름, 색소침착 등)
2. **제품 추천** (Graph RAG): 지식 그래프 기반 맞춤 화장품 추천 (199개 제품, 112개 성분)
3. **성분 분석**: 제품 라벨에서 성분 추출 + 시너지/충돌 감지
4. **제품 비교**: 2-3개 제품 비교 분석 (효능, 적합도, 가격)
5. **피부 상담**: 멀티턴 대화로 피부 정보 수집

---

## 기술 스택

### Backend
| 항목 | 기술 | 버전 | 용도 |
|------|------|------|------|
| **Framework** | FastAPI | 0.115+ | REST API + SSE 스트리밍 |
| **Orchestrator** | LangGraph | 0.2+ | 멀티 에이전트 워크플로우 |
| **LLM** | Ollama | - | Planning, 상담, 비교 (qwen3-vl:30b-a3b) |
| **VLM** | Qwen2/Qwen3-VL | 7B/30B | 피부 이미지 분석 (LoRA 파인튜닝) |
| **Knowledge Base** | Graph RAG | - | JSON 지식 그래프 (421KB, 1,247 엣지) |
| **Python** | CPython | 3.10+ | 런타임 |

### Frontend
| 항목 | 기술 | 버전 | 용도 |
|------|------|------|------|
| **Framework** | React | 19.0.0 | UI 라이브러리 |
| **Language** | TypeScript | 5.7.2 | 타입 안전성 |
| **Build Tool** | Vite | 6.0.3 | 빌드 + HMR |
| **UI Library** | Shadcn/ui v4 | @base-ui/react 0.0.46 | 컴포넌트 (Radix 대신 Base UI) |
| **Styling** | TailwindCSS | 4.1.0 | CSS 프레임워크 |
| **State** | React hooks | - | useState, useEffect, useRef |
| **Storage** | localStorage | - | 세션 영속성 |
| **HTTP** | Fetch API | - | SSE 스트리밍 (ReadableStream) |

### Infrastructure
| 항목 | 기술 | 설정 | 용도 |
|------|------|------|------|
| **Container** | Docker Compose | v2+ | 서비스 오케스트레이션 |
| **Web Server** | Nginx | alpine | React SPA + API 프록시 |
| **GPU** | NVIDIA | runtime | VLM 추론 가속 |
| **Network** | Docker Bridge | bs1004_custom_network | Ollama 외부 연결 |
| **Port** | Backend | 8014 (Host) / 8000 (Container) | API 서버 |
| **Port** | Frontend | 80 (Nginx) | 웹 UI |

## 시스템 구조

### 레이어드 아키텍처

```
┌────────────────────────────────────────────────────────────────────┐
│                       Presentation Layer                           │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  Frontend (React 19 + TypeScript + Vite + Shadcn v4)    │     │
│  │  • 41개 TypeScript 인터페이스                             │     │
│  │  • SSE 스트리밍 (ReadableStream + AbortController)        │     │
│  │  • localStorage 세션 (SESSION_KEY_PREFIX)                │     │
│  │  • 3개 API 메서드 (chat, image, stream)                  │     │
│  └──────────────────────────────────────────────────────────┘     │
└────────────────────────┬───────────────────────────────────────────┘
                         │ HTTP/SSE (/api/v1/agent/*)
┌────────────────────────▼───────────────────────────────────────────┐
│                          API Layer                                 │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  Nginx (포트 80)                                          │     │
│  │  • React SPA 정적 서빙                                     │     │
│  │  • /api/* → FastAPI 프록시 (api:8000)                     │     │
│  └──────────────────────┬───────────────────────────────────┘     │
│                         │                                          │
│  ┌──────────────────────▼───────────────────────────────────┐     │
│  │  FastAPI (포트 8000 → 호스트 8014)                        │     │
│  │  • Lifespan: VLM 사전 로딩 + 세션 정리 (5분 주기)          │     │
│  │  • CORS: 환경변수 CORS_ORIGINS                            │     │
│  │  • Routers: agent_chat, admin                            │     │
│  └──────────────────────┬───────────────────────────────────┘     │
│                         │                                          │
│  ┌──────────────────────▼───────────────────────────────────┐     │
│  │  GraphAgentService (싱글톤)                               │     │
│  │  • 세션 관리 (메모리, TTL=60분, 최대 1000개)                │     │
│  │  • process_message() - 동기 실행                          │     │
│  │  • process_message_stream() - SSE 스트리밍                │     │
│  │  • _build_initial_state() - AgentState 구성              │     │
│  │  • _save_session_meta() - vlm_input, recommendations 저장│     │
│  └──────────────────────┬───────────────────────────────────┘     │
└────────────────────────┬───────────────────────────────────────────┘
                         │
┌────────────────────────▼───────────────────────────────────────────┐
│                       Orchestration Layer                          │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  LangGraph StateGraph (7개 노드)                          │     │
│  │  ┌────────────────────────────────────────────────┐      │     │
│  │  │  Supervisor (Planning + ReAct)                 │      │     │
│  │  │  • Fast Path (이미지/상담/키워드)               │      │     │
│  │  │  • Planning LLM (Reason-Observe-Correct)       │      │     │
│  │  │  • SupervisorGuardrails (전제조건 검증)        │      │     │
│  │  └─────┬──────────────────────────────────────────┘      │     │
│  │        │                                                  │     │
│  │        ├─→ skin_analysis (VLM 피부 분석)                 │     │
│  │        │   • GPU 락 (threading.Lock, 120초 타임아웃)     │     │
│  │        │   • 폴백: VLM 실패 → consultation               │     │
│  │        │                                                  │     │
│  │        ├─→ consultation (상담)                            │     │
│  │        │   • 멀티턴 대화 + 정보 추출 (LLM)                │     │
│  │        │   • consultation_complete → recommendation      │     │
│  │        │                                                  │     │
│  │        ├─→ recommendation (추천)                          │     │
│  │        │   • RecommendationGuardrails (결과 검증)        │     │
│  │        │   • 교차 제품 경고/시너지                         │     │
│  │        │                                                  │     │
│  │        ├─→ comparison (제품 비교)                         │     │
│  │        │   • fuzzy matching (제품 검색)                   │     │
│  │        │   • LLM 비교 분석 생성                           │     │
│  │        │                                                  │     │
│  │        ├─→ product_analysis (성분 분석)                   │     │
│  │        │   • VLM 성분 추출 + Graph RAG 매칭             │     │
│  │        │   • 시너지/충돌 감지                             │     │
│  │        │                                                  │     │
│  │        └─→ synthesize (최종 응답 합성)                    │     │
│  │            • 에이전트 결과 → 사용자 친화적 응답            │     │
│  └──────────────────────┬───────────────────────────────────┘     │
└────────────────────────┬───────────────────────────────────────────┘
                         │
┌────────────────────────▼───────────────────────────────────────────┐
│                         Core Layer                                 │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  VLMSkinAnalyzer (core/vlm_analyzer.py)                  │     │
│  │  • Qwen2/Qwen3-VL 자동 감지 (base_model_name_or_path)   │     │
│  │  • LoRA 어댑터 적용 (PeftModel)                           │     │
│  │  • analyze_skin() → {conditions, severity, ...}          │     │
│  │  • _parse_response() → 정규식 파싱                        │     │
│  └──────────────────────┬───────────────────────────────────┘     │
│                         │                                          │
│  ┌──────────────────────▼───────────────────────────────────┐     │
│  │  SkinConditionTranslator (core/skin_condition_translator.py)│  │
│  │  • translate_vlm_output() → 영어 → 한국어                 │     │
│  │  • CONDITION_EN_TO_KO (101개 매핑)                        │     │
│  │  • infer_skin_type_from_conditions()                     │     │
│  └──────────────────────┬───────────────────────────────────┘     │
│                         │                                          │
│  ┌──────────────────────▼───────────────────────────────────┐     │
│  │  GraphRAGRecommender (core/graph_rag_recommender.py)     │     │
│  │  • GraphIndex (JSON 로딩 + 인덱싱)                        │     │
│  │    - node_by_id, eff_by_name, ing_by_name, edge_props   │     │
│  │    - O(1) 엣지 조회 (2-4ms, 기존 2-4초)                  │     │
│  │  • Recommender.recommend()                               │     │
│  │    - Step 1: 조건 → 효능 매핑                             │     │
│  │    - Step 2: 효능 → 성분 탐색                             │     │
│  │    - Step 3: 피부타입 필터링                              │     │
│  │    - Step 4: 민감도 처리                                  │     │
│  │    - Step 5: 성분 → 제품 탐색                             │     │
│  │    - Step 6: 제품 효능 보너스                             │     │
│  └──────────────────────┬───────────────────────────────────┘     │
│                         │                                          │
│  ┌──────────────────────▼───────────────────────────────────┐     │
│  │  BaseRecommender (core/base_recommender.py)              │     │
│  │  • JSONRecommender (현재 기본값)                          │     │
│  │  • Neo4jRecommender (선택적, Cypher 쿼리)                 │     │
│  │  • create_recommender(backend="json")                    │     │
│  └──────────────────────────────────────────────────────────┘     │
└────────────────────────────────────────────────────────────────────┘
                         │
┌────────────────────────▼───────────────────────────────────────────┐
│                    External Services                               │
│  ┌─────────────────┐         ┌─────────────────┐                  │
│  │  Ollama LLM     │         │  Graph RAG      │                  │
│  │  (외부 서비스)   │         │  (로컬 JSON)     │                  │
│  │  • qwen3-vl:30b │         │  • 1,247 엣지   │                  │
│  │  • Planning     │         │  • 199 제품     │                  │
│  │  • 상담, 비교   │         │  • 112 성분     │                  │
│  │  • 합성         │         │  • 421KB        │                  │
│  └─────────────────┘         └─────────────────┘                  │
└────────────────────────────────────────────────────────────────────┘
```

### Harness Engineering (OpenAI 방식)

```
┌────────────────────────────────────────────────────────────────────┐
│  Harness Layer (harness/)                                          │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  1. 관찰성 (context/observability.py)                     │     │
│  │     • @get_observer().track("agent_name")                │     │
│  │     • 메트릭: calls, avg_duration_ms, errors, error_rate │     │
│  │     • 7개 노드 통합 완료                                   │     │
│  └──────────────────────────────────────────────────────────┘     │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  2. 가드레일 (constraints/guardrails.py)                  │     │
│  │     • SupervisorGuardrails: 라우팅 전제조건              │     │
│  │       - image_required, data_required                    │     │
│  │     • RecommendationGuardrails: 추천 검증                │     │
│  │       - 피부타입 부적합, 금지 성분, 낮은 품질             │     │
│  │     • 2개 에이전트 통합 완료                               │     │
│  └──────────────────────────────────────────────────────────┘     │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  3. 일관성 (entropy/consistency_checker.py)               │     │
│  │     • python -m harness.entropy.consistency_checker      │     │
│  │     • 에이전트 존재성, AgentState 일관성 검증             │     │
│  │     • CLI 도구 사용 가능                                   │     │
│  └──────────────────────────────────────────────────────────┘     │
└────────────────────────────────────────────────────────────────────┘
```

## 데이터 흐름

### 전체 흐름도 (AgentState 중심)

```
┌────────────────────────────────────────────────────────────────────┐
│  AgentState (TypedDict, 61개 필드)                                  │
│  ┌──────────────────────────────────────────────────────────┐     │
│  │  대화: messages (add_messages reducer)                   │     │
│  │  입력: image_path, user_skin_type, user_concerns, ...   │     │
│  │  라우팅: next_agent, current_agent, plan_reasoning      │     │
│  │  피부분석: vlm_raw, skin_analysis, vlm_input             │     │
│  │  추천: recommendations, ingredient_knowledge, ...        │     │
│  │  상담: consultation_complete, derived_conditions, ...    │     │
│  │  비교: comparison_result                                 │     │
│  │  성분분석: product_analysis                              │     │
│  │  최종: final_response, error                             │     │
│  └──────────────────────────────────────────────────────────┘     │
└────────────────────────────────────────────────────────────────────┘
```

### 시나리오 1: 텍스트 채팅 (스트리밍)

**사용자**: "세럼 추천해줘" (이전에 피부 분석 완료)

```
┌───────────────── Frontend ─────────────────┐
│  1. sendChatMessageStream(text, sessionId) │
│     • AbortController 생성 (취소 가능)      │
│     • fetch POST /api/v1/agent/chat/stream │
│     • ReadableStream 읽기                  │
│  ▼                                          │
│  2. SSE 이벤트 처리                          │
│     • type: "node_start" → UI 표시          │
│     • type: "token" → 스트리밍 텍스트 append│
│     • type: "node_end" → 노드 완료 표시     │
│     • type: "complete" → 최종 데이터 저장   │
└─────────────────┬───────────────────────────┘
                  │ HTTP POST (SSE)
┌─────────────────▼───────────────────────────┐
│  FastAPI: POST /api/v1/agent/chat/stream    │
│  3. GraphAgentService.process_message_stream│
│     • 세션 복원 (localStorage)               │
│     • 만료 세션 확인 (60분 TTL)              │
│     • 용량 초과 시 LRU 제거                  │
│  ▼                                           │
│  4. _build_initial_state()                  │
│     • messages: [..., HumanMessage]         │
│     • vlm_input: 세션 메타에서 복원          │
│     • consultation_complete: true           │
│  ▼                                           │
│  5. graph.astream_events(state, version="v2")│
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  LangGraph: StateGraph 실행                 │
│  6. Supervisor Node (Planning)              │
│     • Fast Path: vlm_input 있음 + "추천"    │
│     • next_agent = "recommendation"         │
│     • SSE: node_start("supervisor")         │
│     • SSE: node_end("supervisor")           │
│  ▼                                           │
│  7. Recommendation Node                     │
│     • SSE: node_start("recommendation")     │
│     • vlm_input = state["vlm_input"]        │
│     • recommender.recommend(vlm_input)      │
│     • guardrails.validate(recommendations)  │
│     • SSE: node_end("recommendation")       │
│  ▼                                           │
│  8. Synthesize Node                         │
│     • SSE: node_start("synthesize")         │
│     • LLM 호출 (추천 결과 → 사용자 응답)     │
│     • SSE: token("제품", " 추천이", ...)     │
│     • final_response = "..."                │
│     • SSE: node_end("synthesize")           │
│  ▼                                           │
│  9. SSE: complete                           │
│     • session_id, agent_used, recommendations│
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  GraphAgentService                          │
│  10. 히스토리 저장                           │
│      • history.append(AIMessage)            │
│  11. 세션 메타 저장                          │
│      • _sessions[f"{sid}_meta"] = {         │
│          "vlm_input": ...,                  │
│          "recommendations": ...,            │
│        }                                    │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  Frontend: complete 이벤트 처리              │
│  12. setMessages([...prev, assistantMsg])   │
│  13. setRecommendations(data.recommendations)│
│  14. saveSession(localStorage)              │
└─────────────────────────────────────────────┘
```

**SSE 이벤트 타입** (5가지):
```json
{"type": "node_start", "node": "supervisor"}
{"type": "token", "content": "추천"}
{"type": "node_end", "node": "recommendation"}
{"type": "complete", "session_id": "abc123", "recommendations": [...]}
{"type": "error", "message": "오류 메시지"}
```

---

### 시나리오 2: 이미지 업로드 (VLM 피부 분석)

**사용자**: 피부 이미지 업로드 + "피부 분석해주세요"

```
┌───────────────── Frontend ─────────────────┐
│  1. sendImageMessage(file, text)           │
│     • FormData 생성                         │
│       - image: File (blob)                 │
│       - message: "피부 분석해주세요"         │
│     • fetch POST /api/v1/agent/chat/image  │
└─────────────────┬───────────────────────────┘
                  │ HTTP POST (multipart/form-data)
┌─────────────────▼───────────────────────────┐
│  FastAPI: POST /api/v1/agent/chat/image     │
│  2. 이미지 검증 (validate_image_upload)      │
│     • MIME 타입: image/jpeg, png, webp      │
│     • 최대 크기: 10MB                        │
│  ▼                                           │
│  3. 이미지 저장                               │
│     • filename = f"{uuid.uuid4()}.jpg"      │
│     • save_path = UPLOAD_DIR / filename     │
│  ▼                                           │
│  4. GraphAgentService.process_message()     │
│     • state["image_path"] = str(save_path)  │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  LangGraph: StateGraph 실행                 │
│  5. Supervisor Node (Fast Path)             │
│     • state.get("image_path") 존재          │
│     • _has_product_keywords() → False       │
│     • next_agent = "skin_analysis"          │
│  ▼                                           │
│  6. Skin Analysis Node                      │
│     • _acquire_gpu(timeout=120)  # GPU 락   │
│     • vlm = _get_vlm(VLM_MODEL_PATH)        │
│     • result = vlm.analyze_skin(image_path) │
│       ┌─────────────────────────────────┐   │
│       │  VLMSkinAnalyzer                │   │
│       │  • load_model() (Qwen2/3 감지)  │   │
│       │  • processor.apply_chat_template│   │
│       │  • model.generate(max_new_tokens│   │
│       │    =2048, temperature=0.7)      │   │
│       │  • _parse_response() (정규식)   │   │
│       └─────────────────────────────────┘   │
│     • _gpu_lock.release()                   │
│  ▼                                           │
│  7. 영어 → 한국어 변환                       │
│     • translate_vlm_output(parsed)          │
│       ┌─────────────────────────────────┐   │
│       │  SkinConditionTranslator        │   │
│       │  • conditions: ["Acne"] →       │   │
│       │    ["여드름"]                     │   │
│       │  • severity: "Moderate" →       │   │
│       │    sensitivity: "보통"           │   │
│       │  • infer_skin_type() → "지성"   │   │
│       └─────────────────────────────────┘   │
│     • vlm_input = {skin_type, conditions, ..}│
│     • skin_analysis = {conditions_en, ...}   │
│  ▼                                           │
│  8. Synthesize Node                         │
│     • 분석 결과 안내 메시지 생성              │
│     • "다음 중 원하시는 서비스를 선택..."     │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  FastAPI: ChatResponse 반환                 │
│  9. {                                       │
│      "session_id": "abc123",                │
│      "response": "피부 분석이 완료...",       │
│      "agent_used": "skin_analysis",         │
│      "skin_analysis": {                     │
│        "conditions_en": ["Acne Vulgaris"],  │
│        "severity": "Moderate",              │
│        "condition_details": [...]           │
│      },                                     │
│      "vlm_input": {                         │
│        "skin_type": "지성",                  │
│        "conditions": ["여드름", "모공"],      │
│        "sensitivity": "보통"                │
│      }                                      │
│    }                                        │
└─────────────────┬───────────────────────────┘
                  │
┌─────────────────▼───────────────────────────┐
│  Frontend: 분석 결과 표시                     │
│  10. SkinAnalysisResult 컴포넌트             │
│      • conditions_en → ConditionBadge       │
│      • severity → SeverityIndicator         │
│  11. saveSession(localStorage)              │
│      • last_analysis = skin_analysis        │
│      • last_vlm_input = vlm_input           │
└─────────────────────────────────────────────┘
```

**VLM 출력 예시**:
```
**Observation:**
The patient's skin shows visible issues on the forehead and cheeks.

**Diagnosis:**
- **Acne Vulgaris** (Moderate)
- **Enlarged Pores** (Moderate)

**Severity:** Moderate

**Recommendation Basis:**
Recommended ingredients: **niacinamide, salicylic acid**.
```

---

### 시나리오 3: 제품 추천 (Graph RAG)

**사용자**: "세럼 추천해줘" (vlm_input 있음)

```
┌───────────────── Recommendation Node ─────────────────┐
│  1. vlm_input 준비                                     │
│     • state.get("vlm_input")  # 세션 메타에서 복원     │
│     • {skin_type: "지성", conditions: ["여드름", "모공"], │
│        sensitivity: "보통"}                            │
│  ▼                                                     │
│  2. Graph RAG 추천                                     │
│     • recommender = _get_recommender()                │
│     • result = recommender.recommend(vlm_input, top_k=10)│
│       ┌─────────────────────────────────────────┐     │
│       │  GraphRAGRecommender                    │     │
│       │  Step 1: 조건 → 효능 매핑                │     │
│       │    • ["여드름", "모공"] → ["여드름개선",  │     │
│       │      "항염", "피지조절", "모공축소"]      │     │
│       │  Step 2: 효능 → 성분 탐색                │     │
│       │    • idx.eff_by_name["여드름개선"]       │     │
│       │    • neighbors_in(eff_id, "HAS_EFFECT")  │     │
│       │    • ing_score[ing_id] += 1.0            │     │
│       │  Step 3: 피부타입 필터링                 │     │
│       │    • NOT_RECOMMENDED_FOR("지성") → -10.0│     │
│       │    • RECOMMENDED_FOR("지성") → +0.5      │     │
│       │  Step 4: 민감도 처리 (높음이면)          │     │
│       │    • SKIN_TYPE_CAUTIONS["지성"] → -2.0  │     │
│       │  Step 5: 성분 → 제품 탐색                │     │
│       │    • neighbors_in(ing_id, "CONTAINS_    │     │
│       │      INGREDIENT") → prod_score += ...   │     │
│       │  Step 6: 제품 직접 효능 보너스            │     │
│       │    • PRODUCT_HAS_EFFECT → +0.5          │     │
│       │  ▼                                       │     │
│       │  Top 10 제품 정렬                         │     │
│       │  [                                       │     │
│       │    {rank: 1, product: "닥터지 레드...",  │     │
│       │     score: 8.5, brand: "닥터지",         │     │
│       │     key_ingredients: ["나이아신아마이드"],│     │
│       │     matched_effects: ["여드름개선", ...],│     │
│       │     reason: "핵심 성분 ... 포함. ...",   │     │
│       │     cautions: ["건성 피부 주의"]},       │     │
│       │    ...                                   │     │
│       │  ]                                       │     │
│       └─────────────────────────────────────────┘     │
│  ▼                                                     │
│  3. 가드레일 검증                                       │
│     • guardrails = _get_guardrails()                  │
│     • guardrails.validate(recommendations, vlm_input) │
│       ┌─────────────────────────────────────────┐     │
│       │  RecommendationGuardrails               │     │
│       │  • 피부타입 부적합 제품 차단              │     │
│       │    - "지성" 피부에 "오일 크림" → ❌       │     │
│       │  • 금지 성분 차단                         │     │
│       │    - "수은", "파라벤" → ❌                │     │
│       │  • 낮은 품질 필터링                       │     │
│       │    - score < 0.3 → ❌                    │     │
│       │  • 카테고리 불일치 (선택적)               │     │
│       │    - preferred_category="세럼"이면       │     │
│       │      category!="세럼" → ❌                │     │
│       └─────────────────────────────────────────┘     │
│     • 통과 시 계속, 실패 시 GuardrailViolation         │
│  ▼                                                     │
│  4. 교차 제품 경고/시너지 (선택적)                      │
│     • current_routine = state.get("current_routine")  │
│     • warnings, synergies = _check_cross_product_...  │
│       - "레티놀 + AHA" → 충돌 경고                     │
│       - "나이아신아마이드 + 히알루론산" → 시너지         │
│  ▼                                                     │
│  5. 반환                                               │
│     • return {                                        │
│         "recommendations": [...],                     │
│         "ingredient_knowledge": [...],                │
│         "needed_effects": [...],                      │
│         "cross_product_warnings": [...],              │
│         "cross_product_synergies": [...],             │
│         "current_agent": "recommendation"             │
│       }                                               │
└───────────────────────────────────────────────────────┘
```

**추천 결과 예시**:
```json
{
  "recommendations": [
    {
      "rank": 1,
      "product": "닥터지 레드 블레미쉬 클리어 수딩 크림",
      "brand": "닥터지",
      "score": 8.5,
      "category": "크림",
      "key_ingredients": ["나이아신아마이드", "판테놀", "센텔라"],
      "matched_effects": ["여드름개선", "항염", "피부진정", "모공축소"],
      "reason": "핵심 성분 나이아신아마이드, 판테놀, 센텔라이(가) 포함. 여드름개선, 항염, 피부진정 효과 기대. 지성 피부에 적합.",
      "cautions": ["건성 피부 주의"]
    }
  ],
  "ingredient_knowledge": [
    {
      "ingredient": "나이아신아마이드",
      "mechanisms": "멜라닌 생성 억제, 피지 분비 조절, 피부 장벽 강화",
      "matched_effects": ["여드름개선", "미백", "모공축소"],
      "usage_tips": ["아침 저녁 사용 가능", "비타민C와 함께 사용 가능"]
    }
  ]
}
```

## 데이터 수집 파이프라인

### OCR 기반 제품 정보 수집

**목적**: 네이버 쇼핑, 올리브영 등에서 크롤링한 제품 이미지에서 성분/효능 정보를 자동 추출하여 Graph RAG에 통합

**파이프라인 흐름**:
```
네이버 쇼핑 크롤링 (1,682개 제품)
        ↓
제품 성분 이미지 다운로드
        ↓
ID 매칭 (naver_products_checklist.json)
        ↓
┌───────── OCR 추출 ─────────┐
│  EasyOCR (한글+영문, GPU)  │  ← 124개 이미지 처리
│  평균 2.7초/장, 총 5.7분   │     성공률 100%
│  텍스트 블록 추출          │
└─────────┬─────────────────┘
          ↓
┌─── 규칙 기반 오타 교정 ────┐
│  60개 패턴 매핑            │
│  • "축춧함" → "촉촉함"     │
│  • "흩수력" → "흡수력"     │
│  • "m11" → "ml"          │
│  • "안티에이장" → "안티에이징" │
└─────────┬─────────────────┘
          ↓
┌──── 구조화 파싱 ──────────┐
│  brand, key_ingredients,  │
│  functions, features,     │
│  volume, product_type,    │
│  skin_type 추출           │
└─────────┬─────────────────┘
          ↓
┌──── Graph RAG 통합 ───────┐
│  제품 노드 124개 생성      │
│  성분 매칭 (퍼지 매칭)     │  ← 37개 신규 성분 생성
│  엣지 생성 271개          │     (CONTAINS_INGREDIENT,
│  • CONTAINS_INGREDIENT    │      PRODUCT_HAS_EFFECT,
│  • PRODUCT_HAS_EFFECT     │      RECOMMENDED_FOR)
│  • RECOMMENDED_FOR        │
└───────────────────────────┘
```

**주요 스크립트**:
| 파일 | 역할 | 실행 시간 |
|------|------|----------|
| `scripts/process_product_images_fast.py` | OCR + 규칙 기반 처리 | 5.7분 (124장) |
| `scripts/integrate_to_graph_rag.py` | Graph RAG 통합 | 1초 |
| `scripts/process_product_images_hybrid.py` | OCR + LLM 교정 (대안) | 미사용 (LLM 타임아웃) |
| `scripts/parse_product_info_with_vlm.py` | VLM 직접 추출 (테스트용) | 22배 느림 |

**성과** (2026-04-02):
- 제품 데이터: 75개 → **199개** (+165%)
- 성분 데이터: 75개 → **112개** (+49%)
- 엣지 데이터: 976개 → **1,247개** (+28%)
- Graph RAG 크기: 329KB → 421KB

**데이터 품질**:
- 브랜드 인식률: ~85% (나머지는 "브랜드 미상" 처리)
- 성분 추출 정확도: ~90% (60개 오타 패턴 교정)
- 피부 타입 매핑: 7가지 변형 → 표준 6가지로 정규화

**백업 전략**:
- 기존 Graph RAG: `data/graph_rag_unified_cleaned.v2.0.backup.json`
- 버전 관리: `metadata.changes[]`로 변경 이력 추적

## 성능 최적화

### Graph RAG 엣지 인덱싱
- **문제**: `_get_edge_prop()` 함수가 전체 엣지 순회 (O(976))
- **해결**: `edge_props` 딕셔너리로 O(1) 해시 조회
- **효과**: BAD_COMBINATION 조회 2-4초 → 2-4ms (1000배 개선)

### Supervisor Fast Path
- **문제**: 모든 요청이 Planning LLM 호출 (1.5-2초)
- **해결**: 키워드 기반 직접 라우팅 (추천/비교/루틴)
- **효과**: "세럼 추천해줘" 1.5초 → 0.05초, 커버율 15% → 25-35%

### Planning LLM 캐싱
- **문제**: 반복 질문 시 동일한 Planning LLM 호출
- **해결**: LRU 캐시 (메시지 + 컨텍스트 fingerprint)
- **효과**: 캐시 히트 시 1.8초 → 0.05초 (20-60% 히트율)

### Set 변환
- **문제**: `needed_effects` 리스트 검색 O(n)
- **해결**: Set으로 변환하여 O(1) 검색
- **효과**: 50-100ms 절약

**전체 성능 개선**: 평균 40-60% 응답 시간 단축 (2.5초 → 1.3초)

## 세션 관리

### Backend (메모리 기반) - [api/services/graph_agent_service.py](api/services/graph_agent_service.py)

```python
class GraphAgentService:
    def __init__(self):
        self._sessions: dict[str, list] = {}  # session_id → LangChain messages
        self._last_activity: dict[str, float] = {}  # session_id → epoch timestamp
        self._session_ttl = int(os.getenv("SESSION_TTL_MINUTES", "60")) * 60  # 60분
        self._max_sessions = int(os.getenv("MAX_SESSIONS", "1000"))  # 최대 1000개
```

**저장 구조**:
```python
{
  "abc123": [  # 실제 세션 (메시지 히스토리)
    HumanMessage(content="안녕하세요"),
    AIMessage(content="안녕하세요!"),
    HumanMessage(content="피부 분석해주세요"),
    AIMessage(content="피부 분석이 완료되었습니다..."),
  ],
  "abc123_meta": {  # 메타데이터 (복원용)
    "consultation_active": False,
    "vlm_input": {"skin_type": "지성", "conditions": ["여드름"]},
    "skin_analysis": {...},
    "recommendations": [...]
  }
}
```

**TTL 관리**:
```python
def _touch_session(self, session_id: str):
    """세션 활동 시간 갱신"""
    self._last_activity[session_id] = time.time()

def _is_expired(self, session_id: str) -> bool:
    """TTL 초과 여부 (60분)"""
    last = self._last_activity.get(session_id)
    if last is None:
        return False
    return (time.time() - last) > self._session_ttl
```

**LRU 제거**:
```python
def _evict_oldest_if_full(self):
    """최대 1000개 초과 시 가장 오래된 세션 제거"""
    real_sessions = [k for k in self._sessions if not k.endswith("_meta")]
    if len(real_sessions) < self._max_sessions:
        return
    oldest = min(real_sessions, key=lambda sid: self._last_activity.get(sid, 0))
    self.clear_session(oldest)
    logger.info(f"세션 용량 초과로 가장 오래된 세션 제거: {oldest[:8]}...")
```

**자동 정리** (백그라운드 스레드):
```python
# api/main.py
def _session_cleanup_loop():
    """5분마다 만료 세션 정리"""
    while True:
        _time.sleep(300)  # 5분
        try:
            from api.services.graph_agent_service import GraphAgentService
            service = GraphAgentService.get_instance()
            service.cleanup_expired_sessions()
        except Exception:
            pass

@asynccontextmanager
async def lifespan(app: FastAPI):
    cleanup = threading.Thread(target=_session_cleanup_loop, daemon=True)
    cleanup.start()
    yield
```

**세션 복원**:
```python
def _build_initial_state(self, history, ..., session_id) -> AgentState:
    state: AgentState = {
        "messages": list(history),  # LangChain messages
        ...
    }

    # 세션 메타 복원
    session_meta = self._sessions.get(f"{session_id}_meta", {})
    if session_meta.get("consultation_active"):
        state["consultation_complete"] = False
        state["current_agent"] = "consultation"
    if session_meta.get("vlm_input"):
        state["vlm_input"] = session_meta["vlm_input"]
    if session_meta.get("skin_analysis"):
        state["skin_analysis"] = session_meta["skin_analysis"]
    if session_meta.get("recommendations"):
        state["recommendations"] = session_meta["recommendations"]

    return state
```

---

### Frontend (localStorage) - [frontend/src/lib/session-storage.ts](frontend/src/lib/session-storage.ts)

**저장 구조**:
```typescript
const SESSION_KEY_PREFIX = "chat_session_"
const SESSIONS_LIST_KEY = "chat_sessions"

interface SessionRecord {
  session_id: string
  title: string
  created_at: string
  updated_at: string
  messages: ChatMessage[]
  last_analysis?: SkinAnalysis
  last_vlm_input?: VlmInput
}

// localStorage 저장
{
  "chat_sessions": ["abc123", "def456"],  // 세션 ID 목록
  "chat_session_abc123": {  // 실제 세션 데이터
    "session_id": "abc123",
    "title": "피부 분석 - 2026-03-31",
    "created_at": "2026-03-31T10:00:00.000Z",
    "updated_at": "2026-03-31T10:30:00.000Z",
    "messages": [
      {
        "role": "user",
        "content": "안녕하세요",
        "timestamp": "2026-03-31T10:00:00.000Z"
      },
      {
        "role": "assistant",
        "content": "안녕하세요!",
        "timestamp": "2026-03-31T10:00:05.000Z",
        "agent_used": "supervisor"
      }
    ],
    "last_analysis": {"conditions_en": ["Acne"], ...},
    "last_vlm_input": {"skin_type": "지성", ...}
  }
}
```

**세션 저장**:
```typescript
export function saveSession(session: SessionRecord): void {
  const key = SESSION_KEY_PREFIX + session.session_id

  // 1. 세션 데이터 저장
  localStorage.setItem(key, JSON.stringify(session))

  // 2. 세션 목록 업데이트
  const sessions = getAllSessionIds()
  if (!sessions.includes(session.session_id)) {
    sessions.push(session.session_id)
    localStorage.setItem(SESSIONS_LIST_KEY, JSON.stringify(sessions))
  }
}
```

**세션 복원**:
```typescript
export function getSession(sessionId: string): SessionRecord | null {
  const key = SESSION_KEY_PREFIX + sessionId
  const data = localStorage.getItem(key)

  if (!data) return null

  try {
    return JSON.parse(data) as SessionRecord
  } catch {
    return null
  }
}
```

**useChat 훅에서 세션 동기화**:
```typescript
export function useChat(sessionId: string) {
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [lastAnalysis, setLastAnalysis] = useState<SkinAnalysis | null>(null)

  useEffect(() => {
    // 세션 복원
    const session = getSession(sessionId)
    if (session) {
      setMessages(session.messages)
      setLastAnalysis(session.last_analysis ?? null)
    }
  }, [sessionId])

  // 메시지 추가 시 자동 저장
  const addMessage = (msg: ChatMessage) => {
    setMessages(prev => {
      const updated = [...prev, msg]
      const session = getSession(sessionId) || {
        session_id: sessionId,
        title: `대화 - ${new Date().toLocaleDateString()}`,
        created_at: new Date().toISOString(),
        updated_at: new Date().toISOString(),
        messages: [],
      }
      session.messages = updated
      session.updated_at = new Date().toISOString()
      saveSession(session)
      return updated
    })
  }
}
```

---

### Backend ↔ Frontend 동기화

| 데이터 | Backend | Frontend | 동기화 방식 |
|--------|---------|----------|-----------|
| **messages** | LangChain messages | ChatMessage[] | API 응답 → localStorage 저장 |
| **vlm_input** | 세션 메타 저장 | last_vlm_input | API 응답 → localStorage 저장 |
| **recommendations** | 세션 메타 저장 | ChatMessage.recommendations | API 응답 → 메시지에 포함 |
| **consultation_active** | 세션 메타 저장 | - | API 응답의 consultation_active 필드 |
| **session_id** | UUID 생성 (서버) | 동일 ID 사용 | API 응답에서 받아서 사용 |

**동기화 흐름**:
```
1. Frontend: 새 세션 시작 → session_id = null
2. Backend: UUID 생성 → "abc123"
3. API 응답: {session_id: "abc123", ...}
4. Frontend: localStorage에 "abc123" 세션 생성
5. 이후 요청: session_id="abc123" 전송
6. Backend: 세션 메타 복원 + 메시지 히스토리 유지
7. Frontend: API 응답 → localStorage 업데이트
```

**세션 만료 처리**:
```
Backend TTL 만료 (60분) →
  Backend: 세션 삭제
  Frontend: 다음 요청 시 새 session_id 발급
  Frontend: localStorage에 새 세션 생성 (기존 메시지는 유지)
```

## 보안 고려사항

### 이미지 업로드
- **검증**: 파일 크기 (10MB), MIME 타입 (image/jpeg, image/png, image/webp)
- **저장**: UUID 파일명으로 덮어쓰기 방지
- **경로**: `uploads/` 디렉토리 (컨테이너 내부)

### API 인증
- **현재**: 인증 없음 (로컬 개발용)
- **프로덕션**: API 키, JWT, Rate Limiting 필요

### CORS
- **설정**: `allow_origins=["*"]` (개발용)
- **프로덕션**: 특정 도메인만 허용

## 모니터링 & 관찰성

### Harness Engineering (OpenAI 방식)

**1. 관찰성** ([harness/context/observability.py](harness/context/observability.py)):
```python
from harness.context import get_observer

@get_observer().track("recommendation")
def recommendation_node(state: AgentState) -> dict:
    # 에이전트 로직
    ...
```

**수집 메트릭**:
```python
metrics = get_observer().get_metrics()
# {
#   "recommendation": {
#     "calls": 1234,                    # 호출 횟수
#     "avg_duration_ms": 1500.5,        # 평균 응답 시간
#     "errors": 12,                     # 에러 횟수
#     "error_rate": 0.01,               # 에러율 (1%)
#     "cache_hit_rate": 0.45            # 캐시 히트율 (45%)
#   }
# }
```

**통합 상태**: ✅ 7개 노드 통합 완료 (supervisor, synthesize, recommendation, consultation, comparison, product_analysis, skin_analysis)

**2. 가드레일** ([harness/constraints/guardrails.py](harness/constraints/guardrails.py)):
```python
from harness.constraints import RecommendationGuardrails, GuardrailViolation

guardrails = RecommendationGuardrails()
try:
    guardrails.validate(recommendations=..., vlm_input=...)
except GuardrailViolation as e:
    logger.error(f"가드레일 위반: {e.message}")
    return {"error": f"추천 제품 검증 중 문제: {e.message}"}
```

**검증 항목**:
- ❌ 피부타입 부적합 제품 (지성 피부에 오일 크림)
- ❌ 금지 성분 (수은, 파라벤)
- ❌ 낮은 품질 (score < 0.3)
- ❌ 카테고리 불일치 (세럼 요청 시 크림 추천)

**통합 상태**: ✅ 2개 에이전트 통합 (supervisor, recommendation)

**3. 일관성 검증** ([harness/entropy/consistency_checker.py](harness/entropy/consistency_checker.py)):
```bash
python -m harness.entropy.consistency_checker

# 출력:
# ✅ 에이전트 존재성 검증 통과
# ✅ AgentState 일관성 검증 통과
```

---

### 로깅 레벨

**Python logging** (표준 로거 사용):

```python
import logging

logger = logging.getLogger(__name__)

# INFO: 정상 흐름
logger.info("채팅 요청 session=%s", request.session_id)
logger.info("피부 분석 완료 conditions=%s severity=%s", conditions, severity)

# WARNING: 비정상이지만 처리 가능
logger.warning(f"세션 만료: {session_id[:8]}...")

# ERROR: 처리 실패
logger.error("피부 분석 실패, Consultation으로 폴백: %s", e)
logger.error(f"가드레일 위반: {e.message}")
```

**주요 로그 패턴**:
```
INFO:graphs.agents.supervisor:[Supervisor] Fast path (keywords): recommendation
INFO:harness.context.observability:[Supervisor] Planning cache HIT
INFO:graphs.agents.recommendation:[GraphRAG] Recommendation: 5개 제품, 0.8초
INFO:graphs.agents.skin_analysis:피부 분석 완료 conditions=['Acne Vulgaris'] severity=Moderate
WARNING:api.services.graph_agent_service:세션 용량 초과로 가장 오래된 세션 제거: abc123...
ERROR:graphs.agents.recommendation:가드레일 위반: 지성 피부에 오일 크림은 추천할 수 없습니다.
```

## 배포

### Docker Compose ([docker-compose.yml](docker-compose.yml))

```yaml
services:
  # API 서버 (FastAPI + GPU)
  api:
    build: .
    image: cosmetic-multi-agent-api:latest
    container_name: cosmetic-multi-agent-api
    ports:
      - "8014:8000"  # 호스트 8014 → 컨테이너 8000
    volumes:
      - ./uploads:/app/uploads  # 이미지 업로드 영속성
    environment:
      - OLLAMA_HOST=http://192.168.240.1:11113  # 외부 Ollama
      - OLLAMA_MODEL=qwen3-vl:30b-a3b
      - VLM_MODEL_PATH=/mnt/volume3/.../qwen3_vl_skin_finetune_v10.2
      - SESSION_TTL_MINUTES=60
      - MAX_SESSIONS=1000
      - GPU_LOCK_TIMEOUT=120
      - CORS_ORIGINS=http://localhost:5173,http://localhost:3000
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]  # GPU 할당
    networks:
      - bs1004_custom_network  # 외부 Ollama 연결

  # 프론트엔드 (Nginx + React SPA)
  ui:
    build:
      context: ./frontend
      args:
        - VITE_API_URL=  # 빈 문자열 (상대 경로 사용)
        - VITE_ENABLE_STREAMING=true
    image: cosmetic-multi-agent-ui:latest
    container_name: cosmetic-multi-agent-ui
    ports:
      - "80:80"  # Nginx 포트
    depends_on:
      - api
    networks:
      - bs1004_custom_network

networks:
  bs1004_custom_network:
    external: true  # 외부 네트워크 사용
```

**Nginx 설정** ([frontend/nginx.conf](frontend/nginx.conf)):
```nginx
server {
  listen 80;

  # React SPA 서빙
  location / {
    root /usr/share/nginx/html;
    index index.html;
    try_files $uri $uri/ /index.html;  # SPA 라우팅
  }

  # API 프록시
  location /api/ {
    proxy_pass http://api:8000;  # Docker 내부 네트워크
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;

    # SSE 스트리밍 설정
    proxy_buffering off;
    proxy_cache off;
    proxy_set_header Connection '';
    proxy_http_version 1.1;
    chunked_transfer_encoding off;
  }
}
```

---

### 환경 변수

**Backend** ([graphs/config.py](graphs/config.py)):
```python
GRAPH_CONFIG = {
    "ollama_host": os.getenv("OLLAMA_HOST", "http://192.168.240.1:11113"),
    "ollama_model": os.getenv("OLLAMA_MODEL", "qwen3-vl:30b-a3b"),
    "vlm_model_path": os.getenv("VLM_MODEL_PATH", "/mnt/volume3/.../qwen3_vl_skin_finetune_v10.2"),
    "graph_rag_path": str(PROJECT_ROOT / "data" / "graph_rag_unified_cleaned.json"),
    "session_timeout_minutes": 30,  # (미사용, GraphAgentService에서 SESSION_TTL_MINUTES 사용)
    "llm_timeout": 30,  # Ollama 응답 대기 시간 (초)
    ...
}
```

```python
# api/services/graph_agent_service.py
self._session_ttl = int(os.getenv("SESSION_TTL_MINUTES", "60")) * 60  # 60분
self._max_sessions = int(os.getenv("MAX_SESSIONS", "1000"))  # 최대 1000개
```

```python
# api/main.py
_cors_raw = os.environ.get("CORS_ORIGINS", "")
```

```python
# graphs/agents/skin_analysis.py
_GPU_TIMEOUT = int(os.environ.get("GPU_LOCK_TIMEOUT", "120"))  # 120초
```

**Frontend** ([frontend/vite.config.ts](frontend/vite.config.ts)):
```typescript
export default defineConfig({
  define: {
    'import.meta.env.VITE_API_URL': JSON.stringify(process.env.VITE_API_URL || ''),
    'import.meta.env.VITE_ENABLE_STREAMING': JSON.stringify(process.env.VITE_ENABLE_STREAMING !== 'false'),
  },
  ...
})
```

**환경변수 요약**:

| 변수 | 기본값 | 설명 |
|------|--------|------|
| **OLLAMA_HOST** | `http://192.168.240.1:11113` | Ollama API 주소 |
| **OLLAMA_MODEL** | `qwen3-vl:30b-a3b` | Ollama 모델명 (Planning, 상담, 비교) |
| **VLM_MODEL_PATH** | `/mnt/volume3/.../qwen3_vl_skin_finetune_v10.2` | VLM 모델 경로 (LoRA) |
| **SESSION_TTL_MINUTES** | `60` | 세션 만료 시간 (분) |
| **MAX_SESSIONS** | `1000` | 최대 세션 수 (LRU 제거) |
| **GPU_LOCK_TIMEOUT** | `120` | GPU 락 타임아웃 (초) |
| **CORS_ORIGINS** | `""` | CORS 허용 오리진 (쉼표 구분) |
| **MAX_IMAGE_SIZE_MB** | `10` | 최대 이미지 크기 (MB) |
| **VITE_API_URL** | `""` | API 베이스 URL (빈 문자열 = 상대 경로) |
| **VITE_ENABLE_STREAMING** | `true` | SSE 스트리밍 활성화 |

## 의존성

### Backend 핵심 ([requirements.txt](requirements.txt))
```
# Framework
fastapi==0.115.6
uvicorn==0.34.0
python-multipart==0.0.17  # 이미지 업로드

# LangChain & LangGraph
langchain-core==0.3.29
langchain-ollama==0.2.1
langgraph==0.2.64

# VLM
transformers==4.48.0
peft==0.14.0  # LoRA 어댑터
torch==2.6.0
pillow==11.2.0

# Graph RAG
neo4j==5.27.0  # (선택적, Neo4j 백엔드 사용 시)

# Utilities
python-dotenv==1.0.1
```

### Frontend 핵심 ([frontend/package.json](frontend/package.json))
```json
{
  "dependencies": {
    "react": "19.0.0",
    "react-dom": "19.0.0",
    "typescript": "5.7.2",
    "@base-ui/react": "0.0.46",  // Shadcn v4 (Radix 대신)
    "tailwindcss": "4.1.0",
    "vite": "6.0.3",
    "lucide-react": "0.469.0",  // 아이콘
    "class-variance-authority": "0.7.1",
    "clsx": "2.1.1",
    "tailwind-merge": "2.5.5"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "4.3.4",
    "@types/react": "19.0.6",
    "@types/react-dom": "19.0.2",
    "autoprefixer": "10.4.20",
    "postcss": "8.4.49"
  }
}
```

**주요 차이점**:
- **Shadcn v4**: `@base-ui/react` 사용 (Radix UI 대신)
  - `asChild` prop 제거 → `render` prop 사용
  - Select `onValueChange` 시그니처 변경: `(value, eventDetails) => void`
- **React 19**: 최신 버전 (Concurrent Features, Suspense 개선)
- **TailwindCSS 4**: 새로운 엔진 (Rust 기반 Oxide)

---

## 참고 문서

### 프로젝트 문서
- **[BACKEND.md](docs/BACKEND.md)** - 백엔드 구현 상세 (API, Core, Graphs) [720줄]
- **[FRONTEND.md](docs/FRONTEND.md)** - 프론트엔드 구현 상세 (UI, Hooks, API) [592줄]
- **[AGENTS.md](./AGENTS.md)** - 에이전트 시스템 상세
- **[README.md](README.md)** - 사용법 및 빠른 시작

### 설계 문서
- **[docs/design-docs/core-beliefs.md](docs/design-docs/core-beliefs.md)** - 설계 원칙
- **[docs/design-docs/performance-optimization.md](docs/design-docs/performance-optimization.md)** - 성능 최적화 전략

### 실행 계획
- **[docs/exec-plans/tech-debt-tracker.md](docs/exec-plans/tech-debt-tracker.md)** - 기술 부채 추적

### 평가 문서
- **[docs/QUALITY_SCORE.md](docs/QUALITY_SCORE.md)** - 품질 평가 기준
- **[docs/SECURITY.md](docs/SECURITY.md)** - 보안 체크리스트
- **[docs/RELIABILITY.md](docs/RELIABILITY.md)** - 신뢰성 체크리스트
- **[docs/PRODUCT_SENSE.md](docs/PRODUCT_SENSE.md)** - 제품 비전
- **[docs/DESIGN.md](docs/DESIGN.md)** - 디자인 가이드

### Harness Engineering
- **[harness/README.md](harness/README.md)** - Harness 사용 가이드 (OpenAI 방식)

---

## 마지막 업데이트

- **버전**: 2.0.0
- **최종 업데이트**: 2026-03-31
- **문서 기반**: 실제 코드 분석 (18개 파일)
  - API 레이어: 4 파일 (main.py, agent_chat.py, graph_agent_service.py, chat.py)
  - Core 레이어: 4 파일 (vlm_analyzer.py, graph_rag_recommender.py, base_recommender.py, skin_condition_translator.py)
  - Graphs 레이어: 10 파일 (graph.py, state.py, config.py, 7개 에이전트)

**변경 이력**:
- 2026-03-31: 실제 코드 기반 전면 재작성 (기술 스택, 시스템 구조, 데이터 흐름, 세션 관리)
- 2026-04-02: Harness Engineering 통합, 성능 최적화 반영
