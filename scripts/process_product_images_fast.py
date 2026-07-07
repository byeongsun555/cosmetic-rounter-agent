#!/usr/bin/env python3
"""
제품 정보 이미지 처리 (OCR + 규칙 기반 후처리)

빠르고 안정적인 처리:
1. EasyOCR로 텍스트 추출
2. 규칙 기반 오타 교정
3. 키워드 매칭으로 구조화
4. JSON 업데이트

사용법:
    python scripts/process_product_images_fast.py
    python scripts/process_product_images_fast.py --dry-run  # 테스트 (5개만)
"""

import json
import time
import re
from pathlib import Path
from typing import List, Dict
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
OUTPUT_FILE = Path("data/naver_products_with_parsed_info.json")

# OCR 엔진
ocr_reader = None

# 오타 교정 사전
TYPO_CORRECTIONS = {
    # 촉촉함 변형
    "축속함": "촉촉함",
    "축춧함": "촉촉함",
    "촉촉힘": "촉촉함",

    # 흡수력 변형
    "흘수력": "흡수력",
    "흩수력": "흡수력",
    "음수력": "흡수력",

    # 케어 변형
    "켜어": "케어",
    "키어": "케어",

    # 안티에이징
    "안티에이장": "안티에이징",
    "엔티에이장": "안티에이징",

    # 용량
    "m11": "ml",
    "r11": "ml",
    "m1": "ml",
    "mI": "ml",
    "mi": "ml",
}


def get_ocr_reader():
    """OCR 리더 초기화"""
    global ocr_reader
    if ocr_reader is None:
        print("🔧 EasyOCR 초기화 중...")
        ocr_reader = easyocr.Reader(['ko', 'en'], gpu=True, verbose=False)
        print("✅ OCR 엔진 준비 완료")
    return ocr_reader


def extract_text_blocks(image_path: Path) -> List[str]:
    """이미지에서 텍스트 블록 추출"""
    reader = get_ocr_reader()
    try:
        result = reader.readtext(str(image_path), detail=0)
        return result
    except Exception as e:
        print(f"   ❌ OCR 실패: {e}")
        return []


def correct_typos(text: str) -> str:
    """오타 교정"""
    for typo, correct in TYPO_CORRECTIONS.items():
        text = text.replace(typo, correct)
    return text


