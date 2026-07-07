# 모델 구성 가이드

**작성일**: 2026-04-07
**최종 업데이트**: 2026-06-13

---

## 📋 현재 사용 중인 모델

| 구분 | 모델 | 백엔드 | 용도 | GPU | 상태 |
|------|------|--------|------|-----|------|
| **LLM** | Gemma 4:26b MoE | Ollama | 텍스트 추론 (Supervisor, 상담, 비교) | 4,5,6,7 | ✅ 운영 중 |
| **VLM** | Qwen3-VL 30B | transformers | 이미지 분석 (피부 진단, 성분 추출) | 4,5,6,7 | ✅ 운영 중 |

---

## 🤖 LLM (Large Language Model) - 텍스트 추론

### Gemma 4:26b MoE

**역할**: 텍스트 기반 추론 및 대화

**사용처**:
- **Supervisor Agent**: 사용자 요청 의도 파악 및 에이전트 라우팅
- **Consultation Agent**: 피부 상담 및 대화형 정보 수집
- **Comparison Agent**: 제품 간 비교 분석
- **General Agent**: 일반 질의응답

**스펙**:
```yaml
모델명: google/gemma-4-26B-A4B-it
아키텍처: Mixture of Experts (MoE)
총 파라미터: 26B
활성 파라미터: ~4B (추론 시)
컨텍스트 윈도우: 256K tokens
모델 크기: 17 GB (Ollama)
멀티모달: ✅ (이미지 처리 가능하나 사용 안 함)
```

**설정**:
```bash
# .env
LLM_BACKEND=ollama
OLLAMA_HOST=http://ollama:11434
OLLAMA_MODEL=gemma4:26b
# 추론 튜닝 (선택 — 기본값으로 동작, 환경변수로 재정의 가능)
OLLAMA_REASONING=false     # reasoning 모델 내부 CoT 억제 (기본 false). think가 필요하면 true
LLM_TIMEOUT=120            # ollama 요청 타임아웃(초). client_kwargs로 실제 적용됨
OLLAMA_KEEP_ALIVE=24h      # 모델 idle 언로드 방지
```

> **추론 성능 설정**: ollama 컨테이너 env(`docker-compose.yml`)에 `OLLAMA_KEEP_ALIVE=24h`,
> `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`를 설정한다. `ChatOllama`는
> `reasoning=False`·`keep_alive`·`client_kwargs={"timeout": ...}`로 호출된다
> ([graphs/llm_factory.py](../graphs/llm_factory.py)). 상세 근거는
> [performance-optimization.md Phase 8](design-docs/performance-optimization.md) 참고.
> 참고: `ChatOllama(timeout=...)`는 무효 필드라 무시되므로 타임아웃은 반드시 `client_kwargs`로 전달.

**Ollama 통합 방법**:
- **배경**: transformers 5.1.0에서 `model_type: gemma4` 미지원 → Ollama로 우회
- **Ollama 장점**: 자체적으로 Gemma 4 지원, 설치/관리 간편
- **LLM Factory 패턴**: `LLM_BACKEND` 환경 변수로 백엔드 자동 선택

**설치 및 실행**:
```bash
# 1. 컨테이너 시작
docker compose up -d

# 2. Gemma 4 모델 다운로드
docker exec cosmetic-multi-agent-ollama ollama pull gemma4:26b

# 3. 다운로드 확인
docker exec cosmetic-multi-agent-ollama ollama list

# 4. API 재시작 (환경 변수 적용)
docker compose restart api

# 5. 동작 확인
docker logs cosmetic-multi-agent-api 2>&1 | grep "LLM Factory"
# Expected: [LLM Factory] Ollama 사용: gemma4:26b @ http://ollama:11434
```

**장점**:
- MoE 아키텍처로 효율적인 추론 (4B 활성화)
- 256K 토큰의 긴 컨텍스트 지원
- Ollama 통해 쉬운 배포 및 관리
- transformers 의존성 제거 (Gemma 4 공식 지원 대기 불필요)
- Docker Compose 내부 통합으로 외부 의존성 최소화

**주의사항**:
- 최소 16GB VRAM 필요
- Ollama 버전 0.18.2 이상 필요
- VLM과 GPU 공유 시 충분한 메모리 확인 필요

---

## 👁️ VLM (Vision-Language Model) - 이미지 분석

### Qwen3-VL 32B (LoRA 파인튜닝 → SGLang 서빙)

**역할**: 이미지 이해 및 분석

