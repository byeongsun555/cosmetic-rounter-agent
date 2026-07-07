"""
상담 Agent
멀티턴 대화로 피부 고민을 파악하고 구조화된 조건을 추출합니다.
"""

import json
import re

from langchain_core.messages import AIMessage, HumanMessage

from graphs.state import AgentState
from graphs.utils import extract_json, compress_messages
from harness.context import get_observer
from harness.constraints.guardrails import ConsultationGuardrails
from graphs.prompts.langfuse_client import fetch_prompt, fetch_prompt_template


# ─────────────────────────────────────────────────
# 선택지 프리셋 (UI용)
# ─────────────────────────────────────────────────

OPTION_PRESETS = {
    "PRODUCT_CATEGORY": [
        {"label": "크림", "icon": "🧴", "value": "크림"},
        {"label": "세럼", "icon": "💧", "value": "세럼"},
        {"label": "앰플", "icon": "⚡", "value": "앰플"},
        {"label": "토너", "icon": "💦", "value": "토너"},
        {"label": "에센스", "icon": "✨", "value": "에센스"},
        {"label": "클렌저", "icon": "🧼", "value": "클렌저"},
        {"label": "마스크팩", "icon": "😷", "value": "마스크팩"},
    ],
    "SKIN_TYPE": [
        {"label": "건성", "icon": "🏜️", "value": "건성"},
        {"label": "지성", "icon": "💧", "value": "지성"},
        {"label": "복합성", "icon": "🌓", "value": "복합성"},
        {"label": "정상", "icon": "✅", "value": "정상"},
    ],
    "SENSITIVITY": [
        {"label": "민감", "icon": "⚠️", "value": "민감"},
        {"label": "보통", "icon": "✅", "value": "보통"},
        {"label": "둔감", "icon": "💪", "value": "둔감"},
    ],
    "SKIN_CONCERNS": [
        {"label": "주름", "icon": "📏", "value": "주름"},
        {"label": "탄력", "icon": "🎈", "value": "탄력"},
        {"label": "미백", "icon": "💎", "value": "미백"},
        {"label": "색소침착", "icon": "☀️", "value": "색소침착"},
        {"label": "모공", "icon": "🔍", "value": "모공"},
        {"label": "여드름", "icon": "🔴", "value": "여드름"},
        {"label": "보습", "icon": "💧", "value": "보습"},
        {"label": "진정", "icon": "🧊", "value": "진정"},
    ],
}


def _auto_add_missing_tags(text: str) -> str:
    """
    LLM이 태그를 빼먹은 경우 자동으로 추가 (안전장치)

    Args:
        text: LLM 응답 텍스트

    Returns:
        태그가 추가된 텍스트

    Example:
        "어떤 제품을 찾고 계신가요?" → "어떤 제품을 찾고 계신가요? [OPTIONS:PRODUCT_CATEGORY]"
    """
    import logging
    logger = logging.getLogger(__name__)

    # 이미 태그가 있으면 그대로 반환
    if re.search(r'\[OPTIONS:[^\]]+\]', text):
        # 태그 부분만 추출해서 로그
        tag_match = re.search(r'\[OPTIONS:[^\]]+\]', text)
        tag_text = tag_match.group(0) if tag_match else "?"
        logger.info(f"[AutoTag] 태그 이미 존재 ({tag_text}), 건너뜀")
        return text

    # 제품 종류 질문 패턴 감지
    product_patterns = [
        r'어떤\s*(종류의\s*)?제품',
        r'제품\s*(종류|타입)',
        r'찾고\s*계신\s*제품',
    ]
    for pattern in product_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            result = text.rstrip() + " [OPTIONS:PRODUCT_CATEGORY]"
            logger.info(f"[AutoTag] ✅ PRODUCT_CATEGORY 자동 추가: {text[:50]}...")
            return result

    # 피부 타입 질문 패턴 감지
    skin_type_patterns = [
        r'피부\s*타입',
        r'피부\s*유형',
        r'어떤\s*피부',
    ]
    for pattern in skin_type_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            result = text.rstrip() + " [OPTIONS:SKIN_TYPE]"
            logger.info(f"[AutoTag] ✅ SKIN_TYPE 자동 추가: {text[:50]}...")
            return result

    # 민감도 질문 패턴 감지
    sensitivity_patterns = [
        r'민감도',
        r'얼마나\s*민감',
    ]
    for pattern in sensitivity_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            result = text.rstrip() + " [OPTIONS:SENSITIVITY]"
            logger.info(f"[AutoTag] ✅ SENSITIVITY 자동 추가: {text[:50]}...")
            return result

    # 피부 고민 질문 패턴 감지
    concern_patterns = [
        r'피부\s*고민',
        r'어떤\s*고민',
        r'주요\s*고민',
    ]
    for pattern in concern_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            result = text.rstrip() + " [OPTIONS:SKIN_CONCERNS]"
            logger.info(f"[AutoTag] ✅ SKIN_CONCERNS 자동 추가: {text[:50]}...")
            return result

    logger.warning(f"[AutoTag] ❌ 패턴 매칭 실패, 태그 미추가: {text[:50]}...")
    return text


