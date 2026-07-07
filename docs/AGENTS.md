# Agent 시스템 아키텍처

> **작성일**: 2026-04-03
> **기반**: graphs/agents/ 실제 구현 코드 분석

---

## 목차

1. [개요](#개요)
2. [Agent 목록](#agent-목록)
3. [Supervisor Agent (라우팅 중추)](#supervisor-agent-라우팅-중추)
4. [Skin Analysis Agent (피부 분석)](#skin-analysis-agent-피부-분석)
5. [Consultation Agent (상담)](#consultation-agent-상담)
6. [Recommendation Agent (제품 추천)](#recommendation-agent-제품-추천)
7. [Product Analysis Agent (제품 성분 분석)](#product-analysis-agent-제품-성분-분석)
8. [Comparison Agent (제품 비교)](#comparison-agent-제품-비교)
9. [라우팅 흐름도](#라우팅-흐름도)
10. [성능 최적화](#성능-최적화)
11. [가드레일 시스템](#가드레일-시스템)

---

## 개요

### 아키텍처 패턴

**Multi-Agent Orchestration (LangGraph StateGraph)**

- **Supervisor Pattern**: 단일 중앙 라우터(Supervisor)가 의도 분류 후 전문 Agent로 위임
- **ReAct Pattern**: Reason → Observe → Correct 순환으로 라우팅 오류 자가 수정
- **Shared State**: 모든 Agent가 `AgentState` TypedDict를 통해 상태 공유
- **Singleton Pattern**: LLM, VLM, Recommender, Guardrails 싱글톤으로 메모리 최적화 — 이중 검사 잠금(double-checked locking) 패턴으로 스레드 안전 초기화 보장

### Agent 역할 분리 원칙

| Agent | 역할 | 필수 조건 | 출력 |
|-------|------|----------|------|
| **Supervisor** | 의도 분류 & 라우팅 | - | `next_agent`, `plan_reasoning` |
| **Skin Analysis** | 피부 이미지 → 조건 추출 | `image_path` | `skin_analysis`, `vlm_input` |
| **Consultation** | 대화 → 조건 도출 | - | `derived_conditions`, `consultation_summary` |
| **Recommendation** | 조건 → 제품 추천 | `vlm_input` or `derived_conditions` | `recommendations`, `cross_product_warnings` |
| **Product Analysis** | 제품 사진 → 성분 분석 | `image_path` | `product_analysis`, `matched_ingredients` |
| **Comparison** | 제품 2-3개 비교 | `comparison_products` (추출) | `comparison_result`, `comparison_text` |
| **Routine** *(신규)* | 추천 제품 → 아침/저녁 루틴 생성 | `recommendations` | `final_response` (루틴 텍스트) |

---

## Agent 목록

### 구현 현황

```bash
graphs/agents/
├── supervisor.py        # Planning + ReAct + Synthesize (라우팅 중추)
├── skin_analysis.py     # VLM 피부 분석 + GPU Lock
├── consultation.py      # 멀티턴 대화 + 정보 추출
├── recommendation.py    # Graph RAG 추천 + Guardrails
├── product_analysis.py  # VLM 성분 추출 + 유사 제품 탐색
├── comparison.py        # Fuzzy 제품 매칭 + LLM 비교
└── routine.py           # 스킨케어 루틴 생성 전담 (2026-04-14 신규)
```

---

## Supervisor Agent (라우팅 중추)

### 역할

**Planning + ReAct 기반 의도 분류 및 라우팅**

- 사용자 메시지 → 적절한 전문 Agent 선택
- Fast Path 우선 → Planning → Observe → Correct
- 최종 응답 합성 (Synthesize Node 포함)

### 구현 파일

[graphs/agents/supervisor.py](../graphs/agents/supervisor.py)

### 핵심 기능

#### 1. **Fast Path (LLM 호출 없는 즉시 라우팅)**

```python
# Fast Path 1: 이미지 업로드 감지 (라인 328-343)
if state.get("image_path"):
    target = _classify_image_type(last_msg)  # 키워드로 product_analysis vs skin_analysis
    return {"next_agent": target}

# Fast Path 2: 상담 진행 중 (라인 346-352)
if not state.get("consultation_complete", True):
    return {"next_agent": "consultation"}

# Fast Path 3: 키워드 기반 라우팅 (라인 354-362)
keyword_intent = _classify_by_keywords(last_msg, state)
if keyword_intent:  # "추천", "비교", "루틴" 등
    return {"next_agent": keyword_intent}
```

**Fast Path 키워드 사전**:
- **제품 분석**: `{"제품", "성분", "화장품", "라벨", "뒷면", "성분표"}`
- **피부 분석**: `{"피부", "얼굴", "트러블", "여드름", "모공", "주름"}`
- **추천**: `{"추천", "세럼", "크림", "토너", "앰플", "마스크"}`
- **비교**: `{"비교", "뭐가 더", "어떤 게 낫", "차이", "vs"}`
- **루틴**: `{"도포", "순서", "루틴", "사용법", "아침 저녁"}`

**효과**:
- Fast Path 커버율: ~25-35%
- 응답 시간: 1.5초 → 0.05초 (30배 빠름)

#### 2. **Planning: LLM CoT 추론 (라인 364-384)**

```python
context = _build_context(state)  # has_image, conditions, skin_type, ...
cached_plan = _planning_cache.get(last_msg, context)  # LRU 캐시 조회

if not cached_plan:
    prompt = PLANNING_PROMPT.format(**context)
    response = llm.invoke([...])
    parsed = extract_json(response.content)
    _planning_cache.set(last_msg, context, parsed)  # 캐시 저장
```

**Planning 프롬프트 구조**:
```json
{
  "intent": "recommendation | skin_analysis | consultation | ...",
  "thinking": "사용자가 X를 요청했고, 현재 Y 상태이므로...",
  "reason": "Z 에이전트를 선택한 이유",
  "needs_followup": true/false,
  "followup_suggestion": "다음 단계 제안"
}
```

#### 3. **ReAct: Observe (규칙 기반 검증, 라인 186-242)**

LLM의 Planning 결과를 4가지 규칙으로 검증:

| 규칙 | 검증 조건 | 관찰 메시지 예시 |
|------|----------|-----------------|
| **Rule 1** | 유효하지 않은 intent | "'invalid'는 유효한 에이전트가 아닙니다" |
| **Rule 2** | 이미지 필수인데 없음 | "skin_analysis 선택했지만 이미지 없음 → consultation 또는 general" |
| **Rule 3** | 추천인데 피부 데이터 없음 | "recommendation 선택했지만 conditions 없음 → consultation" |
| **Rule 4** | JSON 파싱 실패 | "JSON 응답이 올바르게 파싱되지 않음" |

```python
def _observe_plan(parsed: dict, state: AgentState) -> str | None:
    intent = parsed.get("intent", "")
    if intent == "recommendation" and not (state.get("skin_analysis") or state.get("derived_conditions")):
        return "recommendation을 선택했지만 피부 조건 정보가 없습니다. ..."
    return None  # 검증 통과
```

#### 4. **Observe 실패 시 Hard Fallback**

Observe에서 문제 발견 시 → LLM 재추론 없이 바로 하드코딩 폴백:

```python
observation = _observe_plan(parsed, state)
if observation:
    # Gemma 4는 단일 Planning으로 충분 → LLM 재추론 불필요
    parsed = {"intent": "general", "thinking": "Observe 검증 실패 → 안전 폴백", "reason": observation}
```

**Gemma 4로 단순화한 이유**:
> Gemma 4:26b MoE는 내부 CoT 추론이 강력하여 단일 Planning으로 정확한 분류 가능.
> 이전 ReAct Correct(LLM 재추론) 단계는 Gemma 4에서 불필요한 오버헤드.
> Observe 실패(엣지 케이스)는 LLM 재호출 없이 하드코딩 폴백으로 안전하게 처리.

#### 5. **Guardrails 검증 (라인 423-440)**

최종 intent를 SupervisorGuardrails로 검증:

```python
guardrails = _get_supervisor_guardrails()
try:
    guardrails.validate(next_agent=intent, state=state)
except GuardrailViolation as e:
    if "image_required" in e.rule:
        intent = "general"
        followup_suggestion = "해당 기능을 사용하려면 이미지를 업로드해주세요."
    elif "data_required" in e.rule:
        intent = "consultation"
```

#### 6. **Synthesize Node (최종 응답 합성, 라인 456-634)**

하위 Agent 결과를 사용자 친화적 한국어로 변환:

```python
@get_observer().track("synthesize")
def synthesize_node(state: AgentState) -> dict:
    agent = state.get("current_agent")

    # 상담 진행 중 → 상담 Agent가 이미 응답 생성
    if agent == "consultation" and not state.get("consultation_complete"):
        return {"final_response": last_ai_message}

    # 추천 결과 → 간결한 요약 (상세는 프론트엔드가 표시)
    if agent == "recommendation" and state.get("recommendations"):
        prompt = RECOMMENDATION_SUMMARY_PROMPT.format(...)
        response = llm.invoke([...])
        return {"final_response": response.content + "\n\n💡 루틴 궁금하시면 말씀해주세요!"}

    # 일반 응답 (루틴은 routine_node가 처리 — synthesize에서 제거됨)
    compressed = compress_messages(msgs, llm, COMPRESSION_PROMPT, max_turns=20, keep_recent=6)
    ...
```

**Synthesize 전략**:
- **추천 결과**: LLM이 제품 상세를 반복하지 않고 간결한 요약만 (프론트엔드 RecommendationCard가 구조화 표시)
- **루틴 가이드**: ~~synthesize 내 인라인~~ → **독립 Routine Agent**로 분리 (2026-04-14)
- **후속 조치 제안**: Planning에서 `suggested_next_step`이 있으면 응답 끝에 추가
- **메모리 압축**: 20턴 초과 시 `compress_messages()`로 오래된 메시지 요약 → LLM 컨텍스트 절약

### 성능 최적화

#### Planning LRU 캐싱 (라인 80-116)

```python
class PlanningCache:
    def __init__(self):
        self._cache: dict = {}
        self._lock = threading.Lock()  # 스레드 안전성

    def get(self, key: str):
        with self._lock:
            return self._cache.get(key)

    def set(self, key: str, value):
        with self._lock:
            self._cache[key] = value

    def _make_key(self, last_msg: str, context: dict) -> str:
        context_parts = [
            str(bool(context.get("has_image"))),
            str(context.get("consultation_active")),
            str(sorted(context.get("conditions") or [])),
            context.get("current_agent", ""),
        ]
        key_str = last_msg + "|" + "|".join(context_parts)
        return hashlib.md5(key_str.encode()).hexdigest()
```

**캐시 무효화**: 세션 상태 변경 시 (피부 분석 완료, 상담 완료) fingerprint가 자동으로 달라져 무효화

**스레드 안전성**: `threading.Lock()`으로 `get()`/`set()` 보호 — 동시 요청에서 race condition 방지 (2026-05-12 추가)

**효과**:
- 캐시 히트율: 20-60% (사용 증가 시)
- 캐시 히트 시: 1.8초 → 0.05초 (36배 빠름)

---

## Skin Analysis Agent (피부 분석)

### 역할

**피부 이미지 → VLM 분석 → 조건/타입/심각도 추출**

- Qwen2/Qwen3-VL 7B/30B 모델 사용
- LoRA 어댑터 지원 (`--lora_path`)
- GPU Lock으로 추론 직렬화 (VRAM 경합 방지)
- VLM 실패 시 Consultation Agent로 자동 폴백

### 구현 파일

[graphs/agents/skin_analysis.py](../graphs/agents/skin_analysis.py)

### 입력/출력

**입력**:
- `state["image_path"]`: 업로드된 피부 사진 경로 (필수)
- `state["user_skin_type"]`: 사용자 직접 입력 피부 타입 (선택)
- `state["user_concerns"]`: 사용자 직접 입력 고민 (선택)

**출력**:
```python
{
    "vlm_raw": "VLM 원본 응답 텍스트",
    "skin_analysis": {
        "conditions_en": ["Acne", "Hyperpigmentation"],  # VLM 영어 출력
        "severity": "Moderate",  # Mild/Moderate/Severe
        "recommended_ingredients_en": ["niacinamide", "salicylic acid"],
        "condition_details": [  # 조건별 심각도 (VLM 2.0+)
            {"condition": "Acne", "severity": "Moderate"},
            {"condition": "Hyperpigmentation", "severity": "Mild"}
        ]
    },
    "vlm_input": {  # Graph RAG Recommender 입력 형식 (한국어 변환)
        "skin_type": "지성",
        "conditions": ["여드름", "색소침착"],
        "concerns": [],
        "current_ingredients": [],
        "sensitivity": "보통"
    },
    "current_agent": "skin_analysis"
}
```

### 주요 로직

#### 1. VLM 싱글톤 + GPU Lock (라인 17-45)

```python
_vlm_instance = None
_vlm_lock = threading.Lock()
_gpu_lock = threading.Lock()
_GPU_TIMEOUT = int(os.environ.get("GPU_LOCK_TIMEOUT", "120"))

def _get_vlm(model_path: str):
    global _vlm_instance
    if _vlm_instance is None:
        with _vlm_lock:
            if _vlm_instance is None:
                from core.vlm_analyzer import VLMSkinAnalyzer
                _vlm_instance = VLMSkinAnalyzer(model_path=model_path)
    return _vlm_instance

def _acquire_gpu(timeout: int = None):
    t = timeout or _GPU_TIMEOUT
    acquired = _gpu_lock.acquire(timeout=t)
    if not acquired:
        raise RuntimeError(f"GPU 락 획득 실패 (타임아웃 {t}초)")
```

**이유**:
- VLM 모델 로딩 무거움 (7GB+ VRAM) → 싱글톤으로 한 번만 로딩
- 여러 요청이 동시에 GPU 추론하면 VRAM OOM → Lock으로 직렬화
- 타임아웃 120초 (환경변수로 조정 가능)

#### 2. VLM 분석 + 예외 처리 (라인 66-98)

```python
try:
    _acquire_gpu()
    try:
        result = vlm.analyze_skin(image_path)
    finally:
        _gpu_lock.release()  # 반드시 해제

    if "error" in result:
        raise RuntimeError(result["error"])

except Exception as e:
    # VLM 실패 → Consultation으로 폴백
    fallback_message = (
        "이미지 분석에 일시적인 문제가 발생했습니다. 😊\n\n"
        "대신 몇 가지 질문을 통해 피부 상태를 파악하고 맞춤 제품을 추천해드리겠습니다. "
        "피부 타입(지성/건성/복합성 등)과 주요 고민(여드름/주름/건조 등)을 알려주세요."
    )
    return {
        "final_response": fallback_message,
        "next_agent": "consultation",
        "consultation_active": True,
    }
```

**폴백 전략**:
- VLM 타임아웃/OOM/모델 로딩 실패 → 에러 표시 대신 자동으로 상담 Agent로 전환
- 사용자 경험 유지 (이미지 분석 실패해도 대화로 조건 파악 가능)

#### 3. 사용자 입력 우선 적용 (라인 100-107)

```python
vlm_input = result.get("vlm_input", {})
if state.get("user_skin_type"):
    vlm_input["skin_type"] = state["user_skin_type"]  # VLM 결과 덮어쓰기
if state.get("user_concerns"):
    vlm_input["concerns"] = state["user_concerns"]
if state.get("user_sensitivity"):
    vlm_input["sensitivity"] = state["user_sensitivity"]
```

**의도**: VLM이 잘못 분석해도 사용자가 직접 입력한 정보는 우선 적용

### VLM 출력 → Graph RAG 입력 변환

[core/skin_condition_translator.py](../core/skin_condition_translator.py)

```python
# 영어 → 한국어 매핑 (101개 조건)
CONDITION_EN_TO_KO = {
    "acne": "여드름", "wrinkle": "주름", "hyperpigmentation": "색소침착",
    "enlarged pores": "모공", "dryness": "건조", "redness": "홍조", ...
}

# 피부 타입 추론
def infer_skin_type_from_conditions(conditions_en, raw_text):
    if "oily" in combined or "sebum" in combined:
        return "지성"
    elif "sensitive" in combined:
        return "민감성"
    elif "dry" in combined:
        return "건성"
    return "정상"

# 심각도 → 민감도 변환
SEVERITY_TO_SENSITIVITY = {
    "mild": "낮음", "moderate": "보통", "severe": "높음"
}
```

---

## Consultation Agent (상담)

### 역할

**멀티턴 대화로 피부 고민 파악 → 구조화된 조건 추출**

- 이미지 분석 실패 시 또는 사용자가 텍스트로만 질문 시
- LLM이 상담 질문 생성 → 사용자 응답 → 정보 추출 반복
- 충분한 정보 수집 시 `consultation_complete=True` + 조건 도출

### 구현 파일

[graphs/agents/consultation.py](../graphs/agents/consultation.py)

### 입력/출력

**입력**:
- `state["messages"]`: 대화 히스토리

**출력**:
```python
# 상담 진행 중
{
    "messages": [AIMessage(content="피부 타입이 어떻게 되시나요?")],
    "consultation_complete": False,
}

# 상담 완료
{
    "messages": [AIMessage(content="알겠습니다. 지성 피부에 여드름 고민이시군요!")],
    "consultation_complete": True,
    "derived_conditions": ["여드름", "모공"],
    "derived_skin_type": "지성",
    "user_sensitivity": "보통",
    "consultation_summary": "피부 타입: 지성, 피부 고민: 여드름, 모공, 민감도: 보통",
    "preferred_category": "세럼",  # 선택
    "current_routine": "토너 → 세럼",  # 선택
}
```

### 주요 로직

#### 1. 상담 대화 생성 (라인 60-69)

```python
chat_msgs = [{"role": "system", "content": CONSULTATION_SYSTEM_PROMPT}]
for msg in messages[-10:]:  # 최근 10개 메시지만
    if isinstance(msg, HumanMessage):
        chat_msgs.append({"role": "user", "content": msg.content})
    elif isinstance(msg, AIMessage):
        chat_msgs.append({"role": "assistant", "content": msg.content})

response = llm.invoke(chat_msgs)
consultation_msg = response.content
```

**CONSULTATION_SYSTEM_PROMPT 전략**:
- "피부 타입, 주요 고민, 민감도, 선호 제품 카테고리, 현재 루틴을 3-5턴 내에 파악"
- "한 번에 1-2가지만 물어보기 (압박 느끼지 않도록)"
- "친근하고 자연스러운 대화체"

#### 2. 정보 추출 (라인 72-91)

```python
conversation_text = _build_conversation_text(messages)
extraction_prompt = EXTRACTION_PROMPT.format(conversation=conversation_text)
extract_response = llm.invoke([{"role": "user", "content": extraction_prompt}])
extracted = extract_json(extract_response.content)

is_complete = extracted.get("is_complete", False)
conditions = extracted.get("conditions", [])
skin_type = extracted.get("skin_type", "정상")
sensitivity = extracted.get("sensitivity", "보통")
preferred_category = extracted.get("preferred_category", "")
```

**EXTRACTION_PROMPT 출력 형식**:
```json
{
  "is_complete": true,
  "conditions": ["여드름", "모공"],
  "skin_type": "지성",
  "sensitivity": "보통",
  "preferred_category": "세럼",
  "current_routine": "토너 → 세럼"
}
```

#### 3. 완료 조건 (라인 92-117)

```python
if is_complete and conditions:
    summary = f"피부 타입: {skin_type}, 피부 고민: {', '.join(conditions)}, 민감도: {sensitivity}"
    if preferred_category and preferred_category != "없음":
        summary += f", 선호 제품: {preferred_category}"

    return {
        "consultation_complete": True,
        "derived_conditions": conditions,
        "derived_skin_type": skin_type,
        "user_sensitivity": sensitivity,
        "consultation_summary": summary,
    }
```

**완료 기준**:
- `is_complete=True` AND `conditions` 비어있지 않음
- 최소한 피부 고민 1개 이상 파악 필요

---

## Recommendation Agent (제품 추천)

### 역할

**피부 조건 → Graph RAG 추천 엔진 → 제품 리스트 + 성분 지식**

- Skin Analysis 또는 Consultation에서 도출된 조건 사용
- Graph RAG Recommender 호출 (JSON 또는 Neo4j 백엔드)
- Guardrails로 추천 결과 검증

### 구현 파일

[graphs/agents/recommendation.py](../graphs/agents/recommendation.py)

### 입력/출력

**입력**:
- `state["vlm_input"]` (Skin Analysis 출력)
  OR
- `state["derived_conditions"]` + `state["derived_skin_type"]` (Consultation 출력)

**출력**:
```python
{
    "vlm_input": {...},  # 추천에 사용된 조건 (로깅용)
    "recommendations": [
        {
            "rank": 1,
            "product": "닥터지 레드 블레미쉬 클리어 수딩 크림",
            "brand": "닥터지",
            "category": "크림",
            "score": 0.92,
            "key_ingredients": ["niacinamide", "panthenol", "madecassoside"],
            "reason": "niacinamide(여드름↓, 모공↓), panthenol(진정), ...",
            "related_effects": ["여드름 완화", "모공 축소", "진정"],
        },
        ...
    ],
    "ingredient_knowledge": [
        {"name": "niacinamide", "effects": ["여드름 완화", ...], ...},
        ...
    ],
    "needed_effects": ["여드름 완화", "모공 축소", "미백"],
    "cross_product_warnings": [  # 추천 제품 간 성분 충돌
        {
            "ingredient_a": "retinol",
            "ingredient_b": "vitamin C",
            "product_a": "제품1",
            "product_b": "제품2",
            "reason": "함께 사용 시 자극 가능",
            "tip": "아침/저녁 분리 사용 권장"
        }
    ],
    "cross_product_synergies": [...],
    "current_agent": "recommendation"
}
```

### 주요 로직

#### 1. Consultation에서 온 경우 vlm_input 구성 (라인 54-62)

```python
if not vlm_input and state.get("derived_conditions"):
    vlm_input = {
        "skin_type": state.get("derived_skin_type", "정상"),
        "conditions": state.get("derived_conditions", []),
        "concerns": state.get("user_concerns", []) or [],
        "current_ingredients": [],
        "sensitivity": state.get("user_sensitivity", "보통"),
    }
```

#### 2. 조건 필수 검증 (라인 64-74)

```python
if not vlm_input or not vlm_input.get("conditions"):
    return {
        "error": (
            "추천을 위한 피부 조건 정보가 없습니다.\n\n"
            "제품 추천을 받으시려면 다음 중 하나를 먼저 진행해주세요:\n"
            "1. 📷 **피부 사진을 업로드**하여 AI 피부 분석을 받으세요.\n"
            "2. 💬 피부 고민을 자세히 설명해주세요"
        ),
    }
```

#### 3. Recommender 호출 + 카테고리 선호 주입 (라인 76-89)

```python
preferred_category = state.get("preferred_category")
if preferred_category:
    vlm_input["preferred_category"] = preferred_category

recommender = _get_recommender()
rec_result = recommender.recommend(vlm_input, top_k=GRAPH_CONFIG["max_recommendations"])
recommendations = rec_result.get("recommendations", [])
```

#### 4. Guardrails 검증 (라인 94-110)

```python
guardrails = _get_guardrails()
try:
    guardrails.validate(
        recommendations=recommendations,
        vlm_input=vlm_input,
        requested_category=preferred_category,
    )
except GuardrailViolation as e:
    logger.error(f"가드레일 위반: {e.message}")
    return {"error": f"추천 제품 검증 중 문제가 발견되었습니다: {e.message}"}
```

**검증 규칙** ([harness/constraints/guardrails.py](../harness/constraints/guardrails.py)):
- 최소 1개 이상 추천 필수
- 카테고리 요청 시 → 추천 제품 중 최소 1개는 해당 카테고리
- Cross-product warnings 3개 이상 → 경고 (위험한 조합 과다)

---

## Product Analysis Agent (제품 성분 분석)

### 역할

**제품 사진 → VLM 성분 추출 → Graph RAG 매칭 → 효능/부작용/유사 제품 분석**

- VLM으로 제품 라벨에서 성분 목록 OCR + 파싱
- Graph RAG 지식 그래프와 매칭 (Fuzzy matching)
- 성분 간 시너지/충돌 감지
- 유사 제품 탐색
- 세션 추천 제품과 충돌 체크

### 구현 파일

[graphs/agents/product_analysis.py](../graphs/agents/product_analysis.py)

### 입력/출력

**입력**:
- `state["image_path"]`: 제품 라벨 사진 (필수)
- `state["vlm_input"]`: 이전 피부 분석 결과 (선택, 적합도 평가용)
- `state["recommendations"]`: 세션 추천 제품 (선택, 충돌 체크용)

**출력**:
```python
{
    "product_analysis": {
        "product_name": "닥터지 레드 블레미쉬 수딩 크림",
        "extracted_ingredients": ["niacinamide", "panthenol", "madecassoside", ...],
        "matched_ingredients": [
            {
                "name": "niacinamide",
                "original_text": "Niacinamide",
                "matched": True,
                "effects": ["여드름 완화", "미백", "모공 축소"],
                "side_effects": ["고농도 시 자극"],
                "recommended_for": ["지성", "여드름성"],
                "not_recommended_for": [],
                "mechanisms": "세포 대사 촉진, 멜라닌 생성 억제",
                "usage_tips": ["아침/저녁 사용 가능", "비타민C와 함께 사용 시 효과↑"]
            },
            ...
        ],
        "combinations": {
            "warnings": [  # 제품 내 성분 간 충돌
                {
                    "ingredient_a": "retinol",
                    "ingredient_b": "vitamin C",
                    "reason": "함께 사용 시 자극 가능",
                    "tip": "아침/저녁 분리 사용"
                }
            ],
            "synergies": [...]
        },
        "skin_suitability": "적합한 점: niacinamide의 여드름 완화 효과가 도움\n주의할 점: ...",
        "similar_products": [
            {
                "product_name": "이니스프리 그린티 씨드 세럼",
                "brand": "이니스프리",
                "category": "세럼",
                "shared_ingredients": ["niacinamide", "panthenol"],
                "shared_effects": ["미백", "진정"],
                "similarity_score": 0.85
            },
            ...
        ],
        "cross_product_conflicts": {  # 세션 추천 제품과 충돌
            "conflicts": [...],
            "synergies": [...]
        }
    },
    "final_response": "LLM 생성 분석 응답",
    "messages": [AIMessage(content="...")],
    "current_agent": "product_analysis",
    "image_path": None  # 사용 후 초기화
}
```

### 주요 로직

#### 1. VLM 성분 추출 (라인 356-376)

```python
from graphs.agents.skin_analysis import _get_vlm, _acquire_gpu, _gpu_lock

vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])
_acquire_gpu()
try:
    result = vlm.analyze_skin(image_path, prompt=PRODUCT_INGREDIENT_EXTRACTION_PROMPT)
finally:
    _gpu_lock.release()

raw_text = result.get("raw_response", "")
if "UNABLE_TO_READ" in raw_text:
    return {"error": "제품 라벨의 성분을 읽을 수 없습니다."}

product_name, ingredients = _extract_ingredients_from_text(raw_text)
```

**PRODUCT_INGREDIENT_EXTRACTION_PROMPT**:
```
제품 라벨 사진을 분석하여 다음 형식으로 응답하세요:
**Product Name:** [제품명]
**Ingredients:** [성분1, 성분2, 성분3, ...]

성분을 읽을 수 없으면: **Ingredients:** UNABLE_TO_READ
```

#### 2. Graph RAG 매칭 (Fuzzy, 라인 54-97)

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
            # 그래프에서 효능/부작용/팁 조회
            effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_id, "HAS_EFFECT")]
            ...
            matched.append({"name": node.get("name"), "matched": True, ...})
        else:
            matched.append({"name": ing_name, "matched": False})

    return matched
```

#### 3. 성분 조합 분석 (라인 100-149)

```python
def _check_ingredient_combinations(matched_ingredients, idx):
    warnings = []
    synergies = []

    for i, (aid, aname) in enumerate(matched_ids):
        for bid, bname in matched_ids[i + 1:]:
            # BAD_COMBINATION 체크
            for _, tgt in idx.neighbors_out(aid, "BAD_COMBINATION"):
                if tgt["id"] == bid:
                    reason = _get_edge_prop(idx, aid, bid, "BAD_COMBINATION", "reason")
                    warnings.append({"ingredient_a": aname, "ingredient_b": bname, "reason": reason})

            # GOOD_COMBINATION 체크
            for _, tgt in idx.neighbors_out(aid, "GOOD_COMBINATION"):
                if tgt["id"] == bid:
                    synergies.append(...)

    return {"warnings": warnings, "synergies": synergies}
```

#### 4. 피부 적합도 평가 (라인 160-193)

```python
def _evaluate_skin_suitability(matched_ingredients, vlm_input):
    skin_type = vlm_input.get("skin_type", "")
    conditions = vlm_input.get("conditions", [])

    good_points = []
    caution_points = []

    for ing in matched_ingredients:
        # 피부 타입 비추천 체크
        if skin_type in ing.get("not_recommended_for", []):
            caution_points.append(f"{ing['name']}은(는) {skin_type} 피부에 비추천")

        # 피부 고민에 맞는 효능 체크
        needed_effects = CONDITION_TO_EFFECTS의 조건별 필요 효능
        matching_effs = set(ing.get("effects", [])) & needed_effects
        if matching_effs:
            good_points.append(f"{ing['name']}의 {', '.join(matching_effs)} 효과가 도움")

    return "적합한 점: ..." + "주의할 점: ..."
```

#### 5. 유사 제품 탐색 (라인 196-248)

```python
def _find_similar_products(matched_ingredients, idx, top_k=5):
    # 분석 제품의 성분 ID + 효능 수집
    matched_ids = set()
    matched_effects = set()
    for ing in matched_ingredients:
        ing_id = idx.ing_by_name.get(ing["name"])
        matched_ids.add(ing_id)
        for _, eff_node in idx.neighbors_out(ing_id, "HAS_EFFECT"):
            matched_effects.add(eff_node.get("name"))

    # 성분 공유하는 제품 찾기
    prod_info = defaultdict(lambda: {"shared_ings": [], "score": 0.0})
    for ing_id in matched_ids:
        for _, prod_node in idx.neighbors_in(ing_id, "CONTAINS_INGREDIENT"):
            prod_info[pid]["shared_ings"].append(ing_name)
            prod_info[pid]["score"] += 1.0

    # 효능 공유 시 점수 추가
    for prod_node in idx.nodes.get("review_products", []):
        for _, eff_node in idx.neighbors_out(pid, "PRODUCT_HAS_EFFECT"):
            if eff_node.get("name") in matched_effects:
                prod_info[pid]["score"] += 0.3

    # 점수 순 정렬
    sorted_prods = sorted(prod_info.items(), key=lambda x: -x[1]["score"])[:top_k]
    return results
```

#### 6. 세션 추천 제품 충돌 체크 (라인 251-336)

```python
def _check_conflicts_with_session_products(matched_ingredients, session_recommendations, idx):
    # 분석 제품 성분 ID
    analyzed_ids = {ing["name"]: ing_id for ing in matched_ingredients}

    # 추천 제품 성분 ID
    rec_ing_ids = {}
    for rec in session_recommendations:
        for ing_name in rec.get("key_ingredients", []):
            rec_ing_ids[ing_name] = (ing_id, rec["product"])

    conflicts = []
    synergies = []
    for a_name, a_id in analyzed_ids.items():
        for r_name, (r_id, r_prod) in rec_ing_ids.items():
            # BAD_COMBINATION 양방향 체크
            if has_bad_edge(a_id, r_id) or has_bad_edge(r_id, a_id):
                conflicts.append({
                    "analyzed_ingredient": a_name,
                    "recommended_ingredient": r_name,
                    "recommended_product": r_prod,
                    "reason": "...",
                })

    return {"conflicts": conflicts, "synergies": synergies}
```

#### 7. LLM 분석 응답 합성 (라인 459-467)

```python
llm = _get_llm()
prompt = PRODUCT_ANALYSIS_SYNTHESIS_PROMPT.format(
    product_info=product_info,
    ingredient_analysis=ingredient_analysis,
    skin_context=skin_context,
    similar_products_text=similar_text,
    cross_product_text=cross_text,
)
response = llm.invoke([{"role": "user", "content": prompt}])
```

**PRODUCT_ANALYSIS_SYNTHESIS_PROMPT 전략**:
- 제품 정보 → 성분 효능/부작용 → 피부 적합도 → 유사 제품 → 충돌 경고
- 구조화된 데이터를 자연스러운 한국어 응답으로 변환
- 충돌 있으면 강조, 시너지 있으면 긍정적 톤

---

## Comparison Agent (제품 비교)

### 역할

**2-3개 제품의 성분/효능/적합도를 비교 분석**

- 사용자 메시지에서 제품명 추출 (LLM)
- Graph RAG에서 제품 Fuzzy 매칭
- **추출 실패 시 토큰 겹침 폴백** — 네이버 SEO식 초장문 제품명이 조사("와/과")로 결합되고 공유 단어가 많으면 추출 LLM이 경계를 잘못 잘라 매칭이 깨진다. 이 경우 원본 메시지에서 **희소도(1/df) 가중 토큰 매칭**으로 제품을 직접 재탐색 (LLM 비의존)
- LLM으로 비교 분석 응답 생성

### 구현 파일

[graphs/agents/comparison.py](../graphs/agents/comparison.py)

### 입력/출력

**입력**:
- `state["comparison_products"]`: 제품명 리스트 (선택)
- 또는 `state["messages"]` 마지막 메시지에서 추출

**출력**:
```python
{
    "comparison_result": {
        "products": ["닥터지 레드 블레미쉬", "이니스프리 그린티 씨드 세럼"],
        "comparison_text": "LLM 생성 비교 분석 응답"
    },
    "final_response": "...",
    "messages": [AIMessage(content="...")],
    "current_agent": "comparison"
}
```

### 주요 로직

#### 1. 제품명 추출 (라인 131-144)

```python
product_names = state.get("comparison_products", [])

if not product_names:
    last_msg = ""
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            last_msg = msg.content
            break

    prompt = PRODUCT_SEARCH_PROMPT.format(user_message=last_msg)
    response = llm.invoke([{"role": "user", "content": prompt}])
    parsed = extract_json(response.content)
    product_names = parsed.get("products", [])
```

**PRODUCT_SEARCH_PROMPT 출력 형식**:
```json
{
  "products": ["닥터지 레드 블레미쉬 수딩 크림", "이니스프리 그린티 씨드 세럼"]
}
```

#### 2. Graph RAG Fuzzy 매칭 (라인 44-91)

```python
def _lookup_product(idx, product_name: str) -> dict:
    query = product_name.lower().strip()
    best_match = None
    best_score = 0

    for prod_node in idx.nodes.get("review_products", []):
        name_lower = prod_node.get("name", "").lower()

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
    return _enrich_product(idx, best_match)  # 성분/효능/부작용 부착
```

> **성분 조회 방향 주의**: `CONTAINS_INGREDIENT` 는 `제품 → 성분` 방향이므로
> 제품의 성분은 `neighbors_out(pid, "CONTAINS_INGREDIENT")` 로 조회한다.
> (과거 `neighbors_in` 오사용으로 성분이 항상 비어 있던 버그를 수정.)
> 효능/부작용은 제품 단위 엣지가 없어 **성분들의 효능을 집계**한다.

#### 2-1. 토큰 겹침 폴백 (`_token_overlap_match`)

LLM 제품명 추출이 2개 미만만 찾으면 원본 메시지에서 직접 재탐색:

```python
# 제품 토큰이 메시지에 '부분 문자열'로 등장하는지 검사 (한국어 조사 결합 대응)
matched = [t for t in prod_tokens if t in message.lower()]
# 매칭 토큰 중 하나 이상이 distinctive(df<=5, 1/df>=0.2)해야 후보 인정
#  → "EGF·재생크림" 같은 흔한 단어만 겹쳐 오매칭되는 것을 차단
score = sum(1.0 / doc_freq[t] for t in matched)   # 희소도 가중 합
```

- 예: `"...살렉스와 이지트라..."` → `살렉스`(df=1)·`이지트라`(df=1)로 두 제품 정확 복구
- 최소 2개까지만 보충하여 노이즈 3번째 제품 유입 방지

#### 3. LLM 비교 분석 (라인 177-193)

```python
product_details = "\n\n".join([_format_product_detail(p) for p in products])

skin_type = vlm_input.get("skin_type", "정상")
conditions = vlm_input.get("conditions", [])

prompt = COMPARISON_PROMPT.format(
    skin_type=skin_type,
    conditions=", ".join(conditions) if conditions else "미지정",
    product_details=product_details,
)

response = llm.invoke([{"role": "user", "content": prompt}])
```

**COMPARISON_PROMPT 전략**:
```
사용자 피부: {skin_type}, 고민: {conditions}

제품 상세:
{product_details}

다음 관점에서 비교 분석:
1. 성분 차이 (핵심 성분, 효능 중복/보완)
2. 사용자 피부 적합도
3. 부작용/주의사항
4. 추천 우선순위
```

---

## 라우팅 흐름도

### 시나리오 1: 피부 사진 업로드 + 추천

```mermaid
graph TD
    User[사용자: 피부 사진 업로드 + "추천해줘"]
    Supervisor[Supervisor: Fast Path - 이미지 감지]
    SkinAnalysis[Skin Analysis: VLM 분석]
    SupervisorRec[Supervisor: Planning]
    Recommendation[Recommendation: Graph RAG 추천]
    Synthesize[Supervisor: Synthesize]

    User --> Supervisor
    Supervisor -->|next_agent=skin_analysis| SkinAnalysis
    SkinAnalysis -->|vlm_input 반환| SupervisorRec
    SupervisorRec -->|next_agent=recommendation| Recommendation
    Recommendation -->|recommendations 반환| Synthesize
    Synthesize -->|final_response| User
```

### 시나리오 2: 텍스트 상담 → 추천

```mermaid
graph TD
    User[사용자: "요즘 여드름이 심해요"]
    Supervisor[Supervisor: Planning]
    Consultation[Consultation: 대화 시작]
    User2[사용자: "지성이고 모공도 넓어요"]
    Consultation2[Consultation: 정보 추출 완료]
    Recommendation[Recommendation: 추천]

    User --> Supervisor
    Supervisor -->|next_agent=consultation| Consultation
    Consultation -->|consultation_complete=False| User2
    User2 --> Consultation2
    Consultation2 -->|derived_conditions 반환| Recommendation
```

### 시나리오 3: 제품 성분 분석

```mermaid
graph TD
    User[사용자: 제품 사진 + "성분 분석해줘"]
    Supervisor[Supervisor: Fast Path - 이미지 + 키워드]
    ProductAnalysis[Product Analysis: VLM 성분 추출 + Graph RAG]
    Synthesize[Supervisor: Synthesize]

    User --> Supervisor
    Supervisor -->|next_agent=product_analysis| ProductAnalysis
    ProductAnalysis -->|product_analysis 반환| Synthesize
    Synthesize -->|final_response| User
```

### 시나리오 4: Observe 실패 → Hard Fallback

```mermaid
graph TD
    User[사용자: "추천해줘"]
    Supervisor[Supervisor: Planning]
    Observe[Observe: 피부 데이터 없음 감지]
    Fallback[Hard Fallback: intent=general]
    Consultation[Consultation: 상담으로 전환]

    User --> Supervisor
    Supervisor -->|intent=recommendation| Observe
    Observe -->|"조건 없음" → 폴백| Fallback
    Fallback -->|Guardrail → consultation| Consultation
```

### 시나리오 5: 루틴 가이드 요청 (Routine Agent)

```mermaid
graph TD
    User[사용자: "이 제품들 어떻게 써야 해?"]
    Supervisor[Supervisor: Fast Path - 루틴 키워드 감지]
    Routine[Routine Agent: 성분 기반 아침/저녁 루틴 생성]

    User --> Supervisor
    Supervisor -->|next_agent=routine| Routine
    Routine -->|아침/저녁 루틴 + 주의사항| User
```

---

## Routine Agent (루틴 생성)

> **추가일**: 2026-04-14
> **분리 이유**: 기존 synthesize_node 인라인 처리 → 루틴 관련 기능 확장 대비 독립화

### 역할

**추천 제품 + 사용자 기존 루틴 + 피부 분석 → 아침/저녁 스킨케어 루틴 생성**

- 성분 의존성 기반 도포 순서 결정 (수분 → 유분 원칙)
- 시간대 분리: 레티놀(밤), 비타민C(아침), AHA/BHA(밤, 주 2-3회)
- 기존 보유 제품 통합 (`current_routine` 필드)
- 흡수 대기 시간 안내 (세럼 1-3분, AHA 10-15분, 레티놀 20-30분)

### 구현 파일

- [graphs/agents/routine.py](../graphs/agents/routine.py)
- [graphs/prompts/routine_prompts.py](../graphs/prompts/routine_prompts.py)

### 입력/출력

**입력** (AgentState에서 읽음):
- `recommendations`: 추천된 제품 목록 (필수 — 없으면 안내 메시지 반환)
- `vlm_input` / `skin_analysis`: 피부 타입, 고민, 민감도
- `current_routine`: 사용자 기존 루틴 (Consultation에서 수집)

**출력**:
```python
{
    "final_response": "### 🌅 아침 루틴\n| 단계 | 제품 | ... |",
    "messages": [AIMessage(content=...)],
    "current_agent": "routine",
}
```

### 라우팅 트리거

**Fast Path 키워드** (`_ROUTINE_KEYWORDS`):
```python
{"도포", "순서", "루틴", "사용법", "아침 저녁"}
```
- 추천 결과 있을 때만 routine으로 라우팅
- 추천 결과 없으면 general로 폴백 (Observe에서 안내 메시지)

### 성분 순서 원칙 (ROUTINE_AGENT_PROMPT)

| 규칙 | 내용 |
|------|------|
| 도포 순서 | 클렌저 → 토너 → 에센스 → 세럼/앰플 → 크림 → SPF |
| 레티놀 | 밤 전용, 도포 후 20-30분 대기 |
| 비타민C | 아침 전용, 항산화 시너지 |
| AHA/BHA | 밤, 주 2-3회, 도포 후 10-15분 대기 |
| 레티놀 + AHA/BHA | 동시 사용 금지 (심한 자극) |

---

## 성능 최적화

### 1. Fast Path (LLM 호출 제거)

| 패턴 | 커버율 | 응답 시간 절감 |
|------|--------|---------------|
| 이미지 업로드 감지 | ~10% | 1.5초 → 0.05초 |
| 상담 연속 | ~5% | 1.5초 → 0.05초 |
| 키워드 기반 라우팅 | ~10-20% | 1.5초 → 0.05초 |
| **전체 Fast Path** | **~25-35%** | **30배 빠름** |

### 2. Planning LRU 캐싱

- 캐시 크기: 1,000개 (메모리 ~1-2MB)
- 캐시 히트율: 20-60% (사용 증가 시)
- 캐시 히트 시: **1.8초 → 0.05초** (36배 빠름)

### 3. Conversation Buffer Memory (메모리 압축)

> **추가일**: 2026-04-14

20턴 초과 시 오래된 메시지를 LLM으로 요약 → 단일 SystemMessage로 압축

```python
# graphs/utils.py
compress_messages(messages, llm, COMPRESSION_PROMPT, max_turns=20, keep_recent=6)
# → [SystemMessage("이전 대화 요약: ..."), ...최근 6개 메시지]
```

**적용 위치**:
- `consultation.py`: 상담 대화 빌드 전 (keep_recent=8)
- `supervisor.py` synthesize_node: 일반 응답 빌드 전 (keep_recent=6)

**폴백**: 요약 LLM 호출 실패 시 → `messages[-keep_recent:]` 그대로 사용 (graceful degradation)

**효과**: 장기 대화 시 LLM 컨텍스트 토큰 절약, OOM 방지

### 4. GPU Lock (VLM 직렬화)

```python
_gpu_lock = threading.Lock()
_GPU_TIMEOUT = 120  # 초

def _acquire_gpu(timeout: int = None):
    acquired = _gpu_lock.acquire(timeout=timeout or _GPU_TIMEOUT)
    if not acquired:
        raise RuntimeError(f"GPU 락 획득 실패")
```

**효과**:
- 동시 VLM 추론 방지 → VRAM OOM 회피
- 타임아웃으로 데드락 방지

### 4. 싱글톤 패턴

| 리소스 | 싱글톤 위치 | 메모리 절감 |
|--------|-----------|-----------|
| VLM 모델 | `skin_analysis.py:_vlm_instance` | 7GB+ VRAM |
| LLM | `supervisor.py:_llm`, `consultation.py:_llm`, ... | 각 Agent별 중복 제거 |
| Graph RAG Index | `comparison.py:_graph_index` | ~30MB |
| Recommender | `recommendation.py:_recommender` | ~50MB |
| Guardrails | `supervisor.py:_supervisor_guardrails`, `recommendation.py:_guardrails` | ~1MB |

**전체 메모리 절감**: ~100MB+ (Agent 6개 × 각 싱글톤)

### 5. 최근 메시지만 전달

```python
# Consultation: 최근 10개 메시지만
for msg in messages[-10:]:
    chat_msgs.append(...)

# Supervisor Synthesize: 최근 6개 메시지만
chat_msgs = [system_msg] + [... for m in msgs[-6:]]
```

**효과**:
- LLM 입력 토큰 절감 → 응답 속도 향상
- 긴 대화에서도 성능 일정

---

## 가드레일 시스템

### 구현 위치

[harness/constraints/guardrails.py](../harness/constraints/guardrails.py)

### SupervisorGuardrails (라우팅 검증)

```python
class SupervisorGuardrails:
    def validate(self, next_agent: str, state: AgentState):
        # Rule: 이미지 필수 Agent인데 이미지 없음
        if next_agent in ["skin_analysis", "product_analysis"]:
            if not state.get("image_path"):
                raise GuardrailViolation(
                    rule="image_required",
                    message=f"{next_agent}는 이미지가 필요합니다",
                    severity="error"
                )

        # Rule: 추천인데 피부 데이터 없음
        if next_agent == "recommendation":
            if not (state.get("vlm_input") or state.get("derived_conditions")):
                raise GuardrailViolation(
                    rule="data_required",
                    message="추천을 위한 피부 데이터가 없습니다",
                    severity="error"
                )
```

### RecommendationGuardrails (추천 결과 검증)

```python
class RecommendationGuardrails:
    def validate(self, recommendations: list, vlm_input: dict, requested_category: str):
        # Rule 1: 최소 1개 추천 필수
        if not recommendations or len(recommendations) == 0:
            raise GuardrailViolation(
                rule="min_recommendations",
                message="추천 제품이 없습니다",
                severity="error"
            )

        # Rule 2: 카테고리 요청 시 해당 카테고리 최소 1개
        if requested_category:
            has_category = any(r.get("category") == requested_category for r in recommendations)
            if not has_category:
                raise GuardrailViolation(
                    rule="category_mismatch",
                    message=f"{requested_category} 카테고리 제품이 없습니다",
                    severity="warning"
                )

        # Rule 3: Cross-product warnings 과다 (위험한 조합)
        warnings = len(vlm_input.get("cross_product_warnings", []))
        if warnings >= 3:
            raise GuardrailViolation(
                rule="excessive_conflicts",
                message=f"추천 제품 간 충돌이 {warnings}개로 과다합니다",
                severity="warning"
            )
```

### 가드레일 위반 처리

#### Supervisor (라인 423-440)

```python
try:
    guardrails.validate(next_agent=intent, state=state)
except GuardrailViolation as e:
    if "image_required" in e.rule:
        intent = "general"
        followup_suggestion = "해당 기능을 사용하려면 이미지를 업로드해주세요."
    elif "data_required" in e.rule:
        intent = "consultation"
        followup_suggestion = "먼저 피부 상태를 파악하기 위해 상담을 진행하겠습니다."
```

**전략**: 에러 메시지 대신 **안전한 폴백 Agent로 자동 전환** + 사용자 안내

#### Recommendation (라인 94-110)

```python
try:
    guardrails.validate(recommendations=recommendations, vlm_input=vlm_input, ...)
except GuardrailViolation as e:
    return {
        "error": f"추천 제품 검증 중 문제가 발견되었습니다: {e.message}\n\n"
                 "더 안전한 추천을 위해 피부 정보를 다시 확인해주세요.",
    }
```

**전략**: 검증 실패 시 추천 결과 반환하지 않고 에러 응답

---

## 요약

### Agent 역할 분리

| Agent | 전문성 | 대체 불가 이유 |
|-------|--------|---------------|
| **Supervisor** | 라우팅 + 응답 합성 | Planning + ReAct로 맥락 이해 필요 |
| **Skin Analysis** | VLM 피부 분석 | 이미지 → 조건 추출은 Vision LLM만 가능 |
| **Consultation** | 대화 정보 추출 | 멀티턴 대화 맥락 유지 필요 |
| **Recommendation** | Graph RAG 추천 | 지식 그래프 탐색 로직 |
| **Product Analysis** | VLM + Graph RAG | 성분 OCR + 그래프 매칭 복합 |
| **Comparison** | 제품 비교 | Fuzzy 매칭 + LLM 비교 생성 |

### 성능 최적화 효과

| 최적화 | 적용률 | 응답 시간 개선 |
|--------|--------|---------------|
| Fast Path | 25-35% | 1.5초 → 0.05초 (30배) |
| Planning 캐싱 | 20-60% | 1.8초 → 0.05초 (36배) |
| GPU Lock | 100% (VLM) | VRAM OOM 방지 |
| 싱글톤 | 100% | ~100MB 메모리 절감 |

### 주요 설계 원칙

1. **명확한 역할 분리**: 각 Agent가 하나의 전문 작업만 수행
2. **공유 상태**: `AgentState` TypedDict로 Agent 간 데이터 전달
3. **폴백 우선**: 에러 시 안전한 대안 Agent로 자동 전환
4. **사용자 중심**: 기술적 에러 대신 친절한 안내 메시지
5. **성능 최적화**: Fast Path, 캐싱, 싱글톤으로 응답 속도 30배 이상 향상

---

## 최근 변경 (2026-06-11)

### Skin Analysis Agent
- **VLM 한국어 출력 + 표준 카테고리**: 프롬프트가 진단명을 한국어 표준 카테고리 12종으로 제약 → 화면 한글화 + 추천 엔진 직접 연동 (상세: [BACKEND.md Changelog](BACKEND.md))
- **성분 효능 매핑**: 추천 성분에서 부형제 제외 후 `ingredient_efficacy`(RAG + 보강 사전)를 응답에 포함 → 프론트 hover 툴팁
- 출력 표는 LLM 호출 없이 Python으로 생성(synthesize), 프론트는 전용 카드로 렌더

### Recommendation Agent
- 추천 결과에 `image_url`(로컬 제품 사진 우선/CDN 폴백)·`product_link`·`price`·`ingredient_efficacy` 추가
- **변별력 개선**: 점수 동점 해소(보조 점수) + 추천 이유 차별화(매칭 성분 + 제품 고유 성분 강조)
- **추천 5개 통일**: 요약문 숫자·화면·데이터 일치 (`max_recommendations=5`)
- **세션 휘발/격리**: `conditions`로 vlm_input 복원하되, 자유 텍스트 상담은 conditions 제외 → 이전 분석이 새 상담 오염 방지

### Consultation Agent
- **상담 흐름 결정화**: 다단계 LLM 질문(설문→루틴→제품종류) 무한 루프 제거 → 결정적 2단계(설문 파싱 → 제품 종류 버튼 → 추천 라우팅)

### Synthesize (Supervisor)
- 피부 분석 응답을 마크다운 표 LLM 생성 → **Python 직접 생성 + 간결 요약**으로 변경 (LLM 호출 ~52초 제거)

---

**다음 단계**: [ARCHITECTURE.md](./ARCHITECTURE.md)에서 전체 시스템 구조 확인