**사용처**:
- **Skin Analysis Agent**: 피부 이미지 분석 (주름, 모공, 여드름 등 진단)
- **Product Analysis Agent**: 화장품 라벨 성분 추출 (OCR + 이해)

**스펙**:
```yaml
베이스 모델: Qwen/Qwen3-VL-32B-Instruct
파인튜닝: LoRA rank=16, alpha=32 (피부 분석 특화)
어댑터 경로: /mnt/volume3/cosmetic-agent/training/qwen3_vl_skin_finetune_v10.2
병합 모델 경로: /mnt/volume3/cosmetic-agent/models/qwen3_vl_merged (62.1GB safetensors)
서빙: SGLang v0.5.12, tp=2 (GPU 6,7)
추론 속도: 6~7초 (실측, A100 80GB×2)
```

**서빙 아키텍처 (SGLang)**:

```
클라이언트 → FastAPI → Celery → VLMHttpClient
                                     ↓ HTTP (OpenAI-compatible)
                               SGLang 서버 (GPU 6,7, tp=2)
                                     ↓
                               Qwen3-VL-32B 병합 모델
```

**설정**:
```bash
# .env
VLM_BACKEND=sglang
VLM_SGLang_HOST=http://cosmetic-vlm-sglang:30000
VLM_SGLang_MODEL=qwen3-vl-skin
VLM_TIMEOUT=180
```

**기동** (2026-06-13부터 docker compose 기본 서비스로 통합):
```bash
# 전체 스택과 함께 기동 — SGLang(vlm-sglang) 포함
docker compose up -d        # 모델 로딩 ~2-3분 (GPU 6,7 tp=2)
docker compose down         # SGLang 포함 전체 종료
docker compose restart vlm-sglang   # SGLang만 재시작
```
> 이전에는 `docker run`으로 별도 실행했으나(SGLang v0.5.12 인수 호환 문제로), 옵션 정리 후
> [docker-compose.yml](../docker-compose.yml)의 `vlm-sglang` 서비스로 통합. profile 없이 기본 기동된다.
> `--disable-log-requests`·`--enable-multimodal`은 v0.5.12에서 미지원이라 제거(멀티모달 자동 인식).
> GPU 6,7을 `device_ids`로 할당하면 컨테이너 내부에서는 `CUDA_VISIBLE_DEVICES=0,1`로 보인다.

**LoRA 병합 사전 작업** (최초 1회):
```bash
# Celery 워커 중지 후 GPU 6,7에서 실행
docker compose stop celery-worker
docker run --rm --gpus '"device=6,7"' \
    -v /mnt/volume3/cosmetic-agent:/cosmetic-agent \
    -e CUDA_VISIBLE_DEVICES="0,1" -e HF_HUB_OFFLINE="1" \
    cosmetic-multi-agent-api \
    bash -c "pip install 'peft==0.14.0' -q --no-deps && python3 /scripts/merge_vlm_lora.py"
# 소요 시간: ~3분, 출력: 62.1GB
```

**한국어 출력 + 표준 카테고리 강제** (2026-06-11):
프롬프트([core/vlm_http_client.py](../core/vlm_http_client.py) `_SKIN_ANALYSIS_PROMPT`)가 VLM에게
**한국어로만** 답변하고 진단명을 **표준 카테고리 12종**에서만 선택하도록 제약한다:
```
주름, 색소침착, 모공, 건조, 홍조, 여드름, 잡티, 탄력저하, 각질, 칙칙함, 민감성, 피지과다
```
- **효과 1 (화면)**: 진단명·설명·성분이 모두 한국어 → 영어/한글 혼재 해소
- **효과 2 (추천 연동)**: 표준 카테고리가 `graph_rag_recommender.CONDITION_TO_EFFECTS` 키와 직접 일치 → 별도 번역 레이어 불필요
- 파싱: `_parse_vlm_response()`가 한국어 출력에서 `condition_details`(진단명+심각도+설명) 추출, severity는 기존 호환을 위해 영어(Mild/Moderate/Severe)로 정규화
- 표 생성: [supervisor.py](../graphs/agents/supervisor.py) `_build_skin_analysis_response()`가 LLM 없이 Python으로 "정도" 컬럼 포함 마크다운 표 생성 (부형제·방부제 성분 자동 필터)

**파인튜닝 특화**:
- 피부 상태 분류 (주름, 모공, 여드름, 색소침착 등)
- 심각도 레벨 예측 (경미/중간/심각 → Mild/Moderate/Severe)
- 한국어 피부 용어 이해

