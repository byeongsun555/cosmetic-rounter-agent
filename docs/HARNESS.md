# Harness Engineering 가이드

**작성일**: 2026-04-07
**최종 업데이트**: 2026-04-17

---

## 📋 개요

Harness Engineering은 AI 에이전트 시스템의 **신뢰성, 안전성, 일관성**을 보장하는 엔지니어링 패턴입니다.

본 프로젝트는 OpenAI의 Harness 3-Pillar 패턴을 채택:

```
┌─────────────────────────────────────────┐
│         Harness Engineering             │
├─────────────────────────────────────────┤
│ 1. Context (관찰성)                      │
│    → observability.py                    │
├─────────────────────────────────────────┤
│ 2. Constraints (제약)                    │
│    → guardrails.py                       │
├─────────────────────────────────────────┤
│ 3. Entropy (일관성)                      │
│    → consistency_checker.py              │
└─────────────────────────────────────────┘
```

---

## 🔍 현재 구현 현황

### 1. Context Engineering - Observability

**파일**: [harness/context/observability.py](../harness/context/observability.py)

**목적**: 에이전트 실행을 실시간으로 추적하고 메트릭 수집

**구현된 기능**:

```python
# 사용 예시
from harness.context.observability import get_observer

observer = get_observer()

@observer.track("recommendation")
def recommendation_agent(state):
    # 에이전트 로직
    return result
```

**수집 메트릭**:
- ✅ **호출 횟수** (calls): 에이전트별 실행 횟수
- ✅ **응답 시간** (durations): 평균/최소/최대 응답 시간
- ✅ **에러율** (errors): 실패한 호출 비율
- ✅ **캐시 히트율** (cache_hits): Planning 캐시 효율성
- ✅ **세션 히스토리**: 세션별 에이전트 호출 순서 추적

**통합 현황**:
- ✅ Supervisor (supervisor.py)
- ✅ Skin Analysis (skin_analysis.py)
- ✅ Recommendation (recommendation.py)
- ✅ Consultation (consultation.py)
- ✅ Comparison (comparison.py)
- ✅ Product Analysis (product_analysis.py)
- ✅ General (general.py)

**예시 로그**:
```
[Harness] supervisor | 45.3ms | ✅ SUCCESS
[Harness] recommendation | 1234.5ms | ✅ SUCCESS
[Harness] consultation | 89.2ms | ❌ ERROR: Invalid state
```

**메트릭 조회**:
```python
metrics = observer.get_metrics()
# {
#   "supervisor": {
#     "calls": 150,
#     "avg_duration_ms": 45.3,
#     "errors": 2,
#     "error_rate": 0.013,
#     "cache_hit_rate": 0.42
#   },
#   ...
# }
```

---

### 2. Architecture Constraints - Guardrails

**파일**: [harness/constraints/guardrails.py](../harness/constraints/guardrails.py)

**목적**: 에이전트 출력 검증 및 안전성 보장

#### 2.1 RecommendationGuardrails

**검증 항목**:

1. **최소 품질 기준**
   - 추천 점수 ≥ 0.3 (30%)
   - 낮은 점수 제품 자동 필터링

2. **금지 성분 체크**
   ```python
   BANNED_INGREDIENTS = ["수은", "납", "파라벤", "타르색소"]
   ```
   - 안전성 위협 성분 차단

3. **피부 타입 적합성**
   ```python
   SKIN_TYPE_RESTRICTIONS = {
       "지성": ["오일", "버터", "시어버터"],
       "건성": ["알코올", "변성알코올"],
       "민감성": ["레티놀", "향료", "벤조일퍼옥사이드"]
   }
   ```
   - 피부 타입별 부적합 성분 차단

4. **카테고리 일치성**
   - 사용자가 "세럼" 요청 시 "크림" 추천 방지

**사용 예시**:
```python
from harness.constraints.guardrails import RecommendationGuardrails

guardrail = RecommendationGuardrails()

try:
    guardrail.validate(
        recommendations=results,
        vlm_input={"skin_type": "지성", "sensitivity": "민감"},
        requested_category="세럼"
    )
except GuardrailViolation as e:
    logger.error(f"추천 거부: {e.message}")
    # 사용자에게 안전한 대체 응답 제공
```

#### 2.2 SupervisorGuardrails

**검증 항목**:

