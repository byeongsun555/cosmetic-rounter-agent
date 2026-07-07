#!/usr/bin/env python3
"""
식약처 기능성화장품 API 데이터 수집 (효능 정보)

사용법:
    python scripts/collect_mfds_api.py

환경변수:
    MFDS_API_KEY: 식약처 API 키 (.env 파일)
"""

import json
import os
import time
from pathlib import Path
from typing import List, Dict

import requests
from dotenv import load_dotenv

# .env 파일 로드
load_dotenv()

# API 설정
MFDS_API_KEY = os.getenv("MFDS_API_KEY")
if not MFDS_API_KEY:
    raise ValueError("MFDS_API_KEY 환경변수가 설정되지 않았습니다. .env 파일을 확인하세요.")
API_URL = "https://apis.data.go.kr/1471000/FtnltCosmRptPrdlstInfoService/getRptPrdlstInq"

# 출력 디렉토리
OUTPUT_DIR = Path("data/mfds")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def fetch_products(page_no: int = 1, num_of_rows: int = 100) -> Dict:
    """식약처 API로 기능성화장품 검색"""
    params = {
        "serviceKey": MFDS_API_KEY,
        "pageNo": page_no,
        "numOfRows": num_of_rows,
        "type": "json",
    }

    try:
        response = requests.get(API_URL, params=params, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"❌ API 요청 실패 (페이지 {page_no}): {e}")
        return {}


def parse_effects(item: Dict) -> List[str]:
    """효능 플래그를 효능명으로 변환"""
    effects = []

    # EFFECT_YN1, EFFECT_YN2, EFFECT_YN3
    if item.get("EFFECT_YN1") == "Y":
        effects.append("미백")
    if item.get("EFFECT_YN2") == "Y":
        effects.append("주름개선")
    if item.get("EFFECT_YN3") == "Y":
        effects.append("자외선차단")

    return effects


def collect_all_products(max_products: int = 10000) -> List[Dict]:
    """기능성화장품 데이터 수집 (효능 정보 포함)"""
    all_products = []
    page_no = 1
    num_of_rows = 100

    print(f"🏥 식약처 기능성화장품 API 데이터 수집 시작")
    print(f"   최대 수집: {max_products}개")
    print()

    while len(all_products) < max_products:
        print(f"[페이지 {page_no}] 수집 중...", end=" ")

        result = fetch_products(page_no, num_of_rows)

        # 응답 확인
        header = result.get("header", {})
        if header.get("resultCode") != "00":
            print(f"❌ 실패: {header.get('resultMsg')}")
            break

        body = result.get("body", {})
        items = body.get("items", [])

        if not items:
            print("✅ 마지막 페이지 도달")
            break

        # 데이터 파싱
        for item in items:
            # 제품명 필수
            product_name = item.get("ITEM_NAME")
            if not product_name:
                continue

            # 효능 파싱
            effects = parse_effects(item)

            # 효능이 있는 제품만 수집
            if not effects:
                continue

            product = {
                "product_name": product_name.strip(),
                "company": item.get("ENTP_NAME", "").strip(),
                "effects": effects,
                "report_date": item.get("REPORT_DATE", ""),
                "cosmetic_target": item.get("COSMETIC_TARGET_FLAG_NAME", ""),
                "source": "MFDS_API",
            }

            all_products.append(product)

        print(f"✅ {len(items)}개 (효능 있음: {len([p for p in all_products if p])}개)")

        # 목표 달성 확인
        if len(all_products) >= max_products:
            print(f"\n✅ 목표 달성: {len(all_products)}개")
            break

        # 다음 페이지
        page_no += 1
        time.sleep(0.1)  # Rate limiting

    print()
    print(f"✅ 수집 완료: 총 {len(all_products)}개 제품 (효능 정보 포함)")
    return all_products


def save_products(products: List[Dict], filename: str = "mfds_products.json"):
    """제품 데이터를 JSON 파일로 저장"""
    output_path = OUTPUT_DIR / filename

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print(f"💾 저장 완료: {output_path}")
    print(f"   파일 크기: {output_path.stat().st_size / 1024:.1f} KB")


def analyze_products(products: List[Dict]):
    """제품 데이터 통계 분석"""
    print()
    print("=" * 60)
    print("📊 식약처 데이터 분석")
    print("=" * 60)

    # 효능별 집계
    effect_counts = {}
    for product in products:
        for effect in product.get("effects", []):
            effect_counts[effect] = effect_counts.get(effect, 0) + 1

    print(f"\n🎯 효능별 제품 수:")
    for effect, count in sorted(effect_counts.items(), key=lambda x: x[1], reverse=True):
        print(f"   {effect}: {count}개")

    # 업체별 집계
    companies = {}
    for product in products:
        company = product.get("company", "기타")
        if company:
            companies[company] = companies.get(company, 0) + 1

    print(f"\n🏢 업체 TOP 10:")
    for i, (company, count) in enumerate(sorted(companies.items(), key=lambda x: x[1], reverse=True)[:10], 1):
        print(f"   {i:2d}. {company}: {count}개")


def main():
    """메인 실행 함수"""
    print("🏥 식약처 기능성화장품 API 데이터 수집")
    print()

    # 데이터 수집
    products = collect_all_products(max_products=10000)

    if not products:
        print("❌ 수집된 제품이 없습니다.")
        return

    # 저장
    save_products(products)

    # 분석
    analyze_products(products)

    print()
    print("✅ 모든 작업 완료!")
    print(f"   다음 단계: python3 scripts/match_products.py")


if __name__ == "__main__":
    main()
