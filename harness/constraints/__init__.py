"""
Constraints: 아키텍처 제약

AI 에이전트가 따라야 할 규칙과 가드레일을 정의합니다.

구성:
- guardrails.py: 에이전트 출력 검증 및 안전장치
- schema_validator.py: 응답 구조 검증
- safety_checks.py: 안전성 체크 (금지 성분 등)
"""

from .guardrails import (
    GuardrailViolation,
    RecommendationGuardrails,
    SupervisorGuardrails,
)

__all__ = [
    "GuardrailViolation",
    "RecommendationGuardrails",
    "SupervisorGuardrails",
]
