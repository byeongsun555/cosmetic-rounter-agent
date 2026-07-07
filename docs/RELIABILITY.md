# 신뢰성 체크리스트

**마지막 업데이트**: 2026-06-11

## 개요

이 문서는 **시스템 신뢰성**(안정성, 가용성, 복원력)을 체계적으로 점검하기 위한 체크리스트입니다.

**목적**:
- 프로덕션 환경에서 안정적 운영
- 장애 발생 시 빠른 복구
- 사용자 경험 유지 (다운타임 최소화)

**사용법**:
1. 각 항목을 검토하여 ✅/⚠️/❌ 표시
2. ❌/⚠️ 항목은 우선순위에 따라 개선
3. 정기적으로 재평가 (월 1회)

**신뢰성 원칙**:
- **고가용성 (High Availability)**: 99.9% 업타임 목표
- **복원력 (Resilience)**: 장애 시 자동 복구
- **예측 가능성 (Predictability)**: 일관된 성능
- **관측 가능성 (Observability)**: 문제 빠른 탐지

---

## 1. 가용성 (Availability)

### 1.1 서비스 상태

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 서비스가 정상 작동 중 (200 OK) |  | 🔴 HIGH |  |
| Health check 엔드포인트 구현 (/health) |  | 🔴 HIGH |  |
| Readiness probe 구현 (의존성 확인) |  | 🟡 MEDIUM |  |
| Liveness probe 구현 (데드락 탐지) |  | 🟡 MEDIUM |  |
| 업타임 99.9% 이상 (월간) |  | 🔴 HIGH |  |

**예시 구현**:
```python
# api/routers/health.py
from fastapi import APIRouter, HTTPException

router = APIRouter()

@router.get("/health")
def health_check():
    """Liveness probe - 프로세스가 살아있는가"""
    return {"status": "ok"}

@router.get("/ready")
def readiness_check():
    """Readiness probe - 트래픽 받을 준비가 됐는가"""
    checks = {
        "ollama": check_ollama_connection(),
        "graph_rag": check_graph_rag_loaded(),
    }
    if not all(checks.values()):
        raise HTTPException(503, detail=checks)
    return {"status": "ready", "checks": checks}
```

---

### 1.2 외부 의존성

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| Ollama 연결 실패 시 재시도 (3회, exponential backoff) |  | 🔴 HIGH |  |
| Ollama 타임아웃 설정 (30초) |  | 🔴 HIGH |  |
| VLM 실패 시 폴백 (텍스트 기반 상담으로) |  | 🟡 MEDIUM |  |
| Graph RAG 로드 실패 시 에러 알림 |  | 🔴 HIGH |  |
| 네트워크 타임아웃 설정 (모든 HTTP 호출) |  | 🟡 MEDIUM |  |

**예시 구현**:
```python
# core/llm_client.py
import time
from requests.exceptions import Timeout, ConnectionError

def call_ollama_with_retry(prompt: str, max_retries=3):
    for attempt in range(max_retries):
        try:
            response = requests.post(
                OLLAMA_BASE_URL,
                json={"prompt": prompt},
                timeout=30,  # 30초 타임아웃
            )
            response.raise_for_status()
            return response.json()
        except (Timeout, ConnectionError) as e:
            if attempt == max_retries - 1:
                logger.error(f"Ollama 연결 실패 (3회 재시도): {e}")
                raise
            backoff = 2 ** attempt  # 1초, 2초, 4초
            logger.warning(f"Ollama 재시도 {attempt+1}/{max_retries} ({backoff}초 후)")
            time.sleep(backoff)
```

---

## 2. 복원력 (Resilience)

### 2.1 에러 핸들링

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 모든 API 엔드포인트에 try-except |  | 🔴 HIGH |  |
| 에러 발생 시 500 대신 적절한 HTTP 상태 코드 (400, 404, 503) |  | 🟡 MEDIUM |  |
| 에러 메시지가 사용자 친화적 (기술 용어 X) |  | 🟡 MEDIUM |  |
| 에러 발생 시 로그 기록 (스택 트레이스 포함) |  | 🔴 HIGH |  |
| 연속 에러 시 알림 (5분 내 10회 이상) |  | 🟡 MEDIUM |  |

