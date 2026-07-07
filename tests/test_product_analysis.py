"""Product Analysis 핵심 함수 단위 테스트"""

import pytest

from graphs.agents.product_analysis import (
    _find_similar_products,
    _check_conflicts_with_session_products,
)


class TestFindSimilarProducts:
    def test_finds_products_sharing_ingredients(self, graph_index):
        matched = [
            {"name": "AHA", "matched": True},
            {"name": "나이아신아마이드", "matched": True},
        ]
        results = _find_similar_products(matched, graph_index, top_k=5)
        product_ids = [r["product_id"] for r in results]
        # prod_0은 AHA + 나이아신아마이드를 포함
        assert "prod_0" in product_ids

    def test_unmatched_ingredients_ignored(self, graph_index):
        matched = [
            {"name": "UnknownIngredient", "matched": False},
        ]
        results = _find_similar_products(matched, graph_index, top_k=5)
        assert results == []

    def test_empty_matched_returns_empty(self, graph_index):
        results = _find_similar_products([], graph_index, top_k=5)
        assert results == []

    def test_respects_top_k(self, graph_index):
        matched = [{"name": "AHA", "matched": True}]
        results = _find_similar_products(matched, graph_index, top_k=1)
        assert len(results) <= 1

    def test_result_structure(self, graph_index):
        matched = [{"name": "AHA", "matched": True}]
        results = _find_similar_products(matched, graph_index, top_k=5)
        if results:
            r = results[0]
            assert "product_id" in r
            assert "product_name" in r
            assert "brand" in r
            assert "shared_ingredients" in r
            assert "similarity_score" in r


class TestCheckConflictsWithSessionProducts:
    def test_detects_bad_combination(self, graph_index):
        # 비타민C(ing_4) ↔ 레티놀(ing_2) = BAD_COMBINATION
        matched = [{"name": "비타민C", "matched": True}]
        session_recs = [
            {"product": "테스트 크림B", "key_ingredients": ["레티놀"]},
        ]
        result = _check_conflicts_with_session_products(matched, session_recs, graph_index)
        assert len(result["conflicts"]) >= 1
        conflict = result["conflicts"][0]
        assert conflict["analyzed_ingredient"] == "비타민C"
        assert conflict["recommended_ingredient"] == "레티놀"
        assert conflict["recommended_product"] == "테스트 크림B"

    def test_detects_good_combination(self, graph_index):
        # 나이아신아마이드(ing_1) ↔ 레티놀(ing_2) = GOOD_COMBINATION
        matched = [{"name": "나이아신아마이드", "matched": True}]
        session_recs = [
            {"product": "테스트 크림B", "key_ingredients": ["레티놀"]},
        ]
        result = _check_conflicts_with_session_products(matched, session_recs, graph_index)
        assert len(result["synergies"]) >= 1

    def test_empty_recommendations_returns_empty(self, graph_index):
        matched = [{"name": "AHA", "matched": True}]
        result = _check_conflicts_with_session_products(matched, None, graph_index)
        assert result["conflicts"] == []
        assert result["synergies"] == []

    def test_no_overlap_no_results(self, graph_index):
        # 히알루론산과 AHA는 BAD/GOOD_COMBINATION 엣지 없음
        matched = [{"name": "히알루론산", "matched": True}]
        session_recs = [
            {"product": "테스트 세럼A", "key_ingredients": ["AHA"]},
        ]
        result = _check_conflicts_with_session_products(matched, session_recs, graph_index)
        assert result["conflicts"] == []
        assert result["synergies"] == []

    def test_same_ingredient_skipped(self, graph_index):
        # 동일 성분은 자기 자신과 비교하지 않음
        matched = [{"name": "레티놀", "matched": True}]
        session_recs = [
            {"product": "테스트 크림B", "key_ingredients": ["레티놀"]},
        ]
        result = _check_conflicts_with_session_products(matched, session_recs, graph_index)
        assert result["conflicts"] == []
        assert result["synergies"] == []
