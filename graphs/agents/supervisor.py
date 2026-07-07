"""
Supervisor Agent — Router + Planner 패턴

라우팅 전략:
1. Fast path (Router): 이미지·키워드·상담 진행 중 → 즉시 라우팅 (LLM 호출 불필요)
2. Planning path (Planner): Gemma 4 CoT 추론 → 에이전트 선택
3. Observe: 규칙 기반 검증으로 계획 타당성 확인 → 실패 시 하드코딩 폴백

Gemma 4 기반으로 단순화한 이유:
- Gemma 4:26b MoE는 내부 CoT 추론이 강력하여 단일 Planning으로 정확한 분류 가능
- 이전 ReAct Correct(LLM 재추론) 단계는 Gemma 4에서 불필요한 오버헤드
- Observe 실패(엣지 케이스)는 LLM 재호출 없이 하드코딩 폴백으로 안전하게 처리
"""

import hashlib
import json
import logging
import re
import threading
from collections import OrderedDict

from langchain_core.messages import AIMessage, HumanMessage

from graphs.state import AgentState
from graphs.utils import extract_json, compress_messages
from graphs.prompts.langfuse_client import fetch_prompt, fetch_prompt_template
from harness.context import get_observer
from harness.constraints import SupervisorGuardrails, GuardrailViolation


logger = logging.getLogger(__name__)

# 싱글톤 LLM
_llm = None
_llm_lock = threading.Lock()
# 싱글톤 가드레일
_supervisor_guardrails = None
_guardrails_lock = threading.Lock()

_VALID_INTENTS = {
    "skin_analysis", "recommendation", "consultation",
    "comparison", "product_analysis", "general", "routine",
}


def _get_llm():
    global _llm
    if _llm is None:
        with _llm_lock:
            if _llm is None:
                from graphs.config import GRAPH_CONFIG
                from graphs.llm_factory import get_llm
                _llm = get_llm(temperature=GRAPH_CONFIG["supervisor_temperature"])
    return _llm


def _get_supervisor_guardrails():
    """Supervisor 가드레일 싱글톤"""
    global _supervisor_guardrails
    if _supervisor_guardrails is None:
        with _guardrails_lock:
            if _supervisor_guardrails is None:
                _supervisor_guardrails = SupervisorGuardrails()
    return _supervisor_guardrails


# ──────────────────────────────────────────────
# Planning LLM 캐싱
# ──────────────────────────────────────────────

class PlanningCache:
    """Planning 결과 LRU 캐시 (메모리 기반, thread-safe)"""

    def __init__(self, max_size: int = 1000):
        self._cache: OrderedDict = OrderedDict()
        self._max_size = max_size
        self._lock = threading.Lock()

    def _make_key(self, last_msg: str, context: dict) -> str:
        """
        캐시 키 생성 (메시지 + 상태 fingerprint)

        메시지 정규화로 캐시 히트율 향상:
        - "봄철 화장품을 추천해줘" vs "봄철 화장품 추천해줘" → 동일 키
        - "여드름에 좋은 세럼" vs "여드름 좋은 세럼" → 동일 키
        """
        # 메시지 정규화: 소문자 + 한국어 조사 제거
        normalized = re.sub(r'[은는이가을를에게서의도와]', '', last_msg.lower())

        context_parts = [
            str(bool(context.get("has_image"))),
            str(context.get("consultation_active")),
            str(sorted(context.get("conditions") or [])),
            context.get("current_agent", ""),
        ]
        key_str = normalized + "|" + "|".join(context_parts)
        return hashlib.md5(key_str.encode()).hexdigest()

    def get(self, last_msg: str, context: dict) -> dict | None:
        """캐시 조회 (LRU 갱신)"""
        key = self._make_key(last_msg, context)
        with self._lock:
            if key in self._cache:
                self._cache.move_to_end(key)
                return self._cache[key]
        return None

    def set(self, last_msg: str, context: dict, result: dict):
        """캐시 저장 (LRU 제거)"""
        key = self._make_key(last_msg, context)
        with self._lock:
            self._cache[key] = result
            if len(self._cache) > self._max_size:
                self._cache.popitem(last=False)


