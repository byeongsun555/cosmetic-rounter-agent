# 네이버 쇼핑 API 설정 가이드

## 1. 네이버 개발자센터 등록 (5분)

### Step 1: 네이버 개발자센터 접속
https://developers.naver.com/

### Step 2: 애플리케이션 등록
1. 상단 메뉴 → **Application** → **애플리케이션 등록**
2. 다음 정보 입력:
   - **애플리케이션 이름**: `cosmetic-multi-agent` (또는 원하는 이름)
   - **사용 API**: **검색** → ✅ **쇼핑** 체크
   - **비로그인 오픈 API 서비스 환경**:
     - ✅ **WEB 설정** → `http://localhost:8014` 입력

3. **등록하기** 클릭

### Step 3: Client ID/Secret 복사
- 등록 완료 후 **Client ID**와 **Client Secret** 표시됨
- 이 값들을 복사하여 `.env` 파일에 저장

### Step 4: .env 파일 설정

프로젝트 루트에 `.env` 파일을 생성하고 다음 추가:

```bash
# 네이버 쇼핑 API
NAVER_CLIENT_ID=your_client_id_here
NAVER_CLIENT_SECRET=your_client_secret_here
```

---

## 2. API 사용량 제한

- **하루 호출 제한**: 25,000회
- **초당 호출 제한**: 10회
- **월 호출 제한**: 없음 (무료)

---

## 3. API 테스트

등록 후 즉시 사용 가능 (승인 대기 없음):

```bash
curl "https://openapi.naver.com/v1/search/shop.json?query=세럼&display=10" \
  -H "X-Naver-Client-Id: YOUR_CLIENT_ID" \
  -H "X-Naver-Client-Secret: YOUR_CLIENT_SECRET"
```

**응답 예시**:
```json
{
  "items": [
    {
      "title": "라로슈포제 <b>세럼</b>",
      "link": "https://...",
      "image": "https://...",
      "lprice": "35000",
      "hprice": "45000",
      "mallName": "네이버쇼핑",
      "productId": "12345",
      "brand": "라로슈포제",
      "category1": "화장품",
      "category2": "스킨케어"
    }
  ]
}
```

---

## 4. 다음 단계

API 키 발급 후:
1. `scripts/collect_naver_shopping.py` 실행
2. 제품 데이터 수집
3. 식약처 데이터와 매칭
4. Graph RAG에 추가

---

## 참고 문서
- [네이버 검색 API 가이드](https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md)
- [API 명세](https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md#%EC%87%BC%ED%95%91)
