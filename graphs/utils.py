"""LangGraph 에이전트 공유 유틸리티"""

import json
import logging
import re
from functools import lru_cache

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

logger = logging.getLogger(__name__)


def extract_json(text: str) -> dict:
    """LLM 응답에서 JSON 추출 (3단계 fallback)

    1. ```json ... ``` 코드 블록
    2. 중첩 JSON 객체 (1레벨)
    3. 최소 평탄 JSON 객체
    """
    # 1) ```json ... ``` 블록
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1))
        except json.JSONDecodeError:
            pass
    # 2) 중첩 JSON (1레벨)
    match = re.search(r"\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    # 3) 최소 JSON
    match = re.search(r"\{[^{}]*\}", text)
    if match:
        try:
            return json.loads(match.group(0))
        except json.JSONDecodeError:
            pass
    return {}


def compress_messages(messages: list, llm, compression_prompt: str, max_turns: int = 20, keep_recent: int = 6) -> list:
    """장기 대화 메시지 요약 압축 (Conversation Buffer Memory)

    max_turns 초과 시 오래된 메시지를 LLM으로 요약하여 단일 SystemMessage로 대체.
    실패 시 graceful degradation — 최근 keep_recent 메시지만 반환.

    Args:
        messages: 전체 메시지 리스트
        llm: 요약에 사용할 LLM 인스턴스
        compression_prompt: 요약 프롬프트 (history 포맷 변수 포함)
        max_turns: 이 수를 초과하면 압축 트리거 (기본 20)
        keep_recent: 압축 후 유지할 최근 메시지 수 (기본 6)
    """
    if len(messages) <= max_turns:
        return messages

    to_summarize = messages[:-keep_recent]
    recent = messages[-keep_recent:]

    # 요약 대상 텍스트 구성
    history_lines = []
    for msg in to_summarize:
        if isinstance(msg, HumanMessage):
            history_lines.append(f"사용자: {msg.content}")
        elif isinstance(msg, AIMessage):
            history_lines.append(f"어시스턴트: {msg.content}")
        elif isinstance(msg, SystemMessage):
            history_lines.append(f"[시스템 요약]: {msg.content}")
    history_text = "\n".join(history_lines)

    try:
        summary_response = llm.invoke([{"role": "user", "content": compression_prompt.format(history=history_text)}])
        summary_text = summary_response.content.strip()
        logger.info(f"[compress_messages] {len(to_summarize)}개 메시지 → 요약 압축 완료")
        return [SystemMessage(content=f"[이전 대화 요약]\n{summary_text}")] + recent
    except Exception as e:
        logger.warning(f"[compress_messages] 요약 실패, 폴백 적용: {e}")
        return recent
