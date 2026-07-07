"""
Routine Agent — 스킨케어 루틴 생성 전담 에이전트

역할:
- 추천된 제품 + 사용자 기존 루틴 + 피부 분석 결과를 통합
- 성분 의존성 기반 아침/저녁 루틴 구성
- 도포 순서, 흡수 대기시간, 성분 충돌 경고 생성

분리 이유:
- 이전에는 supervisor.py synthesize_node에 인라인으로 구현되어 확장 불가
- 향후 '기존 보유 제품' 통합, DAG 스케줄러, 루틴 저장 기능 추가 시 이 파일만 수정
"""

import logging

from langchain_core.messages import AIMessage

from graphs.state import AgentState
from graphs.prompts.langfuse_client import fetch_prompt
from harness.context import get_observer
from harness.constraints.guardrails import RoutineGuardrails, GuardrailViolation

logger = logging.getLogger(__name__)

_llm = None


def _get_llm():
    global _llm
    if _llm is None:
        from graphs.config import GRAPH_CONFIG
        from graphs.llm_factory import get_llm
        _llm = get_llm(temperature=GRAPH_CONFIG.get("consultation_temperature", 0.7))
    return _llm


def _build_skin_context(state: AgentState) -> str:
    """피부 정보 컨텍스트 문자열 생성"""
    vlm_input = state.get("vlm_input") or {}
    skin = state.get("skin_analysis") or {}
    conditions = vlm_input.get("conditions", []) or skin.get("conditions_en", [])

    parts = [
        f"피부 타입: {vlm_input.get('skin_type') or state.get('derived_skin_type') or '미확인'}",
        f"피부 고민: {', '.join(conditions) if conditions else '미확인'}",
        f"민감도: {vlm_input.get('sensitivity') or state.get('user_sensitivity') or '미확인'}",
    ]
    return ", ".join(parts)


def _format_products_info(recommendations: list) -> str:
    """추천 제품 목록을 프롬프트용 문자열로 변환"""
    if not recommendations:
        return "추천 제품 없음"

    lines = []
    for i, r in enumerate(recommendations[:7]):
        ingredients = r.get("key_ingredients", [])[:4]
        lines.append(
            f"- {r.get('rank', i+1)}위: {r.get('product', '?')} "
            f"({r.get('category', '미분류')}) | "
            f"주요 성분: {', '.join(ingredients) if ingredients else '정보 없음'}"
        )
    return "\n".join(lines)


def routine_node(state: AgentState) -> dict:
    """
    스킨케어 루틴 생성 노드

    입력: state.recommendations + state.vlm_input + state.current_routine
    출력: 아침/저녁 루틴 + 주의사항이 포함된 응답
    """
    observer = get_observer()
    with observer.trace("routine"):
        llm = _get_llm()

        recommendations = state.get("recommendations", [])
        current_routine = state.get("current_routine") or "정보 없음"
        skin_context = _build_skin_context(state)
        products_info = _format_products_info(recommendations)

        try:
            RoutineGuardrails().validate_state(recommendations)
        except GuardrailViolation as e:
            logger.warning("[Routine] 추천 결과 없음 — 가드레일 차단")
            return {
                "final_response": e.message,
                "messages": [AIMessage(content=e.message)],
                "current_agent": "routine",
            }

        prompt = fetch_prompt(
            "routine-agent",
            skin_context=skin_context,
            current_routine=current_routine,
            products_info=products_info,
        )
        response = llm.invoke([{"role": "user", "content": prompt}])
        response_text = response.content
        logger.info(f"[Routine] {len(recommendations)}개 제품 기반 루틴 생성 완료")

        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
            "current_agent": "routine",
        }