_planning_cache = PlanningCache()


# ──────────────────────────────────────────────
# Fast Path: 키워드 기반 분류
# ──────────────────────────────────────────────

_PRODUCT_KEYWORDS = {"제품", "성분", "화장품", "라벨", "뒷면", "성분표", "ingredient", "product"}
_SKIN_KEYWORDS = {"피부", "얼굴", "skin", "face", "트러블", "여드름", "모공", "주름"}

# Fast Path 확장: 추가 키워드 사전
_RECOMMENDATION_KEYWORDS = {
    "추천", "제품 추천", "뭔가 추천", "좋은 제품",
    "세럼", "크림", "토너", "앰플", "마스크", "클렌징",
}
_COMPARISON_KEYWORDS = {"비교", "뭐가 더", "어떤 게 낫", "차이", "vs"}
_ROUTINE_KEYWORDS = {"도포", "순서", "루틴", "사용법", "아침 저녁"}


def _classify_image_type(user_message: str) -> str:
    """
    이미지 업로드 시 메시지 키워드로 유형 분류.

    제품 키워드(성분, 화장품, 라벨 등)가 피부 키워드(피부, 얼굴 등)보다
    많으면 product_analysis, 그 외는 skin_analysis로 분류.
    키워드가 동일하거나 없으면 skin_analysis (더 일반적인 사용 사례이므로).
    """
    msg_lower = user_message.lower()
    product_score = sum(1 for kw in _PRODUCT_KEYWORDS if kw in msg_lower)
    skin_score = sum(1 for kw in _SKIN_KEYWORDS if kw in msg_lower)

    if product_score > skin_score:
        return "product_analysis"
    return "skin_analysis"


def _classify_by_keywords(user_message: str, state: AgentState) -> str | None:
    """
    키워드 기반 직접 라우팅 (이미지 없는 경우만).

    빠른 패턴 매칭으로 Planning LLM 호출 없이 즉시 라우팅.
    이미지가 있으면 None 반환 (기존 로직 사용).
    """
    if state.get("image_path"):
        return None  # 이미지 있으면 기존 로직

    msg_lower = user_message.lower()

    # 비교 요청 감지
    if any(kw in msg_lower for kw in _COMPARISON_KEYWORDS):
        return "comparison"

    # 루틴 가이드 요청 (추천 결과 있을 때만 → 전용 Routine Agent)
    if (any(kw in msg_lower for kw in _ROUTINE_KEYWORDS) and
        state.get("recommendations")):
        return "routine"

    # 추천 요청
    if any(kw in msg_lower for kw in _RECOMMENDATION_KEYWORDS):
        # 피부 정보 있으면 바로 추천
        if state.get("vlm_input") or state.get("skin_analysis"):
            return "recommendation"
        # 피부 정보 없으면 상담으로 유도
        return "consultation"

    return None  # Planning으로 폴백


# ──────────────────────────────────────────────
# ReAct: Observe (규칙 기반 검증)
# ──────────────────────────────────────────────

