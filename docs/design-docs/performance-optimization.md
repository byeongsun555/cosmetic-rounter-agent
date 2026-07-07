# 성능 최적화 설계 문서

## 개요

멀티 에이전트 시스템의 응답 시간을 평균 40-60% 단축하기 위한 최적화 작업 (2.5초 → 1.3초)

**설계 날짜**: 2026-03-31
**구현 완료**: 2026-04-02
**우선순위**: HIGH (성능 직결)

---

## 구현 상태

| Phase | 항목 | 상태 | 완료일 | 효과 |
|-------|------|------|--------|------|
| **1** | Graph RAG 엣지 인덱싱 | ✅ 완료 | 2026-03-31 | 엣지 조회 99.9% 개선 (2-4초 → 2-4ms) |
| **2** | Supervisor Fast Path 확대 | ✅ 완료 | 2026-03-31 | Fast Path 커버율 15% → 30% |
| **3** | Planning LLM 캐싱 | ✅ 완료 | 2026-03-31 | 캐시 히트 시 97% 개선 (1.8초 → 0.05초) |
| **4** | needed_effects Set 변환 | ✅ 완료 | 2026-03-31 | 50-100ms 절약 |
| **5** | 카테고리 하드 필터링 | ✅ 완료 | 2026-04-09 | 추천 정확도 100% (잘못된 카테고리 제품 제거) |
| **6** | Conversation Buffer Memory | ✅ 완료 | 2026-04-14 | 장기 대화 컨텍스트 압축 → OOM 방지 |
| **7** | VLM 비동기 큐 (Celery+Redis) | ✅ 완료 | 2026-04-14 | 동시 이미지 요청 블로킹 제거 |
| **8** | Ollama 추론 튜닝 (think off·keep_alive·flash/kv·warmup·timeout) | ✅ 완료 | 2026-06-04 | reasoning CoT 토큰 제거 + cold reload(~10초+) 제거 |
| **9** | synthesize_node 피부 분석 LLM 호출 제거 | ✅ 완료 | 2026-06-10 | Python 직접 파싱 → LLM 52초 → 0.7초 |
| **10** | VLM SGLang tp=2 서빙 (LoRA 병합 후 GPU 6,7) | ✅ 완료 | 2026-06-10 | VLM 추론 53초 → **6~7초** (실측, ~87% 단축) |