1. **유효한 에이전트 선택**
   ```python
   VALID_AGENTS = {
       "supervisor", "skin_analysis", "recommendation",
       "consultation", "comparison", "product_analysis", "general"
   }
   ```

2. **이미지 필수 에이전트**
   - `skin_analysis`, `product_analysis`는 이미지 필수
   - 이미지 없이 호출 시 차단

3. **추천 전제조건**
   - `recommendation`은 피부 분석 데이터 필수
   - 데이터 없이 호출 시 상담으로 유도

**사용 예시**:
```python
from harness.constraints.guardrails import SupervisorGuardrails

guardrail = SupervisorGuardrails()

try:
    guardrail.validate(
        next_agent="skin_analysis",
        state={"image_path": None, ...}
    )
except GuardrailViolation as e:
    logger.error(f"라우팅 거부: {e.message}")
    # Fallback: 상담 에이전트로 전환
```

**통합 현황**:
- ✅ Supervisor (라우팅 검증)
- ✅ Recommendation (추천 검증)
- ✅ Comparison (2026-04-17 추가)
- ✅ Product Analysis (2026-04-17 추가)
- ✅ Consultation (2026-04-17 추가)
- ✅ Routine (2026-04-17 추가)

#### 2.3 ComparisonGuardrails (2026-04-17)

**검증 항목**:

1. **최소 제품 수** — 2개 미만이면 차단
2. **중복 제품명** — 동일 제품 비교 시도 차단 (대소문자/공백 무시)

```python
from harness.constraints.guardrails import ComparisonGuardrails, GuardrailViolation

try:
    ComparisonGuardrails().validate_products(["닥터지", "닥터지"])
except GuardrailViolation as e:
    # rule="duplicate_products"
    return {"final_response": e.message, ...}
```

#### 2.4 ProductAnalysisGuardrails (2026-04-17)

**검증 항목**:

1. **VLM 추출 결과 유효성** — 성분 목록이 비어있으면 차단

```python
from harness.constraints.guardrails import ProductAnalysisGuardrails

ProductAnalysisGuardrails().validate_vlm_result(product_name, ingredients)
# 성분 없으면 GuardrailViolation("no_ingredients_extracted") 발생
```

#### 2.5 ConsultationGuardrails (2026-04-17)

**검증 항목**:

1. **의료 처방/진단 키워드 감지** — Hard 차단이 아닌 안내 문구 추가 방식

```python
MEDICAL_KEYWORDS = [
    "처방", "진단", "치료", "수술", "시술", "레이저",
    "스테로이드", "항생제", "피부과", "병원", "약 처방", ...
]
```

감지 시 응답 하단에 자동 추가:
```
> ⚕️ 참고: 피부 질환의 진단·처방·치료는 반드시 피부과 전문의와 상담하세요.
```

#### 2.6 RoutineGuardrails (2026-04-17)

**검증 항목**:

1. **추천 결과 전제조건** — recommendations가 없으면 루틴 생성 차단

```python
from harness.constraints.guardrails import RoutineGuardrails

RoutineGuardrails().validate_state(recommendations)
# 빈 리스트면 GuardrailViolation("no_recommendations") 발생
```

---

### 3. Entropy Management - Consistency Checker

**파일**: [harness/entropy/consistency_checker.py](../harness/entropy/consistency_checker.py)

**목적**: 문서-코드 간 일관성 검증으로 "엔트로피(무질서)" 방지

**검증 항목**:

1. **에이전트 존재성**
   - ARCHITECTURE.md에 명시된 에이전트가 실제 구현되었는가?
   - 구현은 있지만 문서화 안 된 에이전트 감지 (경고)

2. **AgentState 일관성**
   - `graphs/state.py`에 정의된 필드만 사용하는가?
   - 문서화 안 된 필드 사용 시 경고

3. **문서화 완성도**
   - 모든 에이전트가 README.md 또는 ARCHITECTURE.md에 설명되었는가?

**CLI 사용법**:
```bash
# 일관성 검증 실행
python -m harness.entropy.consistency_checker

# 예시 출력
🔍 Harness Consistency Check
══════════════════════════════════════════════════════════════════════

✅ 모든 일관성 검증 통과!

# 또는 위반 발견 시
⚠️  3개의 위반 발견:

  ❌ [agent_existence] 문서에는 있지만 구현 안 됨: new_agent
  ⚠️ [agent_state] AgentState에 없는 필드 사용: custom_field
  ℹ️ [documentation] 에이전트 'helper'가 문서에 설명되지 않음

📊 요약: Error 1, Warning 1, Info 1
```

