#!/usr/bin/env python3
"""
제품 정보 페이지 OCR 결과 파싱

사용법:
    python scripts/parse_product_info_ocr.py --image data/product_ingredient_image/10.jpg
    python scripts/parse_product_info_ocr.py --folder data/product_ingredient_image/
    python scripts/parse_product_info_ocr.py --checklist data/naver_products_checklist.json

출력:
    data/parsed_product_info.json
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional
import argparse

try:
    import easyocr
except ImportError:
    print("❌ EasyOCR가 설치되지 않았습니다.")
    print("   설치: pip install easyocr")
    exit(1)


# 경로 설정
CHECKLIST_FILE = Path("data/naver_products_checklist.json")
IMAGE_DIR = Path("data/product_ingredient_image")
OUTPUT_FILE = Path("data/parsed_product_info.json")

# OCR 엔진
ocr_reader = None


def get_ocr_reader():
    """OCR 리더 초기화 (Lazy loading)"""
    global ocr_reader
    if ocr_reader is None:
        print("🔧 EasyOCR 초기화 중... (최초 1회, 10-20초 소요)")
        ocr_reader = easyocr.Reader(['ko', 'en'], gpu=True, verbose=False)
        print("✅ OCR 엔진 준비 완료")
    return ocr_reader


def extract_text_blocks(image_path: Path) -> List[str]:
    """이미지에서 텍스트 블록 추출"""
    if not image_path.exists():
        print(f"❌ 이미지 파일을 찾을 수 없습니다: {image_path}")
        return []

    reader = get_ocr_reader()

    try:
        # detail=0: 텍스트만 반환
        result = reader.readtext(str(image_path), detail=0)
        return result
    except Exception as e:
        print(f"❌ OCR 실패: {image_path.name} - {e}")
        return []


def parse_product_info(text_blocks: List[str]) -> Dict:
    """텍스트 블록에서 제품 정보 추출"""
    info = {
        "brand": "",
        "manufacturer": "",
        "key_ingredients": [],
        "functions": [],
        "features": [],
        "volume": "",
        "product_type": "",
        "skin_type": "",
        "usage_time": "",
        "awards": [],
    }

    # 키워드 매칭
    for i, text in enumerate(text_blocks):
        text_lower = text.lower()

        # 브랜드
        if '브랜드' in text and i + 1 < len(text_blocks):
            info["brand"] = text_blocks[i + 1]

        # 제조사
        if '제조사' in text and i + 1 < len(text_blocks):
            info["manufacturer"] = text_blocks[i + 1]

        # 주요 성분
        if '성분' in text and i + 1 < len(text_blocks):
            next_text = text_blocks[i + 1]
            # "사용특징" 등 다른 섹션이 아니면 성분으로 간주
            if not any(kw in next_text for kw in ['사용특징', '사용부위', '제조사', '브랜드']):
                info["key_ingredients"].append(next_text)

        # 기능 (미백, 주름개선 등)
        if '기능성' in text or '인증' in text:
            if i + 1 < len(text_blocks):
                functions_text = text_blocks[i + 1]
                # "미백도움 주름개선도움" 같은 형식 파싱
                functions = re.findall(r'(미백|주름개선|자외선차단|탄력|보습|진정)', functions_text)
                info["functions"].extend(functions)

        # 제품 특징
        if '주요제품특징' in text or '주요 제품 특징' in text:
            if i + 1 < len(text_blocks):
                features_text = text_blocks[i + 1]
                # 괄호 제거하고 세미콜론/쉼표로 분리
                features_text = re.sub(r'\([^)]*\)', '', features_text)
                features = [f.strip() for f in re.split(r'[;,]', features_text) if f.strip()]
                info["features"].extend(features)

        # 세부 제품 특징
        if '세부제품특징' in text or '세부 제품 특징' in text:
            if i + 1 < len(text_blocks):
                features_text = text_blocks[i + 1]
                features = [f.strip() for f in re.split(r'[,\s]+', features_text) if len(f.strip()) > 2]
                info["features"].extend(features)

        # 용량
        if '용량' in text and i + 1 < len(text_blocks):
            volume_text = text_blocks[i + 1]
            # "2Omllg)" -> "20ml" 같은 OCR 오류 보정
            volume_text = volume_text.replace('O', '0').replace('l', '1').replace('g)', '')
            info["volume"] = volume_text

        # 제품 종류
        if '종류' in text and i + 1 < len(text_blocks):
            next_text = text_blocks[i + 1]
            if next_text in ['세럼', '크림', '토너', '에센스', '앰플', '마스크']:
                info["product_type"] = next_text

        # 피부 타입
        if '피부타입' in text and i + 1 < len(text_blocks):
            info["skin_type"] = text_blocks[i + 1]

        # 사용 시간
        if '사용시간' in text and i + 1 < len(text_blocks):
            info["usage_time"] = text_blocks[i + 1]

        # 수상 내역
        if '부티어워드' in text or '어워드' in text:
            info["awards"].append(text)

    # 중복 제거
    info["key_ingredients"] = list(set(info["key_ingredients"]))
    info["functions"] = list(set(info["functions"]))
    info["features"] = list(set(info["features"]))
    info["awards"] = list(set(info["awards"]))

    return info


def process_single_image(image_path: Path, product_id: Optional[int] = None) -> Dict:
    """단일 이미지 처리"""
    print(f"📷 처리 중: {image_path.name}")

    # OCR 실행
    text_blocks = extract_text_blocks(image_path)

    if not text_blocks:
        print(f"   ⚠️  텍스트 추출 실패")
        return {
            "success": False,
            "product_id": product_id,
            "image_path": str(image_path),
            "info": None,
        }

    # 제품 정보 파싱
    info = parse_product_info(text_blocks)

    # 통계
    stats = {
        "total_text_blocks": len(text_blocks),
        "extracted_fields": sum([
            bool(info["brand"]),
            bool(info["manufacturer"]),
            len(info["key_ingredients"]) > 0,
            len(info["functions"]) > 0,
            len(info["features"]) > 0,
            bool(info["volume"]),
            bool(info["product_type"]),
        ])
    }

    print(f"   ✅ {stats['total_text_blocks']}개 텍스트 블록, {stats['extracted_fields']}개 필드 추출")

    if info["brand"]:
        print(f"      브랜드: {info['brand']}")
    if info["key_ingredients"]:
        print(f"      주요 성분: {', '.join(info['key_ingredients'][:3])}")
    if info["functions"]:
        print(f"      기능: {', '.join(info['functions'])}")

    return {
        "success": True,
        "product_id": product_id,
        "image_path": str(image_path),
        "info": info,
        "stats": stats,
        "raw_text": text_blocks,  # 디버깅용
    }


def process_folder(folder_path: Path) -> List[Dict]:
    """폴더 내 모든 이미지 처리"""
    print(f"📁 폴더 처리: {folder_path}")
    print()

    # 이미지 파일 찾기
    image_extensions = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    image_files = sorted([
        f for f in folder_path.iterdir()
        if f.is_file() and f.suffix.lower() in image_extensions
    ])

    if not image_files:
        print(f"❌ 이미지 파일이 없습니다: {folder_path}")
        return []

    print(f"📦 총 {len(image_files)}개 이미지 발견")
    print()

    results = []
    for i, image_file in enumerate(image_files, 1):
        print(f"[{i}/{len(image_files)}] ", end="")

        # 파일명에서 product_id 추출
        product_id = None
        match = re.search(r'(\d+)', image_file.stem)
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


def save_results(results: List[Dict], output_path: Path):
    """결과 저장"""
    # 성공한 결과만 저장
    successful_results = [r for r in results if r["success"]]

    output_data = {
        "metadata": {
            "total_processed": len(results),
            "successful": len(successful_results),
            "failed": len(results) - len(successful_results),
        },
        "products": successful_results,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print()
    print(f"💾 저장 완료: {output_path}")
    print(f"   파일 크기: {output_path.stat().st_size / 1024:.1f} KB")


def update_checklist(checklist_path: Path, results: List[Dict]):
    """체크리스트 JSON 업데이트"""
    print()
    print("💾 체크리스트 업데이트 중...")

    # 기존 체크리스트 로드
    with open(checklist_path, "r", encoding="utf-8") as f:
        checklist = json.load(f)

    # product_id → 결과 매핑
    result_by_id = {r["product_id"]: r for r in results if r["product_id"] and r["success"]}

    # 업데이트
    updated_count = 0
    for product in checklist["products"]:
        product_id = product["id"]

        if product_id in result_by_id:
            result = result_by_id[product_id]
            info = result["info"]

            # 제품 정보 업데이트
            product["collected"] = True
            product["ingredient_image_path"] = result["image_path"]

            # 파싱된 정보 추가
            product["parsed_info"] = {
                "brand": info["brand"],
                "manufacturer": info["manufacturer"],
                "key_ingredients": info["key_ingredients"],
                "functions": info["functions"],
                "features": info["features"],
                "volume": info["volume"],
                "product_type": info["product_type"],
                "skin_type": info["skin_type"],
                "usage_time": info["usage_time"],
                "awards": info["awards"],
            }

            updated_count += 1

    # 메타데이터 업데이트
    checklist["metadata"]["collected_count"] = sum(
        1 for p in checklist["products"] if p.get("collected", False)
    )

    # 저장
    with open(checklist_path, "w", encoding="utf-8") as f:
        json.dump(checklist, f, ensure_ascii=False, indent=2)

    print(f"✅ {updated_count}개 제품 업데이트 완료")
    print(f"   진행률: {checklist['metadata']['collected_count']}/{checklist['metadata']['total_products']} "
          f"({checklist['metadata']['collected_count']/checklist['metadata']['total_products']*100:.1f}%)")


def main():
    """메인 실행 함수"""
    parser = argparse.ArgumentParser(description="제품 정보 페이지 OCR 파싱")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--image", type=str, help="단일 이미지 파일 경로")
    group.add_argument("--folder", type=str, help="이미지 폴더 경로")
    group.add_argument("--checklist", action="store_true", help="체크리스트 기반 처리")

    args = parser.parse_args()

    print("🔬 제품 정보 OCR 파싱 시작")
    print()

    if args.image:
        # 단일 이미지
        image_path = Path(args.image)
        result = process_single_image(image_path)

        # 결과 출력
        print()
        print("=" * 60)
        print("📊 파싱 결과")
        print("=" * 60)

        if result["success"]:
            info = result["info"]
            print(f"\n브랜드: {info['brand']}")
            print(f"제조사: {info['manufacturer']}")
            print(f"주요 성분: {', '.join(info['key_ingredients']) if info['key_ingredients'] else '없음'}")
            print(f"기능: {', '.join(info['functions']) if info['functions'] else '없음'}")
            print(f"특징: {', '.join(info['features'][:3]) if info['features'] else '없음'}")
            if len(info['features']) > 3:
                print(f"      ... 외 {len(info['features'])-3}개")
            print(f"용량: {info['volume']}")
            print(f"제품 타입: {info['product_type']}")
        else:
            print("❌ 파싱 실패")

    elif args.folder:
        # 폴더 전체
        folder_path = Path(args.folder)
        results = process_folder(folder_path)

        # 결과 저장
        save_results(results, OUTPUT_FILE)

        # 체크리스트 업데이트
        if CHECKLIST_FILE.exists():
            update_checklist(CHECKLIST_FILE, results)

    elif args.checklist:
        # 체크리스트 기반
        print("📋 체크리스트 기반 처리는 --folder 옵션을 사용하세요")
        print(f"   예: python {__file__} --folder {IMAGE_DIR}")

    print()
    print("✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
