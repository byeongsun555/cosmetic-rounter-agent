"""
LangGraph 멀티 에이전트 그래프 빌더

그래프 흐름:
  START → [Supervisor] ─(skin_analysis)────→ [피부분석] → [Synthesize] → END
                        ─(recommendation)──→ [추천] → [Synthesize] → END
                        ─(consultation)────→ [상담] ─(완료)→ [추천] → [Synthesize] → END
                                                    ─(계속)→ [Synthesize] → END
                        ─(product_analysis)→ [제품분석] → END
                        ─(comparison)──────→ [비교] → END
                        ─(routine)─────────→ [루틴] → END
                        ─(general)─────────→ [Synthesize] → END
"""

from langgraph.graph import StateGraph, END, START

from graphs.state import AgentState
from graphs.agents.supervisor import supervisor_node, synthesize_node
from graphs.agents.skin_analysis import skin_analysis_node
from graphs.agents.recommendation import recommendation_node
from graphs.agents.consultation import consultation_node
from graphs.agents.comparison import comparison_node
from graphs.agents.product_analysis import product_analysis_node
from graphs.agents.routine import routine_node


def _route_from_supervisor(state: AgentState) -> str:
    """Supervisor의 라우팅 결정에 따라 다음 노드 선택"""
    next_agent = state.get("next_agent", "general")
    if next_agent in ("skin_analysis", "recommendation", "consultation", "comparison", "product_analysis", "routine"):
        return next_agent
    return "synthesize"


def _route_from_consultation(state: AgentState) -> str:
    """상담 완료 여부에 따라 추천 또는 합성으로 라우팅"""
    if state.get("consultation_complete"):
        return "recommendation"
    return "synthesize"


def build_graph() -> StateGraph:
    """멀티 에이전트 그래프 구성 및 컴파일"""

    graph = StateGraph(AgentState)

    # -- 노드 등록 --
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("skin_analysis", skin_analysis_node)
    graph.add_node("recommendation", recommendation_node)
    graph.add_node("consultation", consultation_node)
    graph.add_node("comparison", comparison_node)
    graph.add_node("product_analysis", product_analysis_node)
    graph.add_node("routine", routine_node)
    graph.add_node("synthesize", synthesize_node)

    # -- 엣지 --
    # 진입점
    graph.add_edge(START, "supervisor")

    # Supervisor → 조건부 라우팅
    graph.add_conditional_edges(
        "supervisor",
        _route_from_supervisor,
        {
            "skin_analysis": "skin_analysis",
            "recommendation": "recommendation",
            "consultation": "consultation",
            "comparison": "comparison",
            "product_analysis": "product_analysis",
            "routine": "routine",
            "synthesize": "synthesize",
        },
    )

    # 피부분석 → 합성 (카테고리 선택 후 별도 추천 요청)
    graph.add_edge("skin_analysis", "synthesize")

    # 추천 → 합성
    graph.add_edge("recommendation", "synthesize")

    # 상담 → 조건부 (완료면 추천, 아니면 합성)
    graph.add_conditional_edges(
        "consultation",
        _route_from_consultation,
        {
            "recommendation": "recommendation",
            "synthesize": "synthesize",
        },
    )

    # 비교 → END (비교 Agent가 자체 응답 생성)
    graph.add_edge("comparison", END)

    # 제품 분석 → END (제품 분석 Agent가 자체 응답 생성)
    graph.add_edge("product_analysis", END)

    # 루틴 → END (Routine Agent가 자체 응답 생성)
    graph.add_edge("routine", END)

    # 합성 → 종료
    graph.add_edge("synthesize", END)

    return graph.compile()


# 편의 함수
def create_agent():
    """컴파일된 그래프 에이전트 반환"""
    return build_graph()
