# 보안 체크리스트

**마지막 업데이트**: 2026-03-31

## 개요

이 문서는 **보안 취약점**을 체계적으로 점검하기 위한 체크리스트입니다.

**목적**:
- OWASP Top 10 기반 취약점 예방
- 프로덕션 배포 전 보안 검증
- 정기적인 보안 감사 (Audit)

**사용법**:
1. 각 항목을 검토하여 ✅/⚠️/❌ 표시
2. ❌/⚠️ 항목은 즉시 수정
3. 프로덕션 배포 전 모든 항목 ✅ 필수

---

## 1. 입력 검증 (Input Validation)

### 1.1 서버 사이드 검증

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 모든 사용자 입력이 서버에서 검증됨 (클라이언트만 X) |  | 🔴 HIGH |  |
| 파일 업로드 시 MIME 타입 검증 (확장자만 X) |  | 🔴 HIGH |  |
| 파일 크기 제한 (DOS 방지) |  | 🟡 MEDIUM |  |
| 파일명 새니타이즈 (경로 조작 방지) |  | 🔴 HIGH |  |
| JSON/XML 파싱 시 크기 제한 (Bomb 공격 방지) |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ 나쁜 예 (클라이언트 검증만)
<input type="file" accept="image/*" />

# ✅ 좋은 예 (서버에서 MIME 타입 검증)
from fastapi import UploadFile
import magic

def validate_image(file: UploadFile):
    mime = magic.from_buffer(file.file.read(2048), mime=True)
    if mime not in ["image/jpeg", "image/png", "image/webp"]:
        raise ValueError("Invalid image type")
```

---

### 1.2 인젝션 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| SQL Injection 방지 (Prepared statement 사용) |  | 🔴 HIGH |  |
| NoSQL Injection 방지 (쿼리 파라미터 검증) |  | 🔴 HIGH |  |
| Command Injection 방지 (shell 호출 최소화) |  | 🔴 HIGH |  |
| LDAP/XPath Injection 방지 |  | 🟡 MEDIUM |  |
| LLM Prompt Injection 방지 (시스템 프롬프트 분리) |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ SQL Injection 취약
cursor.execute(f"SELECT * FROM users WHERE id = {user_id}")

# ✅ Prepared statement
cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))

# ❌ Command Injection 취약
os.system(f"convert {user_file} output.jpg")

# ✅ 라이브러리 사용 (shell 호출 X)
from PIL import Image
img = Image.open(user_file)

# ⚠️ LLM Prompt Injection 주의
# 사용자 입력을 시스템 프롬프트와 분리
system_prompt = "You are a helpful assistant."
user_message = sanitize(user_input)  # 특수 토큰 제거
```

---

### 1.3 XSS (Cross-Site Scripting) 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 사용자 입력이 HTML에 렌더링 시 이스케이프됨 |  | 🔴 HIGH |  |
| React의 `dangerouslySetInnerHTML` 사용 최소화 |  | 🔴 HIGH |  |
| URL 파라미터가 검증/새니타이즈됨 |  | 🟡 MEDIUM |  |
| CSP (Content-Security-Policy) 헤더 설정 |  | 🟡 MEDIUM |  |
| X-XSS-Protection 헤더 설정 |  | 🟢 LOW |  |

**예시 취약점**:
```tsx
// ❌ XSS 취약
<div>{user_comment}</div>  // React는 기본적으로 안전

// ❌ XSS 취약
<div dangerouslySetInnerHTML={{__html: user_html}} />

// ✅ 새니타이즈 후 사용
import DOMPurify from 'dompurify';
<div dangerouslySetInnerHTML={{__html: DOMPurify.sanitize(user_html)}} />

// ✅ CSP 헤더
Content-Security-Policy: default-src 'self'; script-src 'self' 'unsafe-inline'
```

---

## 2. 인증 & 권한 (Authentication & Authorization)

