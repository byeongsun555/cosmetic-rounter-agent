"""
제품추천 Agent
기존 BaseRecommender를 래핑하여 LangGraph 노드로 제공합니다.
"""

import logging

from graphs.state import AgentState
from harness.context import get_observer
from harness.constraints import RecommendationGuardrails, GuardrailViolation

logger = logging.getLogger(__name__)

# 싱글톤 추천 엔진
_recommender = None
# 싱글톤 가드레일
_guardrails = None


def _get_recommender():
    global _recommender
    if _recommender is None:
        from graphs.config import GRAPH_CONFIG
        from core.base_recommender import create_recommender

        _recommender = create_recommender(
            backend=GRAPH_CONFIG["recommender_backend"],
            graph_path=GRAPH_CONFIG["graph_rag_path"],
            uri=GRAPH_CONFIG.get("neo4j_uri"),
            username=GRAPH_CONFIG.get("neo4j_username"),
            password=GRAPH_CONFIG.get("neo4j_password"),
        )
    return _recommender


def _get_guardrails():
    """가드레일 싱글톤"""
    global _guardrails
    if _guardrails is None:
        _guardrails = RecommendationGuardrails()
    return _guardrails


@get_observer().track("recommendation")
def recommendation_node(state: AgentState) -> dict:
    """
    제품 추천 노드

    입력: state["vlm_input"] 또는 상담에서 도출된 조건
    출력: recommendations, ingredient_knowledge, ...
    """
    vlm_input = state.get("vlm_input")

    # 상담 Agent에서 온 경우 → vlm_input 구성
    if not vlm_input and state.get("derived_conditions"):
        vlm_input = {
            "skin_type": state.get("derived_skin_type", "정상"),
            "conditions": state.get("derived_conditions", []),
            "concerns": state.get("user_concerns", []) or [],
            "current_ingredients": [],
            "sensitivity": state.get("user_sensitivity", "보통"),
        }

    if not vlm_input or not vlm_input.get("conditions"):
        logger.warning("추천 불가: 피부 조건 정보 없음")
        return {
            "error": (
                "추천을 위한 피부 조건 정보가 없습니다.\n\n"
                "제품 추천을 받으시려면 다음 중 하나를 먼저 진행해주세요:\n"
                "1. 📷 **피부 사진을 업로드**하여 AI 피부 분석을 받으세요.\n"
                "2. 💬 피부 고민을 자세히 설명해주세요 (예: \"요즘 볼에 여드름이 자주 나고 모공이 넓어졌어요\")"
            ),
            "current_agent": "recommendation",
        }

    logger.info(
        "추천 시작 conditions=%s skin_type=%s category=%s",
        vlm_input.get("conditions"), vlm_input.get("skin_type"),
        state.get("preferred_category"),
    )

    # 카테고리 선호가 있으면 vlm_input에 주입 (또는 사용자 마지막 메시지에서 단순 추출)
    preferred_category = state.get("preferred_category")
    if not preferred_category and state.get("messages"):
        last_msg = state["messages"][-1].content
        for cat in ["크림", "세럼", "앰플", "토너", "에센스", "클렌저", "마스크팩"]:
            if cat in last_msg:
                preferred_category = cat
                break

    if preferred_category:
        vlm_input["preferred_category"] = preferred_category

    from graphs.config import GRAPH_CONFIG
    recommender = _get_recommender()
    rec_result = recommender.recommend(vlm_input, top_k=GRAPH_CONFIG["max_recommendations"])

    recommendations = rec_result.get("recommendations", [])
    logger.info("추천 완료 %d개 제품", len(recommendations))

    # 가드레일 검증
    guardrails = _get_guardrails()
    try:
        guardrails.validate(
            recommendations=recommendations,
            vlm_input=vlm_input,
            requested_category=preferred_category,
        )
    except GuardrailViolation as e:
        logger.error(f"가드레일 위반: {e.message}")
        return {
            "error": (
                f"추천 제품 검증 중 문제가 발견되었습니다: {e.message}\n\n"
                "더 안전한 추천을 위해 피부 정보를 다시 확인해주세요."
            ),
            "current_agent": "recommendation",
        }

    return {
        "vlm_input": vlm_input,
        "recommendations": recommendations,
        "ingredient_knowledge": rec_result.get("ingredient_knowledge", []),
        "needed_effects": rec_result.get("needed_effects", []),
        "cross_product_warnings": rec_result.get("cross_product_warnings", []),
        "cross_product_synergies": rec_result.get("cross_product_synergies", []),
        "current_agent": "recommendation",
    }
