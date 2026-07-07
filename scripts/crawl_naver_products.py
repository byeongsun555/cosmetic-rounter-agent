#!/usr/bin/env python3
"""
네이버 화장품 데이터 통합 크롤러 (제품 정보 + 리뷰)

기능:
1. 네이버 쇼핑 API로 제품 검색
2. 스마트스토어 상품정보제공고시 표 크롤링
3. 고객 리뷰 크롤링 (별점, 텍스트, 작성일, 옵션)
4. 로봇 감지 우회 (selenium-stealth, 랜덤 대기, User-Agent)

필수 설치:
    pip install selenium beautifulsoup4 selenium-stealth requests python-dotenv

사용법:
    python scripts/crawl_naver_products.py
    python scripts/crawl_naver_products.py --limit 10  # 테스트 (10개만)
    python scripts/crawl_naver_products.py --max-reviews 50  # 제품당 최대 50개 리뷰
    python scripts/crawl_naver_products.py --dry-run  # 미리보기
"""

import json
import time
import random
import argparse
import logging
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

import requests
from dotenv import load_dotenv
import os

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.options import Options
    from selenium.common.exceptions import TimeoutException, NoSuchElementException
    from selenium.webdriver.common.action_chains import ActionChains
except ImportError:
    print("❌ Selenium이 설치되지 않았습니다.")
    print("설치: pip install selenium")
    exit(1)

try:
    from selenium_stealth import stealth
except ImportError:
    print("⚠️  selenium-stealth 미설치 (로봇 감지 우회 기능 제한)")
    stealth = None

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("❌ BeautifulSoup4가 설치되지 않았습니다.")
    print("설치: pip install beautifulsoup4")
    exit(1)


load_dotenv()

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════
# 설정
# ═══════════════════════════════════════════════════════════

# 네이버 API 키
NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")
API_URL = "https://openapi.naver.com/v1/search/shop.json"

# 수집할 화장품 카테고리
KEYWORDS = [
    # 스킨케어
    "세럼", "크림", "토너", "앰플", "에센스",
    "수분크림", "재생크림", "미백크림",
    "클렌징폼", "클렌징워터", "선크림",
    # 마스크/팩
    "마스크팩", "수면팩", "시트마스크",
    # 아이케어
    "아이크림", "아이세럼",
]

# 출력 디렉토리
OUTPUT_DIR = Path("data/naver_products")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_FILE = OUTPUT_DIR / "products_with_reviews.json"

# 필드 매핑 (상품정보제공고시)
FIELD_MAPPING = {
    "상품번호": "product_number",
    "제조사": "manufacturer",
    "브랜드": "brand",
    "원산지": "origin",
    "사용부위": "usage_area",
    "피부타입": "skin_type",
    "세부제품특징": "features",
    "용기형태": "container_type",
    "제품형태": "product_type",
    "용량": "volume",
    "성분": "ingredients",
    "주요제품특징": "main_features",
}

# User-Agent 풀 (랜덤 선택)
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
]


# ═══════════════════════════════════════════════════════════
# 1. 네이버 쇼핑 API
# ═══════════════════════════════════════════════════════════