def _parse_options_from_text(text: str) -> list[dict] | None:
    """
    LLM 응답에서 [OPTIONS:TYPE] 태그를 파싱하여 선택지 반환

    Args:
        text: LLM 응답 텍스트

    Returns:
        선택지 리스트 또는 None

    Example:
        "어떤 제품을 찾고 계신가요? [OPTIONS:PRODUCT_CATEGORY]"
        → [{"label": "크림", "icon": "🧴", ...}, ...]
    """
    # 먼저 정확한 형식 (대문자 + 언더스코어) 매칭
    match = re.search(r'\[OPTIONS:([A-Z_]+)\]', text)
    if match:
        option_type = match.group(1)
        return OPTION_PRESETS.get(option_type)

    # 폴백: LLM이 잘못된 형식 사용 시 (예: [OPTIONS:크림,세럼,앰플])
    # 내용 기반으로 유형 추론
    fallback_match = re.search(r'\[OPTIONS:([^\]]+)\]', text)
    if fallback_match:
        content = fallback_match.group(1).lower()
        # 제품 카테고리 키워드 감지
        if any(kw in content for kw in ["크림", "세럼", "앰플", "토너", "클렌저"]):
            return OPTION_PRESETS.get("PRODUCT_CATEGORY")
        # 피부 타입 키워드 감지
        if any(kw in content for kw in ["지성", "건성", "복합성", "정상", "민감성"]):
            return OPTION_PRESETS.get("SKIN_TYPE")
        # 민감도 키워드 감지
        if any(kw in content for kw in ["민감", "보통", "둔감"]):
            return OPTION_PRESETS.get("SENSITIVITY")
        # 피부 고민 키워드 감지
        if any(kw in content for kw in ["여드름", "주름", "모공", "색소", "건조", "홍조"]):
            return OPTION_PRESETS.get("SKIN_CONCERNS")

    return None


_llm = None


def _get_llm():
    global _llm
    if _llm is None:
        from graphs.config import GRAPH_CONFIG
        from graphs.llm_factory import get_llm
        _llm = get_llm(temperature=GRAPH_CONFIG["consultation_temperature"])
    return _llm


def _build_conversation_text(messages: list) -> str:
    """메시지 리스트를 대화 텍스트로 변환"""
    lines = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            lines.append(f"사용자: {msg.content}")
        elif isinstance(msg, AIMessage):
            lines.append(f"상담사: {msg.content}")
    return "\n".join(lines)


# 추천 엔진이 인식하는 표준 피부 고민 카테고리
_STD_CONDITIONS = {
    "여드름", "주름", "색소침착", "잡티", "모공", "건조",
    "홍조", "칙칙함", "민감성", "탄력저하", "각질", "피지과다",
    "탄력", "미백", "보습", "진정",
}
# 설문 고민 표기 → 표준 카테고리 정규화
_CONCERN_ALIAS = {
    "탄력": "탄력저하", "미백": "색소침착", "보습": "건조", "진정": "홍조",
}


