#!/usr/bin/env python3
"""
제품 정보 이미지 처리 (OCR + LLM 하이브리드)

naver_products_checklist.json 기반으로:
1. ID 매칭되는 이미지만 처리
2. EasyOCR로 텍스트 추출 (빠름)
3. LLM으로 오타 교정 + 구조화 (정확함)
4. JSON 업데이트

사용법:
    python scripts/process_product_images_hybrid.py
    python scripts/process_product_images_hybrid.py --dry-run  # 테스트 (5개만)
"""

import json
import time
import re
from pathlib import Path
from typing import List, Dict, Optional
import argparse
import requests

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

# Ollama 설정 (Docker 내부)
import os

# Docker gateway IP를 통해 호스트의 Ollama 접근
OLLAMA_URL = "http://172.17.0.1:11400"  # 호스트의 Ollama (shw_ollama:11400)
LLM_MODEL = "qwen2.5-coder:32b"  # 텍스트 전용 LLM

# OCR 엔진
ocr_reader = None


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


def llm_correct_and_structure(raw_text_blocks: List[str]) -> Dict:
    """LLM으로 OCR 결과 교정 + 구조화"""

    # OCR 결과를 줄바꿈으로 결합
    raw_text = "\n".join(raw_text_blocks)

    # LLM 프롬프트
    prompt = f"""당신은 화장품 제품 정보 파싱 전문가입니다.

아래는 EasyOCR로 추출한 화장품 제품 정보 페이지의 텍스트입니다.
OCR 오타를 교정하고, 제품 정보를 JSON 형식으로 구조화하세요.

OCR 결과:
---
{raw_text}
---

**오타 교정 규칙**:
- "축속함", "축춧함" → "촉촉함"
- "흘수력", "흩수력" → "흡수력"
- "켜어" → "케어"
- "안티에이장" → "안티에이징"
- "m11", "r11" → "ml"

**추출 규칙**:
1. OCR 결과에 **정확히 있는 정보만** 추출
2. 추측하지 마세요
3. 빈 필드는 빈 문자열("") 또는 빈 배열([])

**출력 형식** (JSON만):
{{
  "brand": "브랜드명",
  "manufacturer": "제조사명",
  "key_ingredients": ["성분1", "성분2"],
  "functions": ["미백", "주름개선"],
  "features": ["촉촉함", "흡수력"],
  "volume": "20ml",
  "product_type": "세럼",
  "skin_type": "모든피부",
  "usage_time": "아침저녁"
}}

**주의**: JSON만 출력하세요. 설명 없이 순수 JSON만 반환하세요."""

    try:
        # Ollama API 호출
        response = requests.post(
            f"{OLLAMA_URL}/api/generate",
            json={
                "model": LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": 0.1,
                    "num_predict": 500,
                }
            },
            timeout=60,
        )

        if response.status_code != 200:
            print(f"   ❌ LLM API 오류: {response.status_code}")
            return {}

        result = response.json()
        llm_output = result.get("response", "")

        # JSON 추출
        llm_output = llm_output.strip()

        # 코드 블록 제거
        if "```json" in llm_output:
            llm_output = llm_output.split("```json")[1].split("```")[0]
        elif "```" in llm_output:
            llm_output = llm_output.split("```")[1].split("```")[0]

        # JSON 파싱
        parsed = json.loads(llm_output.strip())
        return parsed

    except requests.exceptions.RequestException as e:
        print(f"   ❌ LLM API 연결 실패: {e}")
        return {}
    except json.JSONDecodeError as e:
        print(f"   ❌ LLM 응답 JSON 파싱 실패: {e}")
        print(f"      응답: {llm_output[:200]}...")
        return {}
    except Exception as e:
        print(f"   ❌ LLM 처리 실패: {e}")
        return {}


def process_single_image(image_path: Path, product_id: int) -> Dict:
    """단일 이미지 처리 (OCR + LLM)"""

    start_time = time.time()

    # Step 1: EasyOCR
    text_blocks = extract_text_blocks(image_path)

    if not text_blocks:
        return {
            "success": False,
            "product_id": product_id,
            "time": time.time() - start_time,
            "info": None,
        }

    ocr_time = time.time() - start_time

    # Step 2: LLM 교정
    llm_start = time.time()
    info = llm_correct_and_structure(text_blocks)
    llm_time = time.time() - llm_start

    if not info:
        return {
            "success": False,
            "product_id": product_id,
            "time": time.time() - start_time,
            "info": None,
        }

    total_time = time.time() - start_time

    return {
        "success": True,
        "product_id": product_id,
        "time": total_time,
        "ocr_time": ocr_time,
        "llm_time": llm_time,
        "info": info,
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
    parser = argparse.ArgumentParser(description="제품 이미지 OCR + LLM 하이브리드 처리")
    parser.add_argument("--dry-run", action="store_true", help="테스트 모드 (5개만 처리)")
    args = parser.parse_args()

    print("🔬 제품 정보 이미지 처리 시작 (OCR + LLM 하이브리드)")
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

        # OCR + LLM 처리
        result = process_single_image(img_path, product_id)

        if result["success"]:
            info = result["info"]

            # 체크리스트 업데이트
            product["collected"] = True
            product["ingredient_image_path"] = str(img_path)
            product["parsed_info"] = info

            print(f"   ✅ 성공 (OCR: {result['ocr_time']:.1f}s + LLM: {result['llm_time']:.1f}s = {result['time']:.1f}s)")
            print(f"      브랜드: {info.get('brand', 'N/A')}")
            print(f"      기능: {', '.join(info.get('functions', [])) if info.get('functions') else 'N/A'}")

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
    avg_ocr = sum(r["ocr_time"] for r in results if r["success"]) / max(success_count, 1)
    avg_llm = sum(r["llm_time"] for r in results if r["success"]) / max(success_count, 1)

    print(f"\n✅ 성공: {success_count}/{len(results)}개")
    print(f"❌ 실패: {fail_count}/{len(results)}개")
    print(f"⏱️  평균 처리 시간: {avg_time:.1f}s/장 (OCR: {avg_ocr:.1f}s + LLM: {avg_llm:.1f}s)")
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
