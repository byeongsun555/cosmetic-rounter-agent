# 에이전트 시스템

## 개요

LangGraph 기반 멀티 노드 시스템 (Note: 진정한 멀티 에이전트가 아닌 Orchestrator + Worker 노드 패턴)

### 아키텍처 패턴
- **Supervisor (Orchestrator)**: 의도 분류 및 라우팅 (Planning + ReAct)
- **Worker Nodes**: 특화된 작업 수행 (상담, VLM, 추천, 비교, 성분 분석, 일반 답변)
- **State**: AgentState (TypedDict) 공유 상태

## 에이전트 목록

### 1. Supervisor Agent

**역할**: 사용자 의도를 분류하고 적절한 워커 노드로 라우팅

**파일**: `graphs/agents/supervisor.py`

**라우팅 전략** (우선순위 순):

#### Fast Path 1: 이미지 업로드
```python
if state.get("image_path"):
    image_type = _classify_image_type(state["image_path"])
    if image_type == "skin":
        return "vlm"  # 피부 이미지 → VLM 분석
    elif image_type == "product":
        return "product_analysis"  # 제품 라벨 → 성분 분석
```

#### Fast Path 2: 상담 진행 중
```python
if not state.get("consultation_complete"):
    return "consultation"  # 상담 완료까지 계속 상담
```

#### Fast Path 3: 키워드 기반 라우팅 (NEW)
```python
msg_lower = user_message.lower()

# 비교 요청
if any(kw in msg_lower for kw in ["비교", "뭐가 더", "어떤 게 낫", "차이", "vs"]):
    return "comparison"

# 루틴 가이드 (추천 결과 있을 때)
if any(kw in msg_lower for kw in ["도포", "순서", "루틴", "사용법"]):
    if state.get("recommendations"):
        return "general"

# 추천 요청
if any(kw in msg_lower for kw in ["추천", "제품 추천", "세럼", "크림", "토너"]):
    if state.get("vlm_input") or state.get("skin_analysis"):
        return "recommendation"  # 피부 정보 있음
    else:
        return "consultation"  # 피부 정보 없음 → 상담 유도
```

#### Planning (Fallback)
```python
# LLM 호출하여 의도 분류 (캐싱 적용)
cached = _planning_cache.get(last_msg, context)
if cached:
    return cached  # 캐시 히트

# LLM 호출
prompt = PLANNING_PROMPT.format(
    last_msg=last_msg,
    has_image=bool(image_path),
    conditions=conditions,
    recommendations=bool(recommendations),
    ...
)
response = llm.invoke([{"role": "system", "content": prompt}, ...])
parsed = extract_json(response.content)  # {"agent": "recommendation", "reason": "..."}

# 캐시 저장
_planning_cache.set(last_msg, context, parsed)
```

**성능 최적화**:
- Fast Path 커버율: 25-35% (LLM 호출 제거)
- Planning 캐싱: 20-60% 히트율 (1.8초 → 0.05초)

**Planning Prompt 구조**:
```
당신은 사용자 의도를 분류하는 Planning Agent입니다.

[Available Agents]
- consultation: 피부 타입, 고민, 민감도 문진
- vlm: 이미지 기반 피부 분석
- recommendation: 제품 추천
- comparison: 제품 비교
- product_analysis: 성분 분석
- general: 일반 답변

[Context]
- has_image: {has_image}
- conditions: {conditions}
- recommendations: {recommendations}
...

[User Message]
{last_msg}

JSON 형식으로 응답:
{{"agent": "...", "reason": "..."}}
```

---

### 2. Consultation Agent

**역할**: 사용자의 피부 타입, 고민, 민감도를 대화형으로 수집

**파일**: `graphs/agents/consultation.py`

**입력**:
- `messages`: 대화 히스토리
- `user_skin_type`, `user_concerns`, `user_sensitivity`: 이미 제공된 정보

