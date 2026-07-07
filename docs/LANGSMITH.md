# LangSmith 모니터링 & 디버깅 가이드

**LangSmith**: LangChain/LangGraph 애플리케이션의 Trace, Debug, Evaluate 플랫폼

**작성일**: 2026-03-31
**업데이트**: 2026-03-31

---

## 📋 목차

1. [개요](#개요)
2. [환경 설정](#환경-설정)
3. [Trace 확인](#trace-확인)
4. [성능 분석](#성능-분석)
5. [에러 추적](#에러-추적)
6. [팁 & 트러블슈팅](#팁--트러블슈팅)

---

## 개요

### LangSmith란?

LangSmith는 LangChain/LangGraph 애플리케이션의 **관찰성(Observability)**을 제공하는 플랫폼입니다.

**주요 기능**:
- 🔍 **Tracing**: 에이전트 실행 흐름 시각화
- 📊 **Performance**: 응답 시간, 토큰 사용량 모니터링
- 🐛 **Debugging**: 에러 발생 시 Input/Output 분석
- 📈 **Evaluation**: A/B 테스트, 프롬프트 최적화

### Cosmetic Multi-Agent에서의 역할

| 에이전트 | Trace 확인 내용 |
|----------|-----------------|
| **Supervisor** | Planning LLM 호출, 캐시 히트율, Fast Path 분기 |
| **Consultation** | 상담 질문 생성, 정보 추출, 완료 판단 |
| **Recommendation** | Graph RAG 탐색 시간, 점수 계산, Guardrail 검증 |
| **VLM** | 피부 분석 추론 시간, 심각도 판단 |
| **General** | 일반 QA 응답 시간 |

---

## 환경 설정

### 1. LangSmith 계정 생성

```bash
# 브라우저에서 접속
https://smith.langchain.com

# 회원가입 (무료 티어 제공)
- Email 또는 GitHub 계정으로 가입
- Organization 생성 (예: "cosmetic-agent")
```

### 2. API 키 발급

1. 로그인 후 우측 상단 **Settings** 클릭
2. 좌측 메뉴 **API Keys** 선택
3. **Create API Key** 클릭
4. Key Name 입력 (예: "local-dev")
5. API 키 복사 (한 번만 표시됨!)

**예시**:
```
lsv2_pt_xxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

### 3. 환경변수 설정

**`.env` 파일**:
```bash
# ── LangSmith 모니터링 ──────────────────────────
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=lsv2_pt_your_api_key_here
LANGCHAIN_PROJECT=cosmetic-multi-agent
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

**환경변수 설명**:

| 변수 | 설명 | 필수 여부 |
|------|------|-----------|
| `LANGCHAIN_TRACING_V2` | Tracing 활성화 (true/false) | ✅ 필수 |
| `LANGCHAIN_API_KEY` | LangSmith API 키 | ✅ 필수 |
| `LANGCHAIN_PROJECT` | 프로젝트 이름 (대시보드에서 구분) | ✅ 필수 |
| `LANGCHAIN_ENDPOINT` | LangSmith API 엔드포인트 | ⚠️ 선택 (기본값 사용 가능) |

### 4. 서비스 재시작

```bash
# Docker 서비스 재시작 (환경변수 적용)
docker compose restart api

# 또는 전체 재빌드
docker compose down && docker compose up -d
```

### 5. 연동 확인

```bash
# 환경변수 확인
docker exec cosmetic-multi-agent-api env | grep LANGCHAIN

# 예상 출력:
# LANGCHAIN_TRACING_V2=true
# LANGCHAIN_API_KEY=lsv2_pt_...
# LANGCHAIN_PROJECT=cosmetic-multi-agent

# 테스트 요청
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "세럼 추천해줘",
    "session_id": "langsmith-test"
  }'

# LangSmith 대시보드에서 Trace 확인
# https://smith.langchain.com/o/{org}/projects/p/{project}
```

---

## Trace 확인

### 대시보드 접속

```bash
# 브라우저에서
https://smith.langchain.com

# 프로젝트 선택
Projects > cosmetic-multi-agent
```

### Trace 목록

**Trace 테이블**에서 확인 가능한 정보:

| 컬럼 | 설명 | 예시 |
|------|------|------|
| **Run Name** | 에이전트 실행 이름 | `supervisor_node`, `recommendation_node` |
| **Status** | 실행 상태 | ✅ Success / ❌ Error |
| **Latency** | 응답 시간 | 2.34s |
| **Tokens** | 사용한 토큰 수 | Input: 250, Output: 180 |
| **Cost** | 예상 비용 (모델별) | $0.0023 |
| **Start Time** | 시작 시간 | 2026-03-31 14:23:45 |
| **User ID** | 세션 ID | `test-001` |

### 상세 Trace 분석

Trace를 클릭하면 다음 정보를 확인할 수 있습니다:

#### 1. Trace Tree (실행 흐름)

```
📊 AgentExecutor (3.2s) ✅
├─ 🔍 supervisor_node (0.5s) ✅
│  ├─ ⚡ Fast Path Check (0.01s)
│  ├─ 💾 Planning Cache Check (0.01s) → ❌ Cache miss
│  ├─ 🤖 Planning LLM (0.4s)
│  │  ├─ Input: "세럼 추천해줘"
│  │  └─ Output: {intent: "recommendation", confidence: 0.95}
│  └─ Decision: → recommendation_node
│
├─ 🛒 recommendation_node (2.6s) ✅
│  ├─ 🔍 Graph RAG Recommender (1.8s)
│  │  ├─ Condition→Effects mapping (0.05s)
│  │  ├─ Effects→Ingredients traversal (0.30s)
│  │  ├─ Ingredients→Products traversal (0.45s)
│  │  ├─ Category hard filter (0.02s)
│  │  └─ Score normalization (0.98s) ⚠️ 느림!
│  ├─ 🤖 Recommendation LLM (0.7s)
│  └─ ✅ GuardrailValidator (0.1s)
│
└─ ✅ Final Response
```

**색상 코드**:
- 🟢 녹색: 정상 (< 1초)
- 🟡 노란색: 보통 (1-2초)
- 🔴 빨간색: 느림 (> 2초)

#### 2. Input/Output

**Input 예시**:
```json
{
  "message": "세럼 추천해줘",
  "session_id": "test-001",
  "skin_type": "oily",
  "sensitivity": "normal"
}
```

**Output 예시**:
```json
{
  "response": "지성 피부에 적합한 세럼 3가지를 추천드립니다...",
  "recommendations": [
    {
      "product_name": "Niacinamide Serum",
      "score": 9.2,
      "category": "세럼"
    }
  ],
  "agent_used": "recommendation"
}
```

#### 3. Metadata

```json
{
  "session_id": "test-001",
  "agent_used": "recommendation",
  "consultation_active": false,
  "environment": "production",
  "model": "gemma4:26b",
  "temperature": 0.7
}
```

---

## 성능 분석

### 1. Latency 분석

#### 평균 응답 시간 확인

**대시보드**:
1. **Runs** 탭 선택
2. **Metrics** → **Latency** 확인
3. **Percentiles** 확인 (P50, P95, P99)

**목표 응답 시간**:
- P50: < 2초
- P95: < 5초
- P99: < 10초

#### 병목 노드 찾기

**Trace Tree에서 확인**:
1. Trace 클릭
2. Tree에서 가장 오래 걸린 노드 찾기
3. 노드 클릭 → 상세 정보 확인

**일반적인 병목**:

| 노드 | 정상 시간 | 병목 시 | 원인 |
|------|-----------|---------|------|
| **Planning LLM** | 0.3-0.5초 | > 2초 | LLM 응답 느림, 캐시 미사용 |
| **Graph RAG Traversal** | 0.8-1.5초 | > 3초 | 엣지 인덱싱 미적용, 대량 탐색 |
| **Recommendation LLM** | 0.5-1.0초 | > 2초 | 긴 프롬프트, 토큰 제한 초과 |
| **GuardrailValidator** | 0.05-0.1초 | > 0.5초 | 복잡한 검증 로직 |

### 2. 토큰 사용량 분석

**대시보드**:
1. **Runs** 탭
2. **Columns** → **Tokens** 활성화
3. **Input/Output 토큰 비율** 확인

**최적화 포인트**:
- Input 토큰 > 1000: 프롬프트 축소 고려
- Output 토큰 > 500: max_tokens 설정 확인
- 전체 토큰 > 2000: 캐싱 또는 요약 고려

### 3. 캐시 히트율 분석

**Planning 캐시 히트율**:
```bash
# Trace Tree에서 확인
supervisor_node
└─ Planning Cache Check
   ├─ Cache HIT: 0.01s ✅
   └─ Cache MISS: 0.4s (LLM 호출) ❌

# 목표: 30% 이상 캐시 히트
```

**개선 방법**:
- 캐시 키 정규화 (조사 제거: "봄철 화장품" ≈ "봄 화장품")
- 캐시 크기 확대 (현재: 1000 → 5000)
- Semantic 캐싱 도입 (임베딩 기반)

---

## 에러 추적

### 1. 에러 발생 시 Trace 확인

**대시보드 필터**:
```bash
# Status: Error만 보기
Filters > Status > Error

# 특정 에이전트만 보기
Filters > Tags > agent:recommendation
```

### 2. 에러 상세 분석

**Trace 클릭 후**:
1. **Error** 탭 선택
2. **Error Message** 확인
3. **Stack Trace** 확인
4. **Input/Output** 확인하여 원인 파악

**일반적인 에러**:

| 에러 | 원인 | 해결 방법 |
|------|------|-----------|
| `GuardrailViolation: min_score` | 추천 점수 < 0.3 | 정규화 로직 확인 (3.0~10.0) |
| `KeyError: 'preferred_category'` | VLM 결과에 카테고리 없음 | 기본값 설정 추가 |
| `TimeoutError: LLM` | LLM 응답 시간 초과 | timeout 설정 확대 (120s → 180s) |
| `IndexError: Graph RAG` | 추천 제품 0개 | 카테고리 필터 로직 확인 |

### 3. 에러 발생 빈도 분석

**대시보드**:
1. **Runs** 탭
2. **Filters** → **Status: Error**
3. **Group by** → **Error Type**
4. 가장 빈번한 에러 우선 해결

---

## 팁 & 트러블슈팅

### 💡 활용 팁

#### 1. 에이전트별 필터링

```bash
# 대시보드 Filters
Tags:
  - agent:supervisor
  - agent:consultation
  - agent:recommendation
  - agent:vlm
  - agent:general
```

#### 2. 세션별 추적

```bash
# User ID로 특정 세션 추적
Filters > User ID > "test-001"

# 세션 전체 흐름 확인
└─ 상담 시작
└─ 현재 루틴 질문
└─ 제품 종류 선택
└─ 추천 결과
```

#### 3. A/B 테스트

**프롬프트 변경 전후 비교**:
1. **Baseline**: 기존 프롬프트로 100개 요청 → 평균 latency 기록
2. **Experiment**: 새 프롬프트로 100개 요청 → 평균 latency 비교
3. **Analysis**: t-test로 통계적 유의성 검증

#### 4. Custom Tags 추가

**코드에서 태그 추가**:
```python
# graphs/agents/recommendation.py

from langsmith import traceable

@traceable(
    run_type="chain",
    tags=["agent:recommendation", "version:v2.1", "experiment:price-filter"]
)
def recommendation_node(state: AgentState) -> dict:
    # ...
```

**대시보드에서 태그 필터링**:
```bash
Filters > Tags > version:v2.1
```

### 🛠️ 트러블슈팅

#### 문제 1: Trace가 안 보일 때

**원인 체크**:
```bash
# 1. 환경변수 확인
docker exec cosmetic-multi-agent-api env | grep LANGCHAIN

# 2. API 키 유효성 확인
curl -H "X-API-Key: $LANGCHAIN_API_KEY" \
  https://api.smith.langchain.com/info

# 3. 네트워크 확인
docker exec cosmetic-multi-agent-api ping -c 3 api.smith.langchain.com

# 4. 로그 확인
docker logs cosmetic-multi-agent-api | grep -i langsmith
```

**해결 방법**:
- API 키 재발급
- 방화벽 설정 확인
- 서비스 재시작

#### 문제 2: Trace가 느리게 표시될 때

**원인**:
- LangSmith는 비동기로 Trace 전송 (5-10초 딜레이)
- 네트워크 지연

**해결 방법**:
- 브라우저 새로고침 (F5)
- 5-10초 대기 후 확인

#### 문제 3: 토큰 사용량이 0으로 표시될 때

**원인**:
- Ollama는 토큰 사용량 반환하지 않음
- LangSmith는 OpenAI API 기반 토큰 추정

**해결 방법**:
- 수동으로 토큰 카운트 추가 (tiktoken 라이브러리)
- 또는 무시 (Ollama는 무료이므로 토큰 비용 불필요)

#### 문제 4: Trace Tree가 너무 복잡할 때

**필터링**:
```bash
# 특정 노드만 보기
Trace Tree > Filter > "recommendation"

# Depth 제한
Settings > Max Depth > 3
```

---

## 관련 문서

- [HARNESS.md](./HARNESS.md) - Harness Engineering (관찰성, 가드레일, 일관성)
- [performance-optimization.md](./design-docs/performance-optimization.md) - 성능 최적화
- [AGENTS.md](./AGENTS.md) - 에이전트 아키텍처

---

## 외부 링크

- [LangSmith 공식 문서](https://docs.smith.langchain.com/)
- [LangSmith Python SDK](https://github.com/langchain-ai/langsmith-sdk)
- [LangChain Tracing 가이드](https://python.langchain.com/docs/langsmith/walkthrough)
