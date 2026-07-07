"""
LangGraph 에이전트 서비스
세션 관리 (TTL + 최대 개수 제한) + 그래프 실행
"""

import logging
import os
import threading
import time
import uuid
from typing import Optional

from langchain_core.messages import HumanMessage

from graphs.graph import create_agent
from graphs.state import AgentState

logger = logging.getLogger(__name__)


class GraphAgentService:
    """싱글톤 서비스: LangGraph 에이전트 + 세션 관리"""

    _instance = None
    _lock = threading.Lock()

    def __init__(self):
        self._graph = None
        self._graph_lock = threading.Lock()
        self._sessions: dict[str, list] = {}  # session_id → message history
        self._last_activity: dict[str, float] = {}  # session_id → epoch timestamp
        self._sessions_lock = threading.RLock()  # RLock: 같은 스레드에서 재진입 허용
        self._session_ttl = int(os.environ.get("SESSION_TTL_MINUTES", "60")) * 60
        self._max_sessions = int(os.environ.get("MAX_SESSIONS", "1000"))
        self._use_langfuse = bool(os.getenv("LANGFUSE_PUBLIC_KEY"))
        self._compress_failures = 0          # 연속 압축 실패 횟수
        self._compress_fail_ts = 0.0         # 마지막 실패 시각

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def _get_graph(self):
        if self._graph is None:
            with self._graph_lock:
                if self._graph is None:
                    self._graph = create_agent()
        return self._graph

    def _make_langfuse_callback(self, session_id: str):
        """세션별 Langfuse CallbackHandler 반환 (v2 SDK). 키 미설정 시 None."""
        if not self._use_langfuse:
            return None
        try:
            from langfuse.callback import CallbackHandler
            return CallbackHandler(
                public_key=os.getenv("LANGFUSE_PUBLIC_KEY"),
                secret_key=os.getenv("LANGFUSE_SECRET_KEY"),
                host=os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com"),
                session_id=session_id,
                user_id=session_id,
                tags=["cosmetic-multi-agent"],
            )
        except Exception as e:
            logger.warning("Langfuse 콜백 초기화 실패 (트레이싱 비활성화): %s", e)
            return None

    # ── 세션 TTL 관리 ──────────────────────────────────────────

    def _touch_session(self, session_id: str):
        """세션 활동 시간 갱신"""
        with self._sessions_lock:
            self._last_activity[session_id] = time.time()

    def _is_expired(self, session_id: str) -> bool:
        """TTL 초과 여부"""
        with self._sessions_lock:
            last = self._last_activity.get(session_id)
        if last is None:
            return False
        return (time.time() - last) > self._session_ttl

    def _evict_oldest_if_full(self):
        """최대 세션 수 초과 시 가장 오래된 세션 제거"""
        with self._sessions_lock:
            real_sessions = [k for k in self._sessions if not k.endswith("_meta")]
            if len(real_sessions) < self._max_sessions:
                return
            oldest = min(real_sessions, key=lambda sid: self._last_activity.get(sid, 0))
        self.clear_session(oldest)
        logger.info(f"세션 용량 초과로 가장 오래된 세션 제거: {oldest[:8]}...")

    def cleanup_expired_sessions(self):
        """만료 세션 일괄 정리 (백그라운드 스레드에서 호출)"""
        now = time.time()
        with self._sessions_lock:
            expired = [
                sid for sid, last in list(self._last_activity.items())
                if (now - last) > self._session_ttl
            ]
        for sid in expired:
            self.clear_session(sid)
        if expired:
            logger.info(f"만료 세션 {len(expired)}개 정리 완료")

    # ── 메시지 처리 ────────────────────────────────────────────

    async def process_message_stream(
        self,
        message: str,
        session_id: Optional[str] = None,
        image_path: Optional[str] = None,
        skin_type: Optional[str] = None,
        concerns: Optional[list[str]] = None,
        sensitivity: Optional[str] = None,
        comparison_products: Optional[list[str]] = None,
        conditions: Optional[list[str]] = None,
    ):
        """메시지 처리 (스트리밍)"""
        import json
        from langchain_core.messages import AIMessage

        if not session_id:
            session_id = str(uuid.uuid4())

        # 만료 세션 처리
        if self._is_expired(session_id):
            self.clear_session(session_id)

        # 용량 초과 시 가장 오래된 세션 제거
        self._evict_oldest_if_full()

        # 활동 시간 갱신
        self._touch_session(session_id)

        # 세션 히스토리
        with self._sessions_lock:
            history = self._sessions.setdefault(session_id, [])
            history.append(HumanMessage(content=message))

        # 초기 상태 구성
        state: AgentState = self._build_initial_state(
            history, image_path, skin_type, concerns, sensitivity,
            comparison_products, session_id, conditions,
        )

        # 그래프 스트리밍 실행
        # 근거: astream()은 각 노드 실행 후 전체 state 반환 → final_response 보장
        # astream_events()는 이벤트만 반환 → 부분 업데이트로 final_response 누락 가능
        graph = self._get_graph()
        result = {}

        cb = self._make_langfuse_callback(session_id)
        run_config = {"callbacks": [cb]} if cb else {}

        stream_error = None
        disconnected = False
        # 부수 상태 정리(langfuse flush·히스토리 갱신·세션 저장)는 클라이언트 disconnect
        # (GeneratorExit) 시에도 반드시 실행돼야 한다. except Exception은 GeneratorExit를
        # 잡지 못하므로, 정리 로직을 finally로 옮겨 stuck/누수를 방지한다.
        try:
            try:
                # astream으로 노드별 state 업데이트 수신
                async for chunk in graph.astream(state, stream_mode="updates", config=run_config):
                    for node_name, node_output in chunk.items():
                        yield f"data: {json.dumps({'type': 'node_start', 'node': node_name})}\n\n"
                        if isinstance(node_output, dict):
                            result.update(node_output)
                        yield f"data: {json.dumps({'type': 'node_end', 'node': node_name})}\n\n"

            except Exception as e:
                stream_error = e
                logger.error(f"스트리밍 오류: {e}", exc_info=True)
                yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

            # 오류 시에도 complete 이벤트 전송 — 클라이언트 상태머신이 정상 종료되도록
            final_response = result.get("final_response", "")
            final_data = {
                "type": "complete",
                "session_id": session_id,
                "response": final_response,
                "agent_used": result.get("current_agent", "supervisor"),
                "recommendations": result.get("recommendations"),
                "comparison_result": result.get("comparison_result"),
                "consultation_active": not result.get("consultation_complete", True),
                "skin_analysis": result.get("skin_analysis"),
                "vlm_input": result.get("vlm_input"),
                "product_analysis": result.get("product_analysis"),
                "question_options": result.get("question_options"),
            }
            if stream_error:
                final_data["error"] = str(stream_error)
            yield f"data: {json.dumps(final_data)}\n\n"

        except GeneratorExit:
            # 클라이언트가 연결을 끊음 → finally에서 상태 정리 후 재전파
            disconnected = True
            raise

        finally:
            if cb:
                cb.flush()

            final_response = result.get("final_response", "")
            with self._sessions_lock:
                if final_response:
                    history.append(AIMessage(content=final_response))
                elif stream_error or disconnected:
                    # 응답 없이 끝나면(에러/중단) HumanMessage 롤백 — 다음 턴 문맥 오염 방지
                    if history and history[-1].__class__.__name__ == "HumanMessage":
                        history.pop()

            # 세션 상태 저장 (오류/중단 시에도 부분 결과 저장)
            self._save_session_meta(session_id, result)

    def _compress_history(self, history: list) -> list:
        """
        히스토리 압축 — 오래된 메시지를 LLM으로 요약 후 SystemMessage로 교체

        임계값(SESSION_MAX_MESSAGES, 기본 20)을 초과하면:
          1. 오래된 부분(history[:-KEEP_RECENT])을 LLM으로 요약
          2. [SystemMessage(요약)] + [최근 KEEP_RECENT개] 반환
          3. 이후 다시 임계값 초과 시 이전 요약을 포함해 재요약 (누적 압축)

        num_ctx=16384 기준:
          요약 메시지 ~500 + 추천 결과 ~2,000 + 최근 8턴 ~4,800 ≈ 7,300 토큰 → 여유
        """
        max_messages = int(os.environ.get("SESSION_MAX_MESSAGES", "20"))
        keep_recent = int(os.environ.get("SESSION_KEEP_RECENT", "8"))

        if len(history) <= max_messages:
            return history

        # 연속 3회 이상 실패 후 2분 내 재시도는 LLM 호출 스킵
        _SKIP_SECS = 120
        if (self._compress_failures >= 3
                and time.time() - self._compress_fail_ts < _SKIP_SECS):
            return history[-max_messages:]

        to_summarize = history[:-keep_recent]
        recent = history[-keep_recent:]

        try:
            from langchain_core.messages import SystemMessage
            from graphs.llm_factory import get_llm

            # 요약 대상 텍스트 구성
            lines = []
            for msg in to_summarize:
                role = "사용자" if msg.__class__.__name__ == "HumanMessage" else "AI"
                content = msg.content if isinstance(msg.content, str) else str(msg.content)
                lines.append(f"{role}: {content[:300]}")  # 너무 긴 메시지는 앞부분만
            conv_text = "\n".join(lines)

            llm = get_llm(temperature=0.3)
            summary_response = llm.invoke([{
                "role": "user",
                "content": (
                    "다음 화장품 상담 대화를 3~5문장으로 요약해주세요.\n"
                    "피부 분석 결과, 추천 제품, 사용자의 피부 고민 등 핵심 정보를 반드시 포함하세요.\n\n"
                    f"대화:\n{conv_text}\n\n요약:"
                ),
            }])
            summary_text = summary_response.content

            logger.info(
                "히스토리 압축: %d → 요약+%d 메시지",
                len(history), keep_recent,
            )
            self._compress_failures = 0
            return [SystemMessage(content=f"[이전 대화 요약]\n{summary_text}")] + recent

        except Exception as e:
            self._compress_failures += 1
            self._compress_fail_ts = time.time()
            logger.warning("히스토리 요약 실패, 트리밍으로 폴백: %s", e)
            return history[-max_messages:]

    def _build_initial_state(
        self, history, image_path, skin_type, concerns, sensitivity,
        comparison_products, session_id, conditions=None,
    ) -> AgentState:
        """초기 상태 구성 (공통 로직 추출)"""
        state: AgentState = {
            "messages": self._compress_history(list(history)),
            "image_path": image_path,
            "user_skin_type": skin_type,
            "user_concerns": concerns,
            "user_sensitivity": sensitivity,
            "comparison_products": comparison_products,
            "consultation_complete": True,
            "next_agent": None,
            "current_agent": None,
            "vlm_raw": None,
            "skin_analysis": None,
            "vlm_input": None,
            "recommendations": None,
            "ingredient_knowledge": None,
            "needed_effects": None,
            "cross_product_warnings": None,
            "cross_product_synergies": None,
            "consultation_summary": None,
            "derived_conditions": None,
            "derived_skin_type": None,
            "comparison_result": None,
            "product_analysis": None,
            "preferred_category": None,
            "current_routine": None,
            "plan_reasoning": None,
            "suggested_next_step": None,
            "final_response": None,
            "error": None,
        }

        # 이전 세션 상태 복원
        with self._sessions_lock:
            session_meta = self._sessions.get(f"{session_id}_meta", {})
        if session_meta.get("consultation_active"):
            state["consultation_complete"] = False
            state["current_agent"] = "consultation"
        if session_meta.get("vlm_input"):
            state["vlm_input"] = session_meta["vlm_input"]
        if session_meta.get("skin_analysis"):
            state["skin_analysis"] = session_meta["skin_analysis"]
        if session_meta.get("recommendations"):
            state["recommendations"] = session_meta["recommendations"]

        # 세션 메타에 vlm_input이 없는데 클라이언트가 분석 조건을 보냈으면 복원
        # (API 재시작·TTL 만료로 인메모리 세션이 휘발돼도 추천이 동작하도록)
        if not state.get("vlm_input") and conditions:
            state["vlm_input"] = {
                "skin_type": skin_type or "정상",
                "conditions": conditions,
                "concerns": concerns or [],
                "current_ingredients": [],
                "sensitivity": sensitivity or "보통",
            }

        return state

    def _save_session_meta(self, session_id: str, result: dict):
        """세션 메타데이터 저장"""
        if "consultation_complete" in result:
            consultation_active = not result["consultation_complete"]
        else:
            consultation_active = result.get("consultation_active", False)
        with self._sessions_lock:
            prev_meta = self._sessions.get(f"{session_id}_meta", {})
            new_recs = result.get("recommendations")
            self._sessions[f"{session_id}_meta"] = {
                "consultation_active": consultation_active,
                "vlm_input": result.get("vlm_input") or prev_meta.get("vlm_input"),
                "skin_analysis": result.get("skin_analysis") or prev_meta.get("skin_analysis"),
                "recommendations": new_recs if new_recs else prev_meta.get("recommendations"),
            }

    def process_message(
        self,
        message: str,
        session_id: Optional[str] = None,
        image_path: Optional[str] = None,
        skin_type: Optional[str] = None,
        concerns: Optional[list[str]] = None,
        sensitivity: Optional[str] = None,
        comparison_products: Optional[list[str]] = None,
        conditions: Optional[list[str]] = None,
    ) -> dict:
        """메시지 처리 (동기)"""
        from langchain_core.messages import AIMessage

        if not session_id:
            session_id = str(uuid.uuid4())

        # 만료 세션 처리
        if self._is_expired(session_id):
            self.clear_session(session_id)

        # 용량 초과 시 가장 오래된 세션 제거
        self._evict_oldest_if_full()

        # 활동 시간 갱신
        self._touch_session(session_id)

        # 세션 히스토리
        with self._sessions_lock:
            history = self._sessions.setdefault(session_id, [])
            history.append(HumanMessage(content=message))

        # 초기 상태 구성
        state = self._build_initial_state(
            history, image_path, skin_type, concerns, sensitivity,
            comparison_products, session_id, conditions,
        )

        # 그래프 실행
        graph = self._get_graph()
        cb = self._make_langfuse_callback(session_id)
        run_config = {"callbacks": [cb]} if cb else {}
        try:
            result = graph.invoke(state, config=run_config)
        except Exception:
            with self._sessions_lock:
                if history and history[-1].__class__.__name__ == "HumanMessage":
                    history.pop()
            raise
        finally:
            if cb:
                cb.flush()

        # AI 응답을 히스토리에 추가
        final_response = result.get("final_response", "")
        if final_response:
            with self._sessions_lock:
                history.append(AIMessage(content=final_response))

        # 세션 상태 저장
        self._save_session_meta(session_id, result)

        return {
            "session_id": session_id,
            "response": final_response,
            "agent_used": result.get("current_agent", "supervisor"),
            "recommendations": result.get("recommendations"),
            "comparison_result": result.get("comparison_result"),
            "consultation_active": not result.get("consultation_complete", True),
            "skin_analysis": result.get("skin_analysis"),
            "vlm_input": result.get("vlm_input"),
            "product_analysis": result.get("product_analysis"),
            "question_options": result.get("question_options"),  # 선택지 데이터
        }

    def clear_session(self, session_id: str):
        """세션 초기화"""
        with self._sessions_lock:
            self._sessions.pop(session_id, None)
            self._sessions.pop(f"{session_id}_meta", None)
            self._last_activity.pop(session_id, None)
