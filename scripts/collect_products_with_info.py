#!/usr/bin/env python3
"""
카테고리별 상품정보 수집기

기존 crawl_naver_products.py 대비 차이점:
- 키워드당 유효 제품 N개 달성 시 즉시 중단 (자원 낭비 없음)
- 상품정보제공고시 표(성분 + 피부타입/특징) 검증 통과한 것만 저장
- 리뷰 수집 없음 (속도 2-3배 향상)
- Playwright 사용 (시스템 Chrome 불필요, 자체 브라우저 바이너리 사용)
- 출력 포맷이 integrate_to_graph_rag.py 입력 포맷과 완전 호환

사전 설치:
    pip install selenium selenium-stealth webdriver-manager beautifulsoup4 requests python-dotenv

사용법:
    python scripts/collect_products_with_info.py
    python scripts/collect_products_with_info.py --target 5         # 키워드당 5개
    python scripts/collect_products_with_info.py --dry-run          # API만 (브라우저 없이)
    python scripts/collect_products_with_info.py --keywords 세럼 크림  # 특정 키워드만
"""

import argparse
import json
import logging
import os
import random
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from dotenv import load_dotenv

try:
    from bs4 import BeautifulSoup
except ImportError:
    print("❌ BeautifulSoup4 미설치: pip install beautifulsoup4")
    sys.exit(1)


load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# 설정
# ─────────────────────────────────────────────

NAVER_CLIENT_ID = os.getenv("NAVER_CLIENT_ID")
NAVER_CLIENT_SECRET = os.getenv("NAVER_CLIENT_SECRET")
API_URL = "https://openapi.naver.com/v1/search/shop.json"

KEYWORDS = [
    "세럼", "크림", "토너", "앰플", "에센스",
    "수분크림", "재생크림", "미백크림",
    "클렌징폼", "클렌징워터", "선크림",
    "마스크팩", "수면팩", "시트마스크",
    "아이크림", "아이세럼",
]

OUTPUT_FILE = Path("data/naver_products_clean.json")

# 상품정보제공고시 필드 → 내부 키 매핑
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

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:121.0) Gecko/20100101 Firefox/121.0",
]


# ─────────────────────────────────────────────
# 네이버 쇼핑 API
# ─────────────────────────────────────────────

def fetch_products_from_api(keyword: str, display: int = 100) -> list:
    """네이버 쇼핑 API로 제품 검색"""
    headers = {
        "X-Naver-Client-Id": NAVER_CLIENT_ID,
        "X-Naver-Client-Secret": NAVER_CLIENT_SECRET,
    }
    params = {"query": keyword, "display": display, "start": 1, "sort": "sim"}

    try:
        resp = requests.get(API_URL, headers=headers, params=params, timeout=10)
        resp.raise_for_status()
        items = resp.json().get("items", [])
        for item in items:
            item["title"] = re.sub(r"<[^>]+>", "", item.get("title", ""))
            item["keyword"] = keyword
        return items
    except requests.exceptions.RequestException as e:
        logger.error(f"❌ API 오류 ({keyword}): {e}")
        return []


# ─────────────────────────────────────────────
# Selenium + selenium-stealth 설정
# ─────────────────────────────────────────────

def setup_driver():
    """
    selenium-stealth가 적용된 Chrome WebDriver 생성.
    webdriver-manager로 ChromeDriver 자동 다운로드.
    """
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.options import Options
        from selenium.webdriver.chrome.service import Service
        from selenium_stealth import stealth
        from webdriver_manager.chrome import ChromeDriverManager
    except ImportError as e:
        logger.error(f"❌ 의존성 미설치: {e}\npip install selenium selenium-stealth webdriver-manager")
        sys.exit(1)

    options = Options()
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-gpu")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(f"--window-size={random.randint(1366,1920)},{random.randint(768,1080)}")
    options.add_argument(f"user-agent={random.choice(USER_AGENTS)}")

    driver = webdriver.Chrome(
        service=Service(ChromeDriverManager().install()),
        options=options,
    )
    stealth(
        driver,
        languages=["ko-KR", "ko", "en-US", "en"],
        vendor="Google Inc.",
        platform="Win32",
        webgl_vendor="Intel Inc.",
        renderer="Intel Iris OpenGL Engine",
        fix_hairline=True,
    )
    return driver


def random_delay(min_sec: float = 1.5, max_sec: float = 3.5):
    time.sleep(random.uniform(min_sec, max_sec))