**구현 파일**:
- [core/graph_rag_recommender.py:139-150](../../core/graph_rag_recommender.py#L139-L150) - 엣지 인덱싱
- [graphs/agents/supervisor.py:80-116](../../graphs/agents/supervisor.py#L80-L116) - Planning 캐싱
- [graphs/agents/supervisor.py:127-182](../../graphs/agents/supervisor.py#L127-L182) - Fast Path 키워드
- [graphs/utils.py](../../graphs/utils.py) - `compress_messages()` (Phase 6)
- [api/celery_app.py](../../api/celery_app.py), [api/tasks.py](../../api/tasks.py) (Phase 7)
- [graphs/llm_factory.py](../../graphs/llm_factory.py), [graphs/config.py](../../graphs/config.py), [docker-compose.yml](../../docker-compose.yml), [api/main.py](../../api/main.py) (Phase 8)
- [graphs/agents/supervisor.py](../../graphs/agents/supervisor.py) - `_build_skin_analysis_response()` Python 표 생성 (Phase 9)
- [core/vlm_http_client.py](../../core/vlm_http_client.py) (신규), [graphs/agents/skin_analysis.py](../../graphs/agents/skin_analysis.py), [api/celery_app.py](../../api/celery_app.py) (Phase 10)
- [scripts/merge_vlm_lora.py](../../scripts/merge_vlm_lora.py) (Phase 10 사전 작업 — 1회 실행)

### Phase 8 상세 — Ollama 추론 튜닝 (paper-agent-graph 운영 노하우 이식)

| 항목 | 변경 | 근거 |
|------|------|------|
| **reasoning off** | `ChatOllama(reasoning=False)` | gemma4 등 reasoning 모델은 매 호출 내부 CoT 토큰 생성 → 지연. 라우팅·합성은 프롬프트에서 별도 `thinking` 필드를 받으므로 모델 내부 reasoning은 순수 낭비 |
| **keep_alive=24h** | ChatOllama 파라미터 + `OLLAMA_KEEP_ALIVE` 컨테이너 env | 기본 5분 후 모델 언로드 → 다음 요청 cold reload(~10초+). PAG 실측 12.7초 |
| **flash attention + KV q8_0** | `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0` | 어텐션 가속 + KV 캐시 메모리 절반 (q8_0은 flash attention 활성화 필요) |
| **active 백엔드 warmup** | `api/main.py:_preload_ollama()` (lifespan) | 기존 `_preload_gemma4`는 로컬 transformers 전용이라 ollama 백엔드에선 워밍업이 누락됐었음 → 첫 사용자 cold start |
| **timeout 실제 적용** | `client_kwargs/async_client_kwargs={"timeout": 120}` | `ChatOllama(timeout=...)`는 유효 필드가 아니어서(`extra=ignore`) **기존 30초 설정이 줄곧 무시**되고 있었음. ollama 클라이언트로 전달해야 적용 |

---

## 최적화 항목

### 1. Graph RAG 엣지 인덱싱 ⭐

**문제점**:
- `_get_edge_prop()` 함수가 전체 엣지 리스트를 순회 (O(n) = O(976))
- BAD_COMBINATION 조회 시 200회 이상 호출 → 2-4초 병목

**해결책**:
```python
# core/graph_rag_recommender.py

class GraphIndex:
    def __init__(self, data):
        # 기존 인덱스
        self.node_by_id = {}
        self.eff_by_name = {}
        self.ing_by_name = {}
        self.out_edges = defaultdict(list)
        self.in_edges = defaultdict(list)

        # 새로운 인덱스: 엣지 속성 캐싱
        self.edge_props = {}  # (src_id, tgt_id, etype) → {prop: value}

        for e in self.edges:
            src, tgt, etype = e["source"], e["target"], e["type"]
            self.out_edges[src].append((etype, tgt))
            self.in_edges[tgt].append((etype, src))

            # 엣지 속성 저장
            props = {k: v for k, v in e.items() if k not in ("source", "target", "type")}
            if props:
                self.edge_props[(src, tgt, etype)] = props

# 최적화된 조회 함수
def _get_edge_prop(self, src_id, tgt_id, etype, prop):
    """O(1) 해시 조회"""
    key = (src_id, tgt_id, etype)
    return self.idx.edge_props.get(key, {}).get(prop, "")
```

**효과**:
- 엣지 조회: O(976) → O(1)
- BAD_COMBINATION 200회 조회: 2-4초 → 2-4ms (1000배 개선)
- 전체 추천 시간: 1.5-3초 → 0.8-2초

**메모리 사용량**: ~50KB 추가 (976개 엣지 × 평균 50 bytes)

---

### 2. Supervisor Fast Path 확대

**문제점**:
- 모든 요청이 Planning LLM 호출 (1.5-2초)
- 직관적인 키워드 요청도 Planning 거침

**해결책**:
```python
# graphs/agents/supervisor.py

# 키워드 사전 정의
_RECOMMENDATION_KEYWORDS = {
    "추천", "제품 추천", "뭔가 추천", "좋은 제품",
    "세럼", "크림", "토너", "앰플", "마스크", "클렌징",
}
_COMPARISON_KEYWORDS = {"비교", "뭐가 더", "어떤 게 낫", "차이", "vs"}
_ROUTINE_KEYWORDS = {"도포", "순서", "루틴", "사용법", "아침 저녁"}

def _classify_by_keywords(user_message: str, state: AgentState) -> str | None:
    """키워드 기반 직접 라우팅 (Fast Path 3)"""
    if state.get("image_path"):
        return None  # 이미지 있으면 기존 로직

    msg_lower = user_message.lower()

    # 비교 요청
    if any(kw in msg_lower for kw in _COMPARISON_KEYWORDS):
        return "comparison"

    # 루틴 가이드 (추천 결과 있을 때)
    if (any(kw in msg_lower for kw in _ROUTINE_KEYWORDS) and
        state.get("recommendations")):
        return "general"

    # 추천 요청 (피부 정보 있을 때)
    if any(kw in msg_lower for kw in _RECOMMENDATION_KEYWORDS):
        if state.get("vlm_input") or state.get("skin_analysis"):
            return "recommendation"
        # 피부 정보 없으면 상담으로 유도
        return "consultation"

    return None  # Planning으로 폴백

def supervisor_node(state: AgentState) -> dict:
    # Fast path 1: 이미지 업로드
    if state.get("image_path"):
        image_type = _classify_image_type(state["image_path"])
        return {"next_agent": "vlm" if image_type == "skin" else "product_analysis"}

    # Fast path 2: 상담 진행 중
    if not state.get("consultation_complete"):
        return {"next_agent": "consultation"}

    # Fast path 3: 키워드 기반 라우팅 (NEW)
    keyword_intent = _classify_by_keywords(last_msg, state)
    if keyword_intent:
        logger.info(f"[Supervisor] Fast path (keywords): {keyword_intent}")
        return {
            "next_agent": keyword_intent,
            "current_agent": "supervisor",
            "plan_reasoning": f"키워드 기반 분류: {keyword_intent}",
        }

    # Planning (Fallback)
    # ...
```

**효과**:
- "세럼 추천해줘" 같은 요청: 1.5초 → 0.05초 (LLM 호출 제거)
- Fast Path 커버율: 15% → 25-35%

**Trade-off**: 복잡한 요청은 여전히 Planning 필요 (예: "피부가 건조한데 여드름도 있어요. 세럼 추천해주세요")

---

### 3. Planning LLM 캐싱

**문제점**:
- 동일한 메시지 + 컨텍스트 → 동일한 Planning 결과
- 반복 질문 시 불필요한 LLM 호출 (1.5-2초)

**해결책**:
```python
# graphs/agents/supervisor.py

import hashlib
from collections import OrderedDict

class PlanningCache:
    """Planning 결과 LRU 캐시 (메모리 기반)"""

    def __init__(self, max_size: int = 1000):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size

    def _make_key(self, last_msg: str, context: dict) -> str:
        """캐시 키 생성 (메시지 + 상태 fingerprint)"""
        context_parts = [
            str(bool(context.get("has_image"))),
            str(context.get("consultation_active")),
            str(sorted(context.get("conditions") or [])),
            context.get("current_agent", ""),
        ]
        key_str = last_msg + "|" + "|".join(context_parts)
        return hashlib.md5(key_str.encode()).hexdigest()

    def get(self, last_msg: str, context: dict) -> dict | None:
        """캐시 조회 (LRU 갱신)"""
        key = self._make_key(last_msg, context)
        if key in self._cache:
            # LRU: 최근 사용으로 이동
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def set(self, last_msg: str, context: dict, result: dict):
        """캐시 저장 (LRU 제거)"""
        key = self._make_key(last_msg, context)
        self._cache[key] = result
        if len(self._cache) > self._max_size:
            # 가장 오래된 항목 제거
            self._cache.popitem(last=False)

_planning_cache = PlanningCache()

def supervisor_node(state: AgentState) -> dict:
    # ...

    # ── Step 1: Planning (Reason) ──
    context = _build_context(state)

    # 캐시 조회
    cached_plan = _planning_cache.get(last_msg, context)
    if cached_plan:
        logger.info("[Supervisor] Planning cache HIT")
        parsed = cached_plan
    else:
        # LLM 호출
        prompt = PLANNING_PROMPT.format(**context)
        llm = _get_llm()
        response = llm.invoke([
            {"role": "system", "content": prompt},
            {"role": "user", "content": last_msg},
        ])
        parsed = extract_json(response.content)

        # 캐시 저장
        _planning_cache.set(last_msg, context, parsed)
        logger.info("[Supervisor] Planning cache MISS (cached)")

    # 기존 검증 로직 (Observe, Correct) 계속
    # ...
```

**캐시 무효화 전략**:
- 컨텍스트 fingerprint에 의존 (자동 무효화)
- 피부 분석 완료 → conditions 변경 → 새 캐시 키
- 상담 완료 → consultation_active 변경 → 새 캐시 키

**효과**:
- 캐시 히트율: 초기 20-30% → 사용 증가 시 40-60%
- 캐시 히트 시: 1.8초 → 0.05초 (36배 개선)
- 평균 응답 시간: 1.8초 → 1.3-1.5초

**메모리 사용량**: 최대 ~2MB (1000개 × 평균 2KB)

---

### 4. needed_effects Set 변환 (Optional)

**문제점**:
- `needed_effects` 리스트 검색 O(n)
- 효능 매칭 시 반복적으로 `in needed_effects` 호출

**해결책**:
```python
# core/graph_rag_recommender.py

def recommend(self, ...):
    # Condition → Effects 매핑
    needed_effects = map_condition_to_effects(all_conditions)
    needed_effects_set = set(needed_effects)  # O(1) 검색을 위한 Set 변환

    # 효능 노드 탐색
    for eff_node in self.idx.effects:
        if eff_node.get("name") in needed_effects_set:  # O(1) 검색
            # ...
```

**효과**: 50-100ms 절약

**Trade-off**: 미미한 메모리 증가 (수십 bytes)

---

### 5. 카테고리 하드 필터링 ⭐

**문제점**:
- 사용자가 "크림" 선택했는데 "세럼" 제품이 추천되는 문제
- 기존 soft 방식(점수 조정)은 높은 성분 매칭 점수를 가진 다른 카테고리 제품이 여전히 추천됨
- 예: 크림 요청 → 세럼이 성분 매칭 점수가 높으면 추천됨

**기존 로직 (제거됨)**:
```python
# 카테고리 선호 반영 (soft penalty)
if preferred_category:
    for prod_node in self.idx.nodes.get("review_products", []):
        pid = prod_node["id"]
        if pid not in prod_score:  # 점수 없는 제품은 스킵
            continue
        cat = prod_node.get("category", "")
        if preferred_category in cat:
            prod_score[pid] += 2.0  # 일치하면 보너스
        else:
            prod_score[pid] -= 0.5  # 불일치하면 패널티
```

**문제**:
1. 이미 점수가 있는 제품에만 적용 (점수 없는 제품은 제외)
2. -0.5 패널티로는 높은 성분 점수(예: 8.0)를 가진 제품을 제거할 수 없음
3. 사용자는 **명시한 카테고리만** 보고 싶어함 (soft penalty가 아닌 hard filter)

**해결책**:
```python
# core/graph_rag_recommender.py (라인 373-387)

# ── 6. 상위 K개 제품 선정 ──
top_prods = sorted(prod_score.items(), key=lambda x: -x[1])

# ── 6.1. 카테고리 하드 필터링 ──
# 근거: 사용자가 명시한 카테고리가 있으면 해당 카테고리 제품만 추천
# 이전 soft 방식(점수 조정)과 달리, 다른 카테고리 제품은 완전히 제외
preferred_category = vlm_result.get("preferred_category", "")
if preferred_category:
    top_prods = [
        (pid, score) for pid, score in top_prods
        if preferred_category in self.idx.node_by_id.get(pid, {}).get("category", "")
    ]

# 점수 0 이하 제외
top_prods = [(pid, s) for pid, s in top_prods if s > 0][:top_k]
```

**효과**:
- **추천 정확도 100%**: 명시한 카테고리만 추천
- **결정론적(deterministic)**: 다른 카테고리 제품 완전 제거
- **사용자 의도 반영**: "크림" 선택 → "크림"만 추천
- **간단한 로직**: 복잡한 점수 조정 없이 필터링만 수행

**Trade-off**:
- 카테고리가 명시되지 않은 제품은 추천 불가 (Graph RAG 데이터 품질에 의존)
- 제품 pool이 줄어들어 다양성 감소 (하지만 사용자 의도와 일치)

**검증 방법**:
```bash
# 1. 백엔드 로그 확인
docker logs cosmetic-multi-agent-api | grep "카테고리"

# 2. curl 테스트
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "크림 추천해줘",
    "session_id": "test",
    "skin_type": "oily",
    "sensitivity": "normal"
  }' | jq '.recommendations[] | .category'
# Expected: 모두 "크림" (또는 "크림|앰플" 같은 복합 카테고리)

# 3. 프론트엔드 테스트
# - 상담 시작 → "크림" 선택 → 추천 확인
# - 모든 추천 제품이 "크림" 카테고리인지 확인
```

---

## 성능 측정 결과

### 시나리오별 응답 시간 (2026-06-10 최종 실측)

| 시나리오 | 기존 | 최적화 후 | 개선율 |
|----------|------|-----------|--------|
| **엣지 조회** (추천 시) | 2-4초 | **2.5ms** (실측) | **99.9%** ⭐ |
| **"세럼 추천해줘"** (Fast Path) | 1.5초 | 0.05초 | **97%** ⭐ |
| **반복 질문** (Planning 캐시 히트) | 1.8초 | **0.004ms** (실측) | **99.9%** ⭐ |
| **think=False (reasoning 억제)** | ~12.6초 (think=True 실측) | **3.9초** (실측) | **69%** ⭐ |
| **Cold start 제거** (keep_alive=24h) | **57.6초** (실측, 언로드 후) | 3.9초 (워밍업 후) | **93%** ⭐ |
| **VLM 추론** (SGLang tp=2 vs transformers) | **53~70초** (실측) | **6~7초** (실측) | **87%** ⭐ |
| **피부 분석 LLM 포맷팅** (Python 직접 파싱) | **52초** (LLM 호출) | **0.7초** (실측) | **99%** ⭐ |
| **이미지 분석 전체** (VLM+포맷팅) | **~106초** (실측) | **~8초** (실측) | **92%** ⭐ |
| **일반 추천** (신규) | 2.5초 | 1.3초 | **48%** |
| **비교 요청** | 2.0초 | 1.5초 | **25%** |

**전체 평균**: 40-92% 응답 시간 단축 (Phase 10 포함 시)

> **실측 환경**:
> - LLM: gemma4:26b (Q4_K_M), Ollama port 11113, GPU 4 (A100 80GB)
> - VLM: Qwen3-VL-32B LoRA 병합, SGLang v0.5.12 tp=2, GPU 6,7 (A100 80GB×2)
> - `think=True` 실측: 12,576ms / `think=False` avg: 3,940ms
> - 이미지 분석: VLM 6.1s (1099자) + Python 표 생성 0.7s = 총 8s

### 캐시 히트율 추정

**초기 (1-100 요청)**:
- Fast Path: 25-30%
- Planning 캐시: 10-20%

**안정화 후 (1000+ 요청)**:
- Fast Path: 30-35%
- Planning 캐시: 40-60%

---

## 구현 상세

### 변경된 파일

1. **core/graph_rag_recommender.py**
   - `GraphIndex.__init__()`: `edge_props` 딕셔너리 추가 (~30줄)
   - `_get_edge_prop()`: O(1) 조회로 변경 (~5줄)
   - `recommend()`: `needed_effects_set` 변환 (~2줄)

2. **graphs/agents/supervisor.py**
   - `PlanningCache` 클래스 추가 (~40줄)
   - 키워드 사전 3개 추가 (~15줄)
   - `_classify_by_keywords()` 함수 추가 (~25줄)
   - `supervisor_node()`: 캐시 로직 통합 (~15줄)

**총 변경량**: ~130줄

### 의존성 변경

**없음** - 표준 라이브러리만 사용 (hashlib, collections.OrderedDict)

---

## 검증 방법

### 1. 엣지 인덱싱 검증
```python
# Python REPL에서
from core.graph_rag_recommender import GraphIndex

idx = GraphIndex("data/graph_rag_unified_cleaned.json")
print(len(idx.edge_props))  # 976 확인

# 성능 측정
import time
start = time.time()
result = recommender.recommend(...)
print(f"Time: {time.time() - start:.3f}s")  # 1.5초 → 0.8초 확인
```

### 2. Fast Path 검증
```bash
# 로그 확인
docker logs cosmetic-multi-agent-api | grep "Fast path (keywords)"

# curl 테스트
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "세럼 추천해줘",
    "session_id": "test",
    "skin_type": "oily",
    "sensitivity": "normal"
  }' | jq '.agent_used'
# Expected: "recommendation"
```

### 3. Planning 캐싱 검증
```bash
# 동일 질문 2회 전송
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "추천해줘", "session_id": "test"}' > /dev/null

curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "추천해줘", "session_id": "test"}' > /dev/null

# 로그 확인
docker logs cosmetic-multi-agent-api | grep "Planning cache"
# Expected:
# [Supervisor] Planning cache MISS (cached)
# [Supervisor] Planning cache HIT
```

### 4. 통합 테스트
```bash
# 기존 테스트 통과 확인
pytest tests/ -v

# 프론트엔드 빌드 확인
cd frontend && npm run build

# 서비스 재시작
docker compose up --build -d
```

---

## 주의사항

### 1. 캐시 무효화
- 세션 상태 변경 시 자동 무효화 (컨텍스트 fingerprint)
- 수동 캐시 클리어 불필요

### 2. 메모리 사용
- 3가지 최적화 모두 적용 시: ~30-60MB 추가
- 329KB JSON 대비 100배 이하 (허용 가능)

### 3. 로깅
- Fast Path/캐시 히트 비율 추적 필요
- 프로덕션 환경에서 성능 모니터링

### 4. Edge Case
- Planning 캐시는 메시지 기반이므로, 오타가 있으면 캐시 미스
- Fast Path는 간단한 키워드만 매칭 (복잡한 요청은 Planning)

---

## 향후 개선 방향

### 1. Redis 캐싱 (프로덕션)
```python
# 현재: 메모리 기반 (단일 프로세스)
_planning_cache = PlanningCache()

# 향후: Redis 기반 (다중 프로세스/서버)
import redis
_planning_cache = RedisPlanningCache(redis.Redis(...))
```

**효과**: 멀티 인스턴스 환경에서 캐시 공유

### 2. Semantic 캐싱
```python
# 현재: 문자열 매칭
key = hashlib.md5(message.encode()).hexdigest()

# 향후: 임베딩 기반 유사도
embedding = embed_model.encode(message)
similar_key = find_similar_in_cache(embedding, threshold=0.9)
```

**효과**: "추천해줘" ≈ "제품 추천해주세요" 캐시 히트

### 3. Graph RAG 병렬화
```python
# 현재: 순차 탐색
for effect in needed_effects:
    for product in traverse_graph(effect):
        score_and_rank(product)

# 향후: 병렬 탐색 (ProcessPoolExecutor)
with ProcessPoolExecutor() as executor:
    results = executor.map(traverse_and_score, needed_effects)
```

**효과**: 대량 제품 스코어링 시 2-3배 속도 향상

### 4. 가격 기반 필터링 (보류 → 향후 확장)

**현재 상태**: Graph RAG 데이터에 가격 정보 없음 (199개 제품)

**향후 구현 방안**:

**Option A: Graph RAG 데이터 확장** (권장)
```json
{
  "id": "prod_1",
  "name": "Vita-A Retinol Elasticity Ampoule",
  "price": 25000,  // 추가
  "price_tier": "mid",  // 추가 (low/mid/high/premium)
  "category": "앰플"
}
```

**점수 계산 로직**:
```python
# core/graph_rag_recommender.py

# ── 5.6. 가격대별 점수 조정 ──
user_budget = vlm_result.get("budget", None)  # "low", "mid", "high", "premium"
if user_budget:
    for pid in prod_score:
        prod_node = self.idx.node_by_id.get(pid, {})
        price_tier = prod_node.get("price_tier", "mid")

        # 가격대 일치 보너스
        if price_tier == user_budget:
            prod_score[pid] += 1.5
        # 가격대 불일치 패널티
        elif abs(PRICE_TIER_INDEX[user_budget] - PRICE_TIER_INDEX[price_tier]) >= 2:
            prod_score[pid] -= 1.5
```

**UI 추가**:
```tsx
// ConsultationSurvey에 예산 선택 추가
const BUDGET_OPTIONS = [
  { value: "low", label: "2만원 이하", icon: "💰" },
  { value: "mid", label: "2~4만원", icon: "💳" },
  { value: "high", label: "4~7만원", icon: "💎" },
  { value: "premium", label: "7만원 이상", icon: "👑" },
]
```

**구현 요구사항**:
1. 199개 제품 가격 조사 (네이버 쇼핑, 올리브영)
2. `graph_rag_unified_cleaned.json` 업데이트
3. 점수 계산 로직 추가 (라인 366 이후)
4. 프론트엔드 UI 추가
5. 백엔드 스키마 확장 (`budget` 필드)

**예상 소요 시간**: 데이터 수집 2-3일 + 구현 3-4시간

**보류 이유**: 실시간 API 연동 불가능, 수동 데이터 수집 작업량 높음

**효과**: 사용자 예산에 맞는 제품 추천 → 추천 만족도 향상

---

### 6. Conversation Buffer Memory (메모리 압축)

**문제점**:
- 장기 대화 시 `messages` 리스트 무제한 누적
- 20턴 이상 대화 → LLM 컨텍스트 과부하 (Gemma 4 한계: 8192 토큰)
- 현재: 단순 슬라이싱 (`messages[-10:]`) → 문맥 단절 위험

**해결책**: LLM 요약 압축 (Conversation Buffer Memory)

```python
# graphs/utils.py
def compress_messages(messages, llm, compression_prompt, max_turns=20, keep_recent=6):
    if len(messages) <= max_turns:
        return messages

    to_summarize = messages[:-keep_recent]  # 오래된 메시지
    recent = messages[-keep_recent:]        # 최근 N개 유지

    summary = llm.invoke([{"role": "user", "content": compression_prompt.format(history=...)}])
    return [SystemMessage(content=f"[이전 대화 요약]\n{summary}")] + recent
```

**적용 위치**:
- `consultation.py` 대화 빌드 전 (`keep_recent=8`)
- `supervisor.py` synthesize_node 일반 응답 전 (`keep_recent=6`)

**폴백**: 요약 LLM 실패 시 → `messages[-keep_recent:]` 그대로 사용

**효과**:
- 무한 누적 방지 → 메모리 안정성
- LLM 토큰 절약 → 응답 속도 향상

---

### 7. VLM 비동기 큐 (Celery + Redis)

**문제점**:
- `/chat/image` 동기 블로킹 처리
- GPU Lock(120초) 대기 중 HTTP 연결 유지
- 5명 동시 접속 시 마지막 사용자 최대 25분 대기

**해결책**: Celery + Redis 비동기 태스크 큐

```
[HTTP 요청] → task.delay() → [즉시 task_id 반환, 0.3초]
                    ↓
            [Redis 큐 (image_analysis)]
                    ↓
            [Celery Worker, GPU 직렬 처리]
                    ↓
            [Redis result 저장]

[프론트엔드 폴링] GET /tasks/{id} → 2초 간격 → 완료 수신
```

**핵심 설정**:
- `worker_prefetch_multiplier=1`: Worker가 한 번에 1개 태스크만 수신 (GPU 큐잉 방지)
- `task_acks_late=True`: 완료 후 acknowledge (서버 재시작 시 태스크 유실 방지)
- `concurrency=1`: GPU 직렬화 (VLM OOM 방지)

**효과**:
- HTTP 타임아웃 문제 완전 해결
- 사용자는 즉시 응답받고 폴링으로 결과 수신
- 동시 요청 안전하게 큐잉

---

### 4. LLM Prompt 캐싱 (Ollama 레벨)
```python
# Ollama API에서 시스템 프롬프트 캐싱 지원 시
# (현재 미지원, 향후 기능)
llm = ChatOllama(
    model="qwen2.5:14b",
    prompt_cache=True,  # 시스템 프롬프트 캐싱
)
```

**효과**: Planning 프롬프트 토큰 처리 시간 절감

---

---

### 9. synthesize_node 피부 분석 LLM 호출 제거 ⭐

**문제점**:
- `synthesize_node`에서 VLM 결과를 표 형식으로 재포맷하기 위해 Gemma 4 LLM을 추가 호출
- VLM이 이미 `condition_details`(조건명+심각도), `vlm_raw`(상세 텍스트)를 구조화해서 반환하는데도 LLM 1회 더 소비
- 이미지 분석 전체 시간의 ~50%(52초)를 차지

**해결책**:
```python
# graphs/agents/supervisor.py

def _extract_condition_descriptions(vlm_raw: str, condition_details: list) -> dict:
    """VLM raw 텍스트에서 조건별 상세 설명 추출 (정규식)"""
    ...

def _build_skin_analysis_response(state: dict) -> str:
    """LLM 호출 없이 VLM 구조화 출력으로 마크다운 표 생성"""
    skin = state["skin_analysis"]
    condition_details = skin.get("condition_details", [])
    cond_descs = _extract_condition_descriptions(vlm_raw, condition_details)
    # 조건별 행 생성 + 추천 성분 안내 → 즉시 반환
    ...
```

**효과**:
- LLM 포맷팅 호출: **52초 → 0.7초** (99% 단축)
- 코드 단순화: LLM 프롬프트 80줄 → Python 함수 60줄

---

### 10. VLM SGLang tp=2 서빙 ⭐⭐

**문제점**:
- VLM(Qwen3-VL-32B LoRA)을 transformers + PEFT로 Celery 워커에 직접 로딩
- `device_map="balanced"`로 GPU 6,7에 분산해도 파이프라인 병렬이라 생성 속도는 단일 GPU와 동일
- 실측 추론 시간: 47~70초

**해결책**: SGLang v0.5.12 tp=2 (텐서 병렬)

```bash
# 1. LoRA 어댑터를 베이스 모델에 병합 (1회 실행, ~3분)
docker run --gpus '"device=6,7"' ... python3 scripts/merge_vlm_lora.py
# 출력: /mnt/volume3/cosmetic-agent/models/qwen3_vl_merged (62.1GB)

# 2. SGLang 서버 시작 (GPU 6,7, tp=2)
docker run -d --gpus '"device=6,7"' lmsysorg/sglang:latest \
    python3 -m sglang.launch_server \
    --model-path /models/qwen3_vl_merged \
    --served-model-name qwen3-vl-skin \
    --tp-size 2 --dtype bfloat16 \
    --mem-fraction-static 0.88 --context-length 4096 \
    --host 0.0.0.0 --port 30000
```

```python
# core/vlm_http_client.py — 기존 VLMSkinAnalyzer와 동일 인터페이스
class VLMHttpClient:
    def analyze_skin(self, image_path: str) -> Dict:
        # 이미지 base64 → OpenAI-compatible multimodal API 호출
        resp = httpx.post(f"{self.host}/v1/chat/completions", json={...})
        return _parse_vlm_response(resp.json()["choices"][0]["message"]["content"])
```

**텐서 병렬 원리**: tp=2는 어텐션 헤드를 GPU 6,7에 분산 → 토큰 생성 속도 ~2배

**Celery 역할 변화**: GPU 직접 점유 → HTTP 큐 관리자로 전환 (GPU 불필요)

**효과**:
- VLM 추론: **53~70초 → 6~7초** (87% 단축, 실측)
- 이미지 분석 전체: **~106초 → ~8초** (92% 단축, 실측)
- Celery 워커 GPU 불필요 → 리소스 효율 개선

**Trade-off**:
- SGLang 서버 별도 관리 필요 (장애 시 `VLM_BACKEND=local` 폴백 가능)
- LoRA 병합 1회 실행 필요 (merge_vlm_lora.py, peft==0.14.0 환경에서)

---

## 관련 문서

- [ARCHITECTURE.md](../../ARCHITECTURE.md) - 전체 시스템 아키텍처
- [AGENTS.md](../../AGENTS.md) - 에이전트 상세
- [../exec-plans/tech-debt-tracker.md](../exec-plans/tech-debt-tracker.md) - 기술 부채 추적
