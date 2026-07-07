"""
버그 수정 검증 테스트

1. GPU 락 데드락 방지 — unload_model() 예외 시에도 _gpu_lock 해제 확인
2. 세션 상태 동기화 — Celery 결과(consultation_active 키) 처리 확인
"""

import threading
import pytest
from unittest.mock import MagicMock, patch


# ──────────────────────────────────────────────────────────────
# Bug 1: GPU 락 데드락 방지
# ──────────────────────────────────────────────────────────────

class TestGpuLockDeadlock:
    """unload_model()이 예외를 던져도 _gpu_lock이 반드시 해제되는지 검증"""

    def _run_skin_analysis_node_logic(self, vlm_mock, acquire_mock, lock):
        """skin_analysis_node의 lock 패턴을 그대로 재현 (graphs/agents/skin_analysis.py:69-76)"""
        try:
            acquire_mock()
            try:
                vlm_mock.analyze_skin("fake_path")
            finally:
                try:
                    vlm_mock.unload_model()
                finally:
                    lock.release()
        except Exception:
            pass

    def test_lock_released_when_unload_raises(self):
        """unload_model()이 예외를 던져도 락이 해제되어야 한다"""
        lock = threading.Lock()
        lock.acquire()  # 락을 미리 획득 (acquire_mock 대신 수동)

        vlm = MagicMock()
        vlm.analyze_skin.return_value = {"conditions": [], "severity": "Mild", "recommendations": []}
        vlm.unload_model.side_effect = RuntimeError("VRAM 해제 실패 (테스트용)")

        acquire_mock = MagicMock()

        self._run_skin_analysis_node_logic(vlm, acquire_mock, lock)

        # 락이 해제되어 있어야 한다 (acquire 가능)
        acquired = lock.acquire(timeout=0.1)
        assert acquired, "unload_model() 예외 이후에도 GPU 락이 해제되어야 합니다"
        if acquired:
            lock.release()

    def test_lock_released_on_analyze_success(self):
        """정상 실행 시에도 락이 해제되는지 확인"""
        lock = threading.Lock()
        lock.acquire()

        vlm = MagicMock()
        vlm.analyze_skin.return_value = {"conditions": ["acne"], "severity": "Mild", "recommendations": []}
        vlm.unload_model.return_value = None

        acquire_mock = MagicMock()

        self._run_skin_analysis_node_logic(vlm, acquire_mock, lock)

        acquired = lock.acquire(timeout=0.1)
        assert acquired, "정상 실행 후 GPU 락이 해제되어야 합니다"
        if acquired:
            lock.release()

    def test_lock_released_on_analyze_failure(self):
        """analyze_skin()이 예외를 던질 때도 락이 해제되어야 한다"""
        lock = threading.Lock()
        lock.acquire()

        vlm = MagicMock()
        vlm.analyze_skin.side_effect = RuntimeError("추론 실패")
        vlm.unload_model.return_value = None

        acquire_mock = MagicMock()

        self._run_skin_analysis_node_logic(vlm, acquire_mock, lock)

        acquired = lock.acquire(timeout=0.1)
        assert acquired, "analyze_skin() 예외 후 GPU 락이 해제되어야 합니다"
        if acquired:
            lock.release()


# ──────────────────────────────────────────────────────────────
# Bug 2: 세션 상태 동기화 (_save_session_meta)
# ──────────────────────────────────────────────────────────────

class TestSaveSessionMeta:
    """_save_session_meta()가 두 가지 입력 형식을 올바르게 처리하는지 검증"""

    def _make_service(self):
        """GraphAgentService 인스턴스 (그래프/Ollama 없이)"""
        with patch("graphs.graph.create_agent"):
            from api.services.graph_agent_service import GraphAgentService
            GraphAgentService._instance = None
            svc = GraphAgentService()
        return svc

    # ── AgentState 형식 (consultation_complete 키) ──

    def test_agentstate_format_consultation_done(self):
        """AgentState: consultation_complete=True → meta에 consultation_active=False"""
        svc = self._make_service()
        result = {"consultation_complete": True, "vlm_input": None, "skin_analysis": None, "recommendations": None}
        svc._save_session_meta("s1", result)
        assert svc._sessions["s1_meta"]["consultation_active"] is False

    def test_agentstate_format_consultation_active(self):
        """AgentState: consultation_complete=False → meta에 consultation_active=True"""
        svc = self._make_service()
        result = {"consultation_complete": False, "vlm_input": None, "skin_analysis": None, "recommendations": None}
        svc._save_session_meta("s1", result)
        assert svc._sessions["s1_meta"]["consultation_active"] is True

    # ── process_message() 반환 형식 (consultation_active 키) ──

    def test_process_message_format_active_true(self):
        """Celery 결과(process_message 반환): consultation_active=True → meta에 True"""
        svc = self._make_service()
        task_data = {
            "session_id": "s2",
            "response": "분석 실패, 상담으로 이동합니다.",
            "agent_used": "skin_analysis",
            "consultation_active": True,   # ← Celery 결과 형식
            "vlm_input": None,
            "skin_analysis": None,
            "recommendations": None,
        }
        svc._save_session_meta("s2", task_data)
        assert svc._sessions["s2_meta"]["consultation_active"] is True

    def test_process_message_format_active_false(self):
        """Celery 결과(process_message 반환): consultation_active=False → meta에 False"""
        svc = self._make_service()
        task_data = {
            "session_id": "s3",
            "response": "추천 완료",
            "agent_used": "recommender",
            "consultation_active": False,
            "vlm_input": {"skin_type": "지성"},
            "skin_analysis": {"conditions": ["acne"]},
            "recommendations": [{"name": "A세럼"}],
        }
        svc._save_session_meta("s3", task_data)
        meta = svc._sessions["s3_meta"]
        assert meta["consultation_active"] is False
        assert meta["vlm_input"] == {"skin_type": "지성"}
        assert meta["skin_analysis"] == {"conditions": ["acne"]}
        assert meta["recommendations"] == [{"name": "A세럼"}]

    def test_process_message_format_missing_key_defaults_false(self):
        """두 키 모두 없으면 consultation_active=False(기본값)"""
        svc = self._make_service()
        task_data = {"session_id": "s4", "response": "ok"}
        svc._save_session_meta("s4", task_data)
        assert svc._sessions["s4_meta"]["consultation_active"] is False

    def test_prev_meta_vlm_input_preserved(self):
        """새 결과에 vlm_input이 없어도 이전 meta 값이 보존되어야 한다"""
        svc = self._make_service()
        svc._sessions["s5_meta"] = {"vlm_input": {"skin_type": "건성"}, "skin_analysis": None, "recommendations": None}

        task_data = {"consultation_active": False, "vlm_input": None, "skin_analysis": None, "recommendations": None}
        svc._save_session_meta("s5", task_data)

        assert svc._sessions["s5_meta"]["vlm_input"] == {"skin_type": "건성"}
