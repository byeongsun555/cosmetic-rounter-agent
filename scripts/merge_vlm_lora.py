"""
Qwen3-VL-32B LoRA 병합 스크립트
LoRA 어댑터를 베이스 모델에 병합하여 SGLang이 직접 로딩 가능한 단일 HF 모델 생성

실행:
    # 현재 Celery 워커 중지 후 실행 (GPU 5,6,7 필요)
    docker compose stop celery-worker
    docker run --rm --gpus '"device=5,6,7"' \\
        -v cosmetic-multi-agent_hf-cache:/root/.cache/huggingface \\
        -v /mnt/volume3/cosmetic-agent:/cosmetic-agent \\
        huggingface:v2 python /cosmetic-agent/training/merge_vlm_lora.py

    # 또는 호스트에서 직접 (GPU 5,6,7 가용 시):
    CUDA_VISIBLE_DEVICES=5,6,7 python scripts/merge_vlm_lora.py

출력:
    /mnt/volume3/cosmetic-agent/models/qwen3_vl_merged/
    → SGLang --model-path 에 직접 지정 가능
"""

import os
import time
import sys

# GPU 설정
if "CUDA_VISIBLE_DEVICES" not in os.environ:
    os.environ["CUDA_VISIBLE_DEVICES"] = "5,6,7"

print("=" * 60)
print("Qwen3-VL-32B LoRA 병합 시작")
print(f"CUDA_VISIBLE_DEVICES: {os.environ.get('CUDA_VISIBLE_DEVICES')}")
print("=" * 60)

ADAPTER_PATH = "/cosmetic-agent/training/qwen3_vl_skin_finetune_v10.2"
OUTPUT_PATH = "/cosmetic-agent/models/qwen3_vl_merged"
os.makedirs(OUTPUT_PATH, exist_ok=True)

import torch
print(f"PyTorch: {torch.__version__}")
print(f"CUDA 사용 가능: {torch.cuda.is_available()}")
if torch.cuda.is_available():
    for i in range(torch.cuda.device_count()):
        mem = torch.cuda.get_device_properties(i).total_memory / 1024**3
        print(f"  GPU {i}: {torch.cuda.get_device_name(i)} ({mem:.0f}GB)")

# 베이스 모델 ID (adapter_config.json에서 자동 감지)
import json
with open(os.path.join(ADAPTER_PATH, "adapter_config.json")) as f:
    adapter_cfg = json.load(f)
base_model_id = adapter_cfg.get("base_model_name_or_path", "Qwen/Qwen3-VL-32B-Instruct")
print(f"\n베이스 모델: {base_model_id}")
print(f"어댑터 경로: {ADAPTER_PATH}")
print(f"출력 경로: {OUTPUT_PATH}")
print()

# ── 1. 베이스 모델 로딩 ────────────────────────────────────────────
print("[1/4] 베이스 모델 로딩 중... (수 분 소요)")
t0 = time.time()

from transformers import Qwen3VLForConditionalGeneration, Qwen3VLProcessor

base_model = Qwen3VLForConditionalGeneration.from_pretrained(
    base_model_id,
    torch_dtype=torch.bfloat16,
    device_map="balanced",   # GPU 5,6,7에 균등 분산
    trust_remote_code=True,
)
print(f"  베이스 모델 로딩 완료 ({time.time()-t0:.0f}초)")

# ── 2. LoRA 어댑터 적용 ────────────────────────────────────────────
print("[2/4] LoRA 어댑터 적용 중...")
t1 = time.time()

from peft import PeftModel
model = PeftModel.from_pretrained(
    base_model,
    ADAPTER_PATH,
    torch_dtype=torch.bfloat16,
)
model = model.to(dtype=torch.bfloat16)
print(f"  LoRA 적용 완료 ({time.time()-t1:.0f}초)")

# ── 3. 병합 ────────────────────────────────────────────────────────
print("[3/4] LoRA 가중치 병합 중...")
t2 = time.time()

model = model.merge_and_unload()
print(f"  병합 완료 ({time.time()-t2:.0f}초)")

# ── 4. 저장 ────────────────────────────────────────────────────────
print(f"[4/4] 병합 모델 저장 중: {OUTPUT_PATH}")
print("  (safetensors 형식, 약 65GB — 수 분 소요)")
t3 = time.time()

model.save_pretrained(OUTPUT_PATH, safe_serialization=True, max_shard_size="10GB")

# 프로세서 저장 (Processor 경로: 어댑터 경로 우선, 없으면 베이스 모델)
proc_path = ADAPTER_PATH if os.path.exists(
    os.path.join(ADAPTER_PATH, "processor_config.json")
) else base_model_id

processor = Qwen3VLProcessor.from_pretrained(proc_path, trust_remote_code=True)
processor.save_pretrained(OUTPUT_PATH)

print(f"  저장 완료 ({time.time()-t3:.0f}초)")

# ── 완료 ───────────────────────────────────────────────────────────
total = time.time() - t0
print()
print("=" * 60)
print(f"✅ LoRA 병합 완료! 총 소요 시간: {total/60:.1f}분")
print(f"   출력 경로: {OUTPUT_PATH}")
print()
print("다음 단계: SGLang 서비스 시작")
print("  docker compose --profile sglang-vlm up vlm-sglang -d")
print("=" * 60)

# 출력 파일 목록 확인
import os
files = os.listdir(OUTPUT_PATH)
total_gb = sum(
    os.path.getsize(os.path.join(OUTPUT_PATH, f)) / 1024**3
    for f in files if os.path.isfile(os.path.join(OUTPUT_PATH, f))
)
print(f"\n저장된 파일: {len(files)}개, 총 크기: {total_gb:.1f}GB")
for f in sorted(files)[:10]:
    size_gb = os.path.getsize(os.path.join(OUTPUT_PATH, f)) / 1024**3
    if size_gb > 0.001:
        print(f"  {f}: {size_gb:.1f}GB")
    else:
        print(f"  {f}")