**출력**:
- `final_response`: 상담 응답 (질문 또는 완료 메시지)
- `vlm_input`: 수집 완료 시 VlmInput 객체
- `consultation_complete`: True (완료 시)

**상담 프로세스**:

1. **초기 정보 확인**
```python
missing = []
if not skin_type: missing.append("피부 타입")
if not concerns: missing.append("피부 고민")
if not sensitivity: missing.append("민감도")
```

2. **대화형 수집**
```python
if len(missing) > 0:
    # LLM에게 자연스러운 질문 생성 요청
    prompt = f"다음 정보를 물어보세요: {', '.join(missing)}"
    response = llm.invoke(...)
    return {"final_response": response, "consultation_complete": False}
```

3. **정보 추출**
```python
# LLM으로 대화에서 정보 추출
extraction_prompt = """
대화에서 다음 정보를 추출하세요:
- skin_type: oily/dry/combination/normal
- concerns: [acne, wrinkles, dark_spots, ...]
- sensitivity: low/normal/high

JSON 형식: {{"skin_type": "...", "concerns": [...], "sensitivity": "..."}}
"""
extracted = llm.invoke(...)
```

4. **완료 처리**
```python
return {
    "vlm_input": VlmInput(
        skin_type=skin_type,
        conditions=concerns,
        sensitivity=sensitivity
    ),
    "consultation_complete": True,
    "final_response": "정보 수집 완료! 제품을 추천해드릴까요?"
}
```

**프롬프트 전략**: Few-shot learning (예제 대화 포함)

---

### 3. Skin Analysis Agent (VLM 기반)

**역할**: 피부 이미지 분석 (MiniCPM-V-2_6 VLM 사용)

**파일**: `graphs/agents/skin_analysis.py`
**라우팅 키**: `"skin_analysis"` (supervisor에서 `next_agent = "skin_analysis"`로 라우팅)

**입력**:
- `image_path`: 업로드된 이미지 경로
- `user_skin_type`, `user_concerns`, `user_sensitivity`: 추가 정보

**출력**:
- `vlm_raw`: VLM 원본 응답
- `skin_analysis`: SkinAnalysis 객체 (conditions, severity, ingredients, condition_details)
- `vlm_input`: VlmInput 객체 (추천에 사용)
- `final_response`: 분석 결과 요약

**처리 과정**:

1. **VLM 추론**
```python
prompt = """
이미지를 분석하여 피부 상태를 영어로 진단하세요.
다음 항목을 포함하세요:
- conditions: [acne, wrinkles, dark_spots, ...]
- severity: Mild/Moderate/Severe
- condition_details: [{"condition": "acne", "severity": "Moderate"}, ...]
- recommended_ingredients: [...]

JSON 형식으로 응답하세요.
"""

vlm_result = vlm.generate(image, prompt)
```

2. **후처리**
```python
# Condition 번역 (영어 → 한국어)
translated = translate_conditions(raw_conditions)

# Condition별 severity 매핑
condition_details = [
    ConditionDetail(condition=c, severity=s)
    for c, s in zip(conditions, severities)
]
```

3. **VlmInput 생성**
```python
vlm_input = VlmInput(
    skin_type=inferred_skin_type or user_skin_type,
    conditions=translated_conditions,
    sensitivity=inferred_sensitivity or user_sensitivity
)
```

**성능**: MLX 가속 (M1/M2/M3 Mac) 또는 CUDA (NVIDIA GPU)

---

### 4. Recommendation Agent

**역할**: Graph RAG 기반 화장품 추천

**파일**: `graphs/agents/recommendation.py`

**입력**:
- `vlm_input`: 피부 정보 (VlmInput)
- `skin_analysis`: 피부 분석 (선택)

**출력**:
- `recommendations`: Recommendation[] (최대 5개)
- `final_response`: 추천 설명

**추천 알고리즘** (GraphRAGRecommender):

1. **Condition → Effects 매핑**
```python
needed_effects = map_condition_to_effects(conditions)
# 예: ["Acne", "Oily"] → ["Anti-Acne", "Sebum Control", "Pore Care"]
needed_effects_set = set(needed_effects)  # O(1) 검색
```