### 2.1 인증 (Authentication)

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 비밀번호가 bcrypt/argon2로 해싱됨 (SHA256 X) |  | 🔴 HIGH |  |
| Salt가 사용자별로 랜덤 생성됨 |  | 🔴 HIGH |  |
| 비밀번호 복잡도 요구사항 (8자+, 특수문자) |  | 🟡 MEDIUM |  |
| 로그인 실패 시 계정 잠금 (Brute-force 방지) |  | 🟡 MEDIUM |  |
| 2FA (Two-Factor Authentication) 지원 |  | 🟡 MEDIUM |  |
| 세션 타임아웃 설정 (30분 idle) |  | 🟡 MEDIUM |  |
| 로그아웃 시 세션 완전 삭제 |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ 평문 저장
user.password = request.password

# ❌ SHA256 (Rainbow table 공격 가능)
user.password = hashlib.sha256(request.password).hexdigest()

# ✅ bcrypt (Salt + 느린 해싱)
from passlib.context import CryptContext
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
user.password = pwd_context.hash(request.password)
```

---

### 2.2 권한 (Authorization)

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| JWT 시크릿이 환경변수로 분리됨 (코드에 없음) |  | 🔴 HIGH |  |
| JWT 만료 시간이 짧음 (15분 access, 7일 refresh) |  | 🟡 MEDIUM |  |
| API 엔드포인트마다 권한 검사 (데코레이터) |  | 🔴 HIGH |  |
| IDOR (Insecure Direct Object Reference) 방지 |  | 🔴 HIGH |  |
| CORS가 특정 origin만 허용 (*가 아님) |  | 🟡 MEDIUM |  |
| CSRF 토큰 사용 (상태 변경 요청 시) |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ IDOR 취약 (다른 사용자 데이터 조회 가능)
@app.get("/session/{session_id}")
def get_session(session_id: str):
    return db.get_session(session_id)  # 권한 검사 없음

# ✅ 권한 검사
@app.get("/session/{session_id}")
def get_session(session_id: str, user: User = Depends(get_current_user)):
    session = db.get_session(session_id)
    if session.user_id != user.id:
        raise HTTPException(403, "Forbidden")
    return session

# ❌ CORS 모두 허용
app.add_middleware(CORSMiddleware, allow_origins=["*"])

# ✅ 특정 origin만 허용
app.add_middleware(CORSMiddleware, allow_origins=["https://yourdomain.com"])
```

---

## 3. 데이터 보호 (Data Protection)

### 3.1 전송 중 (In Transit)

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| HTTPS 사용 (프로덕션) |  | 🔴 HIGH |  |
| HTTP Strict Transport Security (HSTS) 헤더 |  | 🟡 MEDIUM |  |
| TLS 1.2+ 사용 (1.0/1.1 비활성화) |  | 🟡 MEDIUM |  |
| 내부 서비스 간 통신도 암호화 (mTLS) |  | 🟢 LOW |  |

---

### 3.2 저장 중 (At Rest)

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 민감 데이터가 암호화됨 (AES-256) |  | 🔴 HIGH |  |
| 데이터베이스 백업이 암호화됨 |  | 🟡 MEDIUM |  |
| 업로드 파일이 안전한 경로에 저장됨 (웹 루트 밖) |  | 🟡 MEDIUM |  |
| 로그에 민감 정보 없음 (비밀번호, API 키 등) |  | 🔴 HIGH |  |
| 에러 메시지에 시스템 정보 노출 X |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ 로그에 민감 정보
logger.info(f"Login attempt: {username}, {password}")

# ✅ 마스킹
logger.info(f"Login attempt: {username}, ****")

# ❌ 에러 메시지에 내부 경로 노출
return {"error": str(e)}  # "FileNotFoundError: /var/app/secret.key"