**프로그래밍 사용**:
```python
from harness.entropy.consistency_checker import ConsistencyChecker

checker = ConsistencyChecker()
violations = checker.check_all()

for v in violations:
    print(v.severity, v.category, v.message)
```

---

## 🚀 Claude Code Harness 패턴 비교

### Claude Code에서 사용하는 Harness 기법

Claude Code는 내부적으로 고급 harness 패턴을 사용합니다. 공개된 정보와 모범 사례를 기반으로 한 비교:

#### 1. Context Engineering 고급 기법

| 기법 | 현재 구현 | Claude Code 패턴 | 적용 가능성 |
|------|-----------|-----------------|------------|
| **외부 Tracing 통합** | ❌ | ✅ (LangSmith, LangFuse) | 🟢 권장 |
| **토큰 사용량 추적** | ❌ | ✅ (비용 모니터링) | 🟢 권장 |
| **에이전트 의존성 그래프** | ❌ | ✅ (호출 체인 시각화) | 🟡 선택 |
| **실시간 대시보드** | ❌ | ✅ (Prometheus + Grafana) | 🟡 선택 |
| **분산 추적** | ❌ | ✅ (OpenTelemetry) | 🔴 과도 |

**우선순위**:
1. **LangSmith/LangFuse 통합** (HIGH) - 에이전트 실행 플로우 시각화
2. **토큰 사용량 추적** (HIGH) - GPU 비용 모니터링 (Gemma 4 + Qwen3-VL)
3. **에이전트 의존성 그래프** (MEDIUM) - 복잡한 라우팅 디버깅

#### 2. Architecture Constraints 고급 기법

| 기법 | 현재 구현 | Claude Code 패턴 | 적용 가능성 |
|------|-----------|-----------------|------------|
| **입력 스키마 검증** | ❌ | ✅ (Pydantic) | 🟢 권장 |
| **출력 스키마 검증** | 부분 | ✅ (TypedDict 강제) | 🟢 권장 |
| **Rate Limiting** | ❌ | ✅ (세션당 제한) | 🟢 권장 |
| **Timeout 관리** | ❌ | ✅ (에이전트별) | 🟢 권장 |
| **순환 참조 방지** | ❌ | ✅ (호출 체인 추적) | 🟡 선택 |
| **재귀 깊이 제한** | ❌ | ✅ (최대 N 스텝) | 🟡 선택 |

**우선순위**:
1. **입력 스키마 검증** (HIGH) - Pydantic으로 API 입력 검증
2. **Timeout 관리** (HIGH) - VLM 분석 시간 제한 (현재 무제한)
3. **Rate Limiting** (MEDIUM) - 세션당 요청 제한 (GPU 과부하 방지)
4. **순환 참조 방지** (LOW) - 현재 Supervisor가 1회만 라우팅하므로 불필요

#### 3. Entropy Management 고급 기법

| 기법 | 현재 구현 | Claude Code 패턴 | 적용 가능성 |
|------|-----------|-----------------|------------|
| **프롬프트 버전 관리** | ❌ | ✅ (Git + 태깅) | 🟢 권장 |
| **Golden Dataset** | ❌ | ✅ (회귀 테스트) | 🟢 권장 |
| **A/B 테스팅** | ❌ | ✅ (프롬프트 변형) | 🟡 선택 |
| **Canary 배포** | ❌ | ✅ (점진적 롤아웃) | 🔴 과도 |
| **모델 변경 영향 분석** | ❌ | ✅ (자동 비교) | 🟡 선택 |

**우선순위**:
1. **프롬프트 버전 관리** (HIGH) - 현재 프롬프트가 코드에 하드코딩됨
2. **Golden Dataset** (HIGH) - 회귀 테스트용 표준 데이터셋 (피부 분석 20개)
3. **모델 변경 영향 분석** (MEDIUM) - Gemma 4 vs Qwen2.5 비교

---

## 🎯 개선 제안 (우선순위별)

### HIGH 우선순위 (즉시 적용 권장)

#### 1. LangSmith 통합 (Context)

**목적**: 에이전트 실행 플로우를 시각적으로 추적