**로컬 폴백 모드** (`VLM_BACKEND=local`):
SGLang 장애 시 기존 transformers 직접 로딩으로 전환 가능. `skin_analysis.py`가 환경변수로 분기.

**버전 고정 (병합 스크립트 실행 시)**:
```
peft==0.14.0   # 병합 스크립트 전용 — peft>=0.15.0은 float8_e8m0fnu 오류
```
SGLang 서빙 환경에서는 peft 불필요 (병합된 모델 직접 로딩).

#### VLM 워커 생명주기 (SGLang 모드)

`VLM_BACKEND=sglang` 시 Celery 워커는 GPU를 점유하지 않음. 워커 시작 시 SGLang 서버 연결 확인만 수행.

```python
# api/celery_app.py (SGLang 모드)
@worker_ready.connect
def preload_vlm_on_startup(sender, **kwargs):
    client = VLMHttpClient()
    client.wait_until_ready(max_wait=60)  # 서버 연결 확인만

@worker_shutdown.connect
def unload_vlm_on_shutdown(sender, **kwargs):
    pass  # SGLang 서버는 별도 프로세스 — 워커와 무관
```

| 모드 | `worker_ready` | `worker_shutdown` | GPU 사용 |
|------|----------------|-------------------|----------|
| `sglang` | SGLang 연결 확인 | no-op | 없음 |
| `local` | transformers 로딩 | GPU 메모리 해제 | GPU 5,6,7 |

---

## 🔄 LLM/VLM 분리 전략

### 왜 분리했는가?

**기존 문제**:
- Qwen3-VL을 텍스트 작업에도 사용 → 불필요한 이미지 처리 오버헤드
- 모든 요청이 30B 파라미터 모델 통과 → 느린 추론 속도

**개선 후**:
- **텍스트 작업**: Gemma 4 MoE (활성 4B) → 빠른 추론
- **이미지 작업**: Qwen3-VL (30B) → 정확한 분석

**성능 향상**:
- 텍스트 응답 속도: 약 2-3배 향상
- GPU 메모리 효율: MoE로 활성 파라미터 감소
- 동시 처리 능력 향상

---

## 📊 모델 비교표

| 속성 | Gemma 4:26b MoE | Qwen3-VL 30B |
|------|-----------------|--------------|
| **주 용도** | 텍스트 추론 | 이미지 분석 |
| **총 파라미터** | 26B (MoE) | 30B |
| **활성 파라미터** | ~4B | 30B |
| **컨텍스트** | 256K | 32K |
| **모델 크기** | 17 GB | 60 GB |
| **백엔드** | Ollama | transformers |
| **특화** | 일반 대화 | 피부 진단 |
| **파인튜닝** | ❌ | ✅ LoRA |
| **멀티모달** | ✅ (미사용) | ✅ |
| **최소 VRAM** | 16 GB | 24 GB |

---

## 🔧 모델 전환 가이드

### LLM 모델 변경

#### Gemma 4 → Qwen2.5:32b

```bash
# .env 수정
OLLAMA_MODEL=qwen2.5:32b

# Ollama에서 모델 다운로드
docker exec cosmetic-multi-agent-ollama ollama pull qwen2.5:32b

# API 재시작
docker compose restart api
```

#### 다른 Ollama 모델 사용

지원 가능한 모델:
- `llama3.3:70b` - Meta의 Llama 3.3
- `qwen2.5:72b` - 더 큰 Qwen 모델
- `mixtral:8x7b` - Mixtral MoE

```bash
# .env
OLLAMA_MODEL=<모델명>

# 다운로드 및 재시작
docker exec cosmetic-multi-agent-ollama ollama pull <모델명>
docker compose restart api
```

### VLM 모델 변경

**주의**: VLM은 피부 분석에 특화되어 파인튜닝되었으므로 변경 권장하지 않음

다른 VLM으로 변경하려면:
1. 새 모델을 `/mnt/volume3/cosmetic-agent/training/` 경로에 배치
2. `.env`에서 `VLM_MODEL_DIR` 경로 수정
3. `core/vlm_manager.py`에서 모델 로드 로직 확인 필요

---

## 🚀 모델 다운로드 및 관리

### Ollama 모델 관리

```bash
# 모델 목록 확인
docker exec cosmetic-multi-agent-ollama ollama list

# 모델 다운로드
docker exec cosmetic-multi-agent-ollama ollama pull <모델명>

# 모델 삭제 (용량 확보)
docker exec cosmetic-multi-agent-ollama ollama rm <모델명>
```

