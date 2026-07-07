"""
Context Engineering: 문맥 엔지니어링

AI 에이전트가 참조하는 지식 기반과 실시간 관찰성 데이터를 제공합니다.

구성:
- observability.py: 로그, 메트릭, 추적
- knowledge_base.py: Graph RAG 접근 레이어
- dynamic_context.py: 실시간 컨텍스트 주입
"""

from .observability import AgentObserver, get_observer

__all__ = ["AgentObserver", "get_observer"]