# ✅ 일반적 메시지
return {"error": "Internal server error"}
logger.error(f"Error: {e}", exc_info=True)  # 로그에만 상세 기록
```

---

### 3.3 환경 변수 & 시크릿

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| API 키가 코드에 하드코딩 안 됨 |  | 🔴 HIGH |  |
| .env 파일이 .gitignore에 포함됨 |  | 🔴 HIGH |  |
| 프로덕션 시크릿이 AWS Secrets Manager 등 사용 |  | 🟡 MEDIUM |  |
| Docker 이미지에 시크릿 포함 안 됨 (ARG/ENV 주의) |  | 🔴 HIGH |  |
| 시크릿이 정기적으로 로테이션됨 |  | 🟢 LOW |  |

**예시 취약점**:
```python
# ❌ 하드코딩
OLLAMA_BASE_URL = "http://192.168.1.100:11434"

# ✅ 환경 변수
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
```

```dockerfile
# ❌ Dockerfile에 시크릿
ENV API_KEY="sk-1234567890abcdef"

# ✅ 런타임에 주입
# docker run -e API_KEY=$API_KEY ...
```

---

## 4. API 보안

### 4.1 Rate Limiting

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| Rate limiting 구현 (IP/사용자별) |  | 🟡 MEDIUM |  |
| 제한 초과 시 429 에러 반환 |  | 🟢 LOW |  |
| 로그인 엔드포인트 특별 제한 (5회/분) |  | 🟡 MEDIUM |  |
| 이미지 업로드 엔드포인트 제한 (10회/시) |  | 🟡 MEDIUM |  |

**예시**:
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)

@app.post("/chat")
@limiter.limit("60/minute")  # 분당 60회
def chat(request: ChatRequest):
    ...

@app.post("/login")
@limiter.limit("5/minute")  # 분당 5회 (Brute-force 방지)
def login(credentials: LoginRequest):
    ...
```

---

### 4.2 API 설계

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| API 버저닝 (/v1/, /v2/) |  | 🟢 LOW |  |
| 민감 데이터가 URL에 노출 안 됨 (POST body 사용) |  | 🟡 MEDIUM |  |
| OPTIONS 메서드 응답이 최소화됨 |  | 🟢 LOW |  |
| API 문서에 보안 요구사항 명시 |  | 🟢 LOW |  |

---

## 5. 의존성 보안 (Dependency Security)

### 5.1 라이브러리 관리

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 의존성 버전이 고정됨 (== 사용) |  | 🟡 MEDIUM |  |
| 알려진 취약점이 없음 (npm audit, pip-audit) |  | 🔴 HIGH |  |
| 의존성이 정기적으로 업데이트됨 (월 1회) |  | 🟢 LOW |  |
| 불필요한 의존성이 제거됨 |  | 🟢 LOW |  |
| 라이선스 충돌 없음 (GPL vs MIT 확인) |  | 🟢 LOW |  |

**검증 명령어**:
```bash
# Python
pip install pip-audit
pip-audit

# Node.js
npm audit
npm audit fix

# Docker 이미지
docker scan your-image:tag
```

---

### 5.2 Supply Chain 공격 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 패키지가 공식 레지스트리에서 다운로드됨 (PyPI, npm) |  | 🟡 MEDIUM |  |
| requirements.txt에 해시 포함 (--hash) |  | 🟢 LOW |  |
| Dependabot/Renovate로 자동 업데이트 |  | 🟢 LOW |  |

---

## 6. 인프라 보안 (Infrastructure Security)

### 6.1 Docker 보안

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 컨테이너가 non-root 사용자로 실행됨 |  | 🟡 MEDIUM |  |
| 이미지가 최소화됨 (alpine 베이스) |  | 🟢 LOW |  |
| COPY 시 .dockerignore로 불필요 파일 제외 |  | 🟡 MEDIUM |  |
| 포트가 필요한 것만 노출됨 |  | 🟡 MEDIUM |  |
| 네트워크가 분리됨 (frontend/backend/db) |  | 🟢 LOW |  |

**예시**:
```dockerfile
# ❌ root 사용자
FROM python:3.10

# ✅ non-root 사용자
FROM python:3.10
RUN useradd -m appuser
USER appuser
```

---

