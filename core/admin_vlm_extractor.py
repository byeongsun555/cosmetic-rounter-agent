"""
Admin VLM 추출 서비스

복수 이미지(제품 앞면, 성분표, 웹사이트 캡쳐)에서
제품 정보를 추출하여 구조화된 데이터로 반환합니다.
"""

import json
import re
import logging

logger = logging.getLogger(__name__)

ADMIN_EXTRACTION_PROMPT = """\
You are analyzing cosmetic product images for database ingestion.
Extract as much information as possible from the image.

Extract the following fields:
1. **Product Name:** (exact product name as shown)
2. **Brand:** (brand name)
3. **Category:** (one of: 세럼, 크림, 토너, 앰플, 클렌저, 에센스, 마스크팩, 자외선차단제, 로션, 미스트, 기타)
4. **Ingredients:** (comma-separated list of ALL visible ingredients)
5. **Description:** (brief product description if visible)

If any field is not visible in the image, write "UNKNOWN".
Output in the exact format above with ** markers.
"""

CONSOLIDATION_PROMPT = """\
You are consolidating information from multiple images of the same cosmetic product.
Images may include: product front, ingredient label, website screenshot.

VLM outputs from each image:

{vlm_outputs}

Consolidate into a single JSON object:
- product_name: string (best name found)
- brand: string
- category: string (one of: 세럼, 크림, 토너, 앰플, 클렌저, 에센스, 마스크팩, 자외선차단제, 로션, 미스트, 기타)
- ingredients: list of strings (merged, deduplicated)
- description: string

Rules:
- Prefer ingredient label for ingredients, product front for name/brand
- Remove duplicates
- If category unclear, use "기타"

Respond with ONLY a JSON object, no markdown code blocks.
"""


def extract_product_from_images(
    image_paths: list[str],
    vlm_getter,
    model_path: str,
    gpu_lock,
    llm=None,
) -> dict:
    """
    1~N장 이미지에서 제품 정보 추출.

    반환: {product_name, brand, category, ingredients, description, raw_vlm_outputs}
    """
    vlm = vlm_getter(model_path)

    raw_outputs = []
    for img_path in image_paths:
        with gpu_lock:
            result = vlm.analyze_skin(img_path, prompt=ADMIN_EXTRACTION_PROMPT)
        raw_outputs.append(result.get("raw_response", ""))

    if len(raw_outputs) == 1:
        parsed = _parse_single_output(raw_outputs[0])
        parsed["raw_vlm_outputs"] = raw_outputs
        return parsed

    # 복수 이미지: LLM 통합 또는 수동 병합
    if llm is not None:
        try:
            return _consolidate_with_llm(raw_outputs, llm)
        except Exception as e:
            logger.warning(f"LLM 통합 실패, 수동 병합 사용: {e}")

    return _merge_parsed_outputs(
        [_parse_single_output(r) for r in raw_outputs],
        raw_outputs,
    )


def _parse_single_output(raw_text: str) -> dict:
    """VLM 단일 출력을 구조화된 dict로 파싱"""
    result = {
        "product_name": "",
        "brand": "",
        "category": "",
        "ingredients": [],
        "description": "",
    }

    patterns = {
        "product_name": r"\*\*Product Name:\*\*\s*(.+)",
        "brand": r"\*\*Brand:\*\*\s*(.+)",
        "category": r"\*\*Category:\*\*\s*(.+)",
        "description": r"\*\*Description:\*\*\s*(.+)",
    }

    for key, pattern in patterns.items():
        match = re.search(pattern, raw_text)
        if match:
            val = match.group(1).strip()
            if val.upper() != "UNKNOWN":
                result[key] = val

    ing_match = re.search(r"\*\*Ingredients:\*\*\s*(.+)", raw_text, re.DOTALL)
    if ing_match:
        val = ing_match.group(1).strip()
        if val.upper() != "UNKNOWN":
            val = re.split(r"\n\*\*", val)[0]
            result["ingredients"] = [i.strip() for i in val.split(",") if i.strip()]

    return result


def _consolidate_with_llm(raw_outputs: list[str], llm) -> dict:
    """복수 VLM 출력을 LLM으로 통합"""
    combined = "\n\n---\n\n".join(
        f"Image {i + 1}:\n{output}" for i, output in enumerate(raw_outputs)
    )
    prompt = CONSOLIDATION_PROMPT.format(vlm_outputs=combined)
    response = llm.invoke([{"role": "user", "content": prompt}])
    data = _extract_json_from_text(response.content)
    data["raw_vlm_outputs"] = raw_outputs
    return data


def _merge_parsed_outputs(outputs: list[dict], raw_outputs: list[str]) -> dict:
    """복수 파싱 결과를 수동 병합"""
    merged = {
        "product_name": "",
        "brand": "",
        "category": "",
        "ingredients": [],
        "description": "",
        "raw_vlm_outputs": raw_outputs,
    }

    seen_ings = set()
    for out in outputs:
        if out.get("product_name") and not merged["product_name"]:
            merged["product_name"] = out["product_name"]
        if out.get("brand") and not merged["brand"]:
            merged["brand"] = out["brand"]
        if out.get("category") and not merged["category"]:
            merged["category"] = out["category"]
        if out.get("description") and not merged["description"]:
            merged["description"] = out["description"]
        for ing in out.get("ingredients", []):
            if ing.lower() not in seen_ings:
                seen_ings.add(ing.lower())
                merged["ingredients"].append(ing)

    return merged


def _extract_json_from_text(text: str) -> dict:
    """텍스트에서 JSON 객체 추출"""
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        return json.loads(match.group(1))
    match = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text, re.DOTALL)
    if match:
        return json.loads(match.group(0))
    raise ValueError("JSON을 찾을 수 없습니다")