2. **그래프 탐색 (BFS)**
```python
# 효능 노드에서 시작
for effect in needed_effects_set:
    effect_node = idx.eff_by_name.get(effect)
    if not effect_node:
        continue

    # 제품 노드 탐색 (RECOMMENDED_FOR 엣지)
    for etype, prod_id in idx.out_edges[effect_node["id"]]:
        if etype != "RECOMMENDED_FOR":
            continue

        product_node = idx.node_by_id[prod_id]
        # 스코어 계산
```

3. **스코어링**
```python
score = 0.0

# 효능 매칭 (가중치: 1.0)
matched_effects = [e for e in product_effects if e in needed_effects_set]
score += len(matched_effects) * 1.0

# 피부 타입 매칭 (가중치: 0.5)
if user_skin_type in product_skin_types:
    score += 0.5

# 민감도 고려 (가중치: -0.3)
if user_sensitivity == "high" and product_irritants:
    score -= 0.3

# 성분 조합 경고 (가중치: -1.0)
for conflict in bad_combinations:
    if has_conflict(product, conflict):
        score -= 1.0
```

4. **Top-N 정렬**
```python
recommendations = sorted(candidates, key=lambda x: x["score"], reverse=True)[:5]
```

**성능 최적화**:
- 엣지 인덱싱: O(976) → O(1) (2-4초 → 2-4ms)
- Set 검색: O(n) → O(1) (50-100ms 절약)

---

### 5. Comparison Agent

**역할**: 2개 이상의 제품 비교

**파일**: `graphs/agents/comparison.py`

**입력**:
- `comparison_products`: 비교할 제품명 리스트
- `vlm_input`: 사용자 피부 정보

**출력**:
- `comparison_result`: ComparisonResult (products, comparison_text)
- `final_response`: 비교 결과

**비교 항목**:
- 효능 차이 (각 제품이 해결하는 고민)
- 성분 차이 (주요 성분 비교)
- 피부 타입 적합성
- 가격대 (추가 예정)
- 사용자 피부에 더 적합한 제품 추천

**LLM 프롬프트**:
```python
prompt = f"""
다음 제품들을 비교하세요:
{product_details}

사용자 피부 정보:
- 타입: {skin_type}
- 고민: {concerns}
- 민감도: {sensitivity}

비교 항목:
1. 효능 차이
2. 성분 차이
3. 피부 타입 적합성
4. 추천 제품 (사용자에게 더 적합한 것)
"""
```

---

### 6. Product Analysis Agent

**역할**: 제품 라벨 이미지에서 성분 추출 및 분석

**파일**: `graphs/agents/product_analysis.py`

**입력**:
- `image_path`: 제품 라벨 이미지

**출력**:
- `product_analysis`: ProductAnalysis (성분, 조합 경고, 유사 제품)
- `final_response`: 분석 결과

**처리 과정**:

1. **OCR (VLM)**
```python
prompt = "이미지에서 제품명과 성분 리스트를 추출하세요."
ocr_result = vlm.generate(image, prompt)
```

2. **성분 매칭 (Graph RAG)**
```python
for ingredient_text in extracted_ingredients:
    # 지식 그래프에서 성분 노드 검색
    ing_node = idx.ing_by_name.get(normalize(ingredient_text))
    if ing_node:
        matched_ingredients.append({
            "name": ing_node["name"],
            "effects": ing_node["effects"],
            "side_effects": ing_node["side_effects"],
            ...
        })
```

3. **조합 분석**
```python
# BAD_COMBINATION 엣지 확인
warnings = []
for i, ing_a in enumerate(matched_ingredients):
    for ing_b in matched_ingredients[i+1:]:
        conflict = get_bad_combination(ing_a, ing_b)  # O(1) 조회
        if conflict:
            warnings.append(conflict)

# GOOD_COMBINATION 엣지 확인
synergies = []
...
```

