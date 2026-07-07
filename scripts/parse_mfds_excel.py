#!/usr/bin/env python3
"""
식약처 화장품 안전정보 Excel 데이터 파싱

사용법:
    1. https://www.nifds.go.kr/cosmetic/ 에서 데이터 다운로드
    2. data/mfds/ 디렉토리에 Excel 파일 저장
    3. python scripts/parse_mfds_excel.py

필요 패키지:
    pip install openpyxl pandas
"""

import json
from pathlib import Path
from typing import List, Dict

import pandas as pd


# 입출력 디렉토리
INPUT_DIR = Path("data/mfds")
OUTPUT_DIR = Path("data/mfds")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def find_excel_files() -> List[Path]:
    """data/mfds/ 디렉토리에서 Excel 파일 찾기"""
    excel_files = list(INPUT_DIR.glob("*.xlsx")) + list(INPUT_DIR.glob("*.xls"))
    return excel_files


def parse_excel(file_path: Path) -> pd.DataFrame:
    """Excel 파일 파싱"""
    print(f"📂 파일 읽는 중: {file_path.name}")

    try:
        # Excel 읽기 (첫 번째 시트)
        df = pd.read_excel(file_path, sheet_name=0)
        print(f"   ✅ {len(df)}개 행 로드")
        return df
    except Exception as e:
        print(f"   ❌ 파일 읽기 실패: {e}")
        return pd.DataFrame()


def extract_ingredients(ingredients_str: str) -> List[str]:
    """성분 문자열에서 개별 성분 추출

    예시:
        "정제수, 글리세린, 나이아신아마이드, ..." → ["정제수", "글리세린", "나이아신아마이드", ...]
    """
    if pd.isna(ingredients_str) or not ingredients_str:
        return []

    # 쉼표로 분리
    ingredients = [ing.strip() for ing in str(ingredients_str).split(",")]
    # 빈 문자열 제거
    ingredients = [ing for ing in ingredients if ing]
    return ingredients


def clean_product_data(df: pd.DataFrame) -> List[Dict]:
    """제품 데이터 정제 및 구조화"""
    products = []

    # 컬럼명 확인 (파일마다 다를 수 있음)
    print(f"\n📋 Excel 컬럼: {list(df.columns)}")

    # 일반적인 컬럼명 매핑 (실제 파일에 맞게 조정 필요)
    column_mapping = {
        "제품명": ["제품명", "품목명", "제품", "Product Name"],
        "업체명": ["업체명", "제조업체", "회사명", "Company"],
        "성분": ["전성분", "성분", "원료", "Ingredients"],
        "효능효과": ["효능효과", "효능", "기능", "Effect"],
        "제품유형": ["제품유형", "유형", "카테고리", "Category"],
    }

    def find_column(aliases: List[str]) -> str:
        """별칭 리스트에서 실제 컬럼명 찾기"""
        for alias in aliases:
            for col in df.columns:
                if alias in str(col):
                    return col
        return None

    # 실제 컬럼명 찾기
    name_col = find_column(column_mapping["제품명"])
    company_col = find_column(column_mapping["업체명"])
    ingredients_col = find_column(column_mapping["성분"])
    effect_col = find_column(column_mapping["효능효과"])
    category_col = find_column(column_mapping["제품유형"])

    print(f"\n🔍 매핑된 컬럼:")
    print(f"   제품명: {name_col}")
    print(f"   업체명: {company_col}")
    print(f"   성분: {ingredients_col}")
    print(f"   효능효과: {effect_col}")
    print(f"   제품유형: {category_col}")

    if not name_col:
        print("\n❌ 오류: '제품명' 컬럼을 찾을 수 없습니다.")
        print("   Excel 파일의 컬럼명을 확인하세요.")
        return []

    # 데이터 추출
    for idx, row in df.iterrows():
        product_name = row.get(name_col) if name_col else None
        if pd.isna(product_name) or not product_name:
            continue

        # 성분 추출
        ingredients_str = row.get(ingredients_col) if ingredients_col else ""
        ingredients = extract_ingredients(ingredients_str)

        product = {
            "product_name": str(product_name).strip(),
            "company": str(row.get(company_col, "")).strip() if company_col else "",
            "ingredients": ingredients,
            "effect": str(row.get(effect_col, "")).strip() if effect_col else "",
            "category": str(row.get(category_col, "")).strip() if category_col else "",
            "source": "MFDS",
        }

        products.append(product)

    print(f"\n✅ {len(products)}개 제품 추출")
    return products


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

    # 성분 수 분석
    ingredient_counts = [len(p["ingredients"]) for p in products if p["ingredients"]]
    if ingredient_counts:
        print(f"🧪 성분 수: 평균 {sum(ingredient_counts) // len(ingredient_counts)}개")
        print(f"   최소 {min(ingredient_counts)}개 ~ 최대 {max(ingredient_counts)}개")

    # 성분 빈도 분석
    all_ingredients = {}
    for product in products:
        for ing in product["ingredients"]:
            all_ingredients[ing] = all_ingredients.get(ing, 0) + 1

    print(f"\n📦 총 {len(all_ingredients)}개 고유 성분")
    print(f"\n🔝 가장 많이 사용되는 성분 TOP 10:")
    for i, (ing, count) in enumerate(sorted(all_ingredients.items(), key=lambda x: x[1], reverse=True)[:10], 1):
        print(f"   {i:2d}. {ing}: {count}회")

    # 카테고리 분석
    categories = {}
    for product in products:
        cat = product.get("category", "기타")
        if cat:
            categories[cat] = categories.get(cat, 0) + 1

    if categories:
        print(f"\n📁 제품 유형 TOP 10:")
        for i, (cat, count) in enumerate(sorted(categories.items(), key=lambda x: x[1], reverse=True)[:10], 1):
            print(f"   {i:2d}. {cat}: {count}개")


def main():
    """메인 실행 함수"""
    print("🏥 식약처 화장품 데이터 파싱 시작")
    print()

    # Excel 파일 찾기
    excel_files = find_excel_files()

    if not excel_files:
        print("❌ Excel 파일을 찾을 수 없습니다.")
        print(f"   경로: {INPUT_DIR.absolute()}")
        print()
        print("📖 데이터 다운로드:")
        print("   1. https://www.nifds.go.kr/cosmetic/ 접속")
        print("   2. '화장품 안전정보' 또는 '기능성화장품' 메뉴")
        print("   3. Excel 다운로드")
        print(f"   4. {INPUT_DIR}/ 디렉토리에 저장")
        return

    print(f"📁 {len(excel_files)}개 Excel 파일 발견:")
    for f in excel_files:
        print(f"   - {f.name}")
    print()

    # 모든 Excel 파일 파싱
    all_products = []
    for file_path in excel_files:
        df = parse_excel(file_path)
        if not df.empty:
            products = clean_product_data(df)
            all_products.extend(products)

    if not all_products:
        print("❌ 파싱된 제품이 없습니다.")
        return

    # 저장
    save_products(all_products)

    # 분석
    analyze_products(all_products)

    print()
    print("✅ 모든 작업 완료!")
    print(f"   다음 단계: python scripts/match_products.py")


if __name__ == "__main__":
    main()