# ─────────────────────────────────────────────
# 상품정보제공고시 스크래핑
# ─────────────────────────────────────────────

def extract_product_info_table(driver, url: str) -> dict | None:
    """스마트스토어 페이지에서 상품정보제공고시 표 추출 (Selenium)"""
    try:
        driver.get(url)
        random_delay(2.0, 4.0)

        soup = BeautifulSoup(driver.page_source, "html.parser")
        for table in soup.find_all("table"):
            text = table.get_text()
            if any(kw in text for kw in ["상품번호", "제조사", "브랜드", "성분"]):
                return _parse_table(table)
        return None
    except Exception as e:
        logger.warning(f"   ⚠️  스크래핑 실패: {e}")
        return None


def _parse_table(table) -> dict:
    """HTML 테이블 → 딕셔너리"""
    info = {}
    for row in table.find_all("tr"):
        cells = row.find_all(["th", "td"])
        if len(cells) >= 2:
            key = cells[0].get_text(strip=True)
            value = cells[1].get_text(strip=True)
            internal_key = FIELD_MAPPING.get(key)
            if internal_key:
                info[internal_key] = value
    return info


def validate_product_info(info: dict) -> bool:
    """
    Graph RAG 적재를 위한 필수 필드 검증.
    - ingredients 필수
    - skin_type / features / main_features 중 1개 이상
    - 전체 유효 필드 3개 이상
    """
    if not info:
        return False
    if not info.get("ingredients"):
        return False
    if not any(info.get(f) for f in ["skin_type", "features", "main_features"]):
        return False
    if sum(1 for v in info.values() if v) < 3:
        return False
    return True


# ─────────────────────────────────────────────
# 데이터 포맷 변환
# ─────────────────────────────────────────────

def _parse_ingredients_from_full_list(ingredients_text: str) -> list:
    """
    '성분' 전체 성분 문자열에서 주요 성분 추출.
    쉼표 구분 → 앞 10개를 key_ingredients로 사용.
    """
    if not ingredients_text:
        return []
    parts = [p.strip() for p in ingredients_text.split(",") if p.strip()]
    # 너무 긴 성분명(50자 이상)은 제외 (설명 문구 오인식 방지)
    parts = [p for p in parts if len(p) <= 50]
    return parts[:10]


def format_product(api_item: dict, product_info: dict, product_id: int) -> dict:
    """API 응답 + 상품정보제공고시 → integrate_to_graph_rag.py 호환 포맷"""
    # 상품정보에서 브랜드 우선, API 브랜드 fallback
    brand = product_info.get("brand") or api_item.get("brand", "")

    # 성분 파싱: 전체 성분 문자열 → 주요 성분 리스트
    ingredients_raw = product_info.get("ingredients", "")
    key_ingredients = _parse_ingredients_from_full_list(ingredients_raw)

    # features: 세부제품특징 또는 주요제품특징에서 추출
    features_raw = product_info.get("features") or product_info.get("main_features") or ""
    features = [f.strip() for f in features_raw.split(",") if f.strip()] if features_raw else []

    # 카테고리: 상품정보의 product_type 우선
    category = product_info.get("product_type") or api_item.get("category2") or api_item.get("keyword", "기타")

    return {
        "id": product_id,
        "product_name": api_item.get("title", ""),
        "brand": brand,
        "price": int(api_item.get("lprice", 0) or 0),
        "image_url": api_item.get("image", ""),
        "product_link": api_item.get("link", ""),
        "category": "스킨케어",
        "keyword": api_item.get("keyword", ""),
        "collected": True,
        "parsed_info": {
            "brand": brand,
            "product_type": category,
            "features": features,
            "key_ingredients": key_ingredients,
            "functions": [],
            "skin_type": product_info.get("skin_type", ""),
            "volume": product_info.get("volume", ""),
            "ingredients_full": ingredients_raw,
        },
    }


# ─────────────────────────────────────────────
# 메인 수집 로직
# ─────────────────────────────────────────────

