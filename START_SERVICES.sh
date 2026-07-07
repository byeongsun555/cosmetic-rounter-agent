#!/bin/bash
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Cosmetic Multi-Agent 전체 서비스 시작 스크립트
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

set -e

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Cosmetic Multi-Agent 서비스 시작"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

# Step 1: Docker Compose 시작
echo "[Step 1/4] Docker Compose 서비스 시작 중..."
docker compose up -d

echo "✅ 서비스 시작 완료"
echo ""

# Step 2: 서비스 상태 확인
echo "[Step 2/4] 서비스 상태 확인 중..."
sleep 5
docker compose ps
echo ""

# Step 3: Ollama 모델 다운로드
echo "[Step 3/4] Ollama 모델 다운로드 시작..."
echo ""
./scripts/init_ollama.sh
echo ""

# Step 4: API 재시작
echo "[Step 4/4] API 재시작 중..."
docker compose restart api
echo "✅ API 재시작 완료"
echo ""

# 최종 상태
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🎉 모든 서비스 시작 완료!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "실행 중인 서비스:"
docker compose ps
echo ""
echo "접속 정보:"
echo "  🌐 프론트엔드: http://localhost:8502"
echo "  🔌 API:        http://localhost:8014"
echo "  🤖 Ollama:     http://localhost:11113"
echo ""
echo "로그 확인:"
echo "  docker logs -f cosmetic-multi-agent-api"
echo "  docker logs -f cosmetic-multi-agent-ollama"
echo "  docker logs -f cosmetic-multi-agent-ui"
echo ""