def fetch_products_from_api(keyword: str, display: int = 100) -> List[Dict]:
    """네이버 쇼핑 API로 제품 검색"""
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET,
    }
    params = {
        "query": keyword,
        "display": display,
        "start": 1,
        "sort": "sim",
    }

    try:
        response = requests.get(API_URL, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()
        items = data.get("items", [])

        # HTML 태그 제거
        for item in items:
            item["title"] = remove_html_tags(item.get("title", ""))
            item["keyword"] = keyword

        return items
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ API 요청 실패 ({keyword}): {e}")
        return []


def remove_html_tags(text: str) -> str:
    """HTML 태그 제거"""
    import re
    return re.sub(r"<[^>]+>", "", text)


# ═══════════════════════════════════════════════════════════
# 2. Selenium WebDriver 설정 (로봇 감지 우회)
# ═══════════════════════════════════════════════════════════

def setup_stealth_driver() -> webdriver.Chrome:
    """
    로봇 감지 우회가 적용된 Chrome WebDriver 생성

    우회 기법:
    - selenium-stealth (WebDriver 속성 숨김)
    - User-Agent 랜덤화
    - 창 크기 랜덤화
    - WebDriver 플래그 비활성화
    """
    options = Options()

    # Headless 모드 (선택사항 - 디버깅 시 주석 처리)
    options.add_argument('--headless=new')

    # 기본 옵션
    options.add_argument('--no-sandbox')
    options.add_argument('--disable-dev-shm-usage')
    options.add_argument('--disable-gpu')
    options.add_argument('--disable-blink-features=AutomationControlled')

    # 창 크기 랜덤화
    width = random.randint(1366, 1920)
    height = random.randint(768, 1080)
    options.add_argument(f'--window-size={width},{height}')

    # User-Agent 랜덤 선택
    user_agent = random.choice(USER_AGENTS)
    options.add_argument(f'user-agent={user_agent}')

    # 자동화 플래그 비활성화
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option('useAutomationExtension', False)

    driver = webdriver.Chrome(options=options)

    # selenium-stealth 적용 (설치되어 있으면)
    if stealth:
        stealth(driver,
                languages=["ko-KR", "ko", "en-US", "en"],
                vendor="Google Inc.",
                platform="Win32",
                webgl_vendor="Intel Inc.",
                renderer="Intel Iris OpenGL Engine",
                fix_hairline=True,
        )

    return driver


def random_delay(min_sec: float = 1.5, max_sec: float = 4.0):
    """랜덤 대기 시간 (로봇 감지 우회)"""
    time.sleep(random.uniform(min_sec, max_sec))


def human_like_scroll(driver: webdriver.Chrome):
    """사람처럼 스크롤 (천천히, 불규칙하게)"""
    total_height = driver.execute_script("return document.body.scrollHeight")
    viewport_height = driver.execute_script("return window.innerHeight")

    current_position = 0
    while current_position < total_height:
        # 랜덤 스크롤 거리
        scroll_distance = random.randint(100, 300)
        current_position += scroll_distance

        driver.execute_script(f"window.scrollTo(0, {current_position});")
        time.sleep(random.uniform(0.1, 0.3))


# ═══════════════════════════════════════════════════════════
# 3. 상품정보제공고시 표 크롤링
# ═══════════════════════════════════════════════════════════

def extract_product_info_table(driver: webdriver.Chrome, url: str) -> Optional[Dict]:
    """
    상품정보제공고시 표 추출

    Returns:
        성공 시: {product_number: "...", brand: "...", ingredients: "...", ...}
        실패 시: None
    """
    try:
        driver.get(url)
        random_delay(2.0, 4.0)  # 페이지 로딩 대기

        # 페이지 소스 가져오기
        soup = BeautifulSoup(driver.page_source, 'html.parser')

        # 상품정보제공고시 테이블 찾기
        tables = soup.find_all('table')

        for table in tables:
            text = table.get_text()
            # "상품번호", "제조사", "브랜드" 중 하나라도 포함되면 해당 테이블
            if any(keyword in text for keyword in ["상품번호", "제조사", "브랜드", "성분"]):
                return parse_table_from_html(table)

        return None

    except Exception as e:
        logger.error(f"❌ 상품 정보 크롤링 실패: {e}")
        return None


def parse_table_from_html(table) -> Dict:
    """HTML 테이블을 파싱하여 딕셔너리로 변환"""
    product_info = {}

    rows = table.find_all('tr')

    for row in rows:
        cells = row.find_all(['th', 'td'])

        if len(cells) >= 2:
            key = cells[0].get_text(strip=True)
            value = cells[1].get_text(strip=True)

            # 매핑 테이블에서 내부 키 찾기
            internal_key = FIELD_MAPPING.get(key)
            if internal_key:
                product_info[internal_key] = value

    return product_info


def validate_product_info(info: Dict) -> bool:
    """
    Graph RAG 적재를 위한 필수 필드 검증

    필수 조건:
    1. ingredients (성분): 필수 - 제품의 핵심 정보
    2. skin_type, features, main_features 중 최소 1개: 필수 - 추천 시스템의 핵심
    3. 전체 필드 3개 이상: 퀄리티 보장

    Returns:
        bool: 검증 통과 여부
    """
    if not info:
        return False

    # 1. 성분(ingredients)은 필수
    if 'ingredients' not in info or not info['ingredients']:
        return False

    # 2. 피부타입 또는 주요특징 중 최소 1개
    has_features = any(
        field in info and info[field]
        for field in ['skin_type', 'features', 'main_features']
    )
    if not has_features:
        return False

    # 3. 전체 필드 3개 이상 (퀄리티 보장)
    total_fields = sum(1 for v in info.values() if v)
    if total_fields < 3:
        return False

    return True


# ═══════════════════════════════════════════════════════════
# 4. 리뷰 크롤링
# ═══════════════════════════════════════════════════════════

def crawl_product_reviews(driver: webdriver.Chrome, product_url: str, max_reviews: int = 100) -> List[Dict]:
    """
    제품 리뷰 크롤링

    Args:
        driver: Selenium WebDriver
        product_url: 제품 상세 페이지 URL
        max_reviews: 최대 수집 리뷰 수

    Returns:
        리뷰 리스트 [{"rating": 5, "text": "...", "date": "2024-01-01", ...}, ...]
    """
    reviews = []

    try:
        # 리뷰 탭 URL로 이동
        review_url = product_url + "#REVIEW"
        driver.get(review_url)
        random_delay(2.0, 4.0)

        # 리뷰 섹션으로 스크롤
        human_like_scroll(driver)

        # 리뷰 더보기 버튼 클릭 (최대 5회)
        for _ in range(5):
            try:
                more_button = driver.find_element(By.CSS_SELECTOR, "a.reviewMoreBtn, button.fold__btn")
                if more_button.is_displayed():
                    driver.execute_script("arguments[0].click();", more_button)
                    random_delay(1.0, 2.0)
                else:
                    break
            except NoSuchElementException:
                break

        # 페이지 소스 파싱
        soup = BeautifulSoup(driver.page_source, 'html.parser')

        # 리뷰 요소 찾기 (네이버 스마트스토어 리뷰 구조)
        review_elements = soup.find_all('li', class_=lambda c: c and 'reviewItems' in c) or \
                          soup.find_all('div', class_=lambda c: c and 'review' in c.lower())

        if not review_elements:
            # 대안: 전체 페이지에서 별점이 있는 요소 찾기
            review_elements = soup.find_all('div', class_=lambda c: c and 'star' in c.lower())

        for elem in review_elements[:max_reviews]:
            review = extract_review_data(elem)
            if review:
                reviews.append(review)

        logger.info(f"   📝 리뷰 수집: {len(reviews)}개")

    except Exception as e:
        logger.warning(f"   ⚠️  리뷰 크롤링 실패: {e}")

    return reviews


def extract_review_data(elem) -> Optional[Dict]:
    """리뷰 요소에서 데이터 추출"""
    try:
        review = {}

        # 별점 (1~5)
        star_elem = elem.find(class_=lambda c: c and 'star' in c.lower())
        if star_elem:
            star_text = star_elem.get_text()
            # "별점 5점" 또는 "평점5점" 형태
            import re
            match = re.search(r'(\d)', star_text)
            if match:
                review['rating'] = int(match.group(1))

        # 리뷰 텍스트
        text_elem = elem.find(class_=lambda c: c and ('text' in c.lower() or 'content' in c.lower()))
        if text_elem:
            review['text'] = text_elem.get_text(strip=True)

        # 작성일
        date_elem = elem.find(class_=lambda c: c and 'date' in c.lower())
        if date_elem:
            review['date'] = date_elem.get_text(strip=True)

        # 옵션 정보
        option_elem = elem.find(class_=lambda c: c and 'option' in c.lower())
        if option_elem:
            review['option'] = option_elem.get_text(strip=True)

        # 최소한 별점과 텍스트가 있어야 유효
        if 'rating' in review and 'text' in review:
            return review

    except Exception as e:
        pass

    return None


# ═══════════════════════════════════════════════════════════
# 5. 메인 크롤링 로직
# ═══════════════════════════════════════════════════════════

def crawl_products(limit: int = None, max_reviews: int = 100, dry_run: bool = False):
    """
    통합 크롤링 메인 함수

    Args:
        limit: 처리할 최대 제품 수 (None이면 전체)
        max_reviews: 제품당 최대 리뷰 수
        dry_run: True면 결과 저장 안 함
    """
    # API 키 확인
    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        logger.error("❌ 네이버 API 키가 설정되지 않았습니다.")
        logger.info("   .env 파일에 다음을 추가:")
        logger.info("   NAVER_CLIENT_ID=your_client_id")
        logger.info("   NAVER_CLIENT_SECRET=your_client_secret")
        return

    # 1단계: 네이버 쇼핑 API로 제품 검색
    logger.info("=" * 70)
    logger.info("1️⃣  네이버 쇼핑 API - 제품 검색")
    logger.info("=" * 70)

    all_products = []
    product_ids = set()

    for i, keyword in enumerate(KEYWORDS, 1):
        items = fetch_products_from_api(keyword, display=100)

        new_count = 0
        for item in items:
            product_id = item.get("productId")
            if product_id and product_id not in product_ids:
                all_products.append(item)
                product_ids.add(product_id)
                new_count += 1

        logger.info(f"[{i}/{len(KEYWORDS)}] '{keyword}' 검색 중... ✅ {len(items)}개 (신규 {new_count}개)")
        time.sleep(0.15)  # API Rate Limiting

    logger.info(f"\n✅ API 검색 완료: 총 {len(all_products)}개 제품")

    if not all_products:
        logger.error("❌ 수집된 제품이 없습니다.")
        return

    # 2단계: 상품정보 + 리뷰 크롤링
    logger.info("\n" + "=" * 70)
    logger.info("2️⃣  Selenium - 상품 정보 + 리뷰 크롤링")
    logger.info("=" * 70)

    driver = setup_stealth_driver()

    collected_products = []
    stats = {"total": 0, "success": 0, "no_table": 0, "invalid": 0, "error": 0}

    try:
        for i, product in enumerate(all_products):
            if limit and i >= limit:
                break

            stats["total"] += 1

            product_id = product.get("productId", product.get("link", "").split("/")[-1])
            product_name = product.get("title", "")
            product_link = product.get("link", "")

            logger.info(f"\n[{i+1}/{len(all_products)}] {product_name[:60]}...")
            logger.info(f"   🔗 {product_link}")

            # 스마트스토어 URL 추출
            if "smartstore.naver.com" not in product_link:
                logger.warning(f"   ⏭️  스마트스토어가 아님, 스킵")
                stats["no_table"] += 1
                continue

            # 상품 정보 크롤링
            product_info = extract_product_info_table(driver, product_link)

            if not product_info:
                logger.warning(f"   ❌ 상품정보제공고시 표 없음")
                stats["no_table"] += 1
                random_delay(1.0, 2.0)
                continue

            # 검증
            if not validate_product_info(product_info):
                logger.warning(f"   ❌ 필수 필드 부족: {list(product_info.keys())}")
                stats["invalid"] += 1
                random_delay(1.0, 2.0)
                continue

            logger.info(f"   ✅ 상품 정보: 브랜드={product_info.get('brand', '?')}, "
                       f"성분={len(product_info.get('ingredients', '').split(','))}개")

            # 리뷰 크롤링
            reviews = crawl_product_reviews(driver, product_link, max_reviews)

            # 결과 저장
            collected_products.append({
                "id": product_id,
                "name": product_name,
                "url": product_link,
                "brand": product.get("brand", ""),
                "category": product.get("category1", ""),
                "price": product.get("lprice", 0),
                "image": product.get("image", ""),
                "keyword": product.get("keyword", ""),
                "product_info": product_info,
                "reviews": reviews,
                "review_count": len(reviews),
                "average_rating": sum(r.get('rating', 0) for r in reviews) / len(reviews) if reviews else 0,
                "crawled_at": datetime.now().isoformat(),
            })

            stats["success"] += 1

            # Rate Limiting (중요!)
            random_delay(2.0, 5.0)

    except KeyboardInterrupt:
        logger.info("\n\n⚠️  사용자가 중단했습니다.")
    finally:
        driver.quit()
        logger.info("\n🔧 WebDriver 종료")

    # 결과 출력
    logger.info("\n" + "=" * 70)
    logger.info("📊 크롤링 결과")
    logger.info("=" * 70)
    logger.info(f"총 처리: {stats['total']}개")
    logger.info(f"✅ 성공: {stats['success']}개")
    logger.info(f"❌ 상품정보 없음: {stats['no_table']}개")
    logger.info(f"❌ 필드 부족: {stats['invalid']}개")
    logger.info(f"❌ 기타 오류: {stats['error']}개")

    # 저장
    if not dry_run and collected_products:
        logger.info(f"\n💾 결과 저장 중...")

        with open(OUTPUT_FILE, 'w', encoding='utf-8') as f:
            json.dump(collected_products, f, ensure_ascii=False, indent=2)

        logger.info(f"   ✅ 저장 완료: {OUTPUT_FILE}")
        logger.info(f"   파일 크기: {OUTPUT_FILE.stat().st_size / 1024:.1f} KB")

        # 통계 출력
        total_reviews = sum(p['review_count'] for p in collected_products)
        logger.info(f"\n📈 수집 통계:")
        logger.info(f"   제품 수: {len(collected_products)}개")
        logger.info(f"   총 리뷰 수: {total_reviews}개")
        logger.info(f"   평균 리뷰/제품: {total_reviews / len(collected_products):.1f}개")

    elif dry_run:
        logger.info(f"\n⚠️  테스트 모드: 결과 저장하지 않음")


def main():
    parser = argparse.ArgumentParser(description="네이버 화장품 통합 크롤러")
    parser.add_argument("--limit", type=int, help="처리할 최대 제품 수 (테스트용)")
    parser.add_argument("--max-reviews", type=int, default=100, help="제품당 최대 리뷰 수 (기본: 100)")
    parser.add_argument("--dry-run", action="store_true", help="테스트 모드 (결과 저장 안 함)")
    args = parser.parse_args()

    logger.info("🚀 네이버 화장품 통합 크롤러 시작")
    logger.info("=" * 70)
    logger.info("기능: 제품 정보 + 리뷰 크롤링")
    logger.info("로봇 감지 우회: selenium-stealth, 랜덤 대기, User-Agent")
    logger.info("필터: 상품정보제공고시 표 있는 제품만 수집")
    logger.info("=" * 70)

    if args.dry_run:
        logger.info("🧪 테스트 모드: 변경사항 저장하지 않음")

    if args.limit:
        logger.info(f"🔢 제한: 최대 {args.limit}개 제품 처리")

    logger.info(f"📝 제품당 최대 리뷰: {args.max_reviews}개\n")

    crawl_products(limit=args.limit, max_reviews=args.max_reviews, dry_run=args.dry_run)

    logger.info("\n✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