### VLM 모델 관리

VLM 모델은 호스트 볼륨에서 마운트됨:
```yaml
volumes:
  - ${VLM_MODEL_DIR}:/models:ro
```

모델 파일 위치: `/mnt/volume3/cosmetic-agent/training/qwen3_vl_skin_finetune_v10.2/`

---

## 📈 성능 모니터링

### LLM 응답 속도

**측정 방법**:
```bash
# API 로그에서 응답 시간 확인
docker logs cosmetic-multi-agent-api | grep "Supervisor"
```

**실측 응답 시간** (2026-06-04, gemma4:26b, 단답 30토큰):
- Cold start (keep_alive 미적용, 언로드 후): **57.6초** → 반드시 `keep_alive=24h` 설정 필요
- 웜업 후 think=False (reasoning 억제): **평균 3.9초** (3회 실측: 3.7~4.1초)
- 웜업 후 think=True (reasoning 활성): **12.6초** → think=False 대비 3.2배 느림
- Planning 캐시 히트: **0.004ms** (LLM 호출 대비 ~94만배 빠름)

### VLM 분석 시간

**목표 분석 시간**:
- 피부 이미지 분석: < 5초
- 성분 추출: < 4초

### GPU 메모리 사용량

```bash
# GPU 사용량 확인
nvidia-smi
```

**예상 사용량**:
- Gemma 4 (추론 시): ~16 GB
- Qwen3-VL (로드 시): ~24 GB
- 동시 사용 시: ~40 GB (GPU 4,5,6,7 공유)

---

## ⚙️ 고급 설정

### Temperature 조정

각 에이전트별로 다른 temperature 사용:

```python
# graphs/config.py
GRAPH_CONFIG = {
    "supervisor_temperature": 0.1,      # 낮음 (정확한 분류)
    "consultation_temperature": 0.7,    # 높음 (자연스러운 대화)
    "comparison_temperature": 0.3,      # 중간 (객관적 비교)
}
```

### 컨텍스트 윈도우 활용

Gemma 4의 256K 토큰 컨텍스트를 활용한 긴 대화:

```python
# LangGraph 상태에 전체 대화 이력 유지
state["messages"]  # 수백 턴의 대화 저장 가능
```

---

## 🔗 관련 문서

- [Gemma 4 transformers 전환 가이드 (향후)](GEMMA_FUTURE.md)
- [LLM Factory 패턴](../graphs/llm_factory.py)
- [VLM 관리자](../core/vlm_manager.py)
- [Docker Compose 설정](../docker-compose.yml)
- [Gemma 4 공식 정보](https://huggingface.co/google/gemma-4-26B-A4B-it)
- [Ollama 공식 문서](https://ollama.com/library/gemma4)

---

## 🆘 트러블슈팅

### LLM 관련

**문제**: "Ollama connection refused"
```bash
# Ollama 서비스 상태 확인
docker compose ps ollama

# 재시작
docker compose restart ollama
```

**문제**: "Model not found"
```bash
# 모델 다운로드 확인
docker exec cosmetic-multi-agent-ollama ollama list

# 모델 재다운로드
docker exec cosmetic-multi-agent-ollama ollama pull gemma4:26b
```

### VLM 관련

**문제**: `AttributeError: module 'torch' has no attribute 'float8_e8m0fnu'`
```
원인: peft >= 0.15.0이 PyTorch 2.7+ 전용 MXFP8 dtype을 참조하나,
      컨테이너의 torch 버전이 2.6.x여서 해당 속성 없음.
      docker compose up --build 시 peft 최신 버전이 설치되면 발생.

해결: Dockerfile과 requirements.txt에서 peft==0.14.0 고정 후 재빌드
```
```bash
# 빠른 확인
docker exec cosmetic-celery-worker pip show peft | grep Version
# Version: 0.14.0 이어야 정상

# 재빌드
docker compose up --build celery-worker
```

**문제**: "CUDA out of memory"
```bash
# GPU 메모리 확인
nvidia-smi

# 해결: Celery 워커 재시작으로 VLM 메모리 해제
docker compose restart celery-worker
```

**문제**: "Model path not found"
```bash
# 볼륨 마운트 확인
docker exec cosmetic-celery-worker ls -la /models/

# 호스트 경로 확인
ls -la /mnt/volume3/cosmetic-agent/training/
```

---

**최종 업데이트**: 2026-06-10
**관리자**: DevOps Team
