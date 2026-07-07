# 기술 부채 & 향후 작업 추적

**마지막 업데이트**: 2026-04-02

## 우선순위 분류

- 🔴 **HIGH**: 성능/신뢰성에 직접 영향 (즉시 해결)
- 🟡 **MEDIUM**: 사용자 경험 개선 (1-2주 내)
- 🟢 **LOW**: Nice-to-have (시간 있을 때)
- 🔵 **FUTURE**: 프로덕션 단계 (추후 고려)

---

## ✅ 완료된 작업

### HIGH 우선순위
- ✅ **SSE 스트리밍 구현** (2026-03-31)
  - Backend: `astream_events` + SSE
  - Frontend: AsyncGenerator 처리
  - 효과: 실시간 토큰 렌더링

- ✅ **Graph RAG 엣지 인덱싱** (2026-03-31)
  - `edge_props` 딕셔너리로 O(1) 조회
  - 효과: 2-4초 → 2-4ms (1000배 개선)

- ✅ **Supervisor Fast Path 확대** (2026-03-31)
  - 키워드 기반 라우팅 (추천/비교/루틴)
  - 효과: LLM 호출 25-35% 제거

- ✅ **Planning LLM 캐싱** (2026-03-31)
  - LRU 캐시 (최대 1000개)
  - 효과: 캐시 히트 시 1.8초 → 0.05초

- ✅ **needed_effects Set 변환** (2026-03-31)
  - 리스트 → Set 검색 최적화
  - 효과: 50-100ms 절약

- ✅ **Ollama 연결 안정화** (2026-04-02)
  - 외부 Ollama 서비스 확인 (ollama_bs1004, 포트 11113)
  - Docker 네트워크 정상 작동 확인

- ✅ **VLM 실패 시 폴백 처리** (2026-04-02)
  - graphs/agents/skin_analysis.py: try-except 예외 처리
  - GPU 타임아웃, 모델 로딩 실패 시 Consultation으로 자동 전환
  - 효과: 사용자 경험 유지, 서비스 중단 방지

- ✅ **LLM 타임아웃 처리** (2026-04-02)
  - graphs/config.py: llm_timeout=30초 설정 추가
  - 4개 에이전트에 타임아웃 적용 (supervisor, consultation, product_analysis, comparison)
  - 효과: Ollama 응답 지연 시 무한 대기 방지

- ✅ **Harness Engineering 통합** (2026-04-02)
  - OpenAI Harness Engineering 방식 적용
  - 관찰성: 7개 노드에 `@get_observer().track()` 데코레이터 추가
  - 가드레일: RecommendationGuardrails, SupervisorGuardrails 통합
  - 일관성 검증: `python -m harness.entropy.consistency_checker` CLI 도구
  - 효과: 에이전트 성능 모니터링, 안전장치 구축, 문서-코드 일치성 확보

---

## 🔴 HIGH 우선순위 (즉시 해결)

**✅ 모든 HIGH 우선순위 작업 완료! (2026-04-02)**

---

## 🟡 MEDIUM 우선순위 (1-2주 내)

### 3. 데이터 확장

#### 제품 데이터 추가
**현재**: 199개 제품 ✅ 부분 완료 (2026-04-02)

**진행 상황**:
- ✅ 네이버 쇼핑 크롤링 (1,682개 제품)
- ✅ OCR 파이프라인 구축 (EasyOCR + 규칙 기반 교정)
- ✅ 124개 제품 Graph RAG 통합 (75 → 199개, +165%)
- ✅ 37개 신규 성분 추가 (75 → 112개, +49%)
- ✅ 271개 엣지 추가 (976 → 1,247개)

**목표**: 500+ 제품 (현재 40% 달성)

**남은 작업**:
1. 나머지 1,558개 제품 이미지 수집 (성분 이미지 없는 것)
2. 올리브영/화해 크롤링 추가
3. 데이터 정제 (중복 제거, 성분 매핑)

**예상 시간**: 1-2일

---

#### 성분 데이터 확장
**현재**: 주요 성분 (~100개)

**목표**: 1000+ 성분 (EWG 데이터베이스)

**작업**:
1. EWG API 연동 또는 크롤링
2. 성분 효능/부작용 매핑
3. Graph RAG 업데이트

**예상 시간**: 3-4일

---

### 4. UI/UX 개선

#### 이미지 미리보기
**기능**: 업로드 전 이미지 미리보기 + 크롭

```tsx
// components/chat/ImageUpload.tsx
<ImageCropper
  image={uploadedImage}
  onCrop={(croppedImage) => setImage(croppedImage)}
/>
```

**라이브러리**: `react-image-crop` 또는 `react-easy-crop`

**예상 시간**: 2시간

---

#### 추천 카드 상세 모달
**기능**: 제품 카드 클릭 → 상세 정보 모달

```tsx
<RecommendationCard onClick={() => setSelectedProduct(product)}>
  ...
</RecommendationCard>

<Dialog open={selectedProduct !== null}>
  <ProductDetailView product={selectedProduct} />
</Dialog>
```

