# Gemma LLM 전환 가이드 (향후)

**작성일**: 2026-04-06
**상태**: 🕐 대기 중 (transformers 공식 지원 필요)

---

## 📋 현재 상황 요약

### ✅ 완료된 작업

- **LLM Factory 패턴 구현** ([llm_factory.py](../graphs/llm_factory.py))
- **Gemma 4 래퍼 작성** ([gemma4_llm.py](../core/gemma4_llm.py))
- **4개 Agent 파일 업데이트** (supervisor, comparison, consultation, product_analysis)
- **환경 변수 설정 준비**
- **Gemma 4 모델 다운로드 완료** (`/mnt/volume3/cosmetic-agent/models/gemma4-26b`)

### ❌ 현재 블로커

**transformers 미지원**: v5.1.0에서 `model_type: gemma4` 인식 불가

```
ValueError: The checkpoint you are trying to load has model type `gemma4`
but Transformers does not recognize this architecture.
```

**원인**: Gemma 4 (2025년 초 출시)가 너무 최신이라 공식 지원 전

---

## 🔄 Gemma 4 전환 방법 (transformers 지원 후)

**예상 시기**: 2025년 Q2~Q3

**전환 절차**:

1. **transformers 업그레이드**
   ```bash
   pip install --upgrade transformers
   python -c "import transformers; print(transformers.__version__)"
   ```

2. **환경 변수 변경**
   ```bash
   # .env
   LLM_BACKEND=gemma4
   GEMMA4_MODEL_PATH=/mnt/volume3/cosmetic-agent/models/gemma4-26b
   ```

3. **테스트**
   ```bash
   python test_gemma4.py
   ```

4. **API 재시작**
   ```bash
   docker compose restart api
   ```

---

## 📊 모델 비교

| 항목 | Gemma 4 (26B MoE) | Ollama (현재) |
|------|-------------------|--------------|
| **활성 파라미터** | 4B | 30B |
| **총 파라미터** | 26B | 30B |
| **컨텍스트** | 256K | 32K |
| **멀티모달** | ✅ | ✅ |
| **transformers 지원** | ❌ (대기 중) | N/A |
| **안정성** | ⚠️ (미지원) | ✅ |

**결론**:
- **현재**: Ollama (Qwen3-VL) 사용 중 - 안정적, 작동 중
- **향후**: Gemma 4 전환 예정 - transformers 공식 지원 시

---

## 🔍 transformers Gemma 4 지원 확인 방법

### 주기적 체크 (월 1회)

```python
# Python 스크립트로 확인
from transformers import AutoConfig

try:
    config = AutoConfig.from_pretrained(
        "/mnt/volume3/cosmetic-agent/models/gemma4-26b",
        trust_remote_code=True
    )
    print(f"✅ Gemma 4 지원됨: {config.model_type}")
except ValueError:
    print("❌ 아직 미지원 - 다음 달 재확인")
```

### HuggingFace 모니터링

- **Model Hub**: https://huggingface.co/google/gemma-4-26B-A4B-it
- **transformers Releases**: https://github.com/huggingface/transformers/releases

---

## 📁 관련 파일

| 파일 | 용도 | 상태 |
|------|------|------|
| [llm_factory.py](../graphs/llm_factory.py) | LLM 백엔드 선택 | ✅ 완료 |
| [gemma4_llm.py](../core/gemma4_llm.py) | Gemma 4 래퍼 | ✅ 완료 (대기 중) |
| [.env](../.env) | 환경 변수 | ✅ Ollama 사용 중 |
| [test_gemma4.py](../test_gemma4.py) | Gemma 4 테스트 | ✅ 준비됨 |
| [GEMMA_INTEGRATION.md](GEMMA_INTEGRATION.md) | 통합 가이드 | ✅ 작성됨 |

---

## ✅ 체크리스트: Gemma 전환 준비도

- [x] LLM Factory 패턴 구현
- [x] Gemma 4 래퍼 작성
- [x] Agent 파일 업데이트 (4개)
- [x] 환경 변수 설정
- [x] Gemma 4 모델 다운로드
- [x] 테스트 스크립트 작성
- [x] 문서화 완료
- [ ] transformers Gemma 4 지원 (외부 의존)
- [ ] 통합 테스트 통과
- [ ] 프로덕션 배포

---

## 📞 다음 액션

### 단기 (현재)

1. **Ollama 사용 유지** - 안정적이고 작동 중
2. **transformers 업데이트 모니터링** - 월 1회 확인

### 중기 (transformers 지원 후)

1. Gemma 4 테스트 (`test_gemma4.py` 실행)
2. 성능 벤치마크 (Ollama vs Gemma 4)
3. 프로덕션 전환 검토

### 장기 (최적화)

1. 멀티모달 기능 활용 (Gemma 4의 이미지 처리)
2. 프롬프트 최적화 (Gemma 4 특화)
3. 성능 튜닝 (Flash Attention, 양자화)

---

## 🔗 참고 링크

- [Gemma 4 공식 블로그](https://github.com/huggingface/blog/blob/main/gemma4.md)
- [transformers GitHub](https://github.com/huggingface/transformers)
- [Gemma 4 Model Hub](https://huggingface.co/google/gemma-4-26B-A4B-it)

---

**최종 업데이트**: 2026-04-06
**다음 검토**: 2025-05 (transformers 업데이트 확인)
