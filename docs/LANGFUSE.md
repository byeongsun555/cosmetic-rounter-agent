# Langfuse 모니터링 가이드

> LangSmith 대체 — 오픈소스, 자체 호스팅 가능, LangGraph 완전 지원  
> **마지막 업데이트**: 2026-04-17 (프롬프트 관리 섹션 추가)

---

## 목차

1. [Langfuse vs LangSmith 비교](#langfuse-vs-langsmith-비교)
2. [설정 방법](#설정-방법)
3. [대시보드 사용법](#대시보드-사용법)
4. [프롬프트 관리](#프롬프트-관리)
5. [Harness 내부 메트릭과의 역할 분담](#harness-내부-메트릭과의-역할-분담)
6. [자체 호스팅 (Docker)](#자체-호스팅-docker)
7. [데이터 영속성 & 백업](#데이터-영속성--백업)
8. [트러블슈팅](#트러블슈팅)

---

## Langfuse vs LangSmith 비교

| 기능 | Langfuse | LangSmith |
|------|----------|-----------|
| **오픈소스** | ✅ (MIT) | ❌ |
| **자체 호스팅** | ✅ Docker 지원 | ❌ SaaS 전용 |
| **LangGraph 트레이싱** | ✅ | ✅ |
| **LLM 토큰/비용 추적** | ✅ | ✅ |
| **세션별 대화 추적** | ✅ | ✅ |
| **웹 대시보드** | ✅ | ✅ |
| **무료 플랜** | ✅ (클라우드 50K 이벤트/월) | ⚠️ 제한적 |
| **평가(Evals)** | ✅ | ✅ |

---

## 설정 방법 (자체 호스팅)

총 2단계로 구성됩니다. **1단계는 최초 1회**, 이후는 `docker compose up`으로 모두 자동 시작됩니다.

---

### 1단계 — Langfuse 서버 초기 셋업

#### 1-1. 시크릿 키 생성

```bash
# NEXTAUTH_SECRET, SALT 각각 생성
openssl rand -hex 32  # → LANGFUSE_NEXTAUTH_SECRET에 사용
openssl rand -hex 32  # → LANGFUSE_SALT에 사용
```

#### 1-2. .env에 서버 설정 추가

```bash
LANGFUSE_DB_PASSWORD=langfuse              # DB 비밀번호 (자유롭게 변경)
LANGFUSE_NEXTAUTH_SECRET=<위에서 생성한 값>
LANGFUSE_SALT=<위에서 생성한 값>
LANGFUSE_NEXTAUTH_URL=http://localhost:3001
```

#### 1-3. Langfuse 서버 시작

```bash
docker compose up -d langfuse-db langfuse
```

#### 1-4. 대시보드에서 프로젝트 & API 키 생성

1. **http://localhost:3001** 접속
2. 계정 생성 (이메일/비밀번호, 외부 전송 없음)
3. 프로젝트 생성 → **Settings → API Keys → Create new key**
4. `Public Key` (pk-lf-...) 와 `Secret Key` (sk-lf-...) 복사

#### 1-5. .env에 API 키 추가

```bash
LANGFUSE_PUBLIC_KEY=pk-lf-...
LANGFUSE_SECRET_KEY=sk-lf-...
LANGFUSE_HOST=http://langfuse:3000   # 내부 컨테이너 주소 (외부 아님)
```

#### 1-6. api, celery-worker 재시작 (재빌드 불필요)

```bash
docker compose up -d api celery-worker
```

---

### 2단계 이후 — 일상 운영

이후부터는 `docker compose up --build` 한 번으로 전체 서비스가 함께 올라옵니다. Langfuse DB 데이터는 `langfuse-db-data` 볼륨에 영구 보존됩니다 (자세한 보존·백업 전략은 [데이터 영속성 & 백업](#데이터-영속성--백업) 참고).

---

### 연동 확인

```bash
# 테스트 요청
curl -X POST http://localhost:8014/api/v1/agent/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "세럼 추천해줘", "session_id": "langfuse-test-01"}'

# 대시보드 → Traces 탭 → session_id=langfuse-test-01 검색
# LangGraph 노드 흐름, 토큰 수, 응답 시간 확인
```

---

## 대시보드 사용법

### Trace Tree (노드 흐름 시각화)

LangGraph 노드 실행 흐름이 트리 형태로 시각화됩니다:

```
trace: process_message (session: abc123)
├─ supervisor_node          0.3s
│  └─ ChatOllama [gemma4]   0.2s  → 1,240 tokens
├─ recommendation_node      2.1s
│  └─ ChatOllama [gemma4]   1.8s  → 2,100 tokens
└─ synthesize_node          0.4s
   └─ ChatOllama [gemma4]   0.3s  → 890 tokens
```

### 세션별 추적

- **Sessions** 탭 → `session_id` 로 필터링
- 동일 세션의 모든 대화 흐름을 시간순 확인 가능

### 토큰 및 비용 분석

- **Dashboard** → Token Usage, Cost 그래프
- 에이전트별 토큰 사용량 비교 (Supervisor vs Recommendation 등)

### 에러 추적

- Traces 목록에서 `level=ERROR` 필터
- 에러 발생 시 full stack trace 및 입력/출력값 확인

---

## 프롬프트 관리

2026-04-17부로 모든 에이전트 프롬프트가 Langfuse Prompt Management로 이관되었습니다.
코드 재배포 없이 대시보드에서 프롬프트를 수정·버전 관리할 수 있습니다.

### 등록된 프롬프트 목록 (14개)

| Langfuse 이름 | 사용 에이전트 | 설명 |
|--------------|------------|------|
| `supervisor-planning` | Supervisor | CoT 기반 에이전트 선택 플래너 |
| `supervisor-synthesis` | Supervisor | 서브에이전트 결과 → 사용자 응답 변환 |
| `supervisor-recommendation-summary` | Supervisor | 추천 결과 1-3문장 요약 |
| `supervisor-general-response` | Supervisor | 일반 피부 Q&A 시스템 프롬프트 |
| `supervisor-compression` | Supervisor, Consultation | 장기 대화 요약 압축 (20턴 초과 시) |
| `supervisor-routine-guide` | Supervisor | 루틴 가이드 (deprecated) |
| `supervisor-intent-classification` | Supervisor | Fast path 분류 (미사용, 폴백용) |
| `consultation-system` | Consultation | 멀티턴 피부 상담 시스템 프롬프트 |
| `consultation-extraction` | Consultation | 대화에서 피부 정보 추출 → JSON |
| `comparison-compare` | Comparison | 제품 상세 비교 분석 |
| `comparison-product-search` | Comparison | 사용자 메시지에서 제품명 추출 |
| `product-ingredient-extraction` | ProductAnalysis | VLM용 성분 추출 (영어) |
| `product-analysis-synthesis` | ProductAnalysis | 성분 분석 결과 → 사용자 응답 |
| `routine-agent` | Routine | 아침/저녁 스킨케어 루틴 생성 |

### 최초 등록 방법

```bash
# 1. Langfuse 서버 실행 확인
docker compose ps langfuse

# 2. 프롬프트 등록 스크립트 실행 (최초 1회)
docker exec cosmetic-multi-agent-api python scripts/register_langfuse_prompts.py

# 3. 대시보드에서 등록 확인
# http://localhost:3001 → Prompts 탭 → 14개 확인
```

### 프롬프트 수정 방법

1. **http://localhost:3001** → **Prompts** 탭
2. 수정할 프롬프트 클릭 → **Edit**
3. 내용 수정 후 저장 → 새 버전 자동 생성
4. **5분 이내** (SDK 캐시 TTL) 자동 반영 — API 재시작 불필요
   - 즉시 반영이 필요하면: `docker compose restart api`

### 버전 롤백

대시보드 → Prompts → 해당 프롬프트 → **Version history** → 이전 버전 → **Promote to production**

### 긴급 폴백 (코드 버전으로 복구)

Langfuse 서버 장애 등 긴급 상황 시:

1. `graphs/prompts/*.py` 에서 해당 프롬프트 상수 주석 해제
2. 에이전트 파일에서 `fetch_prompt(...)` → 기존 상수 + `.format(...)` 으로 교체
3. `docker compose restart api`

### 구현 구조

```python
# graphs/prompts/langfuse_client.py
from graphs.prompts.langfuse_client import fetch_prompt, fetch_prompt_template

# 변수 치환 후 완성된 문자열 반환 (대부분의 에이전트)
prompt = fetch_prompt("supervisor-planning", has_image="Yes", conditions="여드름")

# Python .format() 호환 템플릿 반환 (compress_messages 유틸 전달용)
template = fetch_prompt_template("supervisor-compression")
compress_messages(msgs, llm, template, ...)
```

- **SDK 캐시**: `cache_ttl_seconds=300` (5분) — 매 요청마다 Langfuse 서버 호출 없음
- **싱글톤 클라이언트**: 프로세스당 한 번만 초기화

---

## Harness 내부 메트릭과의 역할 분담

프로젝트는 두 가지 관찰성 시스템을 병렬로 운영합니다.

| 기능 | Harness (`harness/context/`) | Langfuse |
|------|------------------------------|----------|
| 에이전트 호출 횟수 | ✅ `observer.get_metrics()` | ✅ Dashboard |
| 평균 응답 시간 | ✅ | ✅ |
| 에러율 | ✅ | ✅ |
| 캐시 히트율 | ✅ | ❌ |
| 가드레일 위반 횟수 | ✅ | ❌ |
| LLM 토큰 사용량 | ❌ | ✅ |
| LangGraph 노드 흐름 | ❌ | ✅ |
| 세션별 대화 내용 | ❌ | ✅ |
| 웹 대시보드 | ❌ (API 조회) | ✅ |

**요약**: Harness는 가드레일/캐시 등 도메인 메트릭, Langfuse는 LLM 비용/흐름 시각화 담당.

---

## 자체 호스팅 (Docker)

클라우드 대신 서버 내 Langfuse를 직접 운영하는 경우:

```yaml
# docker-compose.yml에 추가
services:
  langfuse-server:
    image: langfuse/langfuse:latest
    container_name: langfuse
    restart: unless-stopped
    ports:
      - "3001:3000"
    environment:
      DATABASE_URL: postgresql://langfuse:langfuse@langfuse-db:5432/langfuse
      NEXTAUTH_SECRET: your-secret-key-here
      SALT: your-salt-here
      NEXTAUTH_URL: http://localhost:3001
    depends_on:
      - langfuse-db
    networks:
      - cosmetic-network

  langfuse-db:
    image: postgres:16-alpine
    container_name: langfuse-db
    restart: unless-stopped
    environment:
      POSTGRES_USER: langfuse
      POSTGRES_PASSWORD: langfuse
      POSTGRES_DB: langfuse
    volumes:
      - langfuse-db-data:/var/lib/postgresql/data
    networks:
      - cosmetic-network

volumes:
  langfuse-db-data:
```

`.env` 설정:
```bash
LANGFUSE_HOST=http://langfuse-server:3000  # 내부 네트워크 주소
```

---

## 데이터 영속성 & 백업

### 볼륨 보존 원칙

Langfuse trace/프로젝트/계정 데이터는 모두 `langfuse-db` (PostgreSQL) 컨테이너에 저장되며, 호스트의 Docker 볼륨 `cosmetic-multi-agent_langfuse-db-data` 에 persist됩니다.

| 명령 | 볼륨 | trace 보존 여부 |
|------|------|-----------------|
| `docker compose stop` / `start` | 유지 | ✅ 보존 |
| `docker compose restart` | 유지 | ✅ 보존 |
| `docker compose down` | 유지 | ✅ 보존 |
| `docker compose up --build` | 유지 | ✅ 보존 |
| **`docker compose down -v`** | **삭제** | ❌ **전부 손실** |
| `docker volume rm cosmetic-multi-agent_langfuse-db-data` | 삭제 | ❌ 전부 손실 |
| `docker volume prune` (dangling) | 조건부 | ⚠️ 서비스 실행 중이면 안전 |

> **규칙**: 일상 재시작에는 절대로 `-v` 플래그를 쓰지 않는다. "전체 초기화" 가 정말 필요할 때만 별도로 판단.

### 볼륨 내용 확인

```bash
# trace/observation 개수 체크
docker exec langfuse-db psql -U langfuse -d langfuse \
  -c "SELECT COUNT(*) AS traces FROM traces;" \
  -c "SELECT COUNT(*) AS observations FROM observations;"

# 가장 최근 trace 10개
docker exec langfuse-db psql -U langfuse -d langfuse \
  -c "SELECT id, name, timestamp FROM traces ORDER BY timestamp DESC LIMIT 10;"
```

### 정기 백업 (pg_dump)

```bash
# 수동 백업
mkdir -p backups
docker exec langfuse-db pg_dump -U langfuse langfuse \
  | gzip > backups/langfuse_$(date +%F_%H%M).sql.gz

# 복원
gunzip -c backups/langfuse_YYYY-MM-DD_HHMM.sql.gz \
  | docker exec -i langfuse-db psql -U langfuse langfuse
```

cron 예시 (매일 03:00 백업, 14일 이상 된 파일 삭제):
```cron
0 3 * * * cd /mnt/volume3/cosmetic-multi-agent && docker exec langfuse-db pg_dump -U langfuse langfuse | gzip > backups/langfuse_$(date +\%F).sql.gz && find backups -name 'langfuse_*.sql.gz' -mtime +14 -delete
```

### 바인드 마운트로 전환 (선택)

Docker 볼륨 대신 호스트 경로에 직접 저장하고 싶으면 `docker-compose.yml` 의 `langfuse-db.volumes` 를 다음과 같이 변경:

```yaml
    volumes:
      - ./data/langfuse-db:/var/lib/postgresql/data
```

그리고 하단 `volumes:` 섹션의 `langfuse-db-data` 엔트리 제거 후 `data/langfuse-db/` 를 `.gitignore` 에 추가.

- **장점**: 경로가 명시적이라 `docker volume prune` 사고 위험 낮음. 호스트 파일시스템 백업 도구(rsync, snapshot) 와 자연스럽게 연동.
- **단점**: UID/GID 불일치 시 Postgres 초기화 오류 가능 (최초 기동 시 빈 디렉토리여야 함).

---

## 트러블슈팅

### 트레이스가 대시보드에 나타나지 않음

```bash
# 1. 환경변수 확인
docker exec cosmetic-multi-agent-api env | grep LANGFUSE

# 2. API 로그 확인 — Langfuse 관련 WARNING/ERROR 여부
docker compose logs api | grep -i "langfuse\|callback\|otlp"

# 3. langfuse SDK 버전 확인 (v2여야 함)
docker exec cosmetic-multi-agent-api pip show langfuse | grep Version
```

### SDK 버전과 서버 버전 불일치 (OTLP 404 오류)

```
ERROR opentelemetry.exporter.otlp.proto.http.trace_exporter — Failed to export span batch code: 404
```

**원인**: langfuse SDK v3/v4는 OpenTelemetry(OTLP) 프로토콜 사용. Langfuse 서버 v2는 REST API만 지원.

| SDK 버전 | 프로토콜 | 서버 요구사항 |
|----------|----------|--------------|
| v2.x | REST API | Langfuse v2 (현재) |
| v3/v4.x | OTLP | Langfuse v3 (ClickHouse+Redis 필요) |

**해결**: Dockerfile에서 SDK 버전 고정
```dockerfile
RUN pip install --no-cache-dir "langfuse>=2.0.0,<3.0.0"
```

### `No module named 'langchain.callbacks'` 오류

```
ModuleNotFoundError: Please install langchain to use the Langfuse langchain integration
```

**원인**: langfuse v2 SDK가 `langchain.callbacks.base`를 사용하나, langchain v1.x에서 해당 모듈이 `langchain_core.callbacks`로 이동됨.

**해결**: Dockerfile에 호환성 심(shim) 추가 (이미 적용됨)
```dockerfile
RUN python -c "
import os, langchain; lc = os.path.dirname(langchain.__file__)
os.makedirs(lc+'/callbacks', exist_ok=True)
open(lc+'/callbacks/base.py','w').write('from langchain_core.callbacks.base import *\n')
"
```

재빌드 후 검증:
```bash
docker exec cosmetic-multi-agent-api python -c "from langfuse.callback import CallbackHandler; print('OK')"
```

### Celery 워커 트레이싱 안 됨

Celery 워커도 `LANGFUSE_*` 환경변수가 필요합니다. `docker-compose.yml` 의 `celery-worker` 서비스에 동일한 환경변수가 설정되어 있는지 확인:

```bash
docker exec cosmetic-celery-worker env | grep LANGFUSE
```

### 재시작 후 "trace 가 전부 사라진 것처럼 보임"

`docker compose down && up` 이후 UI 에 trace 가 하나도 안 보일 때, **대부분 데이터가 실제로 사라진 게 아니라 UI 시간 필터 때문**입니다.

**체크리스트 (이 순서로 확인)**:

1. **DB 에 실제로 데이터가 있는지** (명령은 [볼륨 내용 확인](#볼륨-내용-확인) 참고). `traces > 0` 이면 데이터는 무사.
2. **Traces 탭 시간 필터**: 기본값이 `Last 7 days` 라 오래된 trace 는 숨음 → **`All time` 으로 변경**.
3. **프로젝트 선택**: 좌상단 프로젝트 드롭다운이 `cosmetic-multi-agent` 로 되어 있는지 (재로그인 후 기본 프로젝트가 바뀔 수 있음).
4. **계정 재확인**: `.env` 의 `LANGFUSE_NEXTAUTH_SECRET` 을 바꿨다면 세션이 무효화되어 재로그인이 필요하고, 실수로 새 계정을 만들었다면 프로젝트가 비어 보일 수 있음.

1번에서 `traces = 0` 이면 그때는 진짜 볼륨 손실을 의심 — `docker compose down -v` 이력이나 볼륨 prune 가 있었는지 `docker events --since 24h` 로 추적.

### langfuse 컨테이너가 `unhealthy` 로 표시됨

```bash
docker ps --filter "name=langfuse" --format "{{.Names}}\t{{.Status}}"
# langfuse    Up 3 days (unhealthy)
```

**원인**: healthcheck 가 컨테이너 내부에서 `wget http://localhost:3000/...` 를 호출하는데, Langfuse 의 Next.js 서버는 `0.0.0.0` 이 아니라 컨테이너의 내부 IP(예 `172.25.0.5:3000`) 에만 바인딩됨. 그래서 내부 wget 은 `Connection refused` 로 실패.

```bash
docker exec langfuse ss -tlnp | grep 3000
# tcp LISTEN 172.25.0.5:3000  ← localhost 가 아님
```

**영향**: **데이터·UI·트레이싱 모두 정상 동작** (호스트의 `localhost:3001` 포트 포워딩은 Docker 브릿지 경유이므로 무관). 단지 표시만 `unhealthy`.

**해결(선택)**: `docker-compose.yml` healthcheck 를 HOSTNAME 환경변수 기반으로 교체하거나 제거.

```yaml
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://$$HOSTNAME:3000/api/public/health | grep -q '\"status\":\"ok\"'"]
```

긴급하지 않다면 그대로 두고 운영해도 무방.