**포함 정보**:
- 전체 성분 리스트
- 가격대 (추가 필요)
- 유사 제품 추천
- 리뷰 (추가 필요)

**예상 시간**: 4시간

---

#### 모바일 반응형 디자인
**현재**: 데스크톱 우선

**개선**: TailwindCSS 브레이크포인트 활용

```tsx
<div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3">
  {recommendations.map(rec => <RecommendationCard {...rec} />)}
</div>
```

**예상 시간**: 3시간

---

### 5. 테스트 추가

#### 유닛 테스트 (Backend)
**현재**: 테스트 없음

**목표**: 80% 커버리지

```python
# tests/test_graph_rag.py
def test_edge_indexing():
    idx = GraphIndex("data/test_graph.json")
    assert len(idx.edge_props) > 0
    assert idx._get_edge_prop("ing1", "ing2", "BAD_COMBINATION", "reason") != ""

# tests/test_supervisor.py
def test_fast_path_keywords():
    state = {"vlm_input": {"skin_type": "oily"}, "messages": []}
    result = _classify_by_keywords("세럼 추천해줘", state)
    assert result == "recommendation"

def test_planning_cache():
    cache = PlanningCache()
    cache.set("추천", {"has_image": False}, {"agent": "recommendation"})
    assert cache.get("추천", {"has_image": False}) is not None
```

**예상 시간**: 1일

---

#### E2E 테스트 (Frontend)
**라이브러리**: Playwright 또는 Cypress

```typescript
// e2e/chat.spec.ts
test('should send message and receive response', async ({ page }) => {
  await page.goto('/')
  await page.fill('[data-testid="message-input"]', '안녕하세요')
  await page.click('[data-testid="send-button"]')
  await page.waitForSelector('[data-testid="assistant-message"]')
  expect(await page.textContent('[data-testid="assistant-message"]')).toContain('피부')
})
```

**예상 시간**: 1일

---

## 🟢 LOW 우선순위 (시간 있을 때)

### 6. 사용자 피드백 시스템

#### 추천 결과 평가
**기능**: 추천 제품에 👍/👎 버튼

```tsx
<RecommendationCard>
  ...
  <ButtonGroup>
    <Button onClick={() => rateFeedback(product.id, 1)}>👍</Button>
    <Button onClick={() => rateFeedback(product.id, -1)}>👎</Button>
  </ButtonGroup>
</RecommendationCard>
```

**활용**: 추천 알고리즘 개선 (강화학습)

**예상 시간**: 3시간

---

### 7. 다국어 지원

#### 영어 UI
**현재**: 한국어만

**개선**: i18n 라이브러리 (react-i18next)

```typescript
// i18n/en.json
{
  "chat.input.placeholder": "Type your message...",
  "recommendation.title": "Recommended Products"
}

// Component
import { useTranslation } from 'react-i18next'
const { t } = useTranslation()
<input placeholder={t('chat.input.placeholder')} />
```

**예상 시간**: 2일

---

### 8. 분석 대시보드

#### 사용 통계
**기능**: 세션 수, 평균 응답 시간, 에이전트 사용 비율

```python
# api/routers/analytics.py
@router.get("/analytics/stats")
def get_stats():
    return {
        "total_sessions": len(service._sessions),
        "avg_response_time": calculate_avg_response_time(),
        "agent_usage": {
            "consultation": 30%,
            "recommendation": 50%,
            "comparison": 20%,
        }
    }
```

**시각화**: Chart.js 또는 Recharts

**예상 시간**: 1일

---

## 🔵 FUTURE 우선순위 (프로덕션 단계)

### 9. 인증 & 권한

#### 사용자 계정 시스템
**기술**: JWT + Redis

```python
# api/auth.py
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer

security = HTTPBearer()

def get_current_user(token: str = Depends(security)):
    try:
        payload = jwt.decode(token, SECRET_KEY)
        return payload["user_id"]
    except JWTError:
        raise HTTPException(status_code=401)

@router.post("/chat")
def chat(request: ChatRequest, user_id: str = Depends(get_current_user)):
    # user_id로 세션 분리
    ...
```

**예상 시간**: 3일

---

### 10. 데이터베이스 마이그레이션

#### PostgreSQL + Redis
**현재**: 메모리 세션

**프로덕션**:
- **PostgreSQL**: 사용자, 세션, 추천 히스토리 영구 저장
- **Redis**: Planning 캐시, 세션 상태 (TTL)

**스키마**:
```sql
CREATE TABLE users (
  id UUID PRIMARY KEY,
  email VARCHAR(255) UNIQUE,
  created_at TIMESTAMP
);

CREATE TABLE sessions (
  id UUID PRIMARY KEY,
  user_id UUID REFERENCES users(id),
  title VARCHAR(255),
  messages JSONB,
  last_analysis JSONB,
  created_at TIMESTAMP,
  updated_at TIMESTAMP
);

CREATE TABLE recommendations (
  id UUID PRIMARY KEY,
  session_id UUID REFERENCES sessions(id),
  product_id VARCHAR(255),
  score FLOAT,
  feedback INT,  -- 1 (좋아요), -1 (싫어요), NULL (없음)
  created_at TIMESTAMP
);
```