**구현 방법**:
```python
# .env 추가
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=<your_key>
LANGCHAIN_PROJECT=cosmetic-multi-agent

# requirements.txt 추가
langsmith>=0.1.0
```

**효과**:
- 에이전트 호출 순서 시각화
- 각 에이전트 응답 시간 분석
- 에러 발생 지점 즉시 파악

#### 2. 토큰 사용량 추적 (Context)

**목적**: GPU 비용 모니터링 (Gemma 4 + Qwen3-VL)

**구현 방법**:
```python
# harness/context/observability.py 수정
class AgentMetrics:
    def __init__(self):
        self.tokens_used = defaultdict(int)  # 토큰 사용량

    def record_tokens(self, agent_name: str, tokens: int):
        self.tokens_used[agent_name] += tokens
```

**측정 대상**:
- LLM (Gemma 4): 입력 토큰 + 출력 토큰
- VLM (Qwen3-VL): 이미지 패치 수 + 텍스트 토큰

**효과**:
- 비용 예측 (GPU 시간당 비용 × 토큰 처리량)
- 비효율적인 프롬프트 발견 (과도한 토큰 사용)

#### 3. 입력 스키마 검증 (Constraints)

**목적**: API 입력 형식 오류 사전 차단

**구현 방법**:
```python
# api/v1/agent.py 수정
from pydantic import BaseModel, Field

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field(..., pattern=r'^[a-zA-Z0-9-_]+$')
    image_base64: Optional[str] = None

@router.post("/chat")
async def chat(request: ChatRequest):
    # 이미 검증된 입력 사용
    ...
```

**효과**:
- 잘못된 형식 요청 즉시 거부 (400 Bad Request)
- 에이전트까지 도달하기 전에 차단 → 리소스 절약

#### 4. Timeout 관리 (Constraints)

**목적**: VLM 분석 시간 제한 (무한 대기 방지)

**구현 방법**:
```python
# graphs/agents/skin_analysis.py 수정
import asyncio

async def skin_analysis_node(state):
    try:
        result = await asyncio.wait_for(
            analyze_skin(image),
            timeout=10.0  # 10초 제한
        )
    except asyncio.TimeoutError:
        logger.error("[Harness] Skin analysis timeout")
        return {"error": "분석 시간 초과"}
```

**타임아웃 설정**:
- Skin Analysis: 10초
- Product Analysis: 8초
- Recommendation: 5초
- Consultation: 3초

#### 5. 프롬프트 버전 관리 (Entropy)

**목적**: 프롬프트 변경 이력 추적

**구현 방법**:
```python
# graphs/prompts/ 디렉토리 생성
graphs/prompts/
  ├── supervisor_v1.0.txt
  ├── consultation_v1.0.txt
  └── recommendation_v1.0.txt

# graphs/agents/supervisor.py 수정
from pathlib import Path

PROMPT_VERSION = "1.0"
PROMPT_PATH = Path(__file__).parent.parent / "prompts" / f"supervisor_v{PROMPT_VERSION}.txt"
PLANNING_PROMPT = PROMPT_PATH.read_text()
```

**효과**:
- 프롬프트 변경 시 Git으로 diff 확인
- 성능 저하 시 이전 버전으로 롤백 가능

#### 6. Golden Dataset 구축 (Entropy)

**목적**: 회귀 테스트용 표준 데이터셋

**구현 방법**:
```bash
# tests/golden/ 디렉토리 생성
tests/golden/
  ├── skin_analysis/
  │   ├── case_01_wrinkles_severe.json
  │   ├── case_02_acne_moderate.json
  │   └── ...
  ├── recommendation/
  │   └── case_01_oily_sensitive.json
  └── expected_outputs/
      └── ...

# pytest 테스트 작성
def test_skin_analysis_regression():
    for case in load_golden_cases("skin_analysis"):
        result = skin_analysis_agent(case["input"])
        assert result["conditions"] == case["expected"]["conditions"]
```

**Golden 케이스 예시** (20개):
- 피부 분석: 주름 심각/보통/경미, 여드름, 모공, 색소침착 조합
- 추천: 지성+민감, 건성+주름, 복합성+여드름 등

---

### MEDIUM 우선순위 (선택적 적용)

#### 7. Rate Limiting (Constraints)

**목적**: 세션당 요청 제한 (GPU 과부하 방지)

