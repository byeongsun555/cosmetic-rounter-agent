#!/bin/bash
# ━━���━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Ollama 모델 자동 다운로드 스크립트
# docker-compose up 후 실행
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

set -e

CONTAINER_NAME="cosmetic-multi-agent-ollama"
MODELS=(
    "gemma4:26b"
)

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Ollama 모델 자동 다운로드"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# Ollama 컨테이너 확인
if ! docker ps | grep -q $CONTAINER_NAME; then
    echo "❌ ERROR: Ollama 컨테이너가 실행 중이 아닙니다."
    echo "   먼저 'docker compose up -d'를 실행하세요."
    exit 1
fi

echo "✅ Ollama 컨테이너 확인 완료"
echo ""

# 30초 대기 (Ollama 완전 시작 대기)
echo "⏳ Ollama 시작 대기 중... (30초)"
sleep 30
echo ""

# 기존 모델 확인
echo "[Step 1] 기존 모델 확인 중..."
docker exec $CONTAINER_NAME ollama list
echo ""

# 모델 다운로드
echo "[Step 2] 필요한 모델 다운로드 중..."
echo ""

for model in "${MODELS[@]}"; do
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "📥 모델 다운로드: $model"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

    # 모델이 이미 있는지 확인
    if docker exec $CONTAINER_NAME ollama list | grep -q "$(echo $model | cut -d':' -f1)"; then
        echo "✅ $model 이미 설치됨 (스킵)"
    else
        echo "📥 $model 다운로드 중... (시간이 걸릴 수 있습니다)"
        docker exec $CONTAINER_NAME ollama pull $model
        echo "✅ $model 다운로드 완료"
    fi
    echo ""
done

# 최종 확인
echo "[Step 3] 설치된 모델 목록:"
docker exec $CONTAINER_NAME ollama list
echo ""

# 테스트
echo "[Step 4] 연결 테스트..."
curl -s http://localhost:11113/api/tags | head -20
echo ""

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🎉 Ollama 초기화 완료!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "설치된 모델:"
for model in "${MODELS[@]}"; do
    echo "  ✓ $model"
done
echo ""
echo "다음 단계:"
echo "  1. API 재시작: docker compose restart api"
echo "  2. 로그 확인: docker logs -f cosmetic-multi-agent-api"
echo "  3. 프론트엔드 테스트: http://localhost:8502"
echo ""