**예시 패턴**:
```python
# api/routers/agent.py
@router.post("/chat")
async def chat(request: ChatRequest):
    try:
        result = await agent_service.process_message(request)
        return result
    except OllamaConnectionError as e:
        logger.error(f"Ollama 연결 오류: {e}", exc_info=True)
        raise HTTPException(503, "AI 서비스 연결 오류. 잠시 후 다시 시도해주세요.")
    except ValidationError as e:
        logger.warning(f"입력 검증 실패: {e}")
        raise HTTPException(400, "입력 형식이 올바르지 않습니다.")
    except Exception as e:
        logger.error(f"예기치 않은 오류: {e}", exc_info=True)
        raise HTTPException(500, "서버 오류가 발생했습니다.")
```

**구현된 복원력 패턴 (2026-06-04)**:

- **세션 휘발 시 추천 복원 (2026-06-11)** — `ChatRequest.conditions` + `_build_initial_state`:
  피부 분석 결과(vlm_input)는 인메모리 세션에만 저장되어 API 재시작·TTL 만료 시 휘발된다. 클라이언트가 보관 중인 분석 조건(`conditions`)을 추천 요청에 함께 보내면, 세션 메타에 vlm_input이 없어도 이를 복원하여 추천이 가드레일 위반으로 상담/설문에 빠지지 않는다.
- **SSE 스트림 disconnect 정리** — `process_message_stream` `finally` 블록:
  `GeneratorExit`(클라이언트 disconnect)이 `except Exception`으로 잡히지 않으므로, 부수 상태 정리(langfuse flush·히스토리 갱신/롤백·세션 저장)를 `finally`로 처리. 응답 없이 종료 시 dangling `HumanMessage` 롤백으로 다음 턴 문맥 오염 방지.
- **동기 graph.invoke 에러 시 HumanMessage 롤백** — `process_message`:
  `graph.invoke` 예외 발생 시 `try/except` + 롤백으로 다음 턴에 사용자 메시지만 있고 AI 응답이 없는 비대칭 히스토리 방지.
- **히스토리 압축 circuit breaker** — `_compress_history`:
  연속 3회 LLM 압축 실패 시 2분간 LLM 호출 스킵하고 단순 트리밍으로 폴백. Ollama 다운 시 매 턴마다 타임아웃 대기하던 문제 해결.
- **Celery idempotency + 재배달** — `analyze_image_task`:
  `acks_late=True` + `reject_on_worker_lost=True`로 SIGKILL 시 재배달. 이미지 파일 부재 = 완료 실행으로 판단해 즉시 반환(GPU 중복 처리 방지).
- **Health 의존성 체크** — `GET /health`:
  Graph RAG 파일 존재 + Redis ping 체크. 실패 시 503 반환. Docker healthcheck·readiness probe가 실질적 의미를 갖도록 개선.
- **이미지 매직 바이트 검증** — `validate_image_upload`:
  Content-Type 헤더 스푸핑 방지. JPEG/PNG/WebP 파일 시그니처 검증.
- **세션 ID UUID 검증** — `/session/{id}` 경로:
  non-UUID 형식 시 400 반환. 임의 문자열로 세션 조회·삭제 차단.
- **admin/graph/stats 에러 처리** — `GET /admin/graph/stats`:
  JSON 파일 손상·누락 시 500 crash 대신 503 반환.
- **폴링 404 즉시 중단** — 프론트엔드 `sendImageMessage`:
  task 404 시 10분 폴링 계속하던 문제 수정. 404는 즉시 throw.

---

### 2.2 Graceful Degradation

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| VLM 실패 시 텍스트 상담으로 폴백 |  | 🟡 MEDIUM |  |
| 추천 실패 시 일반 답변으로 폴백 |  | 🟡 MEDIUM |  |
| 캐시 실패 시 직접 계산 (성능 저하 허용) |  | 🟢 LOW |  |
| 이미지 업로드 실패 시 텍스트 입력 유도 |  | 🟡 MEDIUM |  |
| 부분 실패 시 성공한 부분만 반환 |  | 🟢 LOW |  |

**예시**:
```python
# graphs/agents/supervisor.py
def supervisor_node(state: AgentState) -> dict:
    try:
        # VLM 호출 시도
        skin_analysis = call_vlm(state["image_path"])
        return {"next_agent": "recommendation"}
    except VLMError:
        logger.warning("VLM 실패, 상담으로 폴백")
        return {
            "next_agent": "consultation",
            "final_response": "이미지 분석이 어려워요. 피부 상태를 텍스트로 설명해주시겠어요?",
        }
```

---

### 2.3 Circuit Breaker

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 외부 서비스 연속 실패 시 Circuit Open (5회) |  | 🟡 MEDIUM |  |
| Circuit Open 시 즉시 실패 (재시도 X) |  | 🟡 MEDIUM |  |
| 일정 시간 후 Half-Open (자동 복구 시도) |  | 🟢 LOW |  |

