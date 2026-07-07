#!/bin/bash
# API 재시작 스크립트

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "Cosmetic Multi-Agent API 재시작"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

echo "[1/3] API 컨테이너 재시작 중..."
docker compose restart api

echo ""
echo "[2/3] 30초 대기 (모델 로딩)..."
sleep 30

echo ""
echo "[3/3] 로그 확인..."
echo ""
docker logs --tail 50 cosmetic-multi-agent-api

echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "✅ API 재시작 완료!"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "확인사항:"
echo "  1. 로그에 '[LLM Factory] Ollama 사용' 메시지 확인"
echo "  2. 에러 없이 시작되었는지 확인"
echo ""
echo "다음 단계:"
echo "  - 프론트엔드 접속: http://localhost:8502"
echo "  - 채팅 테스트: '피부 미백에 좋은 성분 알려줘'"
echo ""