def parse_product_info(text_blocks: List[str]) -> Dict:
    """텍스트 블록에서 제품 정보 추출 + 오타 교정"""

    # 오타 교정
    text_blocks = [correct_typos(text) for text in text_blocks]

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
        # 브랜드
        if '브랜드' in text and i + 1 < len(text_blocks):
            info["brand"] = text_blocks[i + 1]

        # 제조사
        if '제조사' in text or '제조' in text:
            if i + 1 < len(text_blocks):
                next_text = text_blocks[i + 1]
                if not any(kw in next_text for kw in ['브랜드', '성분', '기능']):
                    info["manufacturer"] = next_text

        # 주요 성분
        if '성분' in text and '전성분' not in text:
            if i + 1 < len(text_blocks):
                next_text = text_blocks[i + 1]
                if not any(kw in next_text for kw in ['사용특징', '사용부위', '제조사', '브랜드', '기능']):
                    # 여러 성분이 하나의 블록에 있을 수 있음
                    ingredients = re.split(r'[,;、]', next_text)
                    for ing in ingredients:
                        ing = ing.strip()
                        if ing and len(ing) > 1 and len(ing) < 50:
                            info["key_ingredients"].append(ing)

        # 기능성
        if '기능성' in text or '인증' in text or '효능' in text:
            if i + 1 < len(text_blocks):
                functions_text = text_blocks[i + 1]
                # 알려진 기능 키워드 찾기
                functions = re.findall(
                    r'(미백|주름개선|자외선차단|탄력|보습|진정|미백도움|주름개선도움)',
                    functions_text
                )
                # "도움" 제거
                functions = [f.replace('도움', '') for f in functions]
                info["functions"].extend(functions)

        # 주요 제품 특징
        if '주요제품특징' in text or '주요 제품 특징' in text or '제품특징' in text:
            if i + 1 < len(text_blocks):
                features_text = text_blocks[i + 1]
                # 괄호 제거
                features_text = re.sub(r'\([^)]*\)', '', features_text)
                # 세미콜론, 쉼표로 분리
                features = [f.strip() for f in re.split(r'[;,、]', features_text) if f.strip()]
                info["features"].extend(features)

        # 세부 제품 특징
        if '세부제품특징' in text or '세부 제품 특징' in text:
            if i + 1 < len(text_blocks):
                features_text = text_blocks[i + 1]
                features = [f.strip() for f in re.split(r'[,\s]+', features_text) if len(f.strip()) > 2]
                info["features"].extend(features)

        # 용량
        if '용량' in text:
            if i + 1 < len(text_blocks):
                volume_text = text_blocks[i + 1]
                # 숫자 + ml 패턴 찾기
                volume_match = re.search(r'(\d+)\s*(ml|mI|mi|m1)', volume_text, re.IGNORECASE)
                if volume_match:
                    info["volume"] = volume_match.group(1) + "ml"
                else:
                    info["volume"] = volume_text

        # 제품 종류
        if '종류' in text or '타입' in text:
            if i + 1 < len(text_blocks):
                next_text = text_blocks[i + 1]
                product_types = ['세럼', '크림', '토너', '에센스', '앰플', '마스크', '로션']
                for ptype in product_types:
                    if ptype in next_text:
                        info["product_type"] = ptype
                        break

        # 피부 타입
        if '피부타입' in text or '피부 타입' in text:
            if i + 1 < len(text_blocks):
                info["skin_type"] = text_blocks[i + 1]

        # 사용 시간
        if '사용시간' in text or '사용 시간' in text:
            if i + 1 < len(text_blocks):
                info["usage_time"] = text_blocks[i + 1]

        # 수상 내역
        if '부티어워드' in text or '어워드' in text or '수상' in text:
            info["awards"].append(text)

    # 중복 제거 및 정리
    info["key_ingredients"] = list(dict.fromkeys(info["key_ingredients"]))  # 순서 유지 중복 제거
    info["functions"] = list(dict.fromkeys(info["functions"]))
    info["features"] = list(dict.fromkeys(info["features"]))
    info["awards"] = list(dict.fromkeys(info["awards"]))

    return info


def process_single_image(image_path: Path, product_id: int) -> Dict:
    """단일 이미지 처리"""

    start_time = time.time()

    # OCR
    text_blocks = extract_text_blocks(image_path)

    if not text_blocks:
        return {
            "success": False,
            "product_id": product_id,
            "time": time.time() - start_time,
            "info": None,
        }

    # 파싱 + 오타 교정
    info = parse_product_info(text_blocks)

    elapsed = time.time() - start_time

    return {
        "success": True,
        "product_id": product_id,
        "time": elapsed,
        "info": info,
        "raw_text_count": len(text_blocks),
    }


