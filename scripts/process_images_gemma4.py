#!/usr/bin/env python3
"""
Gemma 4 (Ollama)로 성분 이미지 → 구조화 데이터 추출

사용법:
    python scripts/process_images_gemma4.py
    python scripts/process_images_gemma4.py --dry-run   # 처음 3개만 테스트
    python scripts/process_images_gemma4.py --input data/collection_targets.json
"""

import argparse
import base64
import json
import logging
import re
import time
from datetime import datetime
from pathlib import Path

import requests

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11113/api/generate"
MODEL = "gemma4:26b"

DEFAULT_INPUT = Path("data/naver_products_checklist.json")
DEFAULT_OUTPUT = Path("data/naver_products_checklist.json")  # 덮어쓰기

PROMPT = """이 이미지는 화장품 상품 페이지의 상품정보제공고시 표 또는 성분 이미지입니다.
다음 정보를 추출해서 반드시 아래 JSON 형식으로만 응답하세요. 다른 설명 없이 JSON만 출력하세요.

{
  "key_ingredients": ["성분1", "성분2", ...],
  "skin_type": "지성 또는 건성 또는 복합성 또는 민감성 또는 모든피부 등",
  "features": ["특징1", "특징2", ...],
  "product_type": "세럼/크림/토너 등 제품 유형",
  "volume": "용량 (예: 30ml)"
}

- key_ingredients: 전성분 목록에서 주요 성분 최대 10개 (한국어 성분명)
- skin_type: 이미지에서 확인되는 추천 피부 타입
- features: 제품 특징이나 효능 (최대 5개)
- 정보가 없으면 빈 배열 [] 또는 빈 문자열 "" 사용"""


def call_gemma4(image_path: Path, timeout: int = 60) -> dict | None:
    """Gemma 4로 이미지 분석"""
    try:
        img_b64 = base64.b64encode(image_path.read_bytes()).decode()
        payload = {
            "model": MODEL,
            "prompt": PROMPT,
            "images": [img_b64],
            "stream": False,
        }
        resp = requests.post(OLLAMA_URL, json=payload, timeout=timeout)
        resp.raise_for_status()
        raw = resp.json().get("response", "")
        return _parse_json(raw)
    except requests.exceptions.Timeout:
        logger.warning(f"   ⏱️  타임아웃: {image_path.name}")
        return None
    except Exception as e:
        logger.warning(f"   ❌ 오류: {e}")
        return None


def _parse_json(text: str) -> dict | None:
    """응답 텍스트에서 JSON 추출"""
    # ```json ... ``` 블록 제거
    text = re.sub(r"```(?:json)?", "", text).strip().strip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # 부분 JSON 추출 시도
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except Exception:
                pass
    return None


def process(input_file: Path, output_file: Path, dry_run: bool):
    """전체 배치 처리"""
    data = json.loads(input_file.read_text(encoding="utf-8"))
    products = data["products"]

    # 이미지 있는 것 전체 처리 (기존 parsed_info 덮어쓰기)
    targets = [
        p for p in products
        if p.get("ingredient_image_path")
        and Path(p["ingredient_image_path"]).exists()
    ]

    if dry_run:
        targets = targets[:3]
        logger.info(f"[Dry-run] 처음 {len(targets)}개만 처리")

    logger.info(f"처리 대상: {len(targets)}개 / 전체 {len(products)}개")
    logger.info("=" * 60)

    success, failed = 0, 0

    for i, product in enumerate(targets, 1):
        img_path = Path(product["ingredient_image_path"])
        logger.info(f"[{i}/{len(targets)}] {product['product_name'][:45]}...")
        logger.info(f"   이미지: {img_path.name}")

        result = call_gemma4(img_path)

        if result:
            product["parsed_info"] = result
            product["collected"] = True
            success += 1
            logger.info(f"   ✅ 성분: {result.get('key_ingredients', [])[:3]}")
            logger.info(f"   피부타입: {result.get('skin_type', '미확인')}")
        else:
            failed += 1
            logger.warning(f"   ❌ 추출 실패")

        # Ollama 과부하 방지
        time.sleep(0.5)

    logger.info("\n" + "=" * 60)
    logger.info(f"완료: 성공 {success}개 / 실패 {failed}개")

    if not dry_run:
        data["metadata"]["gemma4_processed_at"] = datetime.now().isoformat()
        data["metadata"]["gemma4_success"] = success
        output_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info(f"💾 저장 완료: {output_file}")
    else:
        logger.info("(dry-run: 저장하지 않음)")


def main():
    parser = argparse.ArgumentParser(description="Gemma 4로 성분 이미지 처리")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    process(args.input, args.output, args.dry_run)


if __name__ == "__main__":
    main()
