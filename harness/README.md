# 🔧 Harness: AI 에이전트 작동 환경

> OpenAI Harness Engineering 방식을 따라 AI 에이전트가 안전하고 신뢰성 있게 작동하도록 하는 시스템

**Harness Engineering이란?**
AI 에이전트가 코드를 생성하거나 의사결정을 내릴 때, **제약 조건, 피드백 루프, 관찰성**을 제공하여 신뢰성과 안전성을 확보하는 엔지니어링 분야입니다.

> "2026년은 에이전트가 어려운 부분이 아니라, **harness가 어려운 부분**임을 배운 해다."
> — OpenAI, 2026

---

## 📋 구성 요소 (OpenAI 3대 요소)

### 1. 문맥 엔지니어링 (`context/`)

AI 에이전트가 참조하는 지식 기반과 실시간 관찰성 데이터를 제공합니다.

**파일**:
- [`observability.py`](context/observability.py) - 에이전트 호출 추적, 메트릭 수집

**사용법**:
```python
from harness.context import get_observer

# 에이전트 함수에 데코레이터 추가
@get_observer().track("recommendation")
def recommendation_node(state):
    # ... 추천 로직 ...
    return result

# 메트릭 조회
metrics = get_observer().get_metrics()
print(metrics)
# {
#   "recommendation": {
#     "calls": 1234,
#     "avg_duration_ms": 1500.5,
#     "errors": 12,
#     "error_rate": 0.01,
#     "cache_hit_rate": 0.45
#   }
# }
```

**효과**:
- ✅ 에이전트별 성능 모니터링 (응답 시간, 호출 횟수)
- ✅ 에러율 추적
- ✅ 병목 지점 파악

---

### 2. 아키텍처 제약 (`constraints/`)

AI 에이전트가 따라야 할 규칙과 안전장치(Guardrails)를 정의합니다.

**파일**:
- [`guardrails.py`](constraints/guardrails.py) - 추천 검증, 라우팅 검증

**사용법**:
```python
from harness.constraints import RecommendationGuardrails, GuardrailViolation

guardrails = RecommendationGuardrails()

def recommendation_node(state):
    recommendations = recommender.recommend(...)

    # 가드레일 검증
    try:
        guardrails.validate(
            recommendations=recommendations,
            vlm_input=state["vlm_input"],
            requested_category="세럼"
        )
    except GuardrailViolation as e:
        logger.error(f"가드레일 위반: {e}")
        return {"error": "안전하지 않은 추천"}

    return {"recommendations": recommendations}
```

**검증 항목**:
- ❌ 지성 피부에 오일 제품 추천 방지
- ❌ 금지 성분 (수은, 파라벤) 차단
- ❌ 낮은 품질 추천 필터링 (점수 < 0.3)
- ❌ 피부 타입 불일치 감지

---

### 3. 엔트로피 관리 (`entropy/`)

문서와 코드의 일관성을 모니터링하여 "엔트로피 증가"를 방지합니다.

**파일**:
- [`consistency_checker.py`](entropy/consistency_checker.py) - 문서-코드 일치성 검증

**사용법**:
```bash
# CLI 실행
python -m harness.entropy.consistency_checker

# 출력:
# ✅ 에이전트 존재성 검증 통과
# ✅ AgentState 일관성 검증 통과
# ⚠️  1개의 위반 발견:
#   ❌ [agent_existence] 문서에는 있지만 구현 안 됨: general
```

**검증 항목**:
- 📄 ARCHITECTURE.md에 명시된 에이전트가 실제로 구현되었는가?
- 🔗 AgentState 필드가 일관되게 사용되는가?
- 📚 문서에 없는 에이전트가 추가되지 않았는가?

**CI/CD 통합**:
```yaml
# .github/workflows/ci.yml
- name: Harness Consistency Check
  run: python -m harness.entropy.consistency_checker
```

---

## 🚀 빠른 시작

### 1단계: 에이전트에 관찰성 추가 ✅ 완료

```python
# graphs/agents/your_agent.py
from harness.context import get_observer

@get_observer().track("your_agent_name")
def your_agent_node(state: AgentState) -> dict:
    # 에이전트 로직
    return result
```

**통합 상태**: ✅ 7개 노드 통합 완료

### 2단계: 가드레일 추가 (선택)

```python
from harness.constraints import RecommendationGuardrails

guardrails = RecommendationGuardrails()
guardrails.validate(recommendations, vlm_input)
```