def _observe_plan(parsed: dict, state: AgentState) -> str | None:
    """
    ReAct Observe 단계: 계획의 타당성을 규칙 기반으로 검증.

    검증 규칙 (각 규칙이 존재하는 이유):
    1. 유효하지 않은 intent → LLM이 프롬프트 범위 밖의 값을 생성했을 때
    2. 이미지 필수 에이전트에 이미지 없음 → 물리적으로 실행 불가능
    3. 추천인데 피부 데이터 없음 → 추천 엔진이 조건 없이 동작할 수 없음
    4. JSON 파싱 실패 → LLM이 형식을 지키지 않았을 때

    Returns: 관찰 문자열 (문제 있을 때) 또는 None (유효할 때)
    """
    intent = parsed.get("intent", "")
    has_image = bool(state.get("image_path"))
    has_analysis = bool(state.get("skin_analysis"))
    has_conditions = bool(state.get("derived_conditions"))

    # Rule 1: 유효하지 않은 intent
    if not intent or intent not in _VALID_INTENTS:
        return (
            f"'{intent}'는 유효한 에이전트가 아닙니다. "
            f"사용 가능: {', '.join(sorted(_VALID_INTENTS))}. "
            f"사용자의 의도에 가장 가까운 에이전트를 다시 선택하세요."
        )

    # Rule 2: 이미지 필수 에이전트인데 이미지 없음
    if intent == "skin_analysis" and not has_image:
        return (
            "skin_analysis를 선택했지만 이미지가 업로드되지 않았습니다. "
            "이미지 없이 피부 분석은 불가능합니다. "
            "사용자의 피부 고민을 대화로 파악하려면 consultation을, "
            "일반 질문이면 general을 선택하세요."
        )

    if intent == "product_analysis" and not has_image:
        return (
            "product_analysis를 선택했지만 이미지가 업로드되지 않았습니다. "
            "제품 사진 없이 성분 분석은 불가능합니다. "
            "사용자에게 이미지 업로드를 안내하려면 general을 선택하세요."
        )

    # Rule 3: 추천인데 피부 정보가 전혀 없음
    if intent == "recommendation" and not has_analysis and not has_conditions:
        return (
            "recommendation을 선택했지만 피부 조건 정보가 없습니다. "
            "추천 엔진은 conditions(피부 상태)가 필수입니다. "
            "먼저 consultation으로 피부 상태를 파악하거나, "
            "이미지가 있다면 skin_analysis를 선택하세요."
        )

    # Rule 4: JSON이 비어있음 (파싱 실패)
    if not parsed or len(parsed) < 2:
        return "JSON 응답이 올바르게 파싱되지 않았습니다. 형식을 지켜서 다시 응답하세요."

    return None  # 검증 통과


# ──────────────────────────────────────────────
# Context Builder
# ──────────────────────────────────────────────

def _build_context(state: AgentState) -> dict:
    """Planning/ReAct에 필요한 컨텍스트 정보 수집"""
    vlm_input = state.get("vlm_input") or {}
    skin_analysis = state.get("skin_analysis") or {}
    conditions = vlm_input.get("conditions", []) or skin_analysis.get("conditions_en", [])

    return {
        "has_image": "Yes" if state.get("image_path") else "No",
        "has_analysis": "Yes" if skin_analysis else "No",
        "conditions": ", ".join(conditions) if conditions else "없음",
        "skin_type": vlm_input.get("skin_type", "미확인"),
        "consultation_active": "Yes" if (
            state.get("current_agent") == "consultation"
            and not state.get("consultation_complete", True)
        ) else "No",
        "preferred_category": state.get("preferred_category") or "없음",
        "has_recommendations": "Yes" if state.get("recommendations") else "No",
        "turn_count": str(len(state.get("messages", []))),
    }


# ──────────────────────────────────────────────
# Supervisor Node (메인 라우팅)
# ──────────────────────────────────────────────

