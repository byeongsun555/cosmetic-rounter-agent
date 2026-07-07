# 네이버 제품 크롤링 가이드

**파일**: [scripts/crawl_naver_products.py](../scripts/crawl_naver_products.py)
**업데이트**: 2026-04-02

---

## 개요

네이버 쇼핑 API + 스마트스토어 크롤링을 통해 화장품 제품 데이터와 고객 리뷰를 수집하는 통합 스크립트입니다.

### 수집 데이터

| 데이터 종류 | 포함 필드 |
|------------|----------|
| **제품 정보** | 제품명, 브랜드, 카테고리, 가격, 이미지, URL |
| **상품정보제공고시** | 제조사, 원산지, 피부타입, **성분**, 용량, 제품특징 |
| **고객 리뷰** | 별점(1~5), 리뷰 텍스트, 작성일, 옵션 정보 |

---

## 설치

### 1. Python 패키지 설치

```bash
pip install selenium beautifulsoup4 selenium-stealth requests python-dotenv
```

또는 requirements.txt 사용:
```bash
pip install -r requirements.txt
```

### 2. Chrome WebDriver 설치

**자동 설치 (권장)**:
```bash
# webdriver-manager 사용
pip install webdriver-manager
```

**수동 설치**:
1. Chrome 브라우저 버전 확인
2. [ChromeDriver 다운로드](https://chromedriver.chromium.org/downloads)
3. PATH에 추가

### 3. 네이버 API 키 발급

1. [네이버 개발자 센터](https://developers.naver.com/) 접속
2. 애플리케이션 등록
3. **검색 > 쇼핑** API 추가
4. Client ID와 Client Secret 발급

### 4. 환경변수 설정

`.env` 파일에 추가:
```env
NAVER_CLIENT_ID=your_client_id_here
NAVER_CLIENT_SECRET=your_client_secret_here
```

---

## 사용법

### 기본 실행

```bash
python scripts/crawl_naver_products.py
```

**처리 흐름**:
1. 네이버 쇼핑 API로 화장품 키워드 검색 (세럼, 크림, 토너 등)
2. 각 제품의 스마트스토어 페이지 접근
3. **상품정보제공고시 표 확인** → 없으면 스킵
4. **Graph RAG 필수 필드 검증** → 성분, 피부타입/특징 없으면 스킵
5. 제품 정보 크롤링
6. 고객 리뷰 크롤링 (최대 100개)
7. JSON 파일 저장: `data/naver_products/products_with_reviews.json`

### 옵션

#### 1. 테스트 모드 (10개만 처리)
```bash
python scripts/crawl_naver_products.py --limit 10
```

#### 2. 리뷰 수 제한
```bash
python scripts/crawl_naver_products.py --max-reviews 50
```
- 제품당 최대 50개 리뷰만 수집

#### 3. 드라이런 (결과 저장 안 함)
```bash
python scripts/crawl_naver_products.py --dry-run
```
- 크롤링만 실행, 파일 저장하지 않음
- 디버깅용

#### 4. 조합 예시
```bash
# 5개 제품, 제품당 최대 30개 리뷰, 테스트 모드
python scripts/crawl_naver_products.py --limit 5 --max-reviews 30 --dry-run
```

#### 5. Docker 컨테이너에서 실행

**API 컨테이너에서 실행**:
```bash
# 컨테이너 접속
docker exec -it cosmetic-multi-agent-api bash

# 기본 실행
python scripts/crawl_naver_products.py

# 테스트 모드 (10개만)
python scripts/crawl_naver_products.py --limit 10

# 종료
exit
```

**호스트에서 직접 실행** (컨테이너 접속 없이):
```bash
# 기본 실행
docker exec cosmetic-multi-agent-api python scripts/crawl_naver_products.py

# 테스트 모드
docker exec cosmetic-multi-agent-api python scripts/crawl_naver_products.py --limit 10

# 로그 실시간 확인
docker exec cosmetic-multi-agent-api python scripts/crawl_naver_products.py --limit 10 2>&1 | tee crawl.log
```

---

## 로봇 감지 우회 기능

네이버 스마트스토어는 Selenium 봇을 감지하여 차단할 수 있습니다. 이 스크립트는 다음 우회 기법을 사용합니다:

### 1. selenium-stealth
```python
from selenium_stealth import stealth

stealth(driver,
        languages=["ko-KR", "ko"],
        vendor="Google Inc.",
        fix_hairline=True)
```
- WebDriver 속성 숨김
- `navigator.webdriver` = false 설정

### 2. User-Agent 랜덤화
```python
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Safari/605.1.15",
    # ... 5개 User-Agent 풀에서 랜덤 선택
]
```

### 3. 자동화 플래그 비활성화
```python
options.add_argument('--disable-blink-features=AutomationControlled')
options.add_experimental_option("excludeSwitches", ["enable-automation"])
```

### 4. 랜덤 대기 시간
```python
random_delay(2.0, 5.0)  # 2~5초 랜덤 대기
```
- 제품 간: 2~5초
- API 요청 간: 0.15초
- 페이지 로딩: 2~4초

### 5. 사람처럼 스크롤
```python
human_like_scroll(driver)  # 천천히, 불규칙하게 스크롤
```

---

## 필터링 로직

### Graph RAG 적재를 위한 필수 필드 검증

스크립트는 **Graph RAG에 적재 가능한 핵심 필드가 있는 제품만 수집**합니다.

**검증 기준** ([validate_product_info](../scripts/crawl_naver_products.py#L290)):

| 필드 | 필수 여부 | 이유 |
|------|----------|------|
| **ingredients (성분)** | 필수 | 제품의 핵심 정보, Graph RAG의 기반 |
| **skin_type, features, main_features** | 최소 1개 필수 | 추천 시스템의 핵심 (피부타입, 효능/효과) |
| **전체 필드** | 3개 이상 | 데이터 퀄리티 보장 |

```python
# 필수 조건:
# 1. ingredients (성분): 필수
# 2. skin_type, features, main_features 중 최소 1개
# 3. 전체 필드 3개 이상

if 'ingredients' not in info or not info['ingredients']:
    return False

has_features = any(field in info for field in ['skin_type', 'features', 'main_features'])
if not has_features:
    return False

total_fields = len([v for v in info.values() if v])
if total_fields < 3:
    return False
```

**예시**:
- ✅ 통과: `{brand: "설화수", ingredients: "정제수, 글리세린...", skin_type: "모든 피부"}`
- ✅ 통과: `{ingredients: "나이아신아마이드...", features: "보습, 탄력", volume: "60ml"}`
- ❌ 실패: `{brand: "설화수", skin_type: "건성"}` (성분 없음)
- ❌ 실패: `{ingredients: "...", brand: "설화수"}` (피부타입/특징 없음)
- ❌ 실패: `{brand: "설화수"}` (필드 1개만)

---

## 출력 데이터 구조

### JSON 파일 위치
```
data/naver_products/products_with_reviews.json
```

### 데이터 스키마
```json
[
  {
    "id": "12345678",
    "name": "설화수 윤조에센스",
    "url": "https://smartstore.naver.com/...",
    "brand": "설화수",
    "category": "스킨케어",
    "price": 45000,
    "image": "https://...",
    "keyword": "에센스",

    "product_info": {
      "brand": "설화수",
      "manufacturer": "아모레퍼시픽",
      "origin": "대한민국",
      "skin_type": "모든 피부",
      "ingredients": "정제수, 글리세린, 나이아신아마이드, ...",
      "volume": "60ml",
      "features": "보습, 탄력, 영양공급"
    },

    "reviews": [
      {
        "rating": 5,
        "text": "피부가 촉촉해지고 탄력이 생겼어요!",
        "date": "2024.01.15",
        "option": "용량: 60ml"
      },
      // ... 최대 100개 리뷰
    ],

    "review_count": 87,
    "average_rating": 4.6,
    "crawled_at": "2026-04-02T14:30:00"
  }
]
```

---

## 통계 예시

```
📊 크롤링 결과
======================================================================
총 처리: 150개
✅ 성공: 78개
❌ 상품정보 없음: 42개
❌ 성분 없음: 18개
❌ 피부타입/특징 없음: 9개
❌ 필드 부족: 2개
❌ 기타 오류: 1개

📈 수집 통계:
   제품 수: 78개
   총 리뷰 수: 3,824개
   평균 리뷰/제품: 49.0개

🔍 검증 통과율:
   상품정보 제공고시 있음: 108개 (72%)
   Graph RAG 필수 필드 충족: 78개 (52%)
```

---

## 주의사항

### 1. Rate Limiting
- **API**: 초당 10회 제한 (0.15초 대기)
- **크롤링**: 제품당 2~5초 대기 (필수)

### 2. 실행 시간
- 제품 100개 기준: **약 30~60분** 소요
- 리뷰 수집 포함 시 더 오래 걸림

### 3. 로봇 차단 대응
차단 시 다음 조치:
1. `--limit 10`으로 테스트
2. 대기 시간 증가 (`random_delay(5.0, 10.0)`)
3. Headless 모드 비활성화 (디버깅)
   ```python
   # 스크립트 수정: 라인 169
   # options.add_argument('--headless=new')  # 주석 처리
   ```
4. IP 변경 (VPN, 프록시)

### 4. 데이터 정확성
- 리뷰 크롤링은 네이버 페이지 구조 변경 시 실패할 수 있음
- 정기적인 스크립트 업데이트 필요

---

## 트러블슈팅

### 문제 1: "selenium-stealth 미설치" 경고
```bash
pip install selenium-stealth
```

### 문제 2: ChromeDriver 버전 불일치
```bash
# webdriver-manager 사용 (자동 업데이트)
pip install webdriver-manager

# 스크립트에서 사용:
from webdriver_manager.chrome import ChromeDriverManager
driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()))
```

### 문제 3: "상품정보제공고시 표 없음" 너무 많음
- 스마트스토어가 아닌 제품 필터링
- 키워드 조정 (`KEYWORDS` 변수 수정)

### 문제 4: 리뷰 수집 실패
- 네이버 페이지 구조 변경 가능성
- `extract_review_data()` 함수 디버깅 필요
- 브라우저 창 열어서 수동 확인 (Headless 비활성화)

---

## 다음 단계

### 1. 데이터 전처리
```bash
python scripts/process_crawled_data.py
```
- 중복 제거
- 성분 정규화
- Graph RAG 형식으로 변환

### 2. 지식 그래프 통합
```bash
python scripts/integrate_to_graph.py
```
- 기존 `graph_rag_unified_cleaned.json`에 병합

### 3. 리뷰 분석
- 감성 분석 (긍정/부정)
- 키워드 추출 (피부 고민, 효과)
- 제품 추천 점수에 반영

---

## 관련 문서

- [네이버 쇼핑 API 문서](https://developers.naver.com/docs/serviceapi/search/shopping/shopping.md)
- [Selenium 공식 문서](https://www.selenium.dev/documentation/)
- [selenium-stealth GitHub](https://github.com/diprajpatra/selenium-stealth)

---

## Changelog

### 2026-03-31
- ✅ **Graph RAG 필수 필드 검증 강화**
  - `ingredients` (성분) 필수 조건 추가
  - `skin_type`, `features`, `main_features` 중 최소 1개 필수
  - 검증 통과율: 72% → 52% (퀄리티 향상)
- ✅ Docker 실행 명령어 가이드 추가

### 2026-04-02
- ✅ 통합 크롤러 작성 (제품 정보 + 리뷰)
- ✅ 로봇 감지 우회 기능 추가
- ✅ 상품정보제공고시 필터링 구현
- 🗑️ 기존 2개 스크립트 삭제 (`collect_naver_shopping.py`, `crawl_smartstore_product_info.py`)
