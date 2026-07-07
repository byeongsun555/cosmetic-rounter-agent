# download_gemma4.py 스크립트 생성
from huggingface_hub import snapshot_download
import os

print("🔄 Gemma 4 모델 다운로드 시작...")
print("📦 모델: google/gemma-4-26B-A4B-it")
print("📁 저장 위치: /mnt/volume3/cosmetic-agent/models/gemma4-26b")
print("⏱️  예상 시간: 30분~2시간 (약 50GB)")
print("-" * 70)

try:
    snapshot_download(
        repo_id="google/gemma-4-26B-A4B-it",
        local_dir="/mnt/volume3/cosmetic-agent/models/gemma4-26b",
        local_dir_use_symlinks=False,
        resume_download=True  # 중단 시 이어받기
    )
    print("\n✅ 다운로드 완료!")
except Exception as e:
    print(f"\n❌ 다운로드 실패: {e}")
    print("💡 Hugging Face 로그인이 필요할 수 있습니다:")
    print("   huggingface-cli login")