**예시**:
```python
# core/circuit_breaker.py
from datetime import datetime, timedelta

class CircuitBreaker:
    def __init__(self, failure_threshold=5, timeout=60):
        self.failure_count = 0
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
        self.last_failure_time = None

    def call(self, func, *args, **kwargs):
        if self.state == "OPEN":
            if datetime.now() - self.last_failure_time > timedelta(seconds=self.timeout):
                self.state = "HALF_OPEN"
            else:
                raise Exception("Circuit breaker OPEN")

        try:
            result = func(*args, **kwargs)
            if self.state == "HALF_OPEN":
                self.state = "CLOSED"
                self.failure_count = 0
            return result
        except Exception as e:
            self.failure_count += 1
            self.last_failure_time = datetime.now()
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
            raise e
```

---

## 3. 성능 (Performance)

### 3.1 응답 시간

| 항목 | 평가 | 목표 | 현재 | 비고 |
|------|------|------|------|------|
| P50 응답 시간 (중간값) |  | < 1초 |  |  |
| P95 응답 시간 |  | < 3초 |  |  |
| P99 응답 시간 |  | < 5초 |  |  |
| 스트리밍 첫 토큰 시간 (TTFT) |  | < 500ms |  |  |
| 이미지 업로드 처리 시간 |  | < 10초 |  |  |

**측정 방법**:
```python
# core/metrics.py
import time
from functools import wraps

def measure_latency(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        start = time.time()
        result = func(*args, **kwargs)
        latency = time.time() - start
        logger.info(f"{func.__name__} latency: {latency:.3f}s")
        # Prometheus 메트릭 기록
        return result
    return wrapper
```

---

### 3.2 처리량 (Throughput)

| 항목 | 평가 | 목표 | 현재 | 비고 |
|------|------|------|------|------|
| QPS (초당 요청 수) |  | 10+ |  |  |
| 동시 접속자 수 |  | 100+ |  |  |
| 이미지 업로드 동시 처리 |  | 5+ |  |  |

---

### 3.3 리소스 사용률

| 항목 | 평가 | 목표 | 현재 | 비고 |
|------|------|------|------|------|
| CPU 사용률 (평균) |  | < 70% |  |  |
| 메모리 사용률 |  | < 80% |  |  |
| GPU 사용률 (VLM 추론 시) |  | < 90% |  |  |
| 디스크 I/O |  | < 80% |  |  |
| 네트워크 대역폭 |  | < 70% |  |  |

**모니터링 명령어**:
```bash
# CPU, 메모리
docker stats cosmetic-multi-agent-api

# GPU (NVIDIA)
nvidia-smi -l 1

# 디스크
df -h
iostat -x 1
```

---

## 4. 확장성 (Scalability)

### 4.1 수평 확장

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 상태 없는 설계 (Stateless) |  | 🔴 HIGH |  |
| 세션이 외부 저장소에 저장 (Redis, DB) |  | 🟡 MEDIUM |  |
| 로드 밸런서 지원 (Nginx, ALB) |  | 🟡 MEDIUM |  |
| 컨테이너 오케스트레이션 (Kubernetes) |  | 🟢 LOW |  |

**현재 상태**:
- ⚠️ **세션이 메모리 기반** → Redis 마이그레이션 필요
- ✅ **Graph RAG가 로컬 JSON** → 불변 데이터, 복사 가능
- ✅ **Ollama가 외부 서비스** → 여러 백엔드가 공유 가능

---

### 4.2 수직 확장

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 멀티프로세싱 지원 (Gunicorn workers) |  | 🟡 MEDIUM |  |
| 비동기 처리 (async/await) |  | 🔴 HIGH |  |
| GPU 멀티태스킹 (MPS, MIG) |  | 🟢 LOW |  |

**예시 (Gunicorn)**:
```bash
# 4개 워커로 실행 (CPU 코어 수에 맞춤)
gunicorn app:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

---

### 4.3 캐싱

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| Planning LLM 캐싱 구현 ✅ |  | 🔴 HIGH |  |
| Graph RAG 엣지 인덱싱 ✅ |  | 🔴 HIGH |  |
| HTTP 응답 캐싱 (CDN) |  | 🟢 LOW |  |
| 캐시 히트율 > 30% |  | 🟡 MEDIUM |  |
| 캐시 무효화 전략 명확 |  | 🟡 MEDIUM |  |

---

## 5. 모니터링 & 관측성 (Observability)

### 5.1 로깅

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 구조화된 로그 (JSON 포맷) |  | 🟡 MEDIUM |  |
| 로그 레벨 적절 (DEBUG/INFO/WARNING/ERROR) |  | 🔴 HIGH |  |
| Request ID 추적 (분산 추적) |  | 🟡 MEDIUM |  |
| 로그 중앙화 (ELK, CloudWatch) |  | 🟢 LOW |  |
| 로그 검색 가능 (Kibana) |  | 🟢 LOW |  |

**예시 (구조화된 로그)**:
```python
import logging
import json