def _parse_survey(text: str) -> dict:
    """설문 메시지([피부 정보] ...)에서 피부 타입·민감도·고민 추출"""
    skin_type = re.search(r"피부\s*타입:\s*([가-힣]+)", text)
    sensitivity = re.search(r"민감도:\s*([가-힣]+)", text)
    concerns = re.search(r"주요\s*고민:\s*(.+?)(?:$|\n)", text)

    cond_list = []
    if concerns:
        for c in re.split(r"[,、]", concerns.group(1)):
            c = c.strip()
            c = _CONCERN_ALIAS.get(c, c)
            if c in _STD_CONDITIONS and c not in cond_list:
                cond_list.append(c)

    SENS_MAP = {"민감": "높음", "보통": "보통", "둔감": "낮음"}
    return {
        "skin_type": skin_type.group(1) if skin_type else "정상",
        "sensitivity": SENS_MAP.get(
            sensitivity.group(1) if sensitivity else "", "보통"
        ),
        "conditions": cond_list,
    }


def _detect_category(text: str) -> str:
    """메시지에서 제품 카테고리 추출 (없으면 빈 문자열)"""
    for opt in OPTION_PRESETS["PRODUCT_CATEGORY"]:
        if opt["value"] in text:
            return opt["value"]
    # 동의어
    if "클렌징" in text:
        return "클렌저"
    if "팩" in text:
        return "마스크팩"
    return ""


def _find_survey_message(messages: list) -> str | None:
    """히스토리에서 가장 최근 설문([피부 정보]) 메시지 반환"""
    for m in reversed(messages):
        if isinstance(m, HumanMessage) and "[피부 정보]" in m.content:
            return m.content
    return None


import logging as _logging
_logger = _logging.getLogger(__name__)


def _force_complete_from_history(messages: list, llm) -> dict:
    """max_turns 도달 시 현재까지 대화에서 정보 추출해 강제 완료"""
    conversation_text = _build_conversation_text(messages)
    extraction_prompt = fetch_prompt("consultation-extraction", conversation=conversation_text)
    try:
        ext_resp = llm.invoke([{"role": "user", "content": extraction_prompt}])
        extracted = extract_json(ext_resp.content)
        conditions = extracted.get("conditions") or ["건조"]
        skin_type = extracted.get("skin_type") or "정상"
        sensitivity = extracted.get("sensitivity") or "보통"
        preferred_category = extracted.get("preferred_category", "")
        current_routine = extracted.get("current_routine", "")
    except Exception as e:
        _logger.warning("[Consultation] 강제 완료 추출 실패, 기본값 사용: %s", e)
        conditions, skin_type, sensitivity = ["건조"], "정상", "보통"
        preferred_category, current_routine = "", ""
    return {
        "conditions": conditions,
        "skin_type": skin_type,
        "sensitivity": sensitivity,
        "preferred_category": preferred_category,
        "current_routine": current_routine,
    }