@get_observer().track("supervisor")
def supervisor_node(state: AgentState) -> dict:
    """
    Planning + ReAct 기반 의도 분류 & 라우팅 노드.

    처리 순서:
    1. Fast path 체크 (이미지 키워드, 상담 연속)
    2. Planning: LLM CoT 추론으로 에이전트 선택
    3. Observe: 규칙 기반 검증
    4. Correct: 검증 실패 시 LLM 재추론 (최대 1회)
    5. Final guard: 재추론 후에도 실패하면 하드코딩 폴백
    """
    # 마지막 사용자 메시지 추출
    last_msg = ""
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            last_msg = msg.content
            break

    # ── Fast path: 이미지 업로드됨 ──
    if state.get("image_path"):
        target = _classify_image_type(last_msg)
        # 복합 요청 감지: 이미지 + 추천 키워드가 함께 있으면 후속 추천 안내
        followup = ""
        recommend_keywords = {"추천", "알려줘", "뭐가 좋"}
        if any(kw in last_msg for kw in recommend_keywords):
            followup = "피부 분석이 완료되면 분석 결과를 바탕으로 제품을 추천받으실 수 있습니다."

        logger.info(f"[Supervisor] Fast path (image): {target}, followup={bool(followup)}")
        return {
            "next_agent": target,
            "current_agent": "supervisor",
            "plan_reasoning": f"이미지 감지 → 키워드 분류(제품:{sum(1 for kw in _PRODUCT_KEYWORDS if kw in last_msg.lower())}, 피부:{sum(1 for kw in _SKIN_KEYWORDS if kw in last_msg.lower())}) → {target}",
            "suggested_next_step": followup or None,
        }

    # ── Fast path: 상담 진행 중 ──
    if not state.get("consultation_complete", True) and state.get("current_agent") == "consultation":
        logger.info("[Supervisor] Fast path: consultation continuation")
        return {
            "next_agent": "consultation",
            "current_agent": "supervisor",
            "plan_reasoning": "상담이 진행 중(consultation_complete=False)이므로 계속 상담 에이전트로 라우팅",
        }

    # ── Fast path: 키워드 기반 라우팅 ──
    keyword_intent = _classify_by_keywords(last_msg, state)
    if keyword_intent:
        logger.info(f"[Supervisor] Fast path (keywords): {keyword_intent}")
        return {
            "next_agent": keyword_intent,
            "current_agent": "supervisor",
            "plan_reasoning": f"키워드 기반 분류 → {keyword_intent}",
        }

    # ── Step 1: Planning (Reason) ──
    context = _build_context(state)

    # 캐시 조회
    cached_plan = _planning_cache.get(last_msg, context)
    if cached_plan:
        logger.info("[Supervisor] Planning cache HIT")
        parsed = cached_plan
    else:
        # LLM 호출
        prompt = fetch_prompt("supervisor-planning", **context)
        llm = _get_llm()
        response = llm.invoke([
            {"role": "system", "content": prompt},
            {"role": "user", "content": last_msg},
        ])
        parsed = extract_json(response.content)

        # 캐시 저장
        _planning_cache.set(last_msg, context, parsed)
        logger.info("[Supervisor] Planning cache MISS (cached)")

    logger.info(
        f"[Supervisor] Plan: intent={parsed.get('intent')}, "
        f"thinking={str(parsed.get('thinking', ''))[:100]}"
    )

    # ── Step 2: Observe (검증) ──
    # Gemma 4는 추론 능력이 내장되어 있어 단일 Planning으로 충분함.
    # Observe 실패 시 LLM 재추론(ReAct Correct) 없이 바로 하드코딩 폴백 처리.
    observation = _observe_plan(parsed, state)
    if observation:
        logger.warning(f"[Supervisor] Observe failed, hard fallback: {observation[:100]}")
        parsed = {"intent": "general", "thinking": "Observe 검증 실패 → 안전 폴백", "reason": observation}

    # ── 최종 결과 추출 ──
    intent = parsed.get("intent", "general")
    thinking = parsed.get("thinking", "")
    reason = parsed.get("reason", "")
    needs_followup = parsed.get("needs_followup", False)
    followup_suggestion = parsed.get("followup_suggestion", "")

    if intent not in _VALID_INTENTS:
        intent = "general"

    # ── 가드레일 검증 ──
    guardrails = _get_supervisor_guardrails()
    try:
        guardrails.validate(next_agent=intent, state=state)
        logger.info(f"[Supervisor] Guardrail passed: {intent}")
    except GuardrailViolation as e:
        # 가드레일 위반 시 안전한 폴백
        logger.warning(f"[Supervisor] Guardrail violation: {e.message}")
        # 위반 이유를 사용자에게 친절하게 전달
        if "image_required" in e.rule:
            intent = "general"
            followup_suggestion = "해당 기능을 사용하려면 이미지를 업로드해주세요."
        elif "data_required" in e.rule:
            intent = "consultation"
            followup_suggestion = "먼저 피부 상태를 파악하기 위해 상담을 진행하겠습니다."
        else:
            intent = "general"
            followup_suggestion = None

    plan_reasoning = f"[사고] {thinking}\n[결정] {intent} — {reason}" if thinking else reason

    return {
        "next_agent": intent,
        "current_agent": "supervisor",
        "plan_reasoning": plan_reasoning,
        "suggested_next_step": followup_suggestion if needs_followup and followup_suggestion else None,
    }