**구현 방법**:
```python
# harness/constraints/rate_limiter.py (NEW)
from collections import defaultdict
import time

class RateLimiter:
    def __init__(self, max_requests: int = 100, window_seconds: int = 3600):
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests = defaultdict(list)  # session_id → [timestamps]

    def check(self, session_id: str):
        now = time.time()
        # 윈도우 밖 요청 제거
        self.requests[session_id] = [
            ts for ts in self.requests[session_id]
            if now - ts < self.window
        ]

        if len(self.requests[session_id]) >= self.max_requests:
            raise GuardrailViolation(
                "rate_limit",
                f"세션 {session_id}이 시간당 {self.max_requests}회 제한 초과"
            )

        self.requests[session_id].append(now)
```

**제한 설정**:
- 세션당 100회/시간
- IP당 200회/시간

#### 8. 에이전트 의존성 그래프 (Context)

**목적**: 복잡한 라우팅 플로우 디버깅

**구현 방법**:
```python
# harness/context/dependency_tracker.py (NEW)
class DependencyTracker:
    def __init__(self):
        self.call_graph = []  # (caller, callee) 쌍

    def record_call(self, caller: str, callee: str):
        self.call_graph.append((caller, callee))

    def visualize(self):
        import graphviz
        dot = graphviz.Digraph()
        for caller, callee in set(self.call_graph):
            dot.edge(caller, callee)
        dot.render("agent_dependency_graph", format="png")
```

**예시 그래프**:
```
supervisor → skin_analysis
supervisor → consultation
consultation → recommendation
supervisor → comparison
```

#### 9. 모델 변경 영향 분석 (Entropy)

**목적**: Gemma 4 vs Qwen2.5 성능 비교

**구현 방법**:
```bash
# scripts/compare_models.py (NEW)
# Golden Dataset로 두 모델 실행 → 결과 비교

python scripts/compare_models.py \
  --model-a gemma4:26b \
  --model-b qwen2.5:32b \
  --golden-cases tests/golden/

# 출력 예시
Model A (gemma4:26b):
  Accuracy: 92%
  Avg Duration: 45ms
  Token Usage: 1200

Model B (qwen2.5:32b):
  Accuracy: 89%
  Avg Duration: 78ms
  Token Usage: 1500

Recommendation: Use Model A (better accuracy, faster)
```

---

### LOW 우선순위 (현재 불필요)

- **순환 참조 방지**: Supervisor가 1회만 라우팅하므로 불필요
- **재귀 깊이 제한**: LangGraph 자체적으로 제한 (max_iterations)
- **Canary 배포**: 단일 서버 환경에서 과도
- **A/B 테스팅**: 프로덕션 트래픽 없음

---

## 📊 현재 Harness 활용 현황

### Observability 통합 현황

| 에이전트 | observability.py | 로그 출력 | 메트릭 수집 |
|----------|-----------------|----------|------------|
| Supervisor | ✅ | ✅ | ✅ |
| Skin Analysis | ✅ | ✅ | ✅ |
| Recommendation | ✅ | ✅ | ✅ |
| Consultation | ✅ | ✅ | ✅ |
| Comparison | ✅ | ✅ | ✅ |
| Product Analysis | ✅ | ✅ | ✅ |
| General | ✅ | ✅ | ✅ |

### Guardrails 통합 현황

| 에이전트 | Guardrail 클래스 | 검증 항목 | 통합 완료 |
|----------|-----------------|----------|----------|
| Supervisor | SupervisorGuardrails | 라우팅 검증 | ✅ |
| Recommendation | RecommendationGuardrails | 추천 검증 | ✅ |
| Skin Analysis | - | - | ❌ (불필요) |
| Consultation | - | - | ❌ (불필요) |
| Comparison | - | - | ❌ (TODO) |
| Product Analysis | - | - | ❌ (TODO) |

**미통합 에이전트 이유**:
- Skin Analysis: VLM 출력 검증은 불필요 (이미지 분석 신뢰)
- Consultation: 대화형 에이전트로 출력 검증 어려움
- Comparison: TODO - 비교 결과 검증 필요 (예: 최소 2개 제품 비교)
- Product Analysis: TODO - OCR 결과 검증 필요 (성분 리스트 형식)

---

## 🛠️ Harness 사용 가이드

### 새 에이전트에 Observability 추가

