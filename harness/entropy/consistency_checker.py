"""
Consistency Checker: 일관성 검증기

문서와 코드의 일관성을 검증하여 "엔트로피"를 관리합니다.
OpenAI Harness Engineering의 "엔트로피 관리" 요소.

검증 항목:
1. ARCHITECTURE.md에 명시된 에이전트가 실제로 구현되었는가?
2. 에이전트 간 인터페이스(AgentState)가 일치하는가?
3. 문서에 없는 에이전트가 추가되지 않았는가?
"""

import logging
import re
from pathlib import Path
from typing import List, Dict, Set

logger = logging.getLogger(__name__)


class ConsistencyViolation:
    """일관성 위반 보고"""
    def __init__(self, category: str, severity: str, message: str):
        self.category = category
        self.severity = severity  # "error", "warning", "info"
        self.message = message

    def __str__(self):
        emoji = {"error": "❌", "warning": "⚠️", "info": "ℹ️"}
        return f"{emoji[self.severity]} [{self.category}] {self.message}"


class ConsistencyChecker:
    """
    문서-코드 일관성 검증기

    사용법:
        checker = ConsistencyChecker()
        violations = checker.check_all()
        if violations:
            for v in violations:
                print(v)
    """

    # 프로젝트 루트 (이 파일 기준 3단계 위)
    PROJECT_ROOT = Path(__file__).parent.parent.parent

    # 문서화된 에이전트 (ARCHITECTURE.md 기준)
    DOCUMENTED_AGENTS = {
        "supervisor",
        "skin_analysis",
        "recommendation",
        "consultation",
        "comparison",
        "product_analysis",
        "general",  # Synthesize 노드 (일반 응답)
    }

    def __init__(self):
        self.violations: List[ConsistencyViolation] = []

    def check_all(self) -> List[ConsistencyViolation]:
        """모든 일관성 검증 실행"""
        self.violations = []

        self.check_agent_existence()
        self.check_agent_state_consistency()
        self.check_undocumented_agents()

        return self.violations

    def check_agent_existence(self):
        """
        ARCHITECTURE.md에 명시된 에이전트가 실제로 구현되었는지 확인
        """
        agents_dir = self.PROJECT_ROOT / "graphs" / "agents"

        if not agents_dir.exists():
            self.violations.append(
                ConsistencyViolation(
                    "agent_existence",
                    "error",
                    f"에이전트 디렉토리가 존재하지 않음: {agents_dir}"
                )
            )
            return

        # 실제 구현된 에이전트 파일 탐색
        implemented_agents = set()
        for py_file in agents_dir.glob("*.py"):
            if py_file.name == "__init__.py":
                continue
            agent_name = py_file.stem  # 확장자 제거
            implemented_agents.add(agent_name)

        # 문서에는 있지만 구현 안 된 에이전트
        missing = self.DOCUMENTED_AGENTS - implemented_agents
        for agent in missing:
            self.violations.append(
                ConsistencyViolation(
                    "agent_existence",
                    "error",
                    f"문서에는 있지만 구현 안 됨: {agent}"
                )
            )

        # 구현은 있지만 문서에 없는 에이전트 (엔트로피)
        extra = implemented_agents - self.DOCUMENTED_AGENTS
        for agent in extra:
            self.violations.append(
                ConsistencyViolation(
                    "agent_existence",
                    "warning",
                    f"구현은 있지만 문서화 안 됨: {agent}"
                )
            )

        if not missing and not extra:
            logger.info("[ConsistencyCheck] ✅ 에이전트 존재성 검증 통과")

    def check_agent_state_consistency(self):
        """
        AgentState 스키마가 일관되게 사용되는지 확인
        (예: 모든 에이전트가 동일한 필드명 사용)
        """
        state_file = self.PROJECT_ROOT / "graphs" / "state.py"

        if not state_file.exists():
            self.violations.append(
                ConsistencyViolation(
                    "agent_state",
                    "error",
                    f"AgentState 파일이 존재하지 않음: {state_file}"
                )
            )
            return

        # AgentState에 정의된 필드 추출 (간단한 정규식)
        content = state_file.read_text(encoding="utf-8")
        # TypedDict 필드 추출: field_name: type
        field_pattern = r'^\s+(\w+):\s+'
        documented_fields = set(re.findall(field_pattern, content, re.MULTILINE))

        # 에이전트 파일들에서 state 접근 패턴 확인
        agents_dir = self.PROJECT_ROOT / "graphs" / "agents"
        used_fields = set()

        for py_file in agents_dir.glob("*.py"):
            if py_file.name == "__init__.py":
                continue

            agent_content = py_file.read_text(encoding="utf-8")
            # state.get("field_name") 또는 state["field_name"] 패턴
            get_pattern = r'state\.get\(["\'](\w+)["\']\)'
            bracket_pattern = r'state\[["\'](\w+)["\']\]'

            used_fields.update(re.findall(get_pattern, agent_content))
            used_fields.update(re.findall(bracket_pattern, agent_content))

        # 사용되지만 문서화 안 된 필드 (엔트로피)
        undocumented_fields = used_fields - documented_fields
        if undocumented_fields:
            self.violations.append(
                ConsistencyViolation(
                    "agent_state",
                    "warning",
                    f"AgentState에 없는 필드 사용: {', '.join(undocumented_fields)}"
                )
            )
        else:
            logger.info("[ConsistencyCheck] ✅ AgentState 일관성 검증 통과")

    def check_undocumented_agents(self):
        """
        README.md나 ARCHITECTURE.md에 언급되지 않은 에이전트 감지
        """
        arch_file = self.PROJECT_ROOT / "harness" / "ARCHITECTURE.md"
        readme_file = self.PROJECT_ROOT / "README.md"

        if not arch_file.exists():
            self.violations.append(
                ConsistencyViolation(
                    "documentation",
                    "warning",
                    f"ARCHITECTURE.md 파일 없음: {arch_file}"
                )
            )
            return

        # 문서 내용 읽기
        arch_content = arch_file.read_text(encoding="utf-8").lower()
        readme_content = (
            readme_file.read_text(encoding="utf-8").lower()
            if readme_file.exists() else ""
        )

        # 각 에이전트가 문서에 언급되는지 확인
        for agent in self.DOCUMENTED_AGENTS:
            mentioned_in_arch = agent in arch_content
            mentioned_in_readme = agent in readme_content

            if not mentioned_in_arch and not mentioned_in_readme:
                self.violations.append(
                    ConsistencyViolation(
                        "documentation",
                        "warning",
                        f"에이전트 '{agent}'가 문서에 설명되지 않음"
                    )
                )

        logger.info("[ConsistencyCheck] ✅ 문서화 검증 완료")

    def get_violations_count(self) -> Dict[str, int]:
        """위반 건수를 심각도별로 반환"""
        counts = {"error": 0, "warning": 0, "info": 0}
        for v in self.violations:
            counts[v.severity] += 1
        return counts


def run_consistency_check():
    """
    일관성 검증 실행 (CLI 또는 주기적 실행)

    사용법:
        python -m harness.entropy.consistency_checker
    """
    print("=" * 70)
    print("🔍 Harness Consistency Check")
    print("=" * 70)

    checker = ConsistencyChecker()
    violations = checker.check_all()

    if not violations:
        print("\n✅ 모든 일관성 검증 통과!")
        return 0

    print(f"\n⚠️  {len(violations)}개의 위반 발견:\n")
    for v in violations:
        print(f"  {v}")

    counts = checker.get_violations_count()
    print(f"\n📊 요약: Error {counts['error']}, Warning {counts['warning']}, Info {counts['info']}")

    return 1 if counts["error"] > 0 else 0


if __name__ == "__main__":
    import sys
    sys.exit(run_consistency_check())
