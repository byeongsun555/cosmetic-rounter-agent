"""
히스토리 압축 (_compress_history) 테스트

검증 항목:
1. 임계값 미만 → 압축 없이 그대로 반환
2. 임계값 초과 → LLM 요약 호출 + [SystemMessage + 최근 N개] 반환
3. 누적 압축 — 이전 SystemMessage 요약이 다음 요약에 포함
4. LLM 오류 시 → 트리밍 폴백
5. Human/AI 쌍 보존 — keep_recent는 짝수 유지
"""

import os
import pytest
from unittest.mock import MagicMock, patch

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage


def _make_service():
    with patch("graphs.graph.create_agent"):
        from api.services.graph_agent_service import GraphAgentService
        GraphAgentService._instance = None
        return GraphAgentService()


def _make_history(n: int) -> list:
    """Human/AI 쌍 n턴 생성"""
    msgs = []
    for i in range(n):
        msgs.append(HumanMessage(content=f"사용자 메시지 {i+1}"))
        msgs.append(AIMessage(content=f"AI 응답 {i+1}"))
    return msgs  # 총 n*2 개


class TestCompressHistory:

    # ── 1. 임계값 미만 ──────────────────────────────────────────

    def test_no_compression_below_threshold(self):
        """20개 이하 → 압축 없이 그대로"""
        svc = _make_service()
        history = _make_history(10)  # 20개
        result = svc._compress_history(history)
        assert result == history
        assert len(result) == 20

    def test_no_compression_at_exact_threshold(self):
        """정확히 20개 → 압축 안 함"""
        svc = _make_service()
        history = _make_history(10)
        result = svc._compress_history(history)
        assert len(result) == 20

    # ── 2. 임계값 초과 → LLM 요약 ──────────────────────────────

    def test_compression_triggered_above_threshold(self):
        """21개 이상 → LLM 호출하고 [SystemMessage + 최근 8개] 반환"""
        svc = _make_service()
        history = _make_history(11)  # 22개

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="요약: 사용자는 지성 피부, 여드름 고민")

        with patch("graphs.llm_factory.get_llm", return_value=mock_llm):
            result = svc._compress_history(history)

        assert len(result) == 9  # SystemMessage 1 + 최근 8개
        assert isinstance(result[0], SystemMessage)
        assert "[이전 대화 요약]" in result[0].content
        assert "요약: 사용자는 지성 피부" in result[0].content

        # 최근 8개는 원본 그대로
        assert result[1:] == history[-8:]

    def test_llm_called_with_old_messages(self):
        """오래된 메시지(history[:-8])가 요약 대상으로 전달되는지 확인"""
        svc = _make_service()
        history = _make_history(11)  # 22개, 최근 8개 = history[-8:]

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="요약 내용")

        with patch("graphs.llm_factory.get_llm", return_value=mock_llm):
            svc._compress_history(history)

        call_args = mock_llm.invoke.call_args[0][0]
        prompt_content = call_args[0]["content"]

        # 오래된 메시지 내용이 프롬프트에 포함돼야 함
        assert "사용자 메시지 1" in prompt_content
        # 최근 메시지는 요약 대상이 아님 (최근 8개는 직접 유지)
        assert "사용자 메시지 11" not in prompt_content

    # ── 3. 누적 압축 ────────────────────────────────────────────

    def test_cumulative_compression(self):
        """이전 SystemMessage 요약이 다음 요약 대상에 포함"""
        svc = _make_service()

        # 1차 압축 결과: [SystemMessage(요약1)] + 최근 8개
        first_summary = SystemMessage(content="[이전 대화 요약]\n요약1: 지성 피부, 여드름")
        recent_8 = _make_history(4)  # 8개
        compressed_once = [first_summary] + recent_8

        # 여기에 새 메시지 13개 추가 → 총 22개 → 다시 압축 트리거
        new_msgs = _make_history(6) + [HumanMessage(content="세럼 추천해줘")]
        history2 = compressed_once + new_msgs  # 9 + 13 = 22개

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="누적 요약: 지성 피부, 세럼 추천 완료")

        with patch("graphs.llm_factory.get_llm", return_value=mock_llm):
            result = svc._compress_history(history2)

        # 새 SystemMessage가 생성됨
        assert isinstance(result[0], SystemMessage)
        assert "[이전 대화 요약]" in result[0].content

        # 이전 요약(요약1)이 LLM 프롬프트에 포함됐어야 함
        call_content = mock_llm.invoke.call_args[0][0][0]["content"]
        assert "요약1" in call_content

    # ── 4. LLM 오류 → 트리밍 폴백 ──────────────────────────────

    def test_fallback_to_trim_on_llm_error(self):
        """LLM 호출 실패 시 단순 트리밍으로 폴백"""
        svc = _make_service()
        history = _make_history(15)  # 30개

        with patch("graphs.llm_factory.get_llm", side_effect=RuntimeError("Ollama 연결 실패")):
            result = svc._compress_history(history)

        # 폴백: 최근 20개 유지
        assert len(result) == 20
        assert result == history[-20:]
        # SystemMessage 없음
        assert not any(isinstance(m, SystemMessage) for m in result)

    # ── 5. 환경변수 커스텀 ──────────────────────────────────────

    def test_custom_max_messages_env(self, monkeypatch):
        """SESSION_MAX_MESSAGES 환경변수로 임계값 조정"""
        monkeypatch.setenv("SESSION_MAX_MESSAGES", "10")
        monkeypatch.setenv("SESSION_KEEP_RECENT", "4")

        svc = _make_service()
        history = _make_history(6)  # 12개 → 임계값(10) 초과

        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="요약")

        with patch("graphs.llm_factory.get_llm", return_value=mock_llm):
            result = svc._compress_history(history)

        assert len(result) == 5  # SystemMessage 1 + 최근 4개
        assert isinstance(result[0], SystemMessage)

    def test_below_custom_threshold_no_compression(self, monkeypatch):
        """커스텀 임계값 미만 → 압축 없음"""
        monkeypatch.setenv("SESSION_MAX_MESSAGES", "30")

        svc = _make_service()
        history = _make_history(10)  # 20개 < 30

        result = svc._compress_history(history)
        assert result == history
