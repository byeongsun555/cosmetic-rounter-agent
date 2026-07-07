"""Recommender 단위 테스트"""

import pytest


class TestRecommender:
    @pytest.fixture
    def recommender(self, minimal_graph_file):
        from core.graph_rag_recommender import Recommender
        return Recommender(minimal_graph_file)

    def test_basic_recommend_returns_structure(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        })
        assert "recommendations" in result
        assert "needed_effects" in result
        assert "ingredient_knowledge" in result
        assert isinstance(result["recommendations"], list)

    def test_needed_effects_for_condition(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        })
        # 건조 → 보습이 필요 효과에 포함
        assert "보습" in result["needed_effects"]

    def test_filters_zero_score(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        })
        for rec in result["recommendations"]:
            assert rec["score"] > 0

    def test_respects_top_k(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        }, top_k=1)
        assert len(result["recommendations"]) <= 1

    def test_recommendation_has_required_fields(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        })
        if result["recommendations"]:
            rec = result["recommendations"][0]
            assert "product" in rec
            assert "brand" in rec
            assert "score" in rec
            assert "category" in rec
            assert "key_ingredients" in rec

    def test_ingredient_knowledge_populated(self, recommender):
        result = recommender.recommend({
            "skin_type": "건성",
            "conditions": ["건조"],
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": "보통",
        })
        assert len(result.get("ingredient_knowledge", [])) > 0