@get_observer().track("consultation")
def consultation_node(state: AgentState) -> dict:
    """
    상담 대화 처리 노드 (LLM 1회 호출로 대화+추출 통합)

    1) 설문 미제출 시 → 환영 메시지만 반환 (설문 폼이 함께 표시됨)
    2) max_consultation_turns 도달 시 → 강제 완료 후 추천 라우팅
    3) 설문 제출 후 → LLM 1회로 상담 응답 + 구조화 추출 동시 처리
    4) 완료 판단 시 → derived_conditions 설정 → 추천으로 라우팅
    """
    from graphs.config import GRAPH_CONFIG
    messages = state.get("messages", [])

    # ── 설문 제출 여부 확인 ──────────────────────────────────────
    survey_submitted = any(
        isinstance(m, HumanMessage) and "[피부 정보]" in m.content
        for m in messages
    )

    if not survey_submitted:
        welcome_msg = (
            "안녕하세요! 피부 전문 상담사입니다. 😊\n"
            "아래 피부 정보 설문을 작성해주시면 맞춤 상담을 시작하겠습니다."
        )
        return {
            "messages": [AIMessage(content=welcome_msg)],
            "consultation_complete": False,
            "current_agent": "consultation",
            "question_options": None,
        }

    # ── 상담 흐름: 설문 → 제품 종류 선택 → 추천 (LLM 없이 결정적 처리) ──
    last_msg = messages[-1].content if messages else ""
    last_is_human = bool(messages) and isinstance(messages[-1], HumanMessage)

    # [1] 설문 제출 턴 → 제품 종류 선택 요청 (카테고리 버튼 표시)
    if last_is_human and "[피부 정보]" in last_msg:
        survey = _parse_survey(last_msg)
        if survey["conditions"]:
            ask_msg = (
                f"{survey['skin_type']} 피부에 "
                f"{', '.join(survey['conditions'])} 고민이시군요! 😊\n"
                "어떤 종류의 제품을 찾고 계신가요? 아래에서 선택해주세요."
            )
            return {
                "messages": [AIMessage(content=ask_msg)],
                "consultation_complete": False,
                "question_options": OPTION_PRESETS["PRODUCT_CATEGORY"],
                "current_agent": "consultation",
            }

    # [2] 설문 이후 제품 종류 선택 턴 → 추천 라우팅
    if last_is_human and "[피부 정보]" not in last_msg:
        survey_msg = _find_survey_message(messages)
        if survey_msg:
            survey = _parse_survey(survey_msg)
            category = _detect_category(last_msg)
            if survey["conditions"]:
                summary = (
                    f"피부 타입: {survey['skin_type']}, "
                    f"피부 고민: {', '.join(survey['conditions'])}, "
                    f"민감도: {survey['sensitivity']}"
                )
                if category:
                    summary += f", 선호 제품: {category}"
                done_msg = (
                    f"{category or '맞춤'} 제품으로 추천해드릴게요! 😊\n"
                    "잠시만 기다려주세요."
                )
                result = {
                    "messages": [AIMessage(content=done_msg)],
                    "consultation_complete": True,
                    "derived_conditions": survey["conditions"],
                    "derived_skin_type": survey["skin_type"],
                    "user_sensitivity": survey["sensitivity"],
                    "consultation_summary": summary,
                    "current_agent": "consultation",
                }
                if category:
                    result["preferred_category"] = category
                return result

    llm = _get_llm()

    # ── max_consultation_turns 초과 → 강제 완료 ──────────────────
    max_turns = GRAPH_CONFIG.get("max_consultation_turns", 10)
    human_turns = sum(1 for m in messages if isinstance(m, HumanMessage))
    if human_turns >= max_turns:
        _logger.warning("[Consultation] max_turns(%d) 도달, 강제 완료 처리", max_turns)
        info = _force_complete_from_history(messages, llm)
        forced_msg = "충분히 파악했습니다! 지금까지 알려주신 정보로 맞춤 추천을 시작할게요. 😊"
        result = {
            "messages": [AIMessage(content=forced_msg)],
            "consultation_complete": True,
            "derived_conditions": info["conditions"],
            "derived_skin_type": info["skin_type"],
            "user_sensitivity": info["sensitivity"],
            "consultation_summary": (
                f"피부 타입: {info['skin_type']}, "
                f"피부 고민: {', '.join(info['conditions'])}, "
                f"민감도: {info['sensitivity']}"
            ),
            "current_agent": "consultation",
        }
        if info["preferred_category"] and info["preferred_category"] != "없음":
            result["preferred_category"] = info["preferred_category"]
        if info["current_routine"]:
            result["current_routine"] = info["current_routine"]
        return result

    # ── 의료 처방/진단 요청 감지 ─────────────────────────────────
    _consultation_guardrails = ConsultationGuardrails()
    last_user_msg = next(
        (m.content for m in reversed(messages) if isinstance(m, HumanMessage)), ""
    )
    medical_advisory = _consultation_guardrails.check_medical_query(last_user_msg)

    # ── 장기 대화 압축 ────────────────────────────────────────────
    compression_template = fetch_prompt_template("supervisor-compression")
    compressed = compress_messages(messages, llm, compression_template, max_turns=20, keep_recent=8)

    # ── LLM 1회 호출: 상담 응답 + 구조화 추출 통합 ───────────────
    # 시스템 프롬프트에 추출 지시를 인라인으로 추가해 LLM 호출을 2→1회로 감소
    system_base = fetch_prompt("consultation-system")
    extraction_schema = (
        '\n\n---\n'
        '**중요: 응답 마지막에 반드시 다음 JSON을 <extraction> 태그로 출력하세요 (UI 파싱에 사용):**\n'
        '<extraction>\n'
        '{"is_complete": false, "conditions": [], "skin_type": "정상", '
        '"sensitivity": "보통", "preferred_category": "", "current_routine": ""}\n'
        '</extraction>\n'
        '조건이 충분히 파악된 경우 is_complete를 true로, conditions에 한국어 피부 고민을 채우세요.'
    )
    combined_system = system_base + extraction_schema

    chat_msgs = [{"role": "system", "content": combined_system}]
    for msg in compressed[-10:]:
        if isinstance(msg, HumanMessage):
            chat_msgs.append({"role": "user", "content": msg.content})
        elif isinstance(msg, AIMessage):
            chat_msgs.append({"role": "assistant", "content": msg.content})

    response = llm.invoke(chat_msgs)
    raw_content = response.content

    # <extraction>...</extraction> 파싱
    extraction_match = re.search(r'<extraction>\s*(.*?)\s*</extraction>', raw_content, re.DOTALL)
    if extraction_match:
        extracted = extract_json(extraction_match.group(1))
        consultation_msg = re.sub(
            r'\s*<extraction>.*?</extraction>', '', raw_content, flags=re.DOTALL
        ).strip()
    else:
        # 폴백: extraction 태그 없으면 빈 결과로 처리 (상담 계속)
        _logger.warning("[Consultation] <extraction> 태그 누락, extraction 스킵")
        extracted = {}
        consultation_msg = raw_content

    is_complete = extracted.get("is_complete", False)
    conditions = extracted.get("conditions", [])
    skin_type = extracted.get("skin_type", "정상")
    sensitivity = extracted.get("sensitivity", "보통")
    preferred_category = extracted.get("preferred_category", "")
    current_routine = extracted.get("current_routine", "")

    if is_complete and conditions:
        summary = (
            f"피부 타입: {skin_type}, "
            f"피부 고민: {', '.join(conditions)}, "
            f"민감도: {sensitivity}"
        )
        if preferred_category and preferred_category != "없음":
            summary += f", 선호 제품: {preferred_category}"
        if current_routine:
            summary += f", 현재 루틴: {current_routine}"

        result = {
            "messages": [AIMessage(content=consultation_msg)],
            "consultation_complete": True,
            "derived_conditions": conditions,
            "derived_skin_type": skin_type,
            "user_sensitivity": sensitivity,
            "consultation_summary": summary,
            "current_agent": "consultation",
        }
        if preferred_category and preferred_category != "없음":
            result["preferred_category"] = preferred_category
        if current_routine:
            result["current_routine"] = current_routine
        return result

    # 상담 계속 - 선택지 파싱 + 태그 제거
    options = _parse_options_from_text(consultation_msg)
    if options:
        _logger.info("[Consultation] 선택지 파싱 성공: %d개", len(options))
    else:
        _logger.warning("[Consultation] 선택지 파싱 실패 (None)")

    clean_msg = re.sub(r'\s*\[OPTIONS:[^\]]+\]', '', consultation_msg)
    if medical_advisory:
        clean_msg += medical_advisory

    return {
        "messages": [AIMessage(content=clean_msg)],
        "consultation_complete": False,
        "current_agent": "consultation",
        "question_options": options,
    }
