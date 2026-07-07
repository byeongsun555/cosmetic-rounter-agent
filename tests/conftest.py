"""
테스트 공통 Fixture
GPU/VLM/Ollama 없이 핵심 로직을 테스트하기 위한 최소 그래프 데이터 제공
"""

import json
import sys
from pathlib import Path

import pytest

# 프로젝트 루트를 sys.path에 추가
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

FIXTURES_DIR = Path(__file__).parent / "fixtures"


@pytest.fixture
def minimal_graph_data():
    """최소 그래프 JSON을 dict로 로딩"""
    with open(FIXTURES_DIR / "minimal_graph.json", "r", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def minimal_graph_file(tmp_path, minimal_graph_data):
    """최소 그래프를 임시 파일에 저장하고 경로 반환"""
    graph_file = tmp_path / "test_graph.json"
    with open(graph_file, "w", encoding="utf-8") as f:
        json.dump(minimal_graph_data, f, ensure_ascii=False, indent=2)
    return str(graph_file)


@pytest.fixture
def graph_index(minimal_graph_file):
    """GraphIndex 인스턴스 (최소 그래프 기반)"""
    from core.graph_rag_recommender import GraphIndex
    return GraphIndex(minimal_graph_file)