# ──────────────────────────────────────────────
# Synthesize Node (최종 응답 합성)
# ──────────────────────────────────────────────


# ── 피부 분석 응답 빌더 (LLM 없이 Python으로 표 생성) ──────────────────────────
# VLM이 한국어 표준 카테고리로 출력하므로 영어→한글 매핑 불필요.
# 표준 카테고리별 이모지만 부여한다.
_COND_EMOJI = {
    "주름": "👵", "색소침착": "✨", "잡티": "✨", "모공": "🔍",
    "건조": "💧", "홍조": "🌹", "여드름": "🔴", "탄력저하": "🎈",
    "각질": "🌫️", "칙칙함": "🌥️", "민감성": "⚠️", "피지과다": "💦",
}
_SEV_BADGE = {"Mild": "🟡 경미", "Moderate": "🟠 중간", "Severe": "🔴 심각"}


def _build_skin_analysis_response(state: dict) -> str:
    """피부 분석 채팅 버블용 간결 요약.

    상세 진단표·진행바·추천 성분은 프론트엔드 SkinAnalysisCard가
    structured data(condition_details)로 렌더링하므로, 버블에는
    한 줄 요약과 다음 행동 안내만 둔다 (마크다운 표 깨짐 방지).
    """
    skin = state["skin_analysis"]
    vlm_input = state.get("vlm_input") or {}

    skin_type = vlm_input.get("skin_type") or "미확인"
    conditions_ko = vlm_input.get("conditions", [])
    cond_str = ", ".join(conditions_ko) if conditions_ko else "특이사항 없음"

    return (
        f"피부 분석을 완료했어요! 😊\n\n"
        f"**{skin_type}** 피부에서 **{cond_str}** 등이 확인되었습니다. "
        f"아래 카드에서 항목별 상세 분석과 추천 관리 성분을 확인하실 수 있어요.\n\n"
        f"💡 분석 결과를 바탕으로 맞춤 제품을 추천받아 보세요!"
    )