4. **유사 제품 추천**
```python
# 공통 성분이 많은 제품 찾기
similar_products = find_similar_by_ingredients(matched_ingredients)
```

---

### 7. General Agent (Synthesize 통합)

**역할**: 일반 질의응답 (루틴 가이드, FAQ 등)

**파일**: `graphs/agents/supervisor.py` (synthesize_node 함수 내부)
**라우팅 키**: `"general"`

**구현 특징**:
- 독립된 파일 없음 (복잡한 로직이 필요 없어서 synthesize 단계에 통합)
- `synthesize_node()` 함수에서 `next_agent == "general"` 조건으로 처리
- 루틴 가이드 감지 시 전용 프롬프트 사용

**입력**:
- `messages`: 대화 히스토리
- `recommendations`: 추천 결과 (있을 경우)

**출력**:
- `final_response`: 답변

**처리** (supervisor.py 라인 451-510):
```python
if state.get("next_agent") == "general":
    llm = _get_llm()
    msgs = state.get("messages", [])

    # 루틴 가이드 감지: 이전 추천 결과 + 사용법/루틴 키워드
    last_user_msg = ""
    for msg in reversed(msgs):
        if isinstance(msg, HumanMessage):
            last_user_msg = msg.content
            break

    recs = state.get("recommendations", [])
    routine_keywords = {"루틴", "사용법", "사용 순서", "도포 순서", ...}
    is_routine_request = recs and any(kw in last_user_msg for kw in routine_keywords)

    if is_routine_request:
        # 루틴 가이드 전용 프롬프트 (ROUTINE_GUIDE_PROMPT)
        prompt = ROUTINE_GUIDE_PROMPT.format(
            skin_context=skin_context,
            products_info=products_info,
        )
        response = llm.invoke([{"role": "user", "content": prompt}])
    else:
        # 일반 질문 응답 (GENERAL_RESPONSE_PROMPT)
        system_msg = {"role": "system", "content": GENERAL_RESPONSE_PROMPT}
        chat_msgs = [system_msg] + [...]
        response = llm.invoke(chat_msgs)

    return {"final_response": response.content}
```

---

### 8. Synthesize Node (최종 응답 합성)

**역할**: 모든 에이전트의 결과를 사용자 친화적인 한국어 응답으로 변환

**파일**: `graphs/agents/supervisor.py` (synthesize_node 함수)
**그래프 위치**: 모든 에이전트 → supervisor 루프 → synthesize → END

**입력**:
- `current_agent`: 마지막 실행된 에이전트
- `recommendations`, `skin_analysis`, `comparison_result`, `product_analysis` 등

**출력**:
- `final_response`: 최종 사용자 응답
- `messages`: AIMessage 추가

**처리 로직** (supervisor.py 라인 423-600):

1. **에러 처리**
```python
if state.get("error"):
    return {"final_response": f"죄송합니다, 처리 중 문제가 발생했습니다: {state['error']}"}
```

2. **상담 진행 중** (consultation_complete=False)
```python
if agent == "consultation" and not state.get("consultation_complete", True):
    # 상담 Agent가 이미 메시지 추가함 → 그대로 반환
    return {"final_response": last_ai_message}
```

3. **General 요청** (루틴 가이드 or 일반 질문)
```python
if state.get("next_agent") == "general":
    # 위 섹션 7 참고
```

4. **추천 결과 요약** (recommendations 있고 current_agent=recommendation)
```python
if recs and agent == "recommendation":
    # LLM으로 간결한 요약 생성 (RECOMMENDATION_SUMMARY_PROMPT)
    # 이유: 프론트엔드 RecommendationCard가 구조화된 데이터로 표시
    # LLM이 같은 내용 반복할 필요 없음
    prompt = RECOMMENDATION_SUMMARY_PROMPT.format(
        skin_context=skin_context,
        rec_count=len(recs),
        warnings_text=warnings_text,
        synergies_text=synergies_text,
    )
    response = llm.invoke([{"role": "user", "content": prompt}])
    response_text += "\n\n💡 추천 제품의 사용 순서와 루틴이 궁금하시면 말씀해주세요!"
    return {"final_response": response_text}
```

