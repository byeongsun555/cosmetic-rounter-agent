"""GraphIndex 단위 테스트"""

import json


class TestGraphIndexLoading:
    """그래프 로딩 및 인덱스 구축 테스트"""

    def test_load_nodes(self, graph_index):
        assert len(graph_index.nodes["ingredients"]) == 5
        assert len(graph_index.nodes["effects"]) == 5
        assert len(graph_index.nodes["review_products"]) == 3
        assert len(graph_index.nodes["skin_types"]) == 3

    def test_node_by_id(self, graph_index):
        assert graph_index.node_by_id["ing_0"]["name"] == "AHA"
        assert graph_index.node_by_id["prod_0"]["name"] == "테스트 세럼A"
        assert graph_index.node_by_id["eff_1"]["name"] == "보습"

    def test_eff_by_name(self, graph_index):
        assert graph_index.eff_by_name["보습"] == "eff_1"
        assert graph_index.eff_by_name["미백"] == "eff_2"
        assert graph_index.eff_by_name["각질제거"] == "eff_0"

    def test_ing_by_name(self, graph_index):
        assert graph_index.ing_by_name["AHA"] == "ing_0"
        assert graph_index.ing_by_name["나이아신아마이드"] == "ing_1"

    def test_ing_by_name_case_insensitive(self, graph_index):
        assert graph_index.ing_by_name.get("aha") == "ing_0"

    def test_edge_count(self, graph_index):
        assert len(graph_index.edges) == 26


class TestGraphIndexQueries:
    """이웃 노드 쿼리 테스트"""

    def test_neighbors_out_with_filter(self, graph_index):
        results = graph_index.neighbors_out("ing_0", "HAS_EFFECT")
        assert len(results) == 1
        assert results[0][1]["name"] == "각질제거"

    def test_neighbors_out_multiple(self, graph_index):
        results = graph_index.neighbors_out("ing_1", "HAS_EFFECT")
        eff_names = {r[1]["name"] for r in results}
        assert eff_names == {"보습", "미백"}

    def test_neighbors_out_no_filter(self, graph_index):
        results = graph_index.neighbors_out("ing_0")
        etypes = {r[0] for r in results}
        assert "HAS_EFFECT" in etypes
        assert "HAS_SIDE_EFFECT" in etypes
        assert "NOT_RECOMMENDED_FOR" in etypes

    def test_neighbors_in(self, graph_index):
        # eff_1(보습)은 ing_1과 ing_3으로부터 HAS_EFFECT
        results = graph_index.neighbors_in("eff_1", "HAS_EFFECT")
        ing_ids = {r[1]["id"] for r in results}
        assert ing_ids == {"ing_1", "ing_3"}

    def test_neighbors_in_contains_ingredient(self, graph_index):
        # ing_0은 prod_0에 포함
        results = graph_index.neighbors_in("ing_0", "CONTAINS_INGREDIENT")
        prod_ids = {r[1]["id"] for r in results}
        assert "prod_0" in prod_ids


class TestGraphIndexReload:
    """reload 메서드 테스트"""

    def test_reload_picks_up_changes(self, graph_index, minimal_graph_file, minimal_graph_data):
        # 디스크에 새 성분 추가
        data = minimal_graph_data.copy()
        data["nodes"]["ingredients"].append({
            "id": "ing_99", "name": "테스트성분", "mention_count": 1,
            "sources": [], "mechanisms": "", "summary": "",
            "effects": [], "side_effects": [],
            "usage_tips_raw": [], "recommended_skin_types": [],
        })
        with open(minimal_graph_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)

        graph_index.reload()

        assert "ing_99" in graph_index.node_by_id
        assert len(graph_index.nodes["ingredients"]) == 6
