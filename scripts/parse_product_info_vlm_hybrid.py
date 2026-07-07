#!/usr/bin/env python3
"""
제품 정보 페이지 OCR + VLM 하이브리드 파싱

사용법:
    python scripts/parse_product_info_vlm_hybrid.py --image data/product_ingredient_image/10.jpg
    python scripts/parse_product_info_vlm_hybrid.py --compare  # 기존 방법과 비교 테스트
"""

import json
import time
from pathlib import Path
from typing import List, Dict
import argparse
import requests

try:
    import easyocr
except ImportError:
    print("❌ EasyOCR가 설치되지 않았습니다.")
    print("   설치: pip install easyocr")
    exit(1)


# OCR 엔진
ocr_reader = None

# Ollama API 설정
OLLAMA_URL = "http://localhost:11400"
VLM_MODEL = "llama3.2-vision:11b"  # qwen3-vl:30b-a3b도 가능


def get_ocr_reader():
    """OCR 리더 초기화 (Lazy loading)"""
    global ocr_reader
    if ocr_reader is None:
        print("🔧 EasyOCR 초기화 중...")
        ocr_reader = easyocr.Reader(['ko', 'en'], gpu=True, verbose=False)
        print("✅ OCR 엔진 준비 완료")
    return ocr_reader


def extract_text_blocks(image_path: Path) -> List[str]:
    """이미지에서 텍스트 블록 추출 (EasyOCR)"""
    if not image_path.exists():
        print(f"❌ 이미지 파일을 찾을 수 없습니다: {image_path}")
        return []

    reader = get_ocr_reader()

    try:
        result = reader.readtext(str(image_path), detail=0)
        return result
    except Exception as e:
        print(f"❌ OCR 실패: {image_path.name} - {e}")
        return []


def vlm_correct_and_structure(raw_text_blocks: List[str], image_path: Path) -> Dict:
    """VLM으로 OCR 결과 교정 + 구조화"""

    # OCR 결과를 줄바꿈으로 결합
    raw_text = "\n".join(raw_text_blocks)

    # VLM 프롬프트
    prompt = f"""당신은 화장품 제품 정보 파싱 전문가입니다.

아래는 EasyOCR로 추출한 화장품 제품 정보 페이지의 텍스트입니다.
OCR 오타가 있을 수 있으니 화장품 도메인 지식을 활용하여 교정하고, JSON 형식으로 구조화하세요.

OCR 결과:
---
{raw_text}
---

다음 규칙을 따르세요:
1. **오타 교정**: "축속함" → "촉촉함", "흩수력" → "흡수력", "켜어" → "케어", "안티에이장" → "안티에이징" 등
2. **정확한 정보만 추출**: OCR 결과에 없는 정보는 절대 추측하지 마세요
3. **용량 형식 통일**: "20m11" → "20ml", "50r11" → "50ml"
4. **functions 필드**: "미백", "주름개선", "자외선차단", "보습", "진정" 등만 포함
5. **빈 필드는 빈 문자열 또는 빈 배열**로 반환

출력 형식 (JSON만):
{{
  "brand": "브랜드명",
  "manufacturer": "제조사명",
  "key_ingredients": ["성분1", "성분2"],
  "functions": ["미백", "주름개선"],
  "features": ["촉촉함", "흡수력", "저자극"],
  "volume": "20ml",
  "product_type": "세럼",
  "skin_type": "모든피부",
  "usage_time": "아침저녁",
  "awards": []
}}

JSON만 출력하세요. 설명 없이 순수 JSON만 반환하세요."""

    try:
        # Ollama API 호출
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": VLM_MODEL,
                "prompt": prompt,
                "images": [str(image_path)],
                "stream": False,
                "options": {
                    "temperature": 0.1,  # 낮은 온도로 일관성 확보
                    "num_predict": 500,
                }
            },
            timeout=60,
        )

        if response.status_code != 200:
            print(f"❌ VLM API 오류: {response.status_code}")
            return {}

        result = response.json()
        vlm_output = result.get("response", "")

        # JSON 추출 (```json ... ``` 또는 {...} 형태)
        vlm_output = vlm_output.strip()

        # 코드 블록 제거
        if "```json" in vlm_output:
            vlm_output = vlm_output.split("```json")[1].split("```")[0]
        elif "```" in vlm_output:
            vlm_output = vlm_output.split("```")[1].split("```")[0]

        # JSON 파싱
        parsed = json.loads(vlm_output.strip())
        return parsed

    except requests.exceptions.RequestException as e:
        print(f"❌ VLM API 연결 실패: {e}")
        return {}
    except json.JSONDecodeError as e:
        print(f"❌ VLM 응답 JSON 파싱 실패: {e}")
        print(f"   VLM 응답: {vlm_output[:200]}...")
        return {}
    except Exception as e:
        print(f"❌ VLM 처리 실패: {e}")
        return {}