5. **분석/비교 결과 합성** (추천 없음)
```python
# skin_analysis, comparison_result, consultation_summary 등을 수집
result_parts = [...]
agent_result = "\n\n".join(result_parts)

# LLM으로 자연어 응답 생성 (SYNTHESIS_PROMPT)
prompt = SYNTHESIS_PROMPT.format(agent_result=agent_result)
response = llm.invoke([{"role": "user", "content": prompt}])
return {"final_response": response.content}
```

**디자인 이유**:
- 각 에이전트는 구조화된 데이터만 반환 (JSON)
- Synthesize가 사용자 친화적 텍스트로 변환
- 프롬프트 일관성 유지 (중복 제거)

---

## 상태 관리 (AgentState)

```python
class AgentState(TypedDict):
    # 대화
    messages: list[BaseMessage]

    # 라우팅
    next_agent: str | None
    current_agent: str | None

    # 사용자 입력
    image_path: str | None
    user_skin_type: str | None
    user_concerns: list[str] | None
    user_sensitivity: str | None
    comparison_products: list[str] | None

    # 상담
    consultation_complete: bool

    # VLM
    vlm_raw: dict | None
    skin_analysis: SkinAnalysis | None
    vlm_input: VlmInput | None

    # 추천
    recommendations: list[Recommendation] | None
    needed_effects: list[str] | None
    ingredient_knowledge: dict | None

    # 성분 분석
    product_analysis: ProductAnalysis | None

    # 비교
    comparison_result: ComparisonResult | None

    # 응답
    final_response: str
    error: str | None
```

---

## 그래프 구조

**실제 구현** (graphs/workflow.py):

```python
# 노드 추가
graph.add_node("supervisor", supervisor_node)
graph.add_node("consultation", consultation_node)
graph.add_node("skin_analysis", skin_analysis_node)  # VLM 기반
graph.add_node("recommendation", recommendation_node)
graph.add_node("comparison", comparison_node)
graph.add_node("product_analysis", product_analysis_node)
graph.add_node("synthesize", synthesize_node)  # 최종 응답 합성

# 주의: "general"은 독립 노드가 아님 (synthesize 내부에서 처리)

# 시작 → supervisor
graph.add_edge(START, "supervisor")

# supervisor → 각 에이전트 (조건부 라우팅)
graph.add_conditional_edges(
    "supervisor",
    lambda state: state["next_agent"],
    {
        "consultation": "consultation",
        "skin_analysis": "skin_analysis",  # "vlm" 아님!
        "recommendation": "recommendation",
        "comparison": "comparison",
        "product_analysis": "product_analysis",
        "general": "synthesize",  # general은 바로 synthesize로
        END: END,
    }
)

# 모든 에이전트 → supervisor (루프)
for node in ["consultation", "skin_analysis", "recommendation", "comparison", "product_analysis"]:
    graph.add_edge(node, "supervisor")

# supervisor → synthesize (종료 조건)
graph.add_conditional_edges(
    "supervisor",
    lambda state: "synthesize" if state.get("should_end") else "supervisor",
    {"synthesize": "synthesize", "supervisor": "supervisor"}
)

# synthesize → END
graph.add_edge("synthesize", END)
```

**실제 흐름 예시**:
```
START
  → supervisor (Planning)
  → skin_analysis (이미지 분석)
  → supervisor (Planning)
  → recommendation (제품 추천)
  → supervisor (종료 판단)
  → synthesize (응답 합성)
  → END
```

---

## 참고 문서

- [ARCHITECTURE.md](./ARCHITECTURE.md) - 시스템 전체 아키텍처
- [docs/design-docs/performance-optimization.md](./docs/design-docs/performance-optimization.md) - 성능 최적화
- [README.md](../README.md) - 사용법