class JSONFormatter(logging.Formatter):
    def format(self, record):
        log_data = {
            "timestamp": self.formatTime(record),
            "level": record.levelname,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
        }
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        return json.dumps(log_data)

# 사용
logger = logging.getLogger(__name__)
logger.info("사용자 요청", extra={"user_id": "123", "session_id": "abc"})
```

---

### 5.2 메트릭

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 응답 시간 메트릭 (P50, P95, P99) |  | 🔴 HIGH |  |
| 에러율 메트릭 (4xx, 5xx) |  | 🔴 HIGH |  |
| QPS (초당 요청 수) |  | 🟡 MEDIUM |  |
| 캐시 히트율 |  | 🟡 MEDIUM |  |
| GPU 사용률 (VLM 추론) |  | 🟡 MEDIUM |  |
| Prometheus + Grafana 대시보드 |  | 🟢 LOW |  |

**예시 (Prometheus)**:
```python
from prometheus_client import Counter, Histogram

# 메트릭 정의
request_count = Counter("http_requests_total", "Total HTTP requests", ["method", "endpoint", "status"])
request_latency = Histogram("http_request_duration_seconds", "HTTP request latency")

# 사용
with request_latency.time():
    result = process_request(request)
request_count.labels(method="POST", endpoint="/chat", status="200").inc()
```

---

### 5.3 알림 (Alerting)

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 에러율 > 5% 시 알림 |  | 🔴 HIGH |  |
| 응답 시간 > 5초 (P99) 시 알림 |  | 🟡 MEDIUM |  |
| 서비스 다운 시 즉시 알림 |  | 🔴 HIGH |  |
| 디스크 사용률 > 80% 시 알림 |  | 🟡 MEDIUM |  |
| GPU OOM 시 알림 |  | 🟡 MEDIUM |  |
| Slack/PagerDuty 연동 |  | 🟢 LOW |  |

**예시 (Alertmanager)**:
```yaml
# alertmanager.yml
route:
  receiver: 'slack'

receivers:
  - name: 'slack'
    slack_configs:
      - api_url: 'https://hooks.slack.com/services/XXX'
        channel: '#alerts'
        text: 'Alert: {{ .CommonAnnotations.summary }}'

# Prometheus 알림 규칙
groups:
  - name: api_alerts
    rules:
      - alert: HighErrorRate
        expr: rate(http_requests_total{status=~"5.."}[5m]) > 0.05
        annotations:
          summary: "API error rate > 5%"
```

---

## 6. 백업 & 복구 (Backup & Recovery)

### 6.1 데이터 백업

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| Graph RAG JSON 백업 (일 1회) |  | 🟡 MEDIUM |  |
| 세션 데이터 백업 (Redis AOF/RDB) |  | 🟡 MEDIUM |  |
| 로그 백업 (S3, Glacier) |  | 🟢 LOW |  |
| 백업 무결성 검증 (월 1회) |  | 🟡 MEDIUM |  |
| 백업 복구 테스트 (분기 1회) |  | 🟡 MEDIUM |  |

---

### 6.2 재해 복구 (Disaster Recovery)

| 항목 | 평가 | 목표 | 현재 | 비고 |
|------|------|------|------|------|
| RTO (Recovery Time Objective) |  | < 1시간 |  | 서비스 재시작 시간 |
| RPO (Recovery Point Objective) |  | < 1시간 |  | 데이터 손실 허용 |
| 백업 복구 절차 문서화 |  | ✅ |  |  |
| DR 훈련 (분기 1회) |  | ✅ |  |  |

**복구 절차 예시**:
```bash
# 1. 백업에서 Graph RAG 복구
aws s3 cp s3://backup/graph_rag_unified.json data/

# 2. Docker 컨테이너 재시작
docker compose down
docker compose up -d

# 3. Health check 확인
curl http://localhost:8014/api/v1/health
```

---

## 7. 테스트 (Testing)

### 7.1 신뢰성 테스트

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 부하 테스트 (Load Test) - 10 QPS, 5분 |  | 🟡 MEDIUM |  |
| 스트레스 테스트 (Stress Test) - 한계 찾기 |  | 🟢 LOW |  |
| Chaos 테스트 (Ollama 강제 중단) |  | 🟢 LOW |  |
| 롱런 테스트 (24시간 연속 실행) |  | 🟢 LOW |  |

**예시 (Locust 부하 테스트)**:
```python
# locustfile.py
from locust import HttpUser, task, between

