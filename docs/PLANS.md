# 프로젝트 로드맵 & 향후 계획

**마지막 업데이트**: 2026-03-31

## 프로젝트 단계

### ✅ Phase 1: MVP (완료)
**목표**: 핵심 기능 구현 및 기술 검증

**완료 항목**:
- ✅ LangGraph 멀티 에이전트 시스템
- ✅ Supervisor (Planning + ReAct)
- ✅ Consultation (대화형 상담)
- ✅ Skin Analysis (MiniCPM-V-2_6 VLM 기반 피부 분석)
- ✅ Recommendation (Graph RAG 기반 추천)
- ✅ Comparison (제품 비교)
- ✅ ProductAnalysis (성분 분석)
- ✅ General (일반 답변, synthesize 통합)
- ✅ Synthesize (최종 응답 합성)
- ✅ Frontend (React + TypeScript + Shadcn/ui)
- ✅ SSE 스트리밍
- ✅ 성능 최적화 (Fast Path, 캐싱, 엣지 인덱싱)

**성과**:
- 평균 응답 시간: 2.5초 → 1.3초 (48% 개선)
- 스트리밍 지원 → 실시간 피드백
- 세션 관리 (메모리 + localStorage)

---

### 🔄 Phase 2: 데이터 & 안정성 (진행 중)
**목표**: 데이터 확장 및 프로덕션 준비

**우선순위**:
1. 🔴 **Ollama 연결 안정화** (즉시)
2. 🔴 **에러 핸들링 강화** (즉시)
3. 🟡 **제품 데이터 확장** ✅ **40% 완료** (75 → 199 / 목표 500+)
4. 🟡 **성분 데이터 확장** ⏳ **11% 완료** (75 → 112 / 목표 1000+)
5. 🟡 **테스트 추가** (유닛 + E2E)
6. 🟡 **UI/UX 개선** (모바일 반응형, 상세 모달)

**진행 상황** (2026-04-02):
- ✅ OCR 데이터 파이프라인 구축 (EasyOCR + 규칙 기반 교정)
- ✅ 네이버 쇼핑 124개 제품 통합
- ✅ 37개 신규 성분 추가
- ✅ Graph RAG v2.1 (199 제품, 112 성분, 1,247 엣지)
- ✅ **Harness Engineering 통합 완료** (OpenAI 방식)
  - 관찰성: 7개 노드 메트릭 수집
  - 가드레일: 2개 에이전트 검증 (recommendation, supervisor)
  - 일관성: 문서-코드 일치성 CLI 도구

**예상 기간**: 2-3주 (1주 경과)

**주요 작업**:

#### 1. 데이터 파이프라인 ✅ 구축 완료

**완료 (2026-04-02)**:
```
네이버 쇼핑 크롤링 (1,682개)
  ↓
EasyOCR 추출 (124개 이미지)
  ↓
규칙 기반 오타 교정 (60개 패턴)
  ↓
Graph RAG 통합 (퍼지 매칭)
  ↓
✅ 75 → 199 제품 (+165%)
✅ 75 → 112 성분 (+49%)
✅ 976 → 1,247 엣지 (+28%)
```

**남은 작업**:
```
올리브영, 화해, EWG 크롤링
  ↓
데이터 정제 (중복 제거, 성분 매핑)
  ↓
Graph RAG 확장
```

**도구**:
- OCR: EasyOCR (한글+영문, GPU)
- 크롤링: Scrapy 또는 BeautifulSoup + Pandas

**목표 데이터** (최종):
- 제품: 500+ (현재 199, **40% 달성**)
- 성분: 1000+ (현재 112, **11% 달성**)
- 엣지: 5000+ (현재 1,247, **25% 달성**)

#### 2. 테스트 커버리지
**Backend**:
```python
tests/
├── test_graph_rag.py         # Graph RAG 로직
├── test_supervisor.py         # Fast Path, 캐싱
├── test_agents.py             # 각 에이전트 노드
├── test_api.py                # API 엔드포인트
└── test_vlm.py                # VLM 통합
```

**Frontend**:
```typescript
e2e/
├── chat.spec.ts               # 채팅 흐름
├── image-upload.spec.ts       # 이미지 업로드
├── recommendations.spec.ts    # 추천 카드
└── sessions.spec.ts           # 세션 관리
```

**목표**: 80% 커버리지

---

### 🔜 Phase 3: 고급 기능 (2-4주 후)
**목표**: 사용자 경험 고도화

**기능**:

