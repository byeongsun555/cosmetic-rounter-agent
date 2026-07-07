#!/usr/bin/env python3
"""
네이버 쇼핑 제품과 식약처 제품을 Fuzzy Matching으로 매칭

사용법:
    python scripts/match_products.py

입력:
    - data/naver_shopping/naver_products.json
    - data/mfds/mfds_products.json

출력:
    - data/matched/matched_products.json

필요 패키지:
    pip install rapidfuzz
"""

import json
from pathlib import Path
from typing import List, Dict, Tuple

from rapidfuzz import fuzz, process


# 입출력 경로
NAVER_FILE = Path("data/naver_shopping/naver_products.json")
MFDS_FILE = Path("data/mfds/mfds_products.json")
OUTPUT_DIR = Path("data/matched")
OUTPUT_FILE = OUTPUT_DIR / "matched_products.json"

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Fuzzy Matching 임계값
MATCH_THRESHOLD = 60  # 60점 이상만 매칭으로 간주


def load_json(file_path: Path) -> List[Dict]:
    """JSON 파일 로드"""
    if not file_path.exists():
        print(f"❌ 파일을 찾을 수 없습니다: {file_path}")
        return []

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"✅ {file_path.name}: {len(data)}개 로드")
    return data


def normalize_product_name(name: str) -> str:
    """제품명 정규화 (매칭 정확도 향상)

    - 공백 제거
    - 소문자 변환
    - 특수문자 제거
    """
    import re

    # 소문자 변환
    name = name.lower()
    # 공백 제거
    name = name.replace(" ", "")
    # 특수문자 제거 (한글, 영문, 숫자만 남김)
    name = re.sub(r"[^a-z0-9가-힣]", "", name)
    return name


def find_best_match(
    naver_product: Dict,
    mfds_products: List[Dict],
    mfds_names: List[str],
) -> Tuple[Dict | None, int]:
    """네이버 제품에 대한 최적의 식약처 제품 찾기

    Returns:
        (매칭된 식약처 제품, 유사도 점수) 또는 (None, 0)
    """
    naver_name = normalize_product_name(naver_product["title"])

    # RapidFuzz를 사용한 Fuzzy Matching
    result = process.extractOne(
        naver_name,
        mfds_names,
        scorer=fuzz.token_sort_ratio,  # 단어 순서 무시
    )

    if result and result[1] >= MATCH_THRESHOLD:
        # result: (매칭된 이름, 점수, 인덱스)
        matched_name, score, idx = result
        return mfds_products[idx], score

    return None, 0


def match_products(
    naver_products: List[Dict],
    mfds_products: List[Dict],
) -> List[Dict]:
    """네이버 제품과 식약처 제품 매칭"""
    print()
    print("🔗 제품 매칭 시작...")
    print(f"   임계값: {MATCH_THRESHOLD}점 이상")
    print()

    # 식약처 제품명 정규화
    mfds_names = [normalize_product_name(p["product_name"]) for p in mfds_products]

    matched_products = []
    match_stats = {
        "total": len(naver_products),
        "matched": 0,
        "unmatched": 0,
        "scores": [],
    }

    for i, naver_product in enumerate(naver_products, 1):
        # 진행 상황 표시 (100개마다)
        if i % 100 == 0 or i == len(naver_products):
            print(f"   진행: {i}/{len(naver_products)} ({i*100//len(naver_products)}%)")

        # 매칭 시도
        mfds_match, score = find_best_match(naver_product, mfds_products, mfds_names)

        if mfds_match:
            # 매칭 성공
            matched = {
                # 네이버 데이터
                "product_name": naver_product["title"],
                "brand": naver_product.get("brand", ""),
                "price": int(naver_product.get("lprice", 0)),
                "image": naver_product.get("image", ""),
                "link": naver_product.get("link", ""),
                "category": naver_product.get("category2", naver_product.get("category1", "")),
                # 식약처 데이터
                "company": mfds_match.get("company", ""),
                "ingredients": mfds_match.get("ingredients", []),
                "effect": mfds_match.get("effect", ""),
                "mfds_category": mfds_match.get("category", ""),
                # 매칭 정보
                "match_score": score,
                "mfds_product_name": mfds_match["product_name"],
            }
            matched_products.append(matched)
            match_stats["matched"] += 1
            match_stats["scores"].append(score)
        else:
            # 매칭 실패
            match_stats["unmatched"] += 1

    print()
    print("✅ 매칭 완료")
    return matched_products, match_stats


