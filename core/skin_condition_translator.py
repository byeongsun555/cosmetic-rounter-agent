#!/usr/bin/env python3
"""
VLM 영어 출력 → Graph RAG 한국어 입력 변환 모듈

VLM(Qwen2-VL 등)이 영어로 출력한 피부 진단 결과를
graph_rag_recommender.py의 Recommender가 기대하는 한국어 형식으로 변환합니다.

향후 Neo4j로 전환하더라도 이 모듈만 유지하면 됩니다.
"""

from typing import Dict, List


# ──────────────────────────────────────────────
# 영어 피부 조건 → 한국어 매핑
# ──────────────────────────────────────────────
CONDITION_EN_TO_KO: Dict[str, str] = {
    # 여드름 관련
    "acne": "여드름",
    "acne vulgaris": "여드름",
    "breakout": "여드름",
    "pimple": "여드름",
    "blackhead": "여드름",
    "whitehead": "여드름",
    "comedone": "여드름",
    "pustule": "여드름",

    # 주름/노화 관련
    "wrinkle": "주름",
    "wrinkles": "주름",
    "fine line": "주름",
    "fine lines": "주름",
    "frown line": "주름",
    "crow's feet": "주름",
    "nasolabial fold": "주름",
    "forehead line": "주름",
    "expression line": "주름",

    # 피부 탄력
    "sagging": "탄력저하",
    "skin laxity": "탄력저하",
    "loss of elasticity": "탄력저하",
    "drooping": "탄력저하",

    # 색소/미백 관련
    "hyperpigmentation": "색소침착",
    "pigmentation": "색소침착",
    "dark spot": "잡티",
    "dark spots": "잡티",
    "age spot": "잡티",
    "sun spot": "잡티",
    "melasma": "색소침착",
    "freckle": "잡티",
    "freckles": "잡티",
    "uneven skin tone": "칙칙함",
    "dullness": "칙칙함",
    "dull skin": "칙칙함",

    # 모공 관련
    "pore": "모공",
    "pores": "모공",
    "enlarged pore": "모공",
    "enlarged pores": "모공",
    "open pore": "모공",

    # 건조/수분 관련
    "dryness": "건조",
    "dry skin": "건조",
    "dehydration": "건조",
    "flakiness": "각질",
    "flaky skin": "각질",
    "dry patch": "건조",
    "rough texture": "각질",

    # 홍조/민감성
    "redness": "홍조",
    "rosacea": "홍조",
    "flushing": "홍조",
    "erythema": "홍조",
    "sensitive skin": "민감성",
    "sensitized skin": "민감성",
    "irritation": "민감성",

    # 각질
    "dead skin": "각질",
    "dead skin cells": "각질",
    "flaking": "각질",
    "scaling": "각질",
    "keratosis": "각질",

    # 피부 재생
    "skin damage": "피부재생",
    "damaged skin": "피부재생",
    "skin repair": "피부재생",
    "wound": "피부재생",

    # 유/수분 밸런스
    "oiliness": "모공",
    "excess sebum": "모공",
    "sebum": "모공",
}

# ──────────────────────────────────────────────
# 영어 피부 타입 → 한국어 매핑
# ──────────────────────────────────────────────
SKIN_TYPE_EN_TO_KO: Dict[str, str] = {
    "oily": "지성",
    "oily skin": "지성",
    "dry": "건성",
    "dry skin": "건성",
    "sensitive": "민감성",
    "sensitive skin": "민감성",
    "combination": "복합성",
    "combination skin": "복합성",
    "normal": "정상",
    "normal skin": "정상",
    "acne-prone": "여드름성",
    "acne prone": "여드름성",
    "mature": "노화",
    "aging": "노화",
}

# ──────────────────────────────────────────────
# VLM severity → Recommender 민감도 매핑
# ──────────────────────────────────────────────
SEVERITY_TO_SENSITIVITY: Dict[str, str] = {
    "mild": "낮음",
    "moderate": "보통",
    "severe": "높음",
    "unknown": "보통",
}


def translate_condition(condition_en: str) -> str | None:
    """
    영어 피부 조건 하나를 한국어로 변환합니다.
    매칭되지 않으면 None을 반환합니다.

    대소문자를 구분하지 않으며, 부분 매칭도 지원합니다.
    """
    cond_lower = condition_en.lower().strip()

    # 정확 매칭
    if cond_lower in CONDITION_EN_TO_KO:
        return CONDITION_EN_TO_KO[cond_lower]

    # 부분 매칭 (조건명에 키워드 포함 여부)
    for en_key, ko_val in CONDITION_EN_TO_KO.items():
        if en_key in cond_lower or cond_lower in en_key:
            return ko_val

    return None


