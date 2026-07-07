"""GraphMutator 단위 테스트"""

import json
import pytest


class TestGraphMutatorAddProduct:
    @pytest.fixture
    def mutator(self, minimal_graph_file):
        from core.graph_mutator import GraphMutator
        return GraphMutator(minimal_graph_file)

    def test_add_product_success(self, mutator):
        result = mutator.add_product(
            name="새 제품",
            brand="NewBrand",
            category="세럼",
            ingredient_names=["AHA", "히알루론산"],
        )
        assert result["status"] == "success"
        assert result["product_name"] == "새 제품"
        assert result["edges_created"] == 2  # 2 CONTAINS_INGREDIENT

    def test_duplicate_detection(self, mutator):
        result = mutator.add_product(
            name="테스트 세럼A",
            brand="X",
            category="세럼",
            ingredient_names=["AHA"],
        )
        assert result["status"] == "error"
        assert "이미 존재" in result.get("message", "")

    def test_duplicate_case_insensitive(self, mutator):
        result = mutator.add_product(
            name="테스트 세럼a",
            brand="X",
            category="세럼",
            ingredient_names=["AHA"],
        )
        assert result["status"] == "error"

    def test_new_ingredient_creation(self, mutator, minimal_graph_file):
        result = mutator.add_product(
            name="새제품X",
            brand="X",
            category="크림",
            ingredient_names=["완전새로운성분"],
        )
        assert result["status"] == "success"
        assert len(result["new_ingredients_created"]) == 1
        assert result["new_ingredients_created"][0]["name"] == "완전새로운성분"

    def test_with_effects(self, mutator):
        result = mutator.add_product(
            name="효능제품",
            brand="Y",
            category="앰플",
            ingredient_names=["AHA"],
            effect_names=["보습", "미백"],
        )
        assert result["status"] == "success"
        # 1 ingredient edge + 2 effect edges = 3
        assert result["edges_created"] == 3

    def test_updates_stats(self, mutator, minimal_graph_file):
        mutator.add_product(
            name="통계제품",
            brand="Z",
            category="토너",
            ingredient_names=["AHA"],
        )
        # 파일에서 다시 읽어 stats 확인
        with open(minimal_graph_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert data["metadata"]["stats"]["review_products"] == 4  # was 3

    def test_atomic_save(self, mutator, minimal_graph_file):
        mutator.add_product(
            name="저장검증제품",
            brand="T",
            category="세럼",
            ingredient_names=["AHA"],
        )
        # 파일이 유효한 JSON인지 확인
        with open(minimal_graph_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        assert "nodes" in data
        assert "edges" in data


class TestFuzzyMatching:
    @pytest.fixture
    def mutator(self, minimal_graph_file):
        from core.graph_mutator import GraphMutator
        return GraphMutator(minimal_graph_file)

    def test_fuzzy_exact_case_insensitive(self, mutator, minimal_graph_file):
        data = mutator._load()
        assert mutator._fuzzy_match_ingredient("aha", data) == "ing_0"
        assert mutator._fuzzy_match_ingredient("AHA", data) == "ing_0"

    def test_fuzzy_substring(self, mutator, minimal_graph_file):
        data = mutator._load()
        # "나이아신" is a substring of "나이아신아마이드"
        result = mutator._fuzzy_match_ingredient("나이아신", data)
        assert result == "ing_1"

    def test_fuzzy_no_match(self, mutator, minimal_graph_file):
        data = mutator._load()
        result = mutator._fuzzy_match_ingredient("존재하지않는성분XYZ", data)
        assert result is None