#### 1. 가격 비교 통합
```
Graph RAG에 가격 정보 추가
  ↓
제품 추천 시 가격대 필터링
  ↓
"예산 5만원으로 추천해줘" 지원
```

**데이터 소스**: 올리브영, 쿠팡, 네이버 쇼핑

**예상 시간**: 3일

---

#### 2. 리뷰 감성 분석
```
크롤링 (올리브영, 화해 리뷰)
  ↓
감성 분석 LLM (긍정/부정/중립)
  ↓
제품 추천 시 리뷰 점수 반영
```

**모델**: KoBERT 또는 Qwen2.5 (Zero-shot)

**예상 시간**: 5일

---

#### 3. 루틴 생성 자동화
**현재**: 사용자가 질문하면 General Agent가 답변

**개선**: 추천 결과 기반 자동 루틴 생성

```python
# graphs/agents/routine.py
def routine_node(state: AgentState) -> dict:
    recommendations = state["recommendations"]

    # 제품 카테고리별 분류
    cleanser = [r for r in recommendations if r["category"] == "클렌저"]
    toner = [r for r in recommendations if r["category"] == "토너"]
    serum = [r for r in recommendations if r["category"] == "세럼"]
    cream = [r for r in recommendations if r["category"] == "크림"]

    # 루틴 생성 (아침/저녁)
    routine = {
        "morning": [cleanser[0], toner[0], serum[0], cream[0]],
        "evening": [cleanser[0], toner[0], serum[0], cream[0]]
    }

    # LLM으로 설명 생성
    explanation = generate_routine_explanation(routine)

    return {"routine": routine, "final_response": explanation}
```

**UI**:
```tsx
<RoutineTimeline routine={routine} />
// 1. 클렌저 → 2. 토너 → 3. 세럼 → 4. 크림
```

**예상 시간**: 4일

---

#### 4. 개인화 추천 (강화학습)
**현재**: 모든 사용자에게 동일한 추천 알고리즘

**개선**: 사용자 피드백 기반 개인화

```
사용자 피드백 수집 (👍/👎)
  ↓
추천 알고리즘 학습 (Contextual Bandit)
  ↓
사용자별 가중치 조정
```

**알고리즘**: Thompson Sampling 또는 UCB

**예상 시간**: 1주

---

### 🚀 Phase 4: 프로덕션 배포 (4-6주 후)
**목표**: 실제 서비스 런칭

**인프라**:

#### 1. 스케일 아웃
**현재**: 단일 Docker 컨테이너

**프로덕션**:
```
Nginx (Load Balancer)
  ↓
FastAPI × N (Kubernetes Pods)
  ↓
PostgreSQL (Master-Replica)
  ↓
Redis Cluster (캐시)
```

**예상 비용**: $200-500/월 (AWS EKS 기준)

---

#### 2. 모니터링 스택
```
Prometheus (메트릭 수집)
  ↓
Grafana (대시보드)
  ↓
Alertmanager (알림)
  ↓
Slack/PagerDuty
```

**주요 메트릭**:
- QPS (초당 요청 수)
- P95 응답 시간
- 에러율
- 캐시 히트율
- GPU 사용률

---

#### 3. 보안 강화
**인증**:
```python
# JWT + Refresh Token
@router.post("/login")
def login(email: str, password: str):
    user = authenticate(email, password)
    access_token = create_access_token(user.id, expires_in=15m)
    refresh_token = create_refresh_token(user.id, expires_in=7d)
    return {"access_token": access_token, "refresh_token": refresh_token}
```

**Rate Limiting**:
```python
from slowapi import Limiter

limiter = Limiter(key_func=get_remote_address)

@app.post("/chat")
@limiter.limit("10/minute")  # 분당 10회 제한
def chat(request: ChatRequest):
    ...
```

**HTTPS**: Let's Encrypt (자동 갱신)

---

#### 4. CI/CD 파이프라인
```yaml
# .github/workflows/deploy.yml
Commit → GitHub
  ↓
  Run Tests (pytest, npm test)
  ↓
  Build Docker Image
  ↓
  Push to ECR/DockerHub
  ↓
  Deploy to Kubernetes (ArgoCD)
  ↓
  Health Check
  ↓
  Rollback if Failed
```

**롤백 전략**: Blue-Green Deployment

---

## 기술 로드맵

### 단기 (1-2개월)
- [ ] 데이터 확장 (500+ 제품, 1000+ 성분)
- [ ] 테스트 커버리지 80%
- [ ] 에러 핸들링 강화
- [ ] UI/UX 개선 (모바일 반응형)
- [ ] 가격 비교 통합