def translate_skin_type(skin_type_en: str) -> str:
    """
    영어 피부 타입을 한국어로 변환합니다.
    매칭되지 않으면 기본값 '정상'을 반환합니다.
    """
    st_lower = skin_type_en.lower().strip()

    if st_lower in SKIN_TYPE_EN_TO_KO:
        return SKIN_TYPE_EN_TO_KO[st_lower]

    for en_key, ko_val in SKIN_TYPE_EN_TO_KO.items():
        if en_key in st_lower:
            return ko_val

    return "정상"


def infer_skin_type_from_conditions(conditions_en: List[str], raw_text: str = "") -> str:
    """
    VLM 조건 목록과 원본 텍스트에서 피부 타입을 추론합니다.
    """
    combined = " ".join(conditions_en).lower() + " " + raw_text.lower()

    if "oily" in combined or "sebum" in combined or "greasy" in combined:
        return "지성"
    elif "sensitive" in combined or "rosacea" in combined or "erythema" in combined:
        return "민감성"
    elif "dry" in combined or "flak" in combined or "tight" in combined:
        return "건성"
    elif "combination" in combined:
        return "복합성"
    elif "acne" in combined and ("oily" in combined or "sebum" in combined):
        return "여드름성"

    return "정상"


def translate_vlm_output(parsed_vlm: Dict) -> Dict:
    """
    VLM 파싱 결과를 graph_rag_recommender.Recommender.recommend()가
    기대하는 형식으로 변환합니다.

    Args:
        parsed_vlm: vlm_analyzer._parse_response() 반환값
            {
                'conditions': List[str],       # 영어 조건 목록
                'severity': str,               # Mild/Moderate/Severe
                'recommendations': List[str],  # 영어 추천 성분
                'raw_response': str,           # 원본 VLM 텍스트
                'raw_sections': dict,
            }

    Returns:
        Recommender 입력 형식:
            {
                'skin_type': str,              # 한국어 피부 타입
                'conditions': List[str],       # 한국어 조건 목록
                'concerns': List[str],         # 한국어 추가 고민
                'current_ingredients': List[str],
                'sensitivity': str,            # 낮음/보통/높음
            }
    """
    en_conditions = parsed_vlm.get("conditions", [])
    severity = parsed_vlm.get("severity", "Unknown")
    raw_text = parsed_vlm.get("raw_response", "") or parsed_vlm.get("raw_sections", {}).get("diagnosis", "")

    # ── 1. 조건 변환 (영어 → 한국어, 중복 제거) ──
    # VLM이 명시적으로 진단한 조건만 사용
    ko_conditions = []
    seen = set()
    for en_cond in en_conditions:
        ko = translate_condition(en_cond)
        if ko and ko not in seen:
            ko_conditions.append(ko)
            seen.add(ko)

    # ── 2. 피부 타입 추론 ──
    skin_type_ko = infer_skin_type_from_conditions(en_conditions, raw_text)

    # ── 3. 심각도 → 민감도 변환 ──
    sensitivity = SEVERITY_TO_SENSITIVITY.get(severity.lower(), "보통")

    # ── 4. 결과 조합 ──
    vlm_input = {
        "skin_type": skin_type_ko,
        "conditions": ko_conditions,
        "concerns": [],                # 향후 VLM이 concerns를 분리 출력하면 채울 예정
        "current_ingredients": [],     # 향후 사용자 입력으로 받을 예정
        "sensitivity": sensitivity,
        # 메타 정보 (디버깅/로깅 용)
        "_original_conditions_en": en_conditions,
        "_severity": severity,
    }

    return vlm_input


if __name__ == "__main__":
    # 간단한 단위 테스트
    sample_parsed = {
        "conditions": ["Acne Vulgaris", "Hyperpigmentation", "Enlarged Pores"],
        "severity": "Moderate",
        "recommendations": ["niacinamide", "salicylic acid"],
        "raw_response": "Patient has oily skin with moderate acne and dark spots on the forehead.",
        "raw_sections": {}
    }

    result = translate_vlm_output(sample_parsed)
    print("=== VLM 변환 결과 ===")
    print(f"피부 타입: {result['skin_type']}")
    print(f"조건 (한국어): {result['conditions']}")
    print(f"민감도: {result['sensitivity']}")
    print(f"원본 조건 (영어): {result['_original_conditions_en']}")
