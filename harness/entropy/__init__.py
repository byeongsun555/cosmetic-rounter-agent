"""
Entropy Management: 엔트로피 관리

문서와 코드의 일관성, 아키텍처 패턴 준수를 모니터링합니다.

구성:
- consistency_checker.py: 문서-코드 일치성 검증
- drift_detector.py: 아키텍처 패턴 위반 감지
- quality_monitor.py: 주기적 품질 체크
"""

from .consistency_checker import ConsistencyChecker

__all__ = ["ConsistencyChecker"]