def collect(target_per_keyword: int, keywords: list, dry_run: bool):
    """카테고리별 상품정보 수집"""

    if not NAVER_CLIENT_ID or not NAVER_CLIENT_SECRET:
        logger.error("❌ NAVER_CLIENT_ID / NAVER_CLIENT_SECRET 환경변수 미설정")
        return

    logger.info("=" * 65)
    logger.info(f"수집 대상: {len(keywords)}개 키워드 × {target_per_keyword}개/키워드")
    logger.info(f"모드: {'dry-run (API만, Selenium 없음)' if dry_run else '전체 (API + Selenium 크롤링)'}")
    logger.info("=" * 65)

    # dry-run: API 응답 미리보기만
    if dry_run:
        logger.info("\n[Dry-run] 키워드별 API 검색 결과 (스마트스토어 URL 비율):\n")
        for kw in keywords:
            items = fetch_products_from_api(kw, display=20)
            smartstore = [i for i in items if "smartstore.naver.com" in i.get("link", "")]
            logger.info(f"  {kw}: 총 {len(items)}개 중 스마트스토어 {len(smartstore)}개")
            for item in smartstore[:2]:
                logger.info(f"    - {item['title'][:55]}")
            time.sleep(0.15)
        logger.info("\n✅ Dry-run 완료. 실제 수집: --dry-run 플래그 제거 후 실행")
        return

    # Selenium 드라이버 초기화
    logger.info("\n🌐 Chrome WebDriver 초기화 중...")
    driver = setup_driver()
    logger.info("   ✅ WebDriver 준비 완료\n")

    results = []
    product_id = 1
    summary = {}

    try:
        for kw in keywords:
            logger.info(f"{'─'*55}")
            logger.info(f"🔍 키워드: [{kw}]  목표: {target_per_keyword}개")
            logger.info(f"{'─'*55}")

            items = fetch_products_from_api(kw, display=100)
            smartstore_items = [i for i in items if "smartstore.naver.com" in i.get("link", "")]
            logger.info(f"   API: {len(items)}개 → 스마트스토어: {len(smartstore_items)}개")

            found = 0
            tried = 0

            for item in smartstore_items:
                if found >= target_per_keyword:
                    break

                tried += 1
                title = item.get("title", "")[:55]
                logger.info(f"\n   [{tried}] {title}...")

                product_info = extract_product_info_table(driver, item["link"])
                if not product_info:
                    logger.info("      ❌ 상품정보제공고시 표 없음")
                    random_delay(1.0, 2.0)
                    continue

                if not validate_product_info(product_info):
                    logger.info(f"      ❌ 검증 실패 (필드: {list(product_info.keys())})")
                    random_delay(1.0, 2.0)
                    continue

                formatted = format_product(item, product_info, product_id)
                results.append(formatted)
                product_id += 1
                found += 1

                logger.info(f"      ✅ 수집 ({found}/{target_per_keyword})")
                logger.info(f"         성분: {formatted['parsed_info']['key_ingredients'][:3]}")
                logger.info(f"         피부타입: {formatted['parsed_info']['skin_type']}")

                random_delay(2.0, 4.0)

            summary[kw] = found
            logger.info(f"\n   [{kw}] 완료: {found}개 수집 (시도: {tried}개)\n")
            time.sleep(0.5)

    except KeyboardInterrupt:
        logger.info("\n\n⚠️  사용자 중단")
    finally:
        driver.quit()
        logger.info("🔧 WebDriver 종료")

    # 결과 저장
    logger.info("\n" + "=" * 65)
    logger.info("📊 수집 결과")
    logger.info("=" * 65)
    for kw, cnt in summary.items():
        status = "✅" if cnt >= target_per_keyword else "⚠️ "
        logger.info(f"  {status} {kw}: {cnt}개")

    total = len(results)
    logger.info(f"\n총 수집: {total}개")

    if total == 0:
        logger.warning("⚠️  수집된 제품 없음. 저장하지 않음.")
        return

    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    output = {
        "metadata": {
            "total": total,
            "target_per_keyword": target_per_keyword,
            "keywords": keywords,
            "created_at": datetime.now().isoformat(),
        },
        "products": results,
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    logger.info(f"💾 저장 완료: {OUTPUT_FILE}  ({OUTPUT_FILE.stat().st_size / 1024:.1f} KB)")


def main():
    parser = argparse.ArgumentParser(description="카테고리별 상품정보 수집기")
    parser.add_argument("--target", type=int, default=10, help="키워드당 목표 수집 수 (기본: 10)")
    parser.add_argument("--dry-run", action="store_true", help="API만 테스트 (Selenium 없이)")
    parser.add_argument("--keywords", nargs="+", help="수집할 키워드 (기본: 전체)")
    args = parser.parse_args()

    keywords = args.keywords if args.keywords else KEYWORDS
    collect(target_per_keyword=args.target, keywords=keywords, dry_run=args.dry_run)


if __name__ == "__main__":
    main()
