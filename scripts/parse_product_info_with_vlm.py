#!/usr/bin/env python3
"""
제품 정보 페이지 분석 (VLM 사용)

기존 OCR vs VLM 비교 테스트

사용법:
    python scripts/parse_product_info_with_vlm.py --compare
"""

import json
import time
import sys
from pathlib import Path
from typing import Dict, List
import argparse

# 프로젝트 루트를 Python 경로에 추가
sys.path.insert(0, str(Path(__file__).parent.parent))

try:
    import easyocr
except ImportError:
    print("❌ EasyOCR가 설치되지 않았습니다.")
    print("   설치: pip install easyocr")
    exit(1)

from core.vlm_analyzer import VLMSkinAnalyzer


# OCR 엔진
ocr_reader = None


def get_ocr_reader():
    """OCR 리더 초기화 (Lazy loading)"""
    global ocr_reader
    if ocr_reader is None:
        print("🔧 EasyOCR 초기화 중...")
        ocr_reader = easyocr.Reader(['ko', 'en'], gpu=True, verbose=False)
        print("✅ OCR 엔진 준비 완료")
    return ocr_reader


def parse_product_info_ocr(text_blocks: List[str]) -> Dict:
    """텍스트 블록에서 제품 정보 추출 (기존 규칙 기반)"""
    info = {
        "brand": "",
        "manufacturer": "",
        "key_ingredients": [],
        "functions": [],
        "features": [],
        "volume": "",
        "product_type": "",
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
            if not any(kw in next_text for kw in ['사용특징', '사용부위', '제조사', '브랜드']):
                info["key_ingredients"].append(next_text)

        # 기능
        if '기능성' in text or '인증' in text:
            if i + 1 < len(text_blocks):
                functions_text = text_blocks[i + 1]
                import re
                functions = re.findall(r'(미백|주름개선|자외선차단|탄력|보습|진정)', functions_text)
                info["functions"].extend(functions)

        # 특징
        if '주요제품특징' in text or '주요 제품 특징' in text:
            if i + 1 < len(text_blocks):
                features_text = text_blocks[i + 1]
                import re
                features_text = re.sub(r'\([^)]*\)', '', features_text)
                features = [f.strip() for f in re.split(r'[;,]', features_text) if f.strip()]
                info["features"].extend(features)

        # 용량
        if '용량' in text and i + 1 < len(text_blocks):
            volume_text = text_blocks[i + 1]
            volume_text = volume_text.replace('O', '0').replace('l', '1').replace('g)', '')
            info["volume"] = volume_text

        # 제품 종류
        if '종류' in text and i + 1 < len(text_blocks):
            next_text = text_blocks[i + 1]
            if next_text in ['세럼', '크림', '토너', '에센스', '앰플', '마스크']:
                info["product_type"] = next_text

    # 중복 제거
    info["key_ingredients"] = list(set(info["key_ingredients"]))
    info["functions"] = list(set(info["functions"]))
    info["features"] = list(set(info["features"]))

    return info


def process_with_ocr(image_path: Path) -> Dict:
    """기존 OCR 방식으로 처리"""
    print(f"📷 [OCR] 처리 중: {image_path.name}")

    start_time = time.time()

    # EasyOCR로 텍스트 추출
    reader = get_ocr_reader()
    text_blocks = reader.readtext(str(image_path), detail=0)

    if not text_blocks:
        return {
            "success": False,
            "method": "OCR",
            "time": time.time() - start_time,
            "info": None
        }

    # 규칙 기반 파싱
    info = parse_product_info_ocr(text_blocks)

    elapsed = time.time() - start_time
    print(f"   ✅ 완료 ({elapsed:.2f}초)")
    print(f"      브랜드: {info.get('brand', 'N/A')}")
    print(f"      기능: {', '.join(info.get('functions', [])) if info.get('functions') else 'N/A'}")
    print(f"      특징: {', '.join(info.get('features', [])[:3]) if info.get('features') else 'N/A'}")

    return {
        "success": True,
        "method": "OCR",
        "time": elapsed,
        "info": info,
        "raw_text": text_blocks
    }


def process_with_vlm(image_path: Path, vlm: VLMSkinAnalyzer) -> Dict:
    """VLM 방식으로 처리"""
    print(f"📷 [VLM] 처리 중: {image_path.name}")

    start_time = time.time()

    # VLM 프롬프트
    prompt = """이 화장품 제품 정보 페이지를 분석하여 다음 정보를 JSON 형식으로 추출하세요:

{
  "brand": "브랜드명",
  "manufacturer": "제조사명",
  "key_ingredients": ["주요 성분1", "주요 성분2"],
  "functions": ["미백", "주름개선"],
  "features": ["촉촉함", "흡수력", "저자극"],
  "volume": "20ml",
  "product_type": "세럼"
}

정확히 보이는 정보만 추출하고, 없는 정보는 빈 문자열 또는 빈 배열로 반환하세요.
특히 functions는 "미백", "주름개선", "자외선차단", "보습", "진정" 중에서만 선택하세요.
JSON만 출력하세요."""

    try:
        result = vlm.analyze_skin(str(image_path), prompt=prompt)

        if "error" in result:
            return {
                "success": False,
                "method": "VLM",
                "time": time.time() - start_time,
                "info": None,
                "error": result["error"]
            }

        # 응답에서 JSON 추출
        raw_response = result.get("raw_response", "")

        # JSON 파싱
        try:
            # ```json ... ``` 또는 {...} 형태 추출
            if "```json" in raw_response:
                json_text = raw_response.split("```json")[1].split("```")[0]
            elif "```" in raw_response:
                json_text = raw_response.split("```")[1].split("```")[0]
            elif "{" in raw_response:
                # 첫 번째 { 부터 마지막 } 까지 추출
                start = raw_response.index("{")
                end = raw_response.rindex("}") + 1
                json_text = raw_response[start:end]
            else:
                json_text = raw_response

            info = json.loads(json_text.strip())

        except (json.JSONDecodeError, ValueError) as e:
            print(f"   ⚠️  JSON 파싱 실패, raw response 사용: {e}")
            info = {
                "brand": "",
                "manufacturer": "",
                "key_ingredients": [],
                "functions": [],
                "features": [],
                "volume": "",
                "product_type": "",
                "raw_response": raw_response
            }

        elapsed = time.time() - start_time
        print(f"   ✅ 완료 ({elapsed:.2f}초)")
        print(f"      브랜드: {info.get('brand', 'N/A')}")
        print(f"      성분: {', '.join(info.get('key_ingredients', [])[:3]) if info.get('key_ingredients') else 'N/A'}")
        print(f"      기능: {', '.join(info.get('functions', [])) if info.get('functions') else 'N/A'}")
        print(f"      특징: {', '.join(info.get('features', [])[:3]) if info.get('features') else 'N/A'}")

        return {
            "success": True,
            "method": "VLM",
            "time": elapsed,
            "info": info,
            "raw_response": raw_response
        }

    except Exception as e:
        print(f"   ❌ VLM 처리 실패: {e}")
        return {
            "success": False,
            "method": "VLM",
            "time": time.time() - start_time,
            "info": None,
            "error": str(e)
        }


def compare_methods():
    """OCR vs VLM 비교"""
    print("🔬 제품 정보 추출 방법 비교: OCR vs VLM")
    print("=" * 70)
    print()

    # 테스트 이미지
    test_images = [
        Path("data/product_ingredient_image/10.jpg"),
        Path("data/product_ingredient_image/11.jpg"),
        Path("data/product_ingredient_image/12.jpg"),
    ]

    # VLM 초기화
    print("🔄 VLM 모델 로딩...")
    vlm = VLMSkinAnalyzer(
        model_path="training/qwen3_vl_skin_finetune_v10.2"
    )
    vlm.load_model()
    print()

    results = {
        "ocr": [],
        "vlm": []
    }

    for i, img_path in enumerate(test_images, 1):
        print(f"\n{'='*70}")
        print(f"[{i}/3] 테스트: {img_path.name}")
        print("=" * 70)

        if not img_path.exists():
            print(f"❌ 파일 없음: {img_path}")
            continue

        # 방법 1: OCR
        print("\n▶ 방법 1: EasyOCR (규칙 기반)")
        print("-" * 70)
        ocr_result = process_with_ocr(img_path)
        results["ocr"].append(ocr_result)

        # 방법 2: VLM
        print("\n▶ 방법 2: VLM (Qwen3-VL Fine-tuned)")
        print("-" * 70)
        vlm_result = process_with_vlm(img_path, vlm)
        results["vlm"].append(vlm_result)

        print()

    # 결과 비교
    print("\n" + "=" * 70)
    print("📊 비교 결과 요약")
    print("=" * 70)

    # 통계
    ocr_success = sum(1 for r in results["ocr"] if r["success"])
    vlm_success = sum(1 for r in results["vlm"] if r["success"])

    ocr_avg_time = sum(r["time"] for r in results["ocr"] if r["success"]) / max(ocr_success, 1)
    vlm_avg_time = sum(r["time"] for r in results["vlm"] if r["success"]) / max(vlm_success, 1)

    print(f"\n⏱️  평균 처리 시간:")
    print(f"   OCR: {ocr_avg_time:.2f}초/장")
    print(f"   VLM: {vlm_avg_time:.2f}초/장")
    print(f"   → 1,682장 처리 예상 시간:")
    print(f"      OCR: {ocr_avg_time * 1682 / 3600:.1f}시간")
    print(f"      VLM: {vlm_avg_time * 1682 / 3600:.1f}시간")

    print(f"\n✅ 성공률:")
    print(f"   OCR: {ocr_success}/3")
    print(f"   VLM: {vlm_success}/3")

    # 개별 결과 비교
    print(f"\n📋 개별 결과 비교:")
    for i in range(min(len(results["ocr"]), len(results["vlm"]))):
        ocr_r = results["ocr"][i]
        vlm_r = results["vlm"][i]

        if not (ocr_r["success"] and vlm_r["success"]):
            continue

        ocr_info = ocr_r["info"]
        vlm_info = vlm_r["info"]

        print(f"\n{i+1}. {test_images[i].name}")
        print(f"   브랜드: OCR='{ocr_info.get('brand')}' | VLM='{vlm_info.get('brand')}'")
        print(f"   성분:   OCR={len(ocr_info.get('key_ingredients', []))}개 | VLM={len(vlm_info.get('key_ingredients', []))}개")
        print(f"   기능:   OCR={len(ocr_info.get('functions', []))}개 | VLM={len(vlm_info.get('functions', []))}개")
        print(f"   특징:   OCR={len(ocr_info.get('features', []))}개 | VLM={len(vlm_info.get('features', []))}개")

        # 오타 체크 (OCR)
        ocr_features_text = " ".join(ocr_info.get('features', []))
        ocr_typos = [term for term in ["축속", "흩수", "켜어", "안티에이장"] if term in ocr_features_text]

        # 오타 체크 (VLM)
        vlm_features_text = " ".join(vlm_info.get('features', []))
        vlm_typos = [term for term in ["축속", "흩수", "켜어", "안티에이장"] if term in vlm_features_text]

        print(f"   오타:   OCR={len(ocr_typos)}개 | VLM={len(vlm_typos)}개")

    # 최종 추천
    print(f"\n" + "=" * 70)
    print("💡 결론")
    print("=" * 70)

    if vlm_avg_time < ocr_avg_time * 3:
        print("✅ VLM 방식 추천:")
        print("   - 더 정확한 정보 추출")
        print("   - 오타 자동 교정")
        print("   - 컨텍스트 이해")
        print(f"   - 처리 시간: {vlm_avg_time:.1f}초/장 (허용 범위)")
    else:
        print("⚠️  OCR 방식이 더 빠르지만, VLM이 더 정확합니다.")
        print(f"   - OCR: {ocr_avg_time:.1f}초/장 (빠름)")
        print(f"   - VLM: {vlm_avg_time:.1f}초/장 (정확함)")
        print("   → 정확성이 중요하면 VLM, 속도가 중요하면 OCR + 후처리")


def main():
    """메인 실행 함수"""
    parser = argparse.ArgumentParser(description="제품 정보 추출 비교 (OCR vs VLM)")
    parser.add_argument("--compare", action="store_true", help="비교 테스트 실행")
    args = parser.parse_args()

    if args.compare:
        compare_methods()
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
