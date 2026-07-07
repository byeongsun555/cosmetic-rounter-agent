"""
피부분석 Agent
VLMSkinAnalyzer(로컬 GPU) 또는 VLMHttpClient(SGLang HTTP)를 래핑합니다.

VLM_BACKEND 환경변수:
  "sglang" (기본값) → SGLang HTTP API (tp=3, GPU 5,6,7)
  "local"          → 기존 transformers 직접 로딩 (폴백)
"""

import logging
import os
import threading

from langchain_core.messages import AIMessage

from graphs.state import AgentState
from harness.context import get_observer

logger = logging.getLogger(__name__)

# VLM 백엔드 선택 (환경변수)
_VLM_BACKEND = os.environ.get("VLM_BACKEND", "sglang").lower()

# ── 로컬(transformers) 모드용 ─────────────────────────────────────
_gpu_lock = threading.Lock()
_GPU_TIMEOUT = int(os.environ.get("GPU_LOCK_TIMEOUT", "120"))
_vlm_instance = None
_vlm_lock = threading.Lock()


def _acquire_gpu(timeout: int = None):
    t = timeout or _GPU_TIMEOUT
    acquired = _gpu_lock.acquire(timeout=t)
    if not acquired:
        raise RuntimeError(f"GPU 락 획득 실패 (타임아웃 {t}초)")


def _get_vlm(model_path: str):
    """로컬 VLM 싱글톤 (transformers 모드 전용)"""
    global _vlm_instance
    if _vlm_instance is None:
        with _vlm_lock:
            if _vlm_instance is None:
                from core.vlm_analyzer import VLMSkinAnalyzer
                _vlm_instance = VLMSkinAnalyzer(model_path=model_path)
    return _vlm_instance


# ── SGLang HTTP 모드용 ────────────────────────────────────────────
_vlm_http_instance = None
_vlm_http_lock = threading.Lock()


def _get_vlm_http():
    """SGLang HTTP 클라이언트 싱글톤"""
    global _vlm_http_instance
    if _vlm_http_instance is None:
        with _vlm_http_lock:
            if _vlm_http_instance is None:
                from core.vlm_http_client import VLMHttpClient
                _vlm_http_instance = VLMHttpClient()
    return _vlm_http_instance


@get_observer().track("skin_analysis")
def skin_analysis_node(state: AgentState) -> dict:
    """
    피부 이미지 분석 노드

    입력: state["image_path"]
    출력: vlm_raw, skin_analysis, vlm_input
    """
    image_path = state.get("image_path")
    if not image_path:
        return {
            "error": "분석할 이미지가 제공되지 않았습니다.",
            "current_agent": "skin_analysis",
        }

    logger.info("피부 분석 시작 image=%s backend=%s", image_path, _VLM_BACKEND)

    # ── SGLang HTTP 모드 ──────────────────────────────────────────
    if _VLM_BACKEND == "sglang":
        try:
            vlm_http = _get_vlm_http()
            result = vlm_http.analyze_skin(image_path)
            if "error" in result:
                raise RuntimeError(result["error"])
        except Exception as e:
            logger.error("SGLang VLM 분석 실패, Consultation으로 폴백: %s", e)
            fallback_message = (
                "이미지 분석에 일시적인 문제가 발생했습니다. 😊\n\n"
                "대신 몇 가지 질문을 통해 피부 상태를 파악하고 맞춤 제품을 추천해드리겠습니다. "
                "피부 타입(지성/건성/복합성 등)과 주요 고민(여드름/주름/건조 등)을 알려주세요."
            )
            return {
                "final_response": fallback_message,
                "messages": [AIMessage(content=fallback_message)],
                "next_agent": "consultation",
                "current_agent": "skin_analysis",
                "consultation_active": True,
                "consultation_complete": False,
            }

    # ── 로컬 transformers 모드 (폴백) ────────────────────────────
    else:
        from graphs.config import GRAPH_CONFIG
        vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])

        try:
            _acquire_gpu()
            try:
                result = vlm.analyze_skin(image_path)
            finally:
                _gpu_lock.release()

            if "error" in result:
                raise RuntimeError(result["error"])

        except Exception as e:
            error_msg = str(e)
            logger.error("피부 분석 실패, Consultation으로 폴백: %s", error_msg)
            fallback_message = (
                "이미지 분석에 일시적인 문제가 발생했습니다. 😊\n\n"
                "대신 몇 가지 질문을 통해 피부 상태를 파악하고 맞춤 제품을 추천해드리겠습니다. "
                "피부 타입(지성/건성/복합성 등)과 주요 고민(여드름/주름/건조 등)을 알려주세요."
            )
            return {
                "final_response": fallback_message,
                "messages": [AIMessage(content=fallback_message)],
                "next_agent": "consultation",
                "current_agent": "skin_analysis",
                "consultation_active": True,
                "consultation_complete": False,
            }

    # vlm_input에 사용자 입력 우선 적용
    vlm_input = result.get("vlm_input", {})
    if state.get("user_skin_type"):
        vlm_input["skin_type"] = state["user_skin_type"]
    if state.get("user_concerns"):
        vlm_input["concerns"] = state["user_concerns"]
    if state.get("user_sensitivity"):
        vlm_input["sensitivity"] = state["user_sensitivity"]

    logger.info(
        "피부 분석 완료 conditions=%s severity=%s",
        result.get("conditions", []), result.get("severity"),
    )

    # 추천 성분 — 부형제/방부제 제외 후 효능 매핑 (hover 툴팁용)
    _NON_ACTIVE = {
        "페녹시에탄올", "정제수", "에탄올", "글리세린", "부틸렌글라이콜",
        "1,2-헥산다이올", "잔탄검", "카보머", "다이소듐이디티에이",
        "페놀릭 화합물", "방부제", "물",
    }
    recommended = [
        i.strip() for i in result.get("recommendations", [])
        if i.strip() and len(i.strip()) > 1 and i.strip() not in _NON_ACTIVE
    ]
    from core.ingredient_efficacy import build_efficacy_map
    efficacy = build_efficacy_map(recommended)

    return {
        "vlm_raw": result.get("raw_response", ""),
        "skin_analysis": {
            "conditions_en": result.get("conditions", []),
            "severity": result.get("severity", "Unknown"),
            "recommended_ingredients_en": recommended,
            "condition_details": result.get("condition_details", []),
            "ingredient_efficacy": efficacy,
        },
        "vlm_input": vlm_input,
        "current_agent": "skin_analysis",
    }