class ChatUser(HttpUser):
    wait_time = between(1, 3)

    @task
    def send_chat(self):
        self.client.post("/api/v1/agent/chat", json={
            "message": "세럼 추천해줘",
            "session_id": "test-session",
        })

# 실행: locust -f locustfile.py --host http://localhost:8014
```

---

### 7.2 에러 주입 (Fault Injection)

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| Ollama 타임아웃 시뮬레이션 |  | 🟡 MEDIUM |  |
| VLM OOM 시뮬레이션 |  | 🟢 LOW |  |
| 네트워크 지연 시뮬레이션 (tc qdisc) |  | 🟢 LOW |  |
| 디스크 풀 시뮬레이션 |  | 🟢 LOW |  |

---

## 8. 배포 (Deployment)

### 8.1 배포 전략

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| Blue-Green 배포 (무중단) |  | 🟡 MEDIUM |  |
| Canary 배포 (점진적 롤아웃) |  | 🟢 LOW |  |
| Rollback 절차 문서화 |  | 🔴 HIGH |  |
| 배포 전 Health check 확인 |  | 🔴 HIGH |  |
| 배포 후 스모크 테스트 |  | 🟡 MEDIUM |  |

---

### 8.2 CI/CD

| 항목 | 평가 | 우선순위 | 비고 |
|------|------|----------|------|
| 자동 테스트 (pytest, npm test) |  | 🔴 HIGH |  |
| 자동 배포 (Git push → 프로덕션) |  | 🟡 MEDIUM |  |
| 배포 성공률 > 95% |  | 🟡 MEDIUM |  |
| 평균 배포 시간 < 10분 |  | 🟢 LOW |  |

---

## 신뢰성 점수

| 카테고리 | ✅ | ⚠️ | ❌ | 점수 |
|----------|-----|-----|-----|------|
| 1. 가용성 |  |  |  |  |
| 2. 복원력 |  |  |  |  |
| 3. 성능 |  |  |  |  |
| 4. 확장성 |  |  |  |  |
| 5. 모니터링 |  |  |  |  |
| 6. 백업 & 복구 |  |  |  |  |
| 7. 테스트 |  |  |  |  |
| 8. 배포 |  |  |  |  |
| **총점** |  |  |  | __% |

**등급**:
- **A (90-100%)**: 프로덕션 준비 완료
- **B (80-89%)**: 사소한 개선 필요
- **C (70-79%)**: 일부 개선 필요
- **D (60-69%)**: 상당한 개선 필요
- **F (0-59%)**: 프로덕션 배포 불가

---

## 개선 액션 아이템

### HIGH 우선순위 (즉시)

1. **항목명**: ________
   - **현재 문제**: ________
   - **개선 방법**: ________
   - **예상 시간**: ________

### MEDIUM 우선순위 (1-2주)

2. **항목명**: ________
   - **현재 문제**: ________
   - **개선 방법**: ________
   - **예상 시간**: ________

### LOW 우선순위 (시간 있을 때)

3. **항목명**: ________
   - **현재 문제**: ________
   - **개선 방법**: ________
   - **예상 시간**: ________

---

## SLA (Service Level Agreement)

**목표 SLA** (프로덕션):
- **가용성**: 99.9% (월 43분 다운타임 허용)
- **응답 시간**: P95 < 3초
- **에러율**: < 0.1%

**현재 SLA**:
- 가용성: _____%
- P95 응답 시간: ____초
- 에러율: ____%

---

## 정기 점검 주기

- **매일**: 에러 로그 확인, 성능 메트릭 모니터링
- **매주**: 캐시 히트율, 응답 시간 추세 분석
- **매월**: 전체 신뢰성 체크리스트 재평가
- **분기**: 백업 복구 테스트, DR 훈련

---

## 관련 문서

- [QUALITY_SCORE.md](./QUALITY_SCORE.md) - 품질 평가
- [SECURITY.md](./SECURITY.md) - 보안 체크리스트
- [ARCHITECTURE.md](./ARCHITECTURE.md) - 시스템 아키텍처
- [docs/design-docs/performance-optimization.md](./docs/design-docs/performance-optimization.md) - 성능 최적화

---

**점검자**: ________________
**점검일**: ________________
**신뢰성 점수**: ____% (등급: ____)
**다음 점검 예정**: ________________