def save_matched_products(products: List[Dict]):
    """매칭된 제품 저장"""
    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)

    print(f"💾 저장 완료: {OUTPUT_FILE}")
    print(f"   파일 크기: {OUTPUT_FILE.stat().st_size / 1024:.1f} KB")


def print_match_stats(stats: Dict, products: List[Dict]):
    """매칭 통계 출력"""
    print()
    print("=" * 60)
    print("📊 매칭 결과 통계")
    print("=" * 60)

    # 기본 통계
    total = stats["total"]
    matched = stats["matched"]
    unmatched = stats["unmatched"]
    match_rate = matched / total * 100 if total > 0 else 0

    print(f"📦 전체 제품: {total}개")
    print(f"✅ 매칭 성공: {matched}개 ({match_rate:.1f}%)")
    print(f"❌ 매칭 실패: {unmatched}개 ({100-match_rate:.1f}%)")

    # 매칭 점수 분포
    scores = stats["scores"]
    if scores:
        avg_score = sum(scores) / len(scores)
        print(f"\n🎯 매칭 점수:")
        print(f"   평균: {avg_score:.1f}점")
        print(f"   최소: {min(scores)}점")
        print(f"   최대: {max(scores)}점")

        # 점수 구간별 분포
        ranges = [
            (70, 79, "보통"),
            (80, 89, "좋음"),
            (90, 100, "우수"),
        ]
        print(f"\n   점수 분포:")
        for low, high, label in ranges:
            count = sum(1 for s in scores if low <= s <= high)
            if count > 0:
                print(f"   {low}-{high}점 ({label}): {count}개 ({count/len(scores)*100:.1f}%)")

    # 성분 통계
    ingredient_counts = [len(p["ingredients"]) for p in products if p["ingredients"]]
    if ingredient_counts:
        avg_ing = sum(ingredient_counts) / len(ingredient_counts)
        print(f"\n🧪 성분 정보:")
        print(f"   평균 성분 수: {avg_ing:.1f}개")
        print(f"   성분 있는 제품: {len(ingredient_counts)}개 ({len(ingredient_counts)/len(products)*100:.1f}%)")

    # 예시 출력
    print(f"\n📝 매칭 예시 (상위 5개):")
    for i, product in enumerate(products[:5], 1):
        print(f"\n   {i}. {product['product_name']}")
        print(f"      ↓ (매칭 점수: {product['match_score']}점)")
        print(f"      {product['mfds_product_name']}")
        print(f"      성분 수: {len(product['ingredients'])}개")
        if product["ingredients"]:
            print(f"      주요 성분: {', '.join(product['ingredients'][:3])}...")


def main():
    """메인 실행 함수"""
    print("🔗 네이버 쇼핑 ↔ 식약처 제품 매칭")
    print()

    # 데이터 로드
    naver_products = load_json(NAVER_FILE)
    mfds_products = load_json(MFDS_FILE)

    if not naver_products:
        print("❌ 네이버 쇼핑 데이터가 없습니다.")
        print("   실행: python scripts/collect_naver_shopping.py")
        return

    if not mfds_products:
        print("❌ 식약처 데이터가 없습니다.")
        print("   실행: python scripts/parse_mfds_excel.py")
        return

    # 매칭
    matched_products, match_stats = match_products(naver_products, mfds_products)

    if not matched_products:
        print("❌ 매칭된 제품이 없습니다.")
        print(f"   임계값({MATCH_THRESHOLD}점)을 낮춰보세요.")
        return

    # 저장
    save_matched_products(matched_products)

    # 통계
    print_match_stats(match_stats, matched_products)

    print()
    print("✅ 모든 작업 완료!")
    print(f"   다음 단계: python scripts/convert_to_graph_rag.py")


if __name__ == "__main__":
    main()
