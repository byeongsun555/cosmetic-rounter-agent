#!/usr/bin/env python3
"""
이미지에서 성분 정보 추출 (OCR)

사용법:
    # 단일 이미지 처리
    python scripts/extract_ingredients_ocr.py --image data/ingredient_images/product_1.jpg

    # 폴더 전체 처리
    python scripts/extract_ingredients_ocr.py --folder data/ingredient_images/

    # 체크리스트 기반 처리 (권장)
    python scripts/extract_ingredients_ocr.py --checklist data/naver_products_checklist.json

필요 패키지:
    pip install paddleocr paddlepaddle opencv-python
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional
import argparse

try:
    from paddleocr import PaddleOCR
except ImportError:
    print("❌ PaddleOCR가 설치되지 않았습니다.")
    print("   설치: pip install paddleocr paddlepaddle opencv-python")
    exit(1)


# 경로 설정
CHECKLIST_FILE = Path("data/naver_products_checklist.json")
IMAGE_DIR = Path("data/ingredient_images")
IMAGE_DIR.mkdir(parents=True, exist_ok=True)

# OCR 엔진 초기화 (한글 + 영어)
ocr_engine = None


def get_ocr_engine():
    """OCR 엔진 초기화 (Lazy loading)"""
    global ocr_engine
    if ocr_engine is None:
        print("🔧 PaddleOCR 초기화 중... (최초 1회, 10-20초 소요)")
        # 최신 PaddleOCR 버전은 파라미터가 변경됨 - 기본 설정 사용
        ocr_engine = PaddleOCR(lang='korean')
        print("✅ OCR 엔진 준비 완료")
    return ocr_engine


def extract_text_from_image(image_path: Path) -> str:
    """이미지에서 전체 텍스트 추출"""
    if not image_path.exists():
        print(f"❌ 이미지 파일을 찾을 수 없습니다: {image_path}")
        return ""

    ocr = get_ocr_engine()

    try:
        # OCR 실행 (최신 PaddleOCR API)
        result = ocr.predict(str(image_path))

        if not result or not result[0]:
            return ""

        # 텍스트 추출 (confidence score 무시)
        lines = []
        for line in result[0]:
            text = line[1][0]  # (bbox, (text, confidence))
            lines.append(text)

        full_text = " ".join(lines)
        return full_text

    except Exception as e:
        print(f"❌ OCR 실패: {image_path.name} - {e}")
        return ""


def parse_ingredients(text: str) -> List[str]:
    """OCR 텍스트에서 성분 리스트 추출

    성분표 패턴:
    - "전성분:" 또는 "성분:" 키워드 뒤의 텍스트
    - 콤마(,) 또는 세미콜론(;)으로 구분
    - 괄호 안 내용 제거 (농도, 영문명 등)
    """
    # 1. "전성분:" 또는 "성분:" 키워드 찾기
    patterns = [
        r"전성분\s*[:：]\s*(.+)",
        r"성분\s*[:：]\s*(.+)",
        r"주요\s*성분\s*[:：]\s*(.+)",
        r"Ingredients\s*[:：]\s*(.+)",
    ]

    ingredient_text = ""
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            ingredient_text = match.group(1)
            break

    # 키워드가 없으면 전체 텍스트 사용
    if not ingredient_text:
        ingredient_text = text

    # 2. 불필요한 부분 제거
    # 괄호 안 내용 제거 (예: "정제수(90%)", "Glycerin(보습제)")
    ingredient_text = re.sub(r'\([^)]*\)', '', ingredient_text)
    ingredient_text = re.sub(r'\[[^\]]*\]', '', ingredient_text)

    # 3. 구분자로 분리 (콤마, 세미콜론, 줄바꿈)
    ingredients = re.split(r'[,;、\n]+', ingredient_text)

    # 4. 정리
    cleaned = []
    for ing in ingredients:
        ing = ing.strip()

        # 빈 문자열 제거
        if not ing:
            continue

        # 너무 짧거나 긴 텍스트 제거 (노이즈)
        if len(ing) < 2 or len(ing) > 100:
            continue

        # 숫자만 있는 경우 제거
        if ing.isdigit():
            continue

        cleaned.append(ing)

    return cleaned


def process_single_image(
    image_path: Path,
    product_id: Optional[int] = None,
) -> Dict:
    """단일 이미지 처리"""
    print(f"📷 처리 중: {image_path.name}")

    # OCR 실행
    text = extract_text_from_image(image_path)

    if not text:
        print(f"   ⚠️  텍스트 추출 실패")
        return {
            "success": False,
            "product_id": product_id,
            "image_path": str(image_path),
            "ingredients": [],
            "raw_text": "",
        }

    # 성분 파싱
    ingredients = parse_ingredients(text)

    print(f"   ✅ {len(ingredients)}개 성분 추출")
    if ingredients:
        print(f"      예시: {', '.join(ingredients[:3])}...")

    return {
        "success": True,
        "product_id": product_id,
        "image_path": str(image_path),
        "ingredients": ingredients,
        "raw_text": text,
    }


def process_folder(folder_path: Path) -> List[Dict]:
    """폴더 내 모든 이미지 처리"""
    print(f"📁 폴더 처리: {folder_path}")
    print()

    # 이미지 파일 찾기
    image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_files = [
        f for f in folder_path.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ]

    if not image_files:
        print(f"❌ 이미지 파일이 없습니다: {folder_path}")
        return []

    print(f"📦 총 {len(image_files)}개 이미지 발견")
    print()

    results = []
    for i, image_file in enumerate(image_files, 1):
        print(f"[{i}/{len(image_files)}] ", end="")

        # 파일명에서 product_id 추출 (예: "product_1.jpg" → 1)
        product_id = None
        match = re.search(r'product[_-]?(\d+)', image_file.stem, re.IGNORECASE)
        if match:
            product_id = int(match.group(1))

        result = process_single_image(image_file, product_id)
        results.append(result)
        print()

    # 통계
    success_count = sum(1 for r in results if r["success"])
    print("=" * 60)
    print(f"✅ 처리 완료: {success_count}/{len(results)}개 성공")

    return results


def update_checklist(checklist_path: Path, results: List[Dict]):
    """체크리스트 JSON 업데이트"""
    print()
    print("💾 체크리스트 업데이트 중...")

    # 기존 체크리스트 로드
    with open(checklist_path, "r", encoding="utf-8") as f:
        checklist = json.load(f)

    # product_id → 결과 매핑
    result_by_id = {r["product_id"]: r for r in results if r["product_id"]}

    # 업데이트
    updated_count = 0
    for product in checklist["products"]:
        product_id = product["id"]

        if product_id in result_by_id:
            result = result_by_id[product_id]

            if result["success"] and result["ingredients"]:
                product["collected"] = True
                product["ingredients"] = result["ingredients"]
                product["ingredient_image_path"] = result["image_path"]
                updated_count += 1

    # 메타데이터 업데이트
    checklist["metadata"]["collected_count"] = sum(
        1 for p in checklist["products"] if p["collected"]
    )

    # 저장
    with open(checklist_path, "w", encoding="utf-8") as f:
        json.dump(checklist, f, ensure_ascii=False, indent=2)

    print(f"✅ {updated_count}개 제품 업데이트 완료")
    print(f"   진행률: {checklist['metadata']['collected_count']}/{checklist['metadata']['total_products']} "
          f"({checklist['metadata']['collected_count']/checklist['metadata']['total_products']*100:.1f}%)")


def process_checklist(checklist_path: Path):
    """체크리스트 기반 처리 (이미지 경로가 체크리스트에 있는 경우)"""
    print(f"📋 체크리스트 처리: {checklist_path}")
    print()

    # 체크리스트 로드
    with open(checklist_path, "r", encoding="utf-8") as f:
        checklist = json.load(f)

    # 이미 수집된 제품 제외
    pending_products = [
        p for p in checklist["products"]
        if not p["collected"] and p.get("ingredient_image_path")
    ]

    if not pending_products:
        print("❌ 처리할 제품이 없습니다.")
        print("   ingredient_image_path가 설정된 제품이 없습니다.")
        return

    print(f"📦 처리 대상: {len(pending_products)}개 제품")
    print()

    results = []
    for i, product in enumerate(pending_products, 1):
        print(f"[{i}/{len(pending_products)}] ", end="")

        image_path = Path(product["ingredient_image_path"])
        result = process_single_image(image_path, product["id"])
        results.append(result)
        print()

    # 체크리스트 업데이트
    update_checklist(checklist_path, results)


def main():
    """메인 실행 함수"""
    parser = argparse.ArgumentParser(description="이미지에서 성분 추출 (OCR)")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--image", type=str, help="단일 이미지 파일 경로")
    group.add_argument("--folder", type=str, help="이미지 폴더 경로")
    group.add_argument("--checklist", type=str, help="체크리스트 JSON 파일 경로")

    args = parser.parse_args()

    print("🔬 성분 추출 OCR 시작")
    print()

    if args.image:
        # 단일 이미지
        image_path = Path(args.image)
        result = process_single_image(image_path)

        # 결과 출력
        print()
        print("=" * 60)
        print("📊 추출 결과")
        print("=" * 60)
        print(f"이미지: {result['image_path']}")
        print(f"성공: {result['success']}")
        print(f"성분 수: {len(result['ingredients'])}개")
        print()
        print("성분 리스트:")
        for i, ing in enumerate(result['ingredients'], 1):
            print(f"  {i:2d}. {ing}")

    elif args.folder:
        # 폴더 전체
        folder_path = Path(args.folder)
        results = process_folder(folder_path)

        # 체크리스트 업데이트 여부 확인
        if CHECKLIST_FILE.exists():
            update_checklist(CHECKLIST_FILE, results)

    elif args.checklist:
        # 체크리스트 기반
        checklist_path = Path(args.checklist)
        process_checklist(checklist_path)

    print()
    print("✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