### 3단계: 일관성 검증 (주기적)

```bash
# 로컬 실행
python -m harness.entropy.consistency_checker

# pre-commit hook 추가
echo "python -m harness.entropy.consistency_checker || exit 1" > .git/hooks/pre-commit
chmod +x .git/hooks/pre-commit
```

---

## 📊 현재 통합 상태

| 구성 요소 | 파일 | 통합 여부 |
|----------|------|----------|
| **관찰성** | `context/observability.py` | ✅ 7개 노드 통합 |
| **가드레일** | `constraints/guardrails.py` | ✅ 2개 에이전트 통합 |
| **일관성** | `entropy/consistency_checker.py` | ✅ CLI 사용 가능 |

**관찰성 통합 노드** (7개):
1. `supervisor` - 라우팅 의사결정
2. `synthesize` - 최종 응답 합성
3. `recommendation` - 제품 추천
4. `consultation` - 피부 상담
5. `comparison` - 제품 비교
6. `product_analysis` - 성분 분석
7. `skin_analysis` - 피부 이미지 분석

**가드레일 통합 노드** (2개):
1. `supervisor` - 라우팅 전제조건 검증 (이미지 필수, 데이터 필수)
2. `recommendation` - 추천 결과 검증 (피부 타입 적합성, 금지 성분)

---

## 📚 문서

상세한 프로젝트 문서는 프로젝트 루트의 [`../docs/`](../docs/) 디렉토리를 참조하세요:

### 핵심 문서
- [ARCHITECTURE.md](../ARCHITECTURE.md) - 시스템 아키텍처
- [AGENTS.md](../AGENTS.md) - 에이전트 맵 (간단한 개요)
- [FRONTEND.md](../docs/FRONTEND.md) - 프론트엔드 구현

### 설계 문서
- [core-beliefs.md](../docs/design-docs/core-beliefs.md) - 설계 원칙
- [performance-optimization.md](../docs/design-docs/performance-optimization.md) - 성능 최적화

### 실행 계획
- [tech-debt-tracker.md](../docs/exec-plans/tech-debt-tracker.md) - 기술 부채 추적

### 평가 문서
- [QUALITY_SCORE.md](../docs/QUALITY_SCORE.md) - 품질 평가
- [SECURITY.md](../docs/SECURITY.md) - 보안 체크리스트
- [RELIABILITY.md](../docs/RELIABILITY.md) - 신뢰성 체크리스트
- [PRODUCT_SENSE.md](../docs/PRODUCT_SENSE.md) - 제품 비전
- [DESIGN.md](../docs/DESIGN.md) - 디자인 가이드

---

## 🎯 참고 자료

- [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/)
- [Martin Fowler - Harness Engineering](https://martinfowler.com/articles/exploring-gen-ai/harness-engineering.html)
- [InfoQ - OpenAI Introduces Harness Engineering](https://www.infoq.com/news/2026/02/openai-harness-engineering-codex/)

---

## 🔧 개발

### 테스트 실행
```bash
pytest harness/ -v
```

### 메트릭 확인
```python
from harness.context import get_observer

metrics = get_observer().get_metrics()
for agent, stats in metrics.items():
    print(f"{agent}: {stats['avg_duration_ms']:.1f}ms")
```

### 위반 건수 확인
```python
from harness.constraints import RecommendationGuardrails

guardrails = RecommendationGuardrails()
print(f"총 위반: {guardrails.get_violations_count()}건")
```

### 일관성 검증
```bash
python -m harness.entropy.consistency_checker
```

---

## 📁 디렉토리 구조

```
harness/
├── __init__.py                        # 메인 모듈
├── README.md                          # 이 파일 (Harness 사용 가이드)
├── context/                           # 문맥 엔지니어링
│   ├── __init__.py
│   └── observability.py               # ✅ 에이전트 관찰성
├── constraints/                       # 아키텍처 제약
│   ├── __init__.py
│   └── guardrails.py                  # ✅ 가드레일
├── entropy/                           # 엔트로피 관리
│   ├── __init__.py
│   └── consistency_checker.py         # ✅ 일관성 검증
└── evaluation/                        # 평가 시스템 (향후)
```

프로젝트 문서는 `../docs/` 디렉토리 참조.

---

**버전**: 1.0.0
**마지막 업데이트**: 2026-04-02
**OpenAI Harness Engineering 방식 적용 완료** ✅