**마이그레이션 도구**: Alembic

**예상 시간**: 5일

---

### 11. 모니터링 & 로깅

#### Prometheus + Grafana
**메트릭**:
- 요청 수 (QPS)
- 응답 시간 (P50, P95, P99)
- 에러율
- 캐시 히트율

**구현**:
```python
# api/middleware/metrics.py
from prometheus_client import Counter, Histogram

request_count = Counter("requests_total", "Total requests", ["method", "endpoint"])
response_time = Histogram("response_time_seconds", "Response time")

@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    response_time.observe(time.time() - start_time)
    request_count.labels(method=request.method, endpoint=request.url.path).inc()
    return response
```

**예상 시간**: 3일

---

#### Sentry (에러 추적)
```python
import sentry_sdk

sentry_sdk.init(
    dsn="https://...",
    traces_sample_rate=1.0,
)

# 자동 에러 캡처
```

**예상 시간**: 1시간

---

### 12. CI/CD 파이프라인

#### GitHub Actions
```yaml
# .github/workflows/deploy.yml
name: Deploy

on:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v3
      - name: Run tests
        run: pytest tests/

  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - name: Build Docker image
        run: docker build -t cosmetic-agent .
      - name: Push to registry
        run: docker push ${{ secrets.REGISTRY }}/cosmetic-agent

  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - name: SSH deploy
        run: |
          ssh ${{ secrets.SERVER }} "
            docker pull ${{ secrets.REGISTRY }}/cosmetic-agent
            docker compose up -d
          "
```

**예상 시간**: 2일

---

### 13. 비용 최적화

#### LLM 모델 경량화
**현재**: Qwen2.5-14B (14B 파라미터)

**대안**:
- Qwen2.5-7B (절반 크기, 80% 성능)
- Quantization (INT4/INT8, 메모리 1/2)

**예상 효과**: 추론 시간 30-50% 단축

**예상 시간**: 1일 (벤치마크)

---

#### Graph RAG 압축
**현재**: JSON (329KB)

**대안**:
- MessagePack (바이너리, ~200KB)
- SQLite (인덱스 지원, 빠른 조회)

**예상 시간**: 2일

---

## 기술 부채 요약

| 항목 | 우선순위 | 예상 시간 | 영향도 | 상태 |
|------|----------|-----------|--------|------|
| ~~Ollama 연결 문제~~ | ~~🔴 HIGH~~ | ~~30분~~ | ~~⭐⭐⭐~~ | ✅ 완료 |
| ~~VLM 폴백~~ | ~~🔴 HIGH~~ | ~~1시간~~ | ~~⭐⭐⭐~~ | ✅ 완료 |
| ~~LLM 타임아웃~~ | ~~🔴 HIGH~~ | ~~1시간~~ | ~~⭐⭐⭐~~ | ✅ 완료 |
| 제품 데이터 확장 | 🟡 MEDIUM | 2-3일 | ⭐⭐ | 40% 완료 |
| 성분 데이터 확장 | 🟡 MEDIUM | 3-4일 | ⭐⭐ | 진행 중 |
| UI/UX 개선 | 🟡 MEDIUM | 1일 | ⭐⭐ | 대기 중 |
| 테스트 추가 | 🟡 MEDIUM | 2일 | ⭐⭐ | 대기 중 |
| 피드백 시스템 | 🟢 LOW | 3시간 | ⭐ | 대기 중 |
| 다국어 지원 | 🟢 LOW | 2일 | ⭐ | 대기 중 |
| 인증 시스템 | 🔵 FUTURE | 3일 | - | 계획 중 |
| DB 마이그레이션 | 🔵 FUTURE | 5일 | - | 계획 중 |
| 모니터링 | 🔵 FUTURE | 4일 | - | 계획 중 |
| CI/CD | 🔵 FUTURE | 2일 | - | 계획 중 |

**총 예상 시간 (MEDIUM)**: ~1.5주 (HIGH 우선순위 모두 완료 ✅)

---

## 다음 스프린트 제안

**Sprint 1 (1주)**:
1. Ollama 연결 문제 해결 (0.5일)
2. 에러 핸들링 개선 (0.5일)
3. 제품/성분 데이터 확장 (3일)
4. UI/UX 개선 (1일)

**Sprint 2 (1주)**:
1. 테스트 추가 (2일)
2. 피드백 시스템 (0.5일)
3. 모바일 반응형 (0.5일)
4. 문서 업데이트 (0.5일)
5. 버퍼 (1.5일)

---

## 참고 문서

- [ARCHITECTURE.md](../../ARCHITECTURE.md) - 시스템 아키텍처
- [performance-optimization.md](../design-docs/performance-optimization.md) - 성능 최적화
- [core-beliefs.md](../design-docs/core-beliefs.md) - 설계 원칙