@get_observer().track("synthesize")
def synthesize_node(state: AgentState) -> dict:
    """
    최종 응답 합성 노드.

    하위 에이전트 결과를 사용자 친화적 한국어 응답으로 변환.
    Planning의 후속 조치 제안이 있으면 응답 끝에 추가.
    """
    # 에러가 있으면 에러 응답
    if state.get("error"):
        response_text = f"죄송합니다, 처리 중 문제가 발생했습니다: {state['error']}"
        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
        }

    agent = state.get("current_agent", "")

    # -- 상담 진행 중 (아직 완료 안됨) 거나 다른 에이전트에서 상담으로 폴백한 경우 --
    if not state.get("consultation_complete", True):
        msgs = state.get("messages", [])
        last_ai = ""
        for msg in reversed(msgs):
            if isinstance(msg, AIMessage):
                last_ai = msg.content
                break
        if last_ai:
            return {"final_response": last_ai}

    # -- general 의도 --
    if state.get("next_agent") == "general":
        llm = _get_llm()
        msgs = state.get("messages", [])

        # 일반 질문 응답 (루틴 요청은 routine 노드로 분리됨)
        compression_template = fetch_prompt_template("supervisor-compression")
        compressed = compress_messages(msgs, llm, compression_template, max_turns=20, keep_recent=6)
        system_msg = {"role": "system", "content": fetch_prompt("supervisor-general-response")}
        chat_msgs = [system_msg] + [
            {"role": "user" if isinstance(m, HumanMessage) else "assistant", "content": m.content}
            for m in compressed[-6:]
        ]
        response = llm.invoke(chat_msgs)
        response_text = response.content

        suggested = state.get("suggested_next_step")
        if suggested:
            response_text += f"\n\n💡 {suggested}"

        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
        }

    # -- 추천 결과가 있고, 이번 턴에 새로 생성된 경우: 간결한 요약 생성 --
    # 이유: 제품 상세 정보는 프론트엔드 RecommendationCard가 구조화된 데이터로 표시
    # LLM이 같은 내용을 텍스트로 반복할 필요 없음
    # 조건: current_agent가 recommendation일 때만 (이전 세션에서 복원된 recs는 제외)
    recs = state.get("recommendations", [])
    if recs and agent == "recommendation":
        skin = state.get("skin_analysis") or {}
        vlm_input = state.get("vlm_input") or {}
        conditions = vlm_input.get("conditions", []) or skin.get("conditions_en", [])

        skin_context = (
            f"피부 타입: {vlm_input.get('skin_type', '미확인')}, "
            f"피부 고민: {', '.join(conditions) if conditions else '미확인'}, "
            f"심각도: {skin.get('severity', '미확인')}"
        )

        warnings = state.get("cross_product_warnings", [])
        synergies = state.get("cross_product_synergies", [])
        warnings_text = ""
        synergies_text = ""
        if warnings:
            warn_items = [f"  - {w.get('ingredient_a','')}&{w.get('ingredient_b','')}: {w.get('reason','')}"
                          for w in warnings[:3]]
            warnings_text = "- 성분 충돌 주의:\n" + "\n".join(warn_items)
        if synergies:
            syn_items = [f"  - {s.get('ingredient_a','')}&{s.get('ingredient_b','')}: {s.get('reason','')}"
                         for s in synergies[:3]]
            synergies_text = "- 성분 시너지:\n" + "\n".join(syn_items)

        llm = _get_llm()
        prompt = fetch_prompt(
            "supervisor-recommendation-summary",
            skin_context=skin_context,
            rec_count=len(recs),
            warnings_text=warnings_text,
            synergies_text=synergies_text,
        )
        response = llm.invoke([{"role": "user", "content": prompt}])
        response_text = response.content

        # 추천 후 루틴 가이드 제안
        # 근거: 추천 결과를 받은 사용자의 자연스러운 다음 질문은 "어떻게 써야 하나"
        response_text += "\n\n💡 추천 제품의 사용 순서와 루틴이 궁금하시면 말씀해주세요!"

        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
        }

    # -- 피부 분석 완료 직후: Python으로 직접 표 형식 응답 생성 (LLM 호출 제거) --
    # VLM이 이미 condition_details + vlm_raw 구조화 데이터를 반환하므로
    # 추가 LLM 호출(~50초) 없이 Python 파싱으로 즉시 표 생성
    if agent == "skin_analysis" and state.get("skin_analysis"):
        response_text = _build_skin_analysis_response(state)
        suggested = state.get("suggested_next_step")
        if suggested:
            response_text += f"\n\n💡 {suggested}"
        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
        }

    # -- 분석/비교/상담 결과 합성 (추천 없음) --
    result_parts = []

    skin = state.get("skin_analysis")
    vlm_input = state.get("vlm_input")
    if skin:
        result_parts.append(f"피부 분석: 조건={skin.get('conditions_en', [])}, "
                          f"심각도={skin.get('severity', 'Unknown')}")
    if vlm_input:
        result_parts.append(f"피부타입: {vlm_input.get('skin_type', '정상')}, "
                          f"한국어 조건: {vlm_input.get('conditions', [])}")

    comp = state.get("comparison_result")
    if comp:
        result_parts.append(f"비교 분석:\n{comp.get('comparison_text', '')}")

    if state.get("consultation_summary"):
        result_parts.append(f"상담 요약: {state['consultation_summary']}")

    if not result_parts:
        response_text = "분석 결과가 없습니다. 이미지를 업로드하거나 피부 고민을 알려주세요."
        return {
            "final_response": response_text,
            "messages": [AIMessage(content=response_text)],
        }

    agent_result = "\n\n".join(result_parts)

    llm = _get_llm()
    prompt = fetch_prompt("supervisor-synthesis", agent_result=agent_result)
    response = llm.invoke([{"role": "user", "content": prompt}])
    response_text = response.content

    suggested = state.get("suggested_next_step")
    if suggested:
        response_text += f"\n\n💡 {suggested}"

    return {
        "final_response": response_text,
        "messages": [AIMessage(content=response_text)],
    }