### 6.2 네트워크 보안

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 방화벽 설정 (필요한 포트만 열림) |  | 🟡 MEDIUM |  |
| 내부 서비스가 외부 노출 안 됨 (DB, Redis) |  | 🔴 HIGH |  |
| VPN/프라이빗 네트워크 사용 (SSH 접근 시) |  | 🟡 MEDIUM |  |
| DDoS 방어 (CloudFlare, AWS Shield) |  | 🟢 LOW |  |

---

### 6.3 서버 보안

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| OS가 최신 보안 패치 적용됨 |  | 🟡 MEDIUM |  |
| SSH가 키 기반 인증 (비밀번호 X) |  | 🟡 MEDIUM |  |
| 불필요한 서비스 비활성화 |  | 🟢 LOW |  |
| 로그가 중앙화됨 (ELK, CloudWatch) |  | 🟢 LOW |  |

---

## 7. 코드 보안 패턴

### 7.1 안전한 코딩

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| eval(), exec() 사용 안 함 |  | 🔴 HIGH |  |
| pickle 사용 시 신뢰된 데이터만 (역직렬화 공격) |  | 🔴 HIGH |  |
| 정규식이 ReDoS 공격에 안전함 |  | 🟡 MEDIUM |  |
| 파일 경로가 검증됨 (Path Traversal 방지) |  | 🔴 HIGH |  |
| 난수 생성 시 secrets 모듈 사용 (random X) |  | 🟡 MEDIUM |  |

**예시 취약점**:
```python
# ❌ Path Traversal 취약
file_path = f"uploads/{user_filename}"  # "../../etc/passwd"

# ✅ 경로 정규화
from pathlib import Path
safe_path = Path("uploads") / user_filename
if not safe_path.resolve().is_relative_to(Path("uploads").resolve()):
    raise ValueError("Invalid file path")

# ❌ 약한 난수
import random
token = random.randint(1000, 9999)

# ✅ 암호학적으로 안전한 난수
import secrets
token = secrets.token_urlsafe(32)
```

---

### 7.2 시간 기반 공격 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 비밀번호 비교 시 constant-time 함수 사용 |  | 🟡 MEDIUM |  |
| JWT 검증 시 constant-time 비교 |  | 🟡 MEDIUM |  |

**예시**:
```python
# ❌ 타이밍 공격 가능
if user.password == request.password:
    login()

# ✅ constant-time 비교
import hmac
if hmac.compare_digest(user.password, request.password):
    login()
```

---

## 8. LLM 특화 보안

### 8.1 Prompt Injection 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 시스템 프롬프트와 사용자 입력 분리 |  | 🟡 MEDIUM |  |
| 특수 토큰 필터링 (`<|im_start|>`, `<|im_end|>`) |  | 🟡 MEDIUM |  |
| 출력 검증 (JSON 포맷 강제) |  | 🟢 LOW |  |
| 민감 정보 출력 방지 (시스템 프롬프트 노출 차단) |  | 🟡 MEDIUM |  |

---

### 8.2 데이터 유출 방지

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| LLM에 민감 정보 전달 안 함 (PII, API 키) |  | 🔴 HIGH |  |
| 로그에 LLM 입출력 기록 시 마스킹 |  | 🟡 MEDIUM |  |
| VLM 이미지 업로드 시 EXIF 제거 (위치 정보) |  | 🟡 MEDIUM |  |

---

## 9. 모니터링 & 감사 (Monitoring & Auditing)

### 9.1 로깅

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 보안 이벤트 로깅 (로그인 실패, 권한 오류) |  | 🟡 MEDIUM |  |
| 로그가 변조 방지됨 (append-only) |  | 🟢 LOW |  |
| 로그 보관 기간 설정 (90일) |  | 🟢 LOW |  |

---

### 9.2 알림

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 비정상 트래픽 알림 (Spike, DDoS) |  | 🟡 MEDIUM |  |
| 연속 로그인 실패 알림 (Brute-force 탐지) |  | 🟡 MEDIUM |  |
| 취약점 발견 시 즉시 알림 (Slack, Email) |  | 🟢 LOW |  |

