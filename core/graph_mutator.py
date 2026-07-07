"""
그래프 데이터 변경 서비스

제품/성분 노드 추가, 엣지 생성, JSON 저장을 담당합니다.
"""

import json
import threading
import logging
from pathlib import Path
from difflib import SequenceMatcher

logger = logging.getLogger(__name__)

_write_lock = threading.Lock()


class GraphMutator:
    def __init__(self, graph_path: str):
        self.graph_path = Path(graph_path)

    def _load(self) -> dict:
        with open(self.graph_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _save(self, data: dict):
        """원자적 저장: tmp 파일에 쓰고 rename"""
        tmp_path = self.graph_path.with_suffix(".json.tmp")
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp_path.replace(self.graph_path)

    def _next_id(self, data: dict, category: str, prefix: str) -> str:
        """카테고리 내 max ID + 1 반환"""
        max_num = -1
        for node in data["nodes"].get(category, []):
            try:
                num = int(node["id"].split("_", 1)[1])
                if num > max_num:
                    max_num = num
            except (ValueError, IndexError):
                continue
        return f"{prefix}_{max_num + 1}"

    def _fuzzy_match_ingredient(self, name: str, data: dict, threshold: float = 0.75) -> str | None:
        """
        기존 성분과 매칭 시도.
        1단계: 정확 매칭 (case-insensitive)
        2단계: 부분 문자열 (양방향)
        3단계: SequenceMatcher >= threshold
        """
        name_lower = name.lower().strip()

        for node in data["nodes"].get("ingredients", []):
            existing_lower = node["name"].lower()
            if name_lower == existing_lower:
                return node["id"]
            if name_lower in existing_lower or existing_lower in name_lower:
                return node["id"]

        best_id = None
        best_ratio = 0.0
        for node in data["nodes"].get("ingredients", []):
            ratio = SequenceMatcher(None, name_lower, node["name"].lower()).ratio()
            if ratio > best_ratio and ratio >= threshold:
                best_ratio = ratio
                best_id = node["id"]

        return best_id

    def _match_effect(self, effect_name: str, data: dict) -> str | None:
        """한국어 효능명으로 effect ID 조회"""
        for node in data["nodes"].get("effects", []):
            if node["name"] == effect_name:
                return node["id"]
        return None

    def _add_edge(self, data: dict, source: str, target: str, edge_type: str, **extra) -> bool:
        """엣지 추가 (중복 방지). 추가 성공 시 True."""
        for e in data["edges"]:
            if e["source"] == source and e["target"] == target and e["type"] == edge_type:
                return False
        edge = {"source": source, "target": target, "type": edge_type}
        edge.update(extra)
        data["edges"].append(edge)
        return True

    def _update_stats(self, data: dict):
        """metadata.stats를 실제 데이터로 갱신"""
        stats = data.setdefault("metadata", {}).setdefault("stats", {})
        for category, key in [
            ("ingredients", "ingredients"),
            ("effects", "effects"),
            ("side_effects", "side_effects"),
            ("skin_types", "skin_types"),
            ("review_products", "review_products"),
            ("skin_conditions", "skin_conditions"),
        ]:
            stats[key] = len(data["nodes"].get(category, []))
        stats["edges"] = len(data["edges"])

    def add_product(
        self,
        name: str,
        brand: str,
        category: str,
        ingredient_names: list[str],
        description: str = "",
        effect_names: list[str] | None = None,
    ) -> dict:
        """
        제품을 그래프에 추가.

        반환:
        {
            status: "success" | "error",
            product_id, product_name,
            matched_ingredients: [{name, id, matched_existing}],
            new_ingredients_created: [{name, id}],
            edges_created: int,
            graph_stats: dict,
        }
        """
        with _write_lock:
            data = self._load()

            # 중복 체크
            for node in data["nodes"].get("review_products", []):
                if node["name"].lower() == name.lower():
                    return {
                        "status": "error",
                        "message": f"이미 존재하는 제품입니다: '{name}' (ID: {node['id']})",
                    }

            # 제품 노드 생성
            prod_id = self._next_id(data, "review_products", "prod")
            prod_node = {
                "id": prod_id,
                "name": name,
                "brand": brand,
                "category": category,
                "description": description,
                "source_file": "admin_ingestion",
                "mention_count": 1,
            }
            data["nodes"].setdefault("review_products", []).append(prod_node)

            # 성분 처리
            matched_ingredients = []
            new_ingredients = []
            edges_created = 0

            for ing_name in ingredient_names:
                ing_name = ing_name.strip()
                if not ing_name:
                    continue

                ing_id = self._fuzzy_match_ingredient(ing_name, data)
                if ing_id:
                    matched_ingredients.append({
                        "name": ing_name,
                        "id": ing_id,
                        "matched_existing": True,
                    })
                else:
                    ing_id = self._next_id(data, "ingredients", "ing")
                    new_node = {
                        "id": ing_id,
                        "name": ing_name,
                        "mention_count": 1,
                        "sources": ["admin_ingestion"],
                        "mechanisms": "",
                        "summary": "",
                        "effects": [],
                        "side_effects": [],
                        "usage_tips_raw": [],
                        "recommended_skin_types": [],
                    }
                    data["nodes"].setdefault("ingredients", []).append(new_node)
                    new_ingredients.append({"name": ing_name, "id": ing_id})
                    matched_ingredients.append({
                        "name": ing_name,
                        "id": ing_id,
                        "matched_existing": False,
                    })

                if self._add_edge(data, prod_id, ing_id, "CONTAINS_INGREDIENT"):
                    edges_created += 1

            # 효능 엣지
            if effect_names:
                for eff_name in effect_names:
                    eff_id = self._match_effect(eff_name.strip(), data)
                    if eff_id and self._add_edge(data, prod_id, eff_id, "PRODUCT_HAS_EFFECT"):
                        edges_created += 1

            self._update_stats(data)
            self._save(data)

            logger.info(
                f"제품 적재 완료: {prod_id} '{name}' "
                f"(성분 {len(matched_ingredients)}개, 새 성분 {len(new_ingredients)}개, 엣지 {edges_created}개)"
            )

            return {
                "status": "success",
                "product_id": prod_id,
                "product_name": name,
                "matched_ingredients": matched_ingredients,
                "new_ingredients_created": new_ingredients,
                "edges_created": edges_created,
                "graph_stats": data["metadata"]["stats"],
            }
