"""
LangGraph 멀티 에이전트 공유 상태 스키마
"""

from typing import Optional, Annotated
from typing_extensions import TypedDict
from langgraph.graph import add_messages
from langchain_core.messages import BaseMessage


class AgentState(TypedDict):
    """모든 에이전트가 공유하는 상태"""

    # -- 대화 --
    messages: Annotated[list[BaseMessage], add_messages]

    # -- 사용자 입력 --
    image_path: Optional[str]
    user_skin_type: Optional[str]
    user_concerns: Optional[list[str]]
    user_sensitivity: Optional[str]
    comparison_products: Optional[list[str]]

    # -- 라우팅 --
    next_agent: Optional[str]
    current_agent: Optional[str]

    # -- 피부분석 Agent 출력 --
    vlm_raw: Optional[str]
    skin_analysis: Optional[dict]
    vlm_input: Optional[dict]

    # -- 추천 Agent 출력 --
    recommendations: Optional[list[dict]]
    ingredient_knowledge: Optional[list[dict]]
    needed_effects: Optional[list[str]]
    cross_product_warnings: Optional[list[dict]]
    cross_product_synergies: Optional[list[dict]]

    # -- 상담 Agent 출력 --
    consultation_complete: bool
    consultation_summary: Optional[str]
    derived_conditions: Optional[list[str]]
    derived_skin_type: Optional[str]
    preferred_category: Optional[str]
    current_routine: Optional[str]
    question_options: Optional[list[dict]]  # 선택지 데이터 (UI용)

    # -- 비교 Agent 출력 --
    comparison_result: Optional[dict]

    # -- 제품 분석 Agent 출력 --
    product_analysis: Optional[dict]

    # -- Planning --
    plan_reasoning: Optional[str]          # supervisor의 planning 사고 과정
    suggested_next_step: Optional[str]     # 사용자에게 제안할 다음 단계

    # -- 최종 --
    final_response: Optional[str]
    error: Optional[str]