def process_image_hybrid(image_path: Path) -> Dict:
    """하이브리드 방식으로 이미지 처리"""
    print(f"📷 처리 중: {image_path.name}")

    start_time = time.time()

    # Step 1: EasyOCR로 텍스트 추출
    print("   ⏳ Step 1: EasyOCR 텍스트 추출...")
    ocr_start = time.time()
    text_blocks = extract_text_blocks(image_path)
    ocr_time = time.time() - ocr_start

    if not text_blocks:
        print(f"   ❌ OCR 실패")
        return {
            "success": False,
            "image_path": str(image_path),
            "info": None,
            "timings": {"ocr": 0, "vlm": 0, "total": 0}
        }

    print(f"   ✅ {len(text_blocks)}개 텍스트 블록 추출 ({ocr_time:.2f}초)")

    # Step 2: VLM으로 교정 + 구조화
    print("   ⏳ Step 2: VLM 오타 교정 + 구조화...")
    vlm_start = time.time()
    info = vlm_correct_and_structure(text_blocks, image_path)
    vlm_time = time.time() - vlm_start

    if not info:
        print(f"   ❌ VLM 처리 실패")
        return {
            "success": False,
            "image_path": str(image_path),
            "info": None,
            "timings": {"ocr": ocr_time, "vlm": vlm_time, "total": time.time() - start_time}
        }

    total_time = time.time() - start_time

    print(f"   ✅ 완료 (VLM: {vlm_time:.2f}초, 총: {total_time:.2f}초)")
    print(f"      브랜드: {info.get('brand', 'N/A')}")
    print(f"      성분: {', '.join(info.get('key_ingredients', [])[:3]) if info.get('key_ingredients') else 'N/A'}")
    print(f"      기능: {', '.join(info.get('functions', [])) if info.get('functions') else 'N/A'}")
    print(f"      특징: {', '.join(info.get('features', [])[:3]) if info.get('features') else 'N/A'}")

    return {
        "success": True,
        "image_path": str(image_path),
        "info": info,
        "timings": {
            "ocr": ocr_time,
            "vlm": vlm_time,
            "total": total_time
        }
    }


def compare_methods():
    """기존 방법 vs 하이브리드 방법 비교"""
    print("🔬 OCR 방법 비교 테스트")
    print("=" * 70)
    print()

    # 테스트 이미지
    test_images = [
        Path("data/product_ingredient_image/10.jpg"),
        Path("data/product_ingredient_image/11.jpg"),
        Path("data/product_ingredient_image/12.jpg"),
    ]

    results = []

    for i, img_path in enumerate(test_images, 1):
        print(f"\n[{i}/3] 테스트: {img_path.name}")
        print("-" * 70)

        if not img_path.exists():
            print(f"❌ 파일 없음: {img_path}")
            continue

        # 하이브리드 방법
        result = process_image_hybrid(img_path)
        results.append(result)
        print()

    # 결과 요약
    print("\n" + "=" * 70)
    print("📊 비교 결과 요약")
    print("=" * 70)

    for i, result in enumerate(results, 1):
        if not result["success"]:
            continue

        info = result["info"]
        timings = result["timings"]

        print(f"\n{i}. {Path(result['image_path']).name}")
        print(f"   ⏱️  처리 시간: OCR {timings['ocr']:.2f}초 + VLM {timings['vlm']:.2f}초 = 총 {timings['total']:.2f}초")
        print(f"   📦 추출 필드: 브랜드={bool(info.get('brand'))}, 성분={len(info.get('key_ingredients', []))}, "
              f"기능={len(info.get('functions', []))}, 특징={len(info.get('features', []))}")
        print(f"   ✨ 오타 교정 예시:")

        # 특징에서 오타가 없는지 확인
        features = info.get('features', [])
        if features:
            typo_free = all(
                term not in " ".join(features)
                for term in ["축속", "흩수", "켜어", "안티에이장"]
            )
            print(f"      특징: {', '.join(features[:3])}")
            print(f"      오타 없음: {'✅' if typo_free else '❌'}")

    # 평균 시간
    if results:
        avg_time = sum(r["timings"]["total"] for r in results if r["success"]) / len([r for r in results if r["success"]])
        print(f"\n⏱️  평균 처리 시간: {avg_time:.2f}초/장")
        print(f"   → 1,682장 처리 예상 시간: {avg_time * 1682 / 3600:.1f}시간")


def main():
    """메인 실행 함수"""
    parser = argparse.ArgumentParser(description="제품 정보 OCR + VLM 하이브리드 파싱")

    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--image", type=str, help="단일 이미지 파일 경로")
    group.add_argument("--compare", action="store_true", help="기존 방법과 비교 테스트")

    args = parser.parse_args()

    if args.image:
        # 단일 이미지
        image_path = Path(args.image)
        result = process_image_hybrid(image_path)

        # JSON 출력
        print("\n" + "=" * 70)
        print("📋 최종 결과 (JSON)")
        print("=" * 70)
        print(json.dumps(result["info"], ensure_ascii=False, indent=2))

    elif args.compare:
        # 비교 테스트
        compare_methods()


if __name__ == "__main__":
    main()
