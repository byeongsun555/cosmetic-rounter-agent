#!/usr/bin/env python3
"""
new-cature/ + 1111-cature/ 이미지 Gemma 4 처리 후 통합 JSON 생성

- new-cature/  : collection_targets.json ID 기반 캡처 (64개)
- 1111-cature/ : 제품명 기반 캡처 (9개), 1111/ 에 제품 이미지 존재
결과: data/all_processed_products.json (checklist 124 + new 64 + 1111 9)
"""

import base64
import json
import logging
import re
import time
from pathlib import Path

import requests

logging.basicConfig(level=logging.INFO, format="%(message)s")
logger = logging.getLogger(__name__)

OLLAMA_URL = "http://localhost:11113/api/generate"
MODEL = "gemma4:26b"

DATA_DIR = Path("data")
NEW_CATURE_DIR = DATA_DIR / "new-cature"
CATURE_1111_DIR = DATA_DIR / "1111-cature"
IMG_1111_DIR = DATA_DIR / "1111"
COLLECTION_TARGETS = DATA_DIR / "collection_targets.json"
CHECKLIST = DATA_DIR / "naver_products_checklist.json"
OUTPUT = DATA_DIR / "all_processed_products.json"

PROMPT = """이 이미지는 화장품 상품 페이지의 상품정보제공고시 표 또는 성분 이미지입니다.
다음 정보를 추출해서 반드시 아래 JSON 형식으로만 응답하세요. 다른 설명 없이 JSON만 출력하세요.

{
  "key_ingredients": ["성분1", "성분2"],
  "skin_type": "지성 또는 건성 또는 복합성 또는 민감성 또는 모든피부 등",
  "features": ["특징1", "특징2"],
  "product_type": "세럼/크림/토너 등 제품 유형",
  "volume": "용량 (예: 30ml)"
}
- key_ingredients: 전성분 목록에서 주요 성분 최대 10개 (한국어 성분명)
- skin_type: 이미지에서 확인되는 추천 피부 타입
- features: 제품 특징이나 효능 (최대 5개)
- 정보가 없으면 빈 배열 [] 또는 빈 문자열 "" 사용"""


def call_gemma4(image_path: Path, timeout: int = 90) -> dict | None:
    try:
        img_b64 = base64.b64encode(image_path.read_bytes()).decode()
        payload = {"model": MODEL, "prompt": PROMPT, "images": [img_b64], "stream": False}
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
    text = re.sub(r"```(?:json)?", "", text).strip().strip("`").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group())
            except Exception:
                pass
    return None


def process_new_cature() -> list[dict]:
    """new-cature/ 처리: collection_targets.json ID 기반"""
    logger.info("\n=== [1/2] new-cature/ 처리 (collection_targets.json 매칭) ===")

    with open(COLLECTION_TARGETS, encoding="utf-8") as f:
        ct_data = json.load(f)
    id_map = {p["id"]: p for p in ct_data["products"]}

    cap_files = {
        int(f.stem): f
        for f in NEW_CATURE_DIR.iterdir()
        if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    }

    results = []
    success, failed = 0, 0

    for i, (pid, cap_path) in enumerate(sorted(cap_files.items()), 1):
        product = id_map.get(pid)
        if not product:
            logger.warning(f"  [{i}] ID {pid}: collection_targets에 없음, 건너뜀")
            failed += 1
            continue

        logger.info(f"  [{i}/{len(cap_files)}] {product['product_name'][:40]}...")

        parsed = call_gemma4(cap_path)
        if parsed:
            entry = dict(product)
            entry["ingredient_image_path"] = str(cap_path)
            entry["parsed_info"] = parsed
            entry["collected"] = True
            entry["source"] = "collection_targets"
            results.append(entry)
            success += 1
            logger.info(f"    ✅ {parsed.get('key_ingredients', [])[:3]}")
        else:
            failed += 1
            logger.warning(f"    ❌ 추출 실패")

        time.sleep(0.3)

    logger.info(f"  → 성공 {success} / 실패 {failed}")
    return results