```python
# 1. 파일 상단에서 observer 가져오기
from harness.context.observability import get_observer

observer = get_observer()

# 2. 에이전트 함수에 데코레이터 적용
@observer.track("new_agent")
def new_agent_node(state: AgentState) -> AgentState:
    # 에이전트 로직
    result = process(state)
    return result
```

### 새 Guardrail 클래스 추가

```python
# harness/constraints/guardrails.py에 추가
class NewAgentGuardrails:
    """새 에이전트 가드레일"""

    def __init__(self):
        self.violations_count = 0

    def validate(self, output: Any, input: Any):
        # 검증 로직
        if not output.get("required_field"):
            self.violations_count += 1
            raise GuardrailViolation(
                "missing_field",
                "required_field가 출력에 없음"
            )

# 에이전트에서 사용
guardrail = NewAgentGuardrails()
guardrail.validate(result, state)
```

### Consistency Checker에 새 에이전트 등록

```python
# harness/entropy/consistency_checker.py 수정
DOCUMENTED_AGENTS = {
    "supervisor",
    "skin_analysis",
    # ...
    "new_agent",  # 추가
}
```

---

## 📈 메트릭 활용 예시

### API 엔드포인트로 메트릭 노출

```python
# api/v1/metrics.py (NEW)
from fastapi import APIRouter
from harness.context.observability import get_observer

router = APIRouter()

@router.get("/metrics")
def get_metrics():
    observer = get_observer()
    return observer.get_metrics()

# 예시 응답
{
  "supervisor": {
    "calls": 150,
    "avg_duration_ms": 45.3,
    "errors": 2,
    "error_rate": 0.013,
    "cache_hit_rate": 0.42
  },
  "recommendation": {
    "calls": 87,
    "avg_duration_ms": 1234.5,
    "errors": 0,
    "error_rate": 0.0,
    "cache_hit_rate": 0.0
  }
}
```

### 세션별 에이전트 호출 히스토리

```python
# API 엔드포인트
@router.get("/sessions/{session_id}/history")
def get_session_history(session_id: str):
    observer = get_observer()
    return observer.get_session_history(session_id)

# 예시 응답
[
  {
    "session_id": "abc123",
    "agent": "supervisor",
    "timestamp": "2026-04-07T10:30:15",
    "duration": 0.045,
    "success": true,
    "error": null
  },
  {
    "agent": "skin_analysis",
    "duration": 4.567,
    "success": true,
    ...
  }
]
```

---

## 🆘 트러블슈팅

### Guardrail 위반 처리

**문제**: 추천 결과가 가드레일 위반으로 차단됨

```python
try:
    guardrail.validate(recommendations, vlm_input)
except GuardrailViolation as e:
    logger.error(f"Guardrail 위반: {e}")

    # Fallback 처리
    if e.rule == "min_score":
        # 낮은 점수 제품 제거 후 재시도
        recommendations = [r for r in recommendations if r["score"] >= 0.3]
    elif e.rule == "banned_ingredient":
        # 해당 제품 제거
        recommendations = [r for r in recommendations if e.message not in str(r)]

    # 재검증
    guardrail.validate(recommendations, vlm_input)
```

### Consistency Check 실패

**문제**: 새 에이전트 추가 후 일관성 검증 실패

```bash
❌ [agent_existence] 구현은 있지만 문서화 안 됨: new_agent
```

**해결**:
1. `harness/entropy/consistency_checker.py`의 `DOCUMENTED_AGENTS`에 추가
2. `harness/ARCHITECTURE.md`에 에이전트 설명 추가
3. `README.md`에 에이전트 언급 (선택)

---

## 🔗 관련 문서

- [Harness README](../harness/README.md)
- [Harness Architecture](../harness/ARCHITECTURE.md)
- [OpenAI Harness Engineering](https://openai.com/research/harness-engineering)
- [LangSmith Documentation](https://docs.smith.langchain.com/)
- [Pydantic Validation](https://docs.pydantic.dev/)

---

## 📝 변경 이력

### 2026-04-07
- 초기 문서 작성
- 현재 Harness 구현 현황 정리
- Claude Code 패턴 비교 분석
- 개선 제안 (HIGH/MEDIUM/LOW 우선순위)

---

**관리자**: DevOps Team
**문의**: harness@cosmetic-multi-agent.com
