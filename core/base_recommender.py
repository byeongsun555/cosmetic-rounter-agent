#!/usr/bin/env python3
"""
추천 엔진 추상 인터페이스

현재는 JSON 파일 기반(JSONRecommender)으로 동작하며,
Neo4jRecommender는 load_unified_graph_to_neo4j.py로 데이터를
Neo4j에 적재한 후 사용합니다.

백엔드 전환: --backend neo4j 옵션 하나만 변경하면 됨.
"""

import sys
import os
import json
from abc import ABC, abstractmethod
from pathlib import Path
from collections import defaultdict
from typing import Dict, List, Optional

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from core.graph_rag_recommender import (
    CONDITION_TO_EFFECTS, SKIN_TYPE_CAUTIONS, map_condition_to_effects,
    Recommender,
)


class BaseRecommender(ABC):
    """추천 엔진 추상 기반 클래스"""

    @abstractmethod
    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        """
        피부 분석 결과를 바탕으로 제품을 추천합니다.

        Args:
            vlm_input: SkinConditionTranslator.translate_vlm_output() 반환값
                {
                    'skin_type': str,              # 한국어 피부 타입
                    'conditions': List[str],       # 한국어 피부 조건 목록
                    'concerns': List[str],         # 한국어 추가 고민
                    'current_ingredients': List[str],
                    'sensitivity': str,            # 낮음/보통/높음
                }
            top_k: 추천 제품 개수

        Returns:
            {
                'input': dict,
                'needed_effects': List[str],
                'recommendations': List[dict],     # 추천 제품 목록
                'ingredient_knowledge': List[dict],
            }
        """
        ...

    @abstractmethod
    def is_ready(self) -> bool:
        """백엔드 준비 상태 확인"""
        ...

    @abstractmethod
    def close(self):
        """연결/리소스 정리"""
        ...


class JSONRecommender(BaseRecommender):
    """
    JSON 파일 기반 추천 엔진 (현재 기본값)
    youtube/graph_rag_unified.json을 로드하여 사용합니다.
    """

    def __init__(self, graph_path: Optional[str] = None):
        if graph_path is None:
            graph_path = str(Path(__file__).parent.parent / "data" / "graph_rag_unified_cleaned.json")

        self.graph_path = graph_path
        self._recommender = None

        if not Path(graph_path).exists():
            raise FileNotFoundError(
                f"Graph RAG JSON 파일을 찾을 수 없습니다: {graph_path}\n"
                "data/ 디렉토리에 graph_rag_unified_cleaned.json 파일을 배치하세요."
            )

        print(f"  [JSONRecommender] 그래프 로딩: {graph_path}")
        self._recommender = Recommender(graph_path)
        print("  [JSONRecommender] 준비 완료")

    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        if not self._recommender:
            raise RuntimeError("JSONRecommender가 초기화되지 않았습니다.")
        clean_input = {k: v for k, v in vlm_input.items() if not k.startswith("_")}
        return self._recommender.recommend(clean_input, top_k=top_k)

    def reload(self):
        """GraphIndex 리로드 (JSON 재읽기 + 인덱스 재구축)"""
        if self._recommender:
            self._recommender.reload()

    def is_ready(self) -> bool:
        return self._recommender is not None

    def close(self):
        pass