### 중기 (3-6개월)
- [ ] 리뷰 감성 분석
- [ ] 루틴 자동 생성
- [ ] 개인화 추천 (강화학습)
- [ ] PostgreSQL + Redis 마이그레이션
- [ ] 인증 시스템
- [ ] CI/CD 파이프라인

### 장기 (6-12개월)
- [ ] Kubernetes 배포
- [ ] 다국어 지원 (영어, 일본어)
- [ ] 모바일 앱 (React Native)
- [ ] 커뮤니티 기능 (리뷰, Q&A)
- [ ] 파트너십 (브랜드 제휴)

---

## 비즈니스 모델 (검토 중)

### 1. B2C (소비자 직접)
- **무료 플랜**: 하루 10회 추천
- **프리미엄 플랜**: $9.99/월 (무제한 추천, 우선 지원)

### 2. B2B (기업 제휴)
- **브랜드**: 제품 데이터 제공 → 추천 우선순위 상승
- **이커머스**: API 통합 → 제품 페이지에 추천 위젯 제공

### 3. 광고 모델
- **스폰서 제품**: 추천 결과에 "Sponsored" 표시

---

## 성공 지표 (KPI)

### Phase 2 (데이터 & 안정성)
- [ ] 제품 데이터 500+ 개
- [ ] 성분 데이터 1000+ 개
- [ ] 테스트 커버리지 80%
- [ ] 평균 응답 시간 < 1초
- [ ] 에러율 < 0.1%

### Phase 3 (고급 기능)
- [ ] 사용자 피드백 수집 1000+ 건
- [ ] 개인화 추천 정확도 +10%
- [ ] 리뷰 통합 제품 100+ 개

### Phase 4 (프로덕션)
- [ ] DAU (일일 활성 사용자) 100+
- [ ] MAU (월간 활성 사용자) 1000+
- [ ] 세션당 대화 수 5+
- [ ] 사용자 만족도 (NPS) > 50

---

## 리스크 & 대응

### 1. GPU 비용
**리스크**: VLM 추론 시 GPU 필수 → 높은 인프라 비용

**대응**:
- VLM 호출 최소화 (캐싱, 이미지 품질 체크)
- Quantization (INT4/INT8)
- CPU 폴백 (느리지만 동작)

### 2. 데이터 품질
**리스크**: 크롤링 데이터 부정확 → 잘못된 추천

**대응**:
- 수동 검증 (샘플 100개)
- 사용자 피드백 수집
- 주기적 데이터 업데이트 (주 1회)

### 3. LLM 환각
**리스크**: LLM이 존재하지 않는 제품 추천

**대응**:
- Graph RAG 기반 추천 (지식 그래프 제약)
- LLM은 설명만 생성 (제품 선택은 알고리즘)

### 4. 법적 책임
**리스크**: 제품 추천 후 피부 트러블 발생 → 책임 소재

**대응**:
- 면책 조항 (사용자 동의 필수)
- "의학적 조언이 아님" 명시
- 피부과 전문의 상담 권장

---

## 팀 구성 (향후)

**현재**: 1인 개발

**이상적 팀**:
- **Backend Engineer** × 2 (FastAPI, LangGraph)
- **Frontend Engineer** × 1 (React, TypeScript)
- **ML Engineer** × 1 (LLM, VLM, 강화학습)
- **Data Engineer** × 1 (크롤링, ETL, Graph RAG)
- **Designer** × 1 (UI/UX)
- **Product Manager** × 1 (로드맵, 우선순위)

---

## 다음 액션 아이템

### 이번 주
1. [ ] Ollama 연결 문제 해결
2. [ ] VLM 폴백 구현
3. [ ] LLM 타임아웃 처리
4. [ ] 제품 데이터 크롤링 스크립트 작성

### 다음 주
1. [ ] 제품 데이터 500개 수집
2. [ ] 성분 데이터 1000개 수집
3. [ ] 유닛 테스트 작성 시작
4. [ ] 모바일 반응형 디자인

---

## 참고 문서

- [ARCHITECTURE.md](./ARCHITECTURE.md) - 시스템 아키텍처
- [AGENTS.md](./AGENTS.md) - 에이전트 상세
- [docs/exec-plans/tech-debt-tracker.md](./docs/exec-plans/tech-debt-tracker.md) - 기술 부채
- [docs/design-docs/performance-optimization.md](./docs/design-docs/performance-optimization.md) - 성능 최적화
