#!/bin/bash

# MFDS API 403 디버깅 스크립트

# 원본 인증키 (포털에서 받은 그대로)
SERVICE_KEY="13c3580dad7eb7e0ec1d8035c23dfb526caf1d1ff77063393ac4306b2921af05"

echo "========================================="
echo "MFDS 기능성 화장품 API 테스트"
echo "========================================="
echo ""

# Test 1: 기본 요청 (모든 필수 파라미터 포함)
echo "[Test 1] 기본 요청 (pageNo=1, numOfRows=10)"
curl -v "https://apis.data.go.kr/1471000/FtnltCosmRptPrdlstInfoService/getRptPrdlstInq?serviceKey=${SERVICE_KEY}&pageNo=1&numOfRows=10" 2>&1 | grep -E "(HTTP/|<|{)"
echo ""

# Test 2: type=json 명시
echo "[Test 2] type=json 명시"
curl -v "https://apis.data.go.kr/1471000/FtnltCosmRptPrdlstInfoService/getRptPrdlstInq?serviceKey=${SERVICE_KEY}&pageNo=1&numOfRows=10&type=json" 2>&1 | grep -E "(HTTP/|<|{)"
echo ""

# Test 3: 다른 서비스 (CosmtcPrdlstInfoService - 화장품 제품 목록)
echo "[Test 3] 대체 서비스 (CosmtcPrdlstInfoService)"
curl -v "https://apis.data.go.kr/1471000/CosmtcPrdlstInfoService/getPrdlstInq?serviceKey=${SERVICE_KEY}&pageNo=1&numOfRows=10" 2>&1 | grep -E "(HTTP/|<|{)"
echo ""

# Test 4: URL 인코딩된 키로 재시도 (만약 원본 키가 다른 경우)
# URL_ENCODED_KEY=$(echo -n "${SERVICE_KEY}" | jq -sRr @uri)
# echo "[Test 4] URL 인코딩된 키"
# curl -v "https://apis.data.go.kr/1471000/FtnltCosmRptPrdlstInfoService/getRptPrdlstInq?serviceKey=${URL_ENCODED_KEY}&pageNo=1&numOfRows=10"

echo "========================================="
echo "완료"
echo "========================================="
echo ""
echo "해석 가이드:"
echo "- HTTP 200: 성공 (활성화 완료)"
echo "- HTTP 403: 아직 활성화 안됨 or 키 오류"
echo "- HTTP 500: 파라미터 오류"
echo "- <OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>: 에러 메시지 확인"
