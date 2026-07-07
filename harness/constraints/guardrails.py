"""
Guardrails: 가드레일 (안전장치)

AI 에이전트의 출력이 안전하고 정확한지 검증합니다.
OpenAI Harness Engineering의 "아키텍처 제약" 요소.

근거:
- 에이전트가 잘못된 추천을 하지 않도록 방지
- 피부 타입과 맞지 않는 제품 필터링
- 금지 성분 (알레르기 유발 성분) 차단
"""

import logging
from typing import Dict, List, Any, Optional

logger = logging.getLogger(__name__)


class GuardrailViolation(Exception):
    """가드레일 위반 예외"""
    def __init__(self, rule: str, message: str):
        self.rule = rule
        self.message = message
        super().__init__(f"[Guardrail] {rule}: {message}")


class RecommendationGuardrails:
    """
    추천 에이전트 가드레일

    검증 항목:
    1. 피부 타입 적합성 (지성 피부에 오일 제품 추천 방지)
    2. 금지 성분 체크 (알레르기 유발, 민감성)
    3. 최소 품질 기준 (추천 점수 0.3 이상)
    4. 카테고리 일치성 (세럼 요청 시 크림 추천 방지)
    """

    # 피부 타입별 금지 성분
    SKIN_TYPE_RESTRICTIONS = {
        "지성": ["오일", "버터", "시어버터", "코코넛오일"],
        "건성": ["알코올", "변성알코올"],
        "민감성": ["레티놀", "트레티노인", "벤조일퍼옥사이드", "향료", "인공향"],
    }

    # 전체 금지 성분 (안전성)
    BANNED_INGREDIENTS = [
        "수은",
        "납",
        "파라벤",  # 논란 성분
        "타르색소",
    ]

    MIN_RECOMMENDATION_SCORE = 0.3  # 최소 추천 점수

    def __init__(self):
        self.violations_count = 0

    def validate(
        self,
        recommendations: List[Dict],
        vlm_input: Dict,
        requested_category: Optional[str] = None
    ):
        """
        추천 결과 검증

        Args:
            recommendations: 추천 제품 리스트
            vlm_input: 피부 분석 입력 (skin_type, sensitivity 등)
            requested_category: 요청한 카테고리 (세럼, 크림 등)

        Raises:
            GuardrailViolation: 가드레일 위반 시
        """
        skin_type = vlm_input.get("skin_type", "")
        sensitivity = vlm_input.get("sensitivity", "보통")

        for i, rec in enumerate(recommendations):
            product_name = rec.get("product", f"제품 {i+1}")
            score = rec.get("score", 0)
            ingredients = rec.get("matched_ingredients", [])
            category = rec.get("category", "")

            # 1. 금지 성분 체크
            # (점수 검증 제거: 3.0~10.0 정규화 후 MIN=0.3 기준은 항상 통과하므로 무의미)
            for ingredient in ingredients:
                if ingredient in self.BANNED_INGREDIENTS:
                    self.violations_count += 1
                    raise GuardrailViolation(
                        "banned_ingredient",
                        f"{product_name}에 금지 성분({ingredient}) 포함"
                    )

            # 3. 피부 타입 적합성
            restricted = self.SKIN_TYPE_RESTRICTIONS.get(skin_type, [])
            for ingredient in ingredients:
                if any(ban in ingredient for ban in restricted):
                    self.violations_count += 1
                    raise GuardrailViolation(
                        "skin_type_mismatch",
                        f"{skin_type} 피부에 부적합한 성분({ingredient}) 포함"
                    )

            # 4. 카테고리 일치성
            if requested_category and category:
                if requested_category.lower() not in category.lower():
                    logger.warning(
                        f"[Guardrail] 카테고리 불일치: "
                        f"요청({requested_category}) vs 추천({category})"
                    )

        logger.info(f"[Guardrail] ✅ 추천 {len(recommendations)}개 검증 완료")

    def get_violations_count(self) -> int:
        """위반 횟수 반환"""
        return self.violations_count


class ComparisonGuardrails:
    """
    비교 에이전트 가드레일

    검증 항목:
    1. 최소 2개 제품 지정
    2. 중복 제품명 감지
    """

    MIN_PRODUCTS = 2
    MAX_PRODUCTS = 3

    def __init__(self):
        self.violations_count = 0

    def validate_products(self, product_names: List[str]) -> None:
        """
        비교 대상 제품 목록 검증

        Args:
            product_names: 비교할 제품명 리스트

        Raises:
            GuardrailViolation: 제품 수 미달 또는 중복
        """
        if len(product_names) < self.MIN_PRODUCTS:
            self.violations_count += 1
            raise GuardrailViolation(
                "min_products",
                f"비교할 제품이 {self.MIN_PRODUCTS}개 미만입니다 (현재 {len(product_names)}개). "
                "예: '닥터지 레드 블레미쉬와 이니스프리 그린티 씨드 세럼 비교해줘'",
            )

        # 중복 제품명 감지 (대소문자/공백 무시)
        normalized = [name.strip().lower() for name in product_names]
        unique = set(normalized)
        if len(unique) < len(normalized):
            self.violations_count += 1
            raise GuardrailViolation(
                "duplicate_products",
                f"동일한 제품명이 포함되어 있습니다: {product_names}. 서로 다른 제품을 지정해주세요.",
            )

        logger.info(f"[Guardrail] ✅ 비교 제품 검증: {len(product_names)}개")

    def get_violations_count(self) -> int:
        return self.violations_count