def process_1111_cature() -> list[dict]:
    """1111-cature/ 처리: 제품명 기반 신규 제품"""
    logger.info("\n=== [2/2] 1111-cature/ 처리 (제품명 기반 신규 제품) ===")

    cap_files = sorted(
        [f for f in CATURE_1111_DIR.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")]
    )
    img_files = {
        f.stem: f
        for f in IMG_1111_DIR.iterdir()
        if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
    }

    # 기존 최대 ID 파악 (충돌 방지)
    with open(COLLECTION_TARGETS, encoding="utf-8") as f:
        ct_data = json.load(f)
    max_id = max(p["id"] for p in ct_data["products"])

    results = []
    success, failed = 0, 0

    for i, cap_path in enumerate(cap_files, 1):
        product_name = cap_path.stem
        logger.info(f"  [{i}/{len(cap_files)}] {product_name[:45]}...")

        parsed = call_gemma4(cap_path)
        if parsed:
            new_id = max_id + i
            product_img = img_files.get(product_name)
            entry = {
                "id": new_id,
                "product_name": product_name,
                "brand": "",
                "price": 0,
                "image_url": str(product_img) if product_img else "",
                "product_link": "",
                "category": _guess_category(parsed.get("product_type", "")),
                "keyword": parsed.get("product_type", ""),
                "collected": True,
                "source": "1111_manual",
                "ingredient_image_path": str(cap_path),
                "parsed_info": parsed,
            }
            results.append(entry)
            success += 1
            logger.info(f"    ✅ {parsed.get('key_ingredients', [])[:3]}")
        else:
            failed += 1
            logger.warning(f"    ❌ 추출 실패")

        time.sleep(0.3)

    logger.info(f"  → 성공 {success} / 실패 {failed}")
    return results


def _guess_category(product_type: str) -> str:
    pt = product_type.lower()
    if any(k in pt for k in ["선크림", "spf", "선블록"]):
        return "선케어"
    if any(k in pt for k in ["클렌징", "폼", "오일"]):
        return "클렌징"
    if any(k in pt for k in ["마스크", "팩", "시트"]):
        return "마스크/팩"
    if any(k in pt for k in ["아이크림", "아이세럼"]):
        return "아이케어"
    return "스킨케어"


def merge_and_save(new_products: list[dict], cature_1111_products: list[dict]):
    """checklist(124) + new(64) + 1111(9) 통합"""
    logger.info("\n=== 통합 JSON 생성 ===")

    with open(CHECKLIST, encoding="utf-8") as f:
        ck_data = json.load(f)
    checklist_products = [
        {**p, "source": "checklist"} for p in ck_data["products"]
        if p.get("collected") and p.get("parsed_info")
    ]
    logger.info(f"  checklist (Gemma4 처리완료): {len(checklist_products)}개")
    logger.info(f"  new-cature 신규: {len(new_products)}개")
    logger.info(f"  1111-cature 신규: {len(cature_1111_products)}개")

    all_products = checklist_products + new_products + cature_1111_products
    logger.info(f"  → 총합: {len(all_products)}개")

    output = {
        "metadata": {
            "total": len(all_products),
            "sources": {
                "checklist": len(checklist_products),
                "collection_targets_new": len(new_products),
                "1111_manual": len(cature_1111_products),
            },
            "created_at": __import__("datetime").datetime.now().isoformat(),
        },
        "products": all_products,
    }

    OUTPUT.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info(f"  💾 저장: {OUTPUT}")
    return all_products


def main():
    new_products = process_new_cature()
    cature_1111_products = process_1111_cature()
    merge_and_save(new_products, cature_1111_products)
    logger.info("\n✅ 완료! 다음 단계: python scripts/integrate_to_graph_rag.py --input data/all_processed_products.json --output data/graph_rag_unified_cleaned.json --clean-start")


if __name__ == "__main__":
    main()
