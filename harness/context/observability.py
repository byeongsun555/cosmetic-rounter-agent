"""
Observability: 관찰성 시스템

에이전트 호출, 성능 메트릭, 에러를 추적하여 실시간으로 모니터링합니다.
OpenAI Harness Engineering의 "문맥 엔지니어링" 요소.
"""

import time
import logging
from contextlib import contextmanager
from typing import Dict, Any, Optional
from collections import defaultdict, deque
from datetime import datetime
from functools import wraps

logger = logging.getLogger(__name__)


class AgentMetrics:
    """에이전트 메트릭 수집"""

    def __init__(self):
        self.calls = defaultdict(int)        # 에이전트별 호출 횟수
        self.durations = defaultdict(list)   # 에이전트별 응답 시간
        self.errors = defaultdict(int)       # 에이전트별 에러 횟수
        self.cache_hits = defaultdict(int)   # 캐시 히트 횟수
        self.cache_misses = defaultdict(int) # 캐시 미스 횟수

    def record_call(self, agent_name: str, duration: float, success: bool):
        """에이전트 호출 기록"""
        self.calls[agent_name] += 1
        self.durations[agent_name].append(duration)
        if not success:
            self.errors[agent_name] += 1

    def record_cache(self, agent_name: str, hit: bool):
        """캐시 히트/미스 기록"""
        if hit:
            self.cache_hits[agent_name] += 1
        else:
            self.cache_misses[agent_name] += 1

    def get_summary(self) -> Dict[str, Any]:
        """메트릭 요약"""
        summary = {}
        for agent_name in self.calls:
            durations = self.durations[agent_name]
            avg_duration = sum(durations) / len(durations) if durations else 0

            total_cache = self.cache_hits[agent_name] + self.cache_misses[agent_name]
            cache_hit_rate = (
                self.cache_hits[agent_name] / total_cache if total_cache > 0 else 0
            )

            summary[agent_name] = {
                "calls": self.calls[agent_name],
                "avg_duration_ms": avg_duration * 1000,
                "errors": self.errors[agent_name],
                "error_rate": self.errors[agent_name] / self.calls[agent_name],
                "cache_hit_rate": cache_hit_rate,
            }
        return summary


class AgentObserver:
    """
    에이전트 관찰자

    에이전트 실행을 추적하고 메트릭을 수집합니다.
    OpenAI의 "관찰성 데이터" 역할.

    사용법:
        observer = AgentObserver()

        @observer.track("recommendation")
        def recommendation_agent(state):
            # ...
            return result
    """

    _MAX_HISTORY = 2000  # 최대 보존 이벤트 수 (초과 시 오래된 항목 자동 삭제)

    def __init__(self):
        self.metrics = AgentMetrics()
        self.current_session_id: Optional[str] = None
        self.session_history: deque = deque(maxlen=self._MAX_HISTORY)

    def set_session(self, session_id: str):
        """현재 세션 설정"""
        self.current_session_id = session_id

    def track(self, agent_name: str):
        """
        에이전트 호출 데코레이터

        예시:
            @observer.track("recommendation")
            def recommendation_agent(state):
                return recommend(state)
        """
        def decorator(func):
            @wraps(func)
            def wrapper(*args, **kwargs):
                start_time = time.time()
                success = True
                error = None

                try:
                    result = func(*args, **kwargs)
                    return result
                except Exception as e:
                    success = False
                    error = str(e)
                    raise
                finally:
                    duration = time.time() - start_time

                    # 메트릭 기록
                    self.metrics.record_call(agent_name, duration, success)

                    # 세션 이벤트 기록 (deque maxlen으로 자동 상한 관리)
                    if self.current_session_id:
                        self.session_history.append({
                            "session_id": self.current_session_id,
                            "agent": agent_name,
                            "timestamp": datetime.now().isoformat(),
                            "duration": duration,
                            "success": success,
                            "error": error,
                        })

                    # 로그 출력
                    status = "✅ SUCCESS" if success else f"❌ ERROR: {error}"
                    logger.info(
                        f"[Harness] {agent_name} | {duration*1000:.1f}ms | {status}"
                    )

            return wrapper
        return decorator

    @contextmanager
    def trace(self, agent_name: str):
        """track() 데코레이터의 컨텍스트 매니저 버전 (with 블록용)"""
        start_time = time.time()
        success = True
        error = None
        try:
            yield
        except Exception as e:
            success = False
            error = str(e)
            raise
        finally:
            duration = time.time() - start_time
            self.metrics.record_call(agent_name, duration, success)
            if self.current_session_id:
                self.session_history.append({
                    "session_id": self.current_session_id,
                    "agent": agent_name,
                    "timestamp": datetime.now().isoformat(),
                    "duration": duration,
                    "success": success,
                    "error": error,
                })
            status = "✅ SUCCESS" if success else f"❌ ERROR: {error}"
            logger.info("[Harness] %s | %.1fms | %s", agent_name, duration * 1000, status)

    def get_metrics(self) -> Dict[str, Any]:
        """메트릭 조회"""
        return self.metrics.get_summary()

    def get_session_history(self, session_id: Optional[str] = None) -> list:
        """세션 히스토리 조회"""
        if session_id:
            return [
                event for event in self.session_history
                if event["session_id"] == session_id
            ]
        return list(self.session_history)


# 글로벌 싱글톤 인스턴스
_global_observer = AgentObserver()


def get_observer() -> AgentObserver:
    """글로벌 관찰자 인스턴스 반환"""
    return _global_observer