class Neo4jRecommender(BaseRecommender):
    """
    Neo4j 기반 추천 엔진

    graph_rag_unified.json의 추천 로직을 Cypher 쿼리로 재현합니다.
    사용 전 load_unified_graph_to_neo4j.py로 데이터를 적재해야 합니다.
    """

    def __init__(
        self,
        uri: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        database: str = "neo4j",
    ):
        self.uri      = uri      or os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.username = username or os.getenv("NEO4J_USERNAME", "neo4j")
        self.password = password or os.getenv("NEO4J_PASSWORD", "")
        self.database = database
        self._driver  = None

        self._connect()

    def _connect(self):
        try:
            from neo4j import GraphDatabase
        except ImportError:
            raise ImportError("neo4j 패키지가 없습니다: pip install neo4j")

        # URI에 포트 없으면 7687 자동 추가
        uri = self.uri
        if uri and "://" in uri and ":" not in uri.split("://", 1)[1]:
            uri = uri.rstrip("/") + ":7687"
            self.uri = uri

        try:
            print(f"  [Neo4jRecommender] 연결 중: {self.uri}")
            self._driver = GraphDatabase.driver(
                self.uri, auth=(self.username, self.password)
            )
            self._driver.verify_connectivity()
            print("  [Neo4jRecommender] 연결 성공 ✅")
        except Exception as e:
            raise ConnectionError(
                f"Neo4j 연결 실패: {e}\n"
                f"URI: {self.uri}\n"
                "\uba3c저 youtube/load_unified_graph_to_neo4j.py로 데이터를 적재하세요."
            )

    def _run(self, query: str, **params) -> List[Dict]:
        with self._driver.session(database=self.database) as session:
            result = session.run(query, **params)
            return [dict(r) for r in result]

    def recommend(self, vlm_input: Dict, top_k: int = 10) -> Dict:
        """
        Neo4j Cypher 쿼리로 추천 수행
        graph_rag_recommender.py의 Recommender.recommend()와 동일한 로직
        """
        skin_type   = vlm_input.get("skin_type", "")
        conditions  = vlm_input.get("conditions", [])
        concerns    = vlm_input.get("concerns", [])
        current_ings = vlm_input.get("current_ingredients", [])
        sensitivity = vlm_input.get("sensitivity", "보통")

        # ── 1. 필요 효능 도출 ──
        all_conditions = conditions + concerns
        needed_effects = map_condition_to_effects(all_conditions)
        print(f"\n  진단: {skin_type} / 상태={conditions} / 고민={concerns}")
        print(f"  필요 효능: {needed_effects}")

        # ── 2. 효능 → 성분 탐색 (Cypher) ──
        ing_score = defaultdict(float)
        ing_matched_effects = defaultdict(list)

        if needed_effects:
            rows = self._run("""
                UNWIND $effects AS eff_name
                MATCH (i:Ingredient)-[:HAS_EFFECT]->(e:Effect {name: eff_name})
                RETURN i.id AS ing_id, i.name AS ing_name, eff_name
            """, effects=needed_effects)

            for r in rows:
                ing_score[r["ing_id"]] += 1.0
                if r["eff_name"] not in ing_matched_effects[r["ing_id"]]:
                    ing_matched_effects[r["ing_id"]].append(r["eff_name"])

        # ── 3. 피부타입 필터 ──
        not_recommended_ids = set()
        recommended_ids = set()

        if skin_type:
            rows = self._run("""
                MATCH (i:Ingredient)-[:NOT_RECOMMENDED_FOR]->(st:SkinType {name: $st})
                RETURN i.id AS ing_id
            """, st=skin_type)
            not_recommended_ids = {r["ing_id"] for r in rows}

            rows = self._run("""
                MATCH (i:Ingredient)-[:RECOMMENDED_FOR]->(st:SkinType {name: $st})
                RETURN i.id AS ing_id
            """, st=skin_type)
            recommended_ids = {r["ing_id"] for r in rows}

        # 민감도 높으면 자극 성분 페널티
        if sensitivity == "높음":
            caution_names = set(SKIN_TYPE_CAUTIONS.get(skin_type, []))
            if caution_names:
                rows = self._run("""
                    UNWIND $names AS cname
                    MATCH (i:Ingredient) WHERE i.name = cname OR toLower(i.name) = toLower(cname)
                    RETURN i.id AS ing_id
                """, names=list(caution_names))
                for r in rows:
                    ing_score[r["ing_id"]] -= 2.0

        # 피부타입 추천 보너스
        for iid in recommended_ids:
            ing_score[iid] += 0.5

        # 현재 성분 미세 페널티 (중복 추천 방지)
        if current_ings:
            rows = self._run("""
                UNWIND $names AS cname
                MATCH (i:Ingredient) WHERE i.name = cname OR toLower(i.name) = toLower(cname)
                RETURN i.id AS ing_id
            """, names=current_ings)
            for r in rows:
                ing_score[r["ing_id"]] -= 0.3

        # 상위 20개 성분
        top_ings = sorted(ing_score.items(), key=lambda x: -x[1])[:20]
        top_ing_ids = [iid for iid, _ in top_ings]

        # ── 4. 성분 → 제품 탐색 (Cypher) ──
        prod_score = defaultdict(float)
        prod_matched_ings = defaultdict(list)
        prod_matched_effects = defaultdict(set)
        prod_cautions = defaultdict(list)

        if top_ing_ids:
            rows = self._run("""
                UNWIND $ing_ids AS ing_id
                MATCH (i:Ingredient {id: ing_id})<-[:CONTAINS_INGREDIENT]-(p:Product)
                RETURN p.id AS pid, p.name AS pname, p.brand AS brand,
                       p.category AS category, p.description AS description,
                       i.id AS ing_id, i.name AS ing_name
            """, ing_ids=top_ing_ids)

            ing_score_map = dict(top_ings)
            for r in rows:
                pid = r["pid"]
                iid = r["ing_id"]
                prod_score[pid] += ing_score_map.get(iid, 0)
                if r["ing_name"] not in prod_matched_ings[pid]:
                    prod_matched_ings[pid].append(r["ing_name"])
                prod_matched_effects[pid].update(ing_matched_effects.get(iid, []))

            # FOUND_IN_PRODUCT도 확인
            rows = self._run("""
                UNWIND $ing_ids AS ing_id
                MATCH (i:Ingredient {id: ing_id})-[:FOUND_IN_PRODUCT]->(p:Product)
                RETURN p.id AS pid, i.id AS ing_id, i.name AS ing_name
            """, ing_ids=top_ing_ids)
            for r in rows:
                pid = r["pid"]
                iid = r["ing_id"]
                prod_score[pid] += ing_score_map.get(iid, 0) * 0.8
                if r["ing_name"] not in prod_matched_ings[pid]:
                    prod_matched_ings[pid].append(r["ing_name"])
                prod_matched_effects[pid].update(ing_matched_effects.get(iid, []))

        # 제품 직접 효능 보너스
        if needed_effects and list(prod_score):
            rows = self._run("""
                UNWIND $effects AS eff_name
                MATCH (p:Product)-[:PRODUCT_HAS_EFFECT]->(e:Effect {name: eff_name})
                RETURN p.id AS pid, eff_name
            """, effects=needed_effects)
            for r in rows:
                prod_score[r["pid"]] += 0.5
                prod_matched_effects[r["pid"]].add(r["eff_name"])

        # 부작용/주의사항
        if list(prod_score):
            prod_ids = list(prod_score.keys())

            # 제품 직접 부작용
            rows = self._run("""
                UNWIND $pids AS pid
                MATCH (p:Product {id: pid})-[:PRODUCT_HAS_SIDE_EFFECT]->(se:SideEffect)
                RETURN pid, se.name AS se_name
            """, pids=prod_ids)
            for r in rows:
                prod_cautions[r["pid"]].append(r["se_name"])

            # 성분 부작용
            rows = self._run("""
                UNWIND $ing_ids AS ing_id
                MATCH (i:Ingredient {id: ing_id})-[:HAS_SIDE_EFFECT]->(se:SideEffect)
                RETURN ing_id, i.name AS ing_name, se.name AS se_name
            """, ing_ids=top_ing_ids)
            se_by_ing = defaultdict(list)
            for r in rows:
                se_by_ing[r["ing_id"]].append(r["se_name"])

            for pid, ing_names in prod_matched_ings.items():
                for ing_name in ing_names:
                    # ing_name → ing_id 역방향 (간단히 Cypher)
                    rows2 = self._run("""
                        MATCH (i:Ingredient) WHERE i.name = $name OR toLower(i.name) = toLower($name)
                        RETURN i.id AS ing_id LIMIT 1
                    """, name=ing_name)
                    if rows2:
                        for se in se_by_ing.get(rows2[0]["ing_id"], []):
                            if se not in prod_cautions[pid]:
                                prod_cautions[pid].append(se)

            # 피부타입 부적합 제품 페널티
            if skin_type:
                rows = self._run("""
                    MATCH (p:Product)-[:NOT_RECOMMENDED_FOR]->(st:SkinType {name: $st})
                    RETURN p.id AS pid
                """, st=skin_type)
                for r in rows:
                    prod_score[r["pid"]] -= 3.0

        # ── 5. 상위 K개 제품 선정 ──
        top_prods = sorted(prod_score.items(), key=lambda x: -x[1])
        top_prods = [(pid, s) for pid, s in top_prods if s > 0][:top_k]

        # 제품 상세 정보 가져오기
        if top_prods:
            top_prod_ids = [pid for pid, _ in top_prods]
            rows = self._run("""
                UNWIND $pids AS pid
                MATCH (p:Product {id: pid})
                RETURN p.id AS id, p.name AS name, p.brand AS brand,
                       p.category AS category, p.description AS description
            """, pids=top_prod_ids)
            prod_info = {r["id"]: r for r in rows}
        else:
            prod_info = {}

        # ── 6. 결과 조합 ──
        recommendations = []
        for rank, (pid, score) in enumerate(top_prods, 1):
            info = prod_info.get(pid, {})
            matched_effs = list(prod_matched_effects[pid])
            matched_ings = prod_matched_ings[pid]
            cautions     = prod_cautions[pid][:3]

            reason = self._build_reason(
                info.get("name", ""), skin_type, matched_ings, matched_effs, cautions
            )
            recommendations.append({
                "rank": rank,
                "score": round(score, 2),
                "product": info.get("name", ""),
                "brand": info.get("brand", ""),
                "category": info.get("category", ""),
                "description": info.get("description", ""),
                "matched_effects": matched_effs,
                "key_ingredients": matched_ings,
                "reason": reason,
                "cautions": cautions,
            })

        # ── 7. 성분 지식 ──
        ing_knowledge = []
        for ing_id, score in top_ings[:8]:
            rows = self._run("""
                MATCH (i:Ingredient {id: $iid})
                OPTIONAL MATCH (i)-[:HAS_USAGE_TIP]->(t:UsageTip)
                RETURN i.name AS name, i.mechanisms AS mechanisms,
                       collect(t.text) AS tips
            """, iid=ing_id)
            if rows and rows[0].get("name"):
                r = rows[0]
                # mechanisms가 JSON 문자열일 수 있음
                mech = r.get("mechanisms", "")
                if isinstance(mech, str) and mech.startswith("["):
                    try:
                        mech_list = json.loads(mech)
                        mech = " ".join(mech_list) if mech_list else ""
                    except Exception:
                        pass

                tips = r.get("tips", [])
                if isinstance(tips, str):
                    try:
                        tips = json.loads(tips)
                    except Exception:
                        tips = [tips]

                ing_knowledge.append({
                    "ingredient": r["name"],
                    "mechanisms": str(mech)[:200],
                    "matched_effects": ing_matched_effects.get(ing_id, []),
                    "usage_tips": [str(t)[:80] for t in (tips or [])[:2]],
                })

        return {
            "input": vlm_input,
            "needed_effects": needed_effects,
            "recommendations": recommendations,
            "ingredient_knowledge": ing_knowledge,
        }

    def _build_reason(self, prod_name, skin_type, ings, effs, cautions):
        parts = []
        if ings:
            parts.append(f"핵심 성분 {', '.join(ings[:3])}이(가) 포함")
        if effs:
            parts.append(f"{', '.join(effs[:3])} 효과 기대")
        if skin_type:
            parts.append(f"{skin_type} 피부에 적합")
        if cautions:
            parts.append(f"주의: {', '.join(cautions[:2])}")
        return ". ".join(parts) + "."

    def is_ready(self) -> bool:
        return self._driver is not None

    def close(self):
        if self._driver:
            self._driver.close()
            print("  [Neo4jRecommender] 연결 종료")


def create_recommender(backend: str = "json", **kwargs) -> BaseRecommender:
    """
    백엔드 유형에 따라 적절한 Recommender를 생성합니다.

    Args:
        backend: "json" 또는 "neo4j"
        **kwargs: 각 Recommender 생성자에 전달할 파라미터
            - json  : graph_path
            - neo4j : uri, username, password, database

    Returns:
        BaseRecommender 구현체
    """
    if backend == "json":
        return JSONRecommender(graph_path=kwargs.get("graph_path"))
    elif backend == "neo4j":
        return Neo4jRecommender(
            uri=kwargs.get("uri"),
            username=kwargs.get("username"),
            password=kwargs.get("password"),
            database=kwargs.get("database", "neo4j"),
        )
    else:
        raise ValueError(f"지원하지 않는 backend: '{backend}'. 'json' 또는 'neo4j'를 사용하세요.")