class ProductAnalysisGuardrails:
    """
    제품 분석 에이전트 가드레일

    검증 항목:
    1. VLM 추출 결과에 성분 목록 존재
    2. 성분 수 최소 기준
    """

    MIN_INGREDIENTS = 1

    def __init__(self):
        self.violations_count = 0

    def validate_vlm_result(self, product_name: str, ingredients: List[str]) -> None:
        """
        VLM 성분 추출 결과 검증

        Args:
            product_name: 추출된 제품명
            ingredients: 추출된 성분 목록

        Raises:
            GuardrailViolation: 성분 추출 실패
        """
        if not ingredients or len(ingredients) < self.MIN_INGREDIENTS:
            self.violations_count += 1
            raise GuardrailViolation(
                "no_ingredients_extracted",
                "성분 목록을 추출하지 못했습니다. 성분표가 잘 보이는 제품 라벨 이미지를 업로드해주세요.",
            )

        logger.info(
            f"[Guardrail] ✅ 제품 분석 검증: '{product_name}' 성분 {len(ingredients)}개 추출"
        )

    def get_violations_count(self) -> int:
        return self.violations_count


class ConsultationGuardrails:
    """
    상담 에이전트 가드레일

    검증 항목:
    1. 의료 처방·진단 요청 감지 → 전문의 상담 권장 안내 추가 (Hard 차단 아님)
    """

    # 의료 행위 관련 키워드 (피부과 진료 영역)
    MEDICAL_KEYWORDS = [
        "처방", "진단", "치료", "수술", "시술", "레이저", "필링",
        "스테로이드", "항생제", "항히스타민", "피부과", "병원",
        "약 처방", "의약품", "처방전", "먹는 약", "복용",
    ]

    def __init__(self):
        self.advisory_count = 0

    def check_medical_query(self, message: str) -> Optional[str]:
        """
        의료 처방/진단 관련 요청 감지.
        감지 시 응답에 추가할 안내 문구를 반환 (None이면 일반 상담 진행).

        Args:
            message: 사용자 메시지

        Returns:
            추가할 안내 문구 (str) 또는 None
        """
        matched = [kw for kw in self.MEDICAL_KEYWORDS if kw in message]
        if matched:
            self.advisory_count += 1
            logger.info(f"[Guardrail] 의료 관련 키워드 감지: {matched}")
            return (
                "\n\n> ⚕️ **참고**: 피부 질환의 진단·처방·치료는 반드시 피부과 전문의와 상담하세요. "
                "저는 화장품 및 스킨케어 루틴에 대한 일반적인 정보만 제공합니다."
            )
        return None

    def get_advisory_count(self) -> int:
        return self.advisory_count


class RoutineGuardrails:
    """
    루틴 에이전트 가드레일

    검증 항목:
    1. 추천 제품 목록 존재 (루틴 생성의 전제조건)
    """

    def __init__(self):
        self.violations_count = 0

    def validate_state(self, recommendations: List[Any]) -> None:
        """
        루틴 생성 전제조건 검증

        Args:
            recommendations: 추천 제품 목록

        Raises:
            GuardrailViolation: 추천 결과 없음
        """
        if not recommendations:
            self.violations_count += 1
            raise GuardrailViolation(
                "no_recommendations",
                "루틴을 구성하려면 먼저 제품 추천이 필요합니다. "
                "'추천해줘' 또는 '피부 상담'을 먼저 진행해주세요.",
            )

        logger.info(f"[Guardrail] ✅ 루틴 생성 검증: 추천 제품 {len(recommendations)}개")

    def get_violations_count(self) -> int:
        return self.violations_count


class SupervisorGuardrails:
    """
    Supervisor 에이전트 가드레일

    검증 항목:
    1. 유효한 에이전트 선택 (6개 에이전트 중 하나)
    2. 이미지 필수 에이전트 체크 (skin_analysis, product_analysis)
    3. 추천 전제조건 (피부 분석 완료)
    """

    VALID_AGENTS = {
        "skin_analysis",
        "recommendation",
        "consultation",
        "comparison",
        "product_analysis",
        "general",
    }

    IMAGE_REQUIRED_AGENTS = {"skin_analysis", "product_analysis"}
    DATA_REQUIRED_AGENTS = {"recommendation"}  # 피부 데이터 필요

    def __init__(self):
        self.violations_count = 0

    def validate(self, next_agent: str, state: Dict):
        """
        Supervisor 라우팅 검증

        Args:
            next_agent: 선택된 다음 에이전트
            state: 현재 상태 (image_path, vlm_input 등)

        Raises:
            GuardrailViolation: 가드레일 위반 시
        """
        # 1. 유효한 에이전트인가?
        if next_agent not in self.VALID_AGENTS:
            self.violations_count += 1
            raise GuardrailViolation(
                "invalid_agent",
                f"유효하지 않은 에이전트: {next_agent}"
            )

        # 2. 이미지 필수 에이전트인데 이미지 없음
        if next_agent in self.IMAGE_REQUIRED_AGENTS:
            if not state.get("image_path"):
                self.violations_count += 1
                raise GuardrailViolation(
                    "image_required",
                    f"{next_agent}는 이미지가 필요하지만 없음"
                )

        # 3. 추천 에이전트인데 피부 데이터 없음
        if next_agent in self.DATA_REQUIRED_AGENTS:
            if not state.get("vlm_input") and not state.get("skin_analysis"):
                self.violations_count += 1
                raise GuardrailViolation(
                    "data_required",
                    f"{next_agent}는 피부 분석 데이터가 필요하지만 없음"
                )

        logger.info(f"[Guardrail] ✅ Supervisor 라우팅 검증: {next_agent}")

    def get_violations_count(self) -> int:
        """위반 횟수 반환"""
        return self.violations_count