def load_checklist() -> Dict:
    """체크리스트 로드"""
    with open(CHECKLIST_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_checklist(checklist: Dict):
    """체크리스트 저장"""
    with open(CHECKLIST_FILE, "w", encoding="utf-8") as f:
        json.dump(checklist, f, ensure_ascii=False, indent=2)


def save_results(results: List[Dict], output_path: Path):
    """결과 별도 저장"""
    output_data = {
        "metadata": {
            "total_processed": len(results),
            "successful": sum(1 for r in results if r["success"]),
            "failed": sum(1 for r in results if not r["success"]),
            "processed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        },
        "products": [r for r in results if r["success"]],
    }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n💾 결과 저장: {output_path}")


def main():
    """메인 실행"""
    parser = argparse.ArgumentParser(description="제품 이미지 OCR + 규칙 기반 처리")
    parser.add_argument("--dry-run", action="store_true", help="테스트 모드 (5개만 처리)")
    args = parser.parse_args()

    print("🔬 제품 정보 이미지 처리 시작 (OCR + 규칙 기반)")
    print("=" * 70)

    # 1. 체크리스트 로드
    print("\n📋 체크리스트 로딩...")
    checklist = load_checklist()
    total_products = checklist["metadata"]["total_products"]
    print(f"   총 제품 수: {total_products}")

    # 2. 이미지 파일 찾기
    print(f"\n📁 이미지 폴더 스캔: {IMAGE_DIR}")
    image_files = sorted(
        [f for f in IMAGE_DIR.glob("*.jpg")],
        key=lambda x: int(x.stem)
    )
    print(f"   발견된 이미지: {len(image_files)}개")

    # 3. ID 매칭
    print(f"\n🔗 제품 ID 매칭...")
    product_by_id = {p["id"]: p for p in checklist["products"]}

    matched = []
    for img_file in image_files:
        try:
            product_id = int(img_file.stem)
            if product_id in product_by_id:
                matched.append((product_id, img_file))
        except ValueError:
            continue

    print(f"   매칭된 제품: {len(matched)}개")

    if args.dry_run:
        matched = matched[:5]
        print(f"   🧪 테스트 모드: {len(matched)}개만 처리")

    # 4. 처리
    print(f"\n⚙️  처리 시작...")
    print()

    results = []
    start_time = time.time()

    for i, (product_id, img_path) in enumerate(matched, 1):
        product = product_by_id[product_id]

        print(f"[{i}/{len(matched)}] ID {product_id}: {product['product_name'][:40]}...")

        # OCR + 파싱
        result = process_single_image(img_path, product_id)

        if result["success"]:
            info = result["info"]

            # 체크리스트 업데이트
            product["collected"] = True
            product["ingredient_image_path"] = str(img_path)
            product["parsed_info"] = info

            print(f"   ✅ 성공 ({result['time']:.1f}s, {result['raw_text_count']}개 텍스트 블록)")
            print(f"      브랜드: {info.get('brand', 'N/A')}")
            print(f"      성분: {len(info.get('key_ingredients', []))}개")
            print(f"      기능: {', '.join(info.get('functions', [])) if info.get('functions') else 'N/A'}")
            print(f"      특징: {len(info.get('features', []))}개")

        else:
            print(f"   ❌ 실패 ({result['time']:.1f}s)")

        results.append(result)
        print()

    elapsed = time.time() - start_time

    # 5. 통계
    print("=" * 70)
    print("📊 처리 결과")
    print("=" * 70)

    success_count = sum(1 for r in results if r["success"])
    fail_count = len(results) - success_count

    avg_time = sum(r["time"] for r in results if r["success"]) / max(success_count, 1)

    print(f"\n✅ 성공: {success_count}/{len(results)}개")
    print(f"❌ 실패: {fail_count}/{len(results)}개")
    print(f"⏱️  평균 처리 시간: {avg_time:.1f}s/장")
    print(f"⏱️  총 소요 시간: {elapsed / 60:.1f}분")

    if not args.dry_run and len(matched) < len(image_files):
        remaining = len(image_files) - len(matched)
        estimated = remaining * avg_time / 60
        print(f"\n📈 전체 {len(image_files)}개 처리 예상 시간: {estimated:.1f}분")

    # 6. 저장
    if success_count > 0:
        print(f"\n💾 저장 중...")

        # 체크리스트 업데이트
        checklist["metadata"]["collected_count"] = sum(
            1 for p in checklist["products"] if p.get("collected", False)
        )
        save_checklist(checklist)
        print(f"   ✅ 체크리스트 업데이트: {CHECKLIST_FILE}")
        print(f"      수집된 제품: {checklist['metadata']['collected_count']}/{total_products}")

        # 결과 별도 저장
        save_results(results, OUTPUT_FILE)

    print(f"\n✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