---

## 10. 컴플라이언스 (Compliance)

### 10.1 개인정보 보호

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 개인정보 처리 동의 획득 |  | 🔴 HIGH |  |
| 개인정보 삭제 요청 처리 (GDPR Right to Erasure) |  | 🟡 MEDIUM |  |
| 개인정보 처리 방침 명시 |  | 🟡 MEDIUM |  |
| 쿠키 사용 동의 (EU) |  | 🟢 LOW |  |

---

### 10.2 라이선스 준수

| 항목 | 평가 | 위험도 | 비고 |
|------|------|--------|------|
| 오픈소스 라이선스 확인 (GPL, MIT, Apache) |  | 🟡 MEDIUM |  |
| 라이선스 고지 (NOTICE 파일) |  | 🟢 LOW |  |

---

## 보안 점검 명령어

### Python (Backend)

```bash
# 취약점 스캔
pip install pip-audit
pip-audit

# 코드 보안 분석
pip install bandit
bandit -r api/ graphs/ core/ -f json -o security-report.json

# 의존성 체크
pip list --outdated
```

### Node.js (Frontend)

```bash
# 취약점 스캔
npm audit
npm audit fix

# 의존성 업데이트
npm outdated
```

### Docker

```bash
# 이미지 스캔
docker scan cosmetic-multi-agent-api:latest

# 컨테이너 권한 확인
docker inspect cosmetic-multi-agent-api | grep -i user
```

### 네트워크

```bash
# 열린 포트 확인
sudo netstat -tuln | grep LISTEN

# 방화벽 상태
sudo ufw status
```

---

## 보안 체크리스트 총점

**프로덕션 배포 기준**: 모든 🔴 HIGH 항목 ✅ 필수

| 위험도 | ✅ | ⚠️ | ❌ | 총점 |
|--------|-----|-----|-----|------|
| 🔴 HIGH |  |  |  |  |
| 🟡 MEDIUM |  |  |  |  |
| 🟢 LOW |  |  |  |  |

**프로덕션 준비도**:
- ✅ **준비 완료**: 모든 HIGH 항목 ✅, MEDIUM 80% 이상 ✅
- ⚠️ **개선 필요**: 일부 HIGH 항목 미해결
- ❌ **배포 금지**: 여러 HIGH 항목 미해결

---

## 보안 사고 대응 계획 (Incident Response)

### 1단계: 탐지 (Detection)

- 로그 모니터링 (Prometheus, Grafana)
- 알림 설정 (Slack, PagerDuty)

### 2단계: 격리 (Containment)

- 공격 받는 서비스 일시 중단
- 네트워크 차단 (방화벽 규칙)
- 취약한 계정 비활성화

### 3단계: 분석 (Analysis)

- 로그 분석 (공격 경로 파악)
- 영향 범위 확인 (유출된 데이터)

### 4단계: 복구 (Recovery)

- 취약점 패치
- 시크릿 로테이션 (API 키, JWT 시크릿)
- 서비스 재시작

### 5단계: 사후 분석 (Post-Mortem)

- 원인 분석 문서 작성
- 재발 방지 대책 수립
- 보안 체크리스트 업데이트

---

## 정기 점검 주기

- **매일**: 로그 모니터링, 이상 트래픽 확인
- **매주**: 의존성 취약점 스캔 (pip-audit, npm audit)
- **매월**: 전체 보안 체크리스트 재검토
- **분기**: 외부 보안 감사 (Penetration Test)

---

## 관련 문서

- [QUALITY_SCORE.md](./QUALITY_SCORE.md) - 품질 평가 (보안 섹션 포함)
- [RELIABILITY.md](./RELIABILITY.md) - 신뢰성 체크리스트
- [ARCHITECTURE.md](./ARCHITECTURE.md) - 시스템 아키텍처

---

**점검자**: ________________
**점검일**: ________________
**프로덕션 준비도**: ✅ / ⚠️ / ❌
**다음 점검 예정**: ________________
