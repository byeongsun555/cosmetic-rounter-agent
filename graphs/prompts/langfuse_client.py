"""
Langfuse 프롬프트 관리 클라이언트

모든 에이전트 프롬프트를 Langfuse Prompt Management에서 fetch합니다.
대시보드(http://localhost:3001 → Prompts)에서 코드 재배포 없이 프롬프트를 수정·버전 관리할 수 있습니다.

사용법:
    from graphs.prompts.langfuse_client import fetch_prompt, fetch_prompt_template

    # 변수 치환 후 완성된 문자열 반환 (대부분의 에이전트)
    text = fetch_prompt("supervisor-planning", has_image="Yes", conditions="여드름")

    # Python .format() 호환 템플릿 문자열 반환
    # compress_messages() 등 내부에서 .format(history=...) 을 호출하는 유틸에 전달할 때 사용
    template = fetch_prompt_template("supervisor-compression")
    compress_messages(msgs, llm, template, ...)

등록된 프롬프트 목록:
    supervisor-planning              PLANNING_PROMPT
    supervisor-synthesis             SYNTHESIS_PROMPT
    supervisor-recommendation-summary RECOMMENDATION_SUMMARY_PROMPT
    supervisor-general-response      GENERAL_RESPONSE_PROMPT
    supervisor-compression           COMPRESSION_PROMPT
    supervisor-routine-guide         ROUTINE_GUIDE_PROMPT (deprecated)
    supervisor-intent-classification INTENT_CLASSIFICATION_PROMPT (미사용)
    consultation-system              CONSULTATION_SYSTEM_PROMPT
    consultation-extraction          EXTRACTION_PROMPT
    comparison-compare               COMPARISON_PROMPT
    comparison-product-search        PRODUCT_SEARCH_PROMPT
    product-ingredient-extraction    PRODUCT_INGREDIENT_EXTRACTION_PROMPT
    product-analysis-synthesis       PRODUCT_ANALYSIS_SYNTHESIS_PROMPT
    routine-agent                    ROUTINE_AGENT_PROMPT

긴급 폴백:
    Langfuse 서버 장애 시 → graphs/prompts/*.py 주석 해제 후 에이전트에서 직접 import
"""

import logging
import os

logger = logging.getLogger(__name__)

_client = None


def _get_client():
    """Langfuse 싱글톤 클라이언트 반환. 프로세스당 한 번만 초기화."""
    global _client
    if _client is None:
        from langfuse import Langfuse
        _client = Langfuse(
            public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
            secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
            host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
        )
    return _client


def fetch_prompt(name: str, **variables) -> str:
    """
    Langfuse에서 프롬프트를 fetch하고 변수를 치환하여 완성된 문자열 반환.

    Args:
        name: Langfuse 프롬프트 이름 (예: "supervisor-planning")
        **variables: 프롬프트 변수 (예: has_image="Yes", conditions="여드름")

    Returns:
        변수가 치환된 완성된 프롬프트 문자열

    Cache:
        300초(5분) SDK 캐시 — 서버 부하 최소화, 업데이트는 5분 내 자동 반영
    """
    client = _get_client()
    prompt = client.get_prompt(name, cache_ttl_seconds=300)
    if variables:
        return prompt.compile(**variables)
    return prompt.compile()


def fetch_prompt_template(name: str) -> str:
    """
    Langfuse에서 프롬프트를 fetch하여 Python .format() 호환 문자열로 반환.

    Langfuse 템플릿 구문 {{var}} → Python {var} 로 변환합니다.
    compress_messages() 유틸처럼 내부에서 .format(history=...) 을 직접 호출하는
    함수에 템플릿을 넘겨야 할 때 사용합니다.

    Args:
        name: Langfuse 프롬프트 이름 (예: "supervisor-compression")

    Returns:
        Python .format() 호환 템플릿 문자열 ({var} 형식)
    """
    client = _get_client()
    prompt = client.get_prompt(name, cache_ttl_seconds=300)
    raw = prompt.prompt  # Langfuse 원본: {{var}} 형식
    # {{var}} → {var} 변환 (Langfuse 구문 → Python .format() 구문)
    return raw.replace("{{", "{").replace("}}", "}")
