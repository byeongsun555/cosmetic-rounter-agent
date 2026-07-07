#!/usr/bin/env python3
"""
Graph RAG 기반 화장품 추천 엔진

VLM 피부 진단 결과를 입력으로 받아 통합 그래프를 탐색하여
맞춤 제품을 추천합니다.

VLM 입력 형식:
{
  "skin_type":   "지성",
  "conditions":  ["여드름", "모공"],
  "concerns":    ["피부결개선", "보습"],
  "current_ingredients": ["레티놀"],
  "sensitivity": "낮음"
}

사용법:
    # 파일로 진단 결과 입력
    python3 graph_rag_recommender.py --vlm vlm_result.json

    # 명령줄로 직접 입력
    python3 graph_rag_recommender.py \\
        --skin-type 지성 \\
        --conditions 여드름 모공 \\
        --concerns 보습 피부결개선

    # API 서버로 실행
    python3 graph_rag_recommender.py --serve --port 8000
"""

import json, logging, re, sys, argparse
from pathlib import Path
from collections import defaultdict

logger = logging.getLogger(__name__)


def _resolve_image(image_url: str) -> str:
    """제품 이미지 — 로컬 수집본 우선, 없으면 CDN URL 폴백"""
    try:
        from core.product_images import local_image_path
        return local_image_path(image_url) or image_url
    except Exception:
        return image_url


def _build_efficacy(ings: list) -> dict:
    """key_ingredients 각각의 효능 설명 매핑 (hover 툴팁용)"""
    try:
        from core.ingredient_efficacy import build_efficacy_map
        return build_efficacy_map(ings)
    except Exception:
        return {}


# ──────────────────────────────────────────────
# 정규화 (빌더와 동일)
# ──────────────────────────────────────────────
CONDITION_TO_EFFECTS = {
    "여드름":   ["여드름개선","항염","피지조절","각질제거"],
    "홍조":     ["진정","항염","피부장벽강화","홍조개선"],
    "건조":     ["보습","피부장벽강화"],
    "주름":     ["주름개선","콜라겐촉진","항산화","피부탄력"],
    "색소침착": ["미백","멜라닌억제"],
    "잡티":     ["미백","멜라닌억제"],
    "모공":     ["모공축소","피지조절"],
    "칙칙함":   ["미백","항산화","피부결개선"],
    "민감성":   ["진정","피부장벽강화","항염"],
    "탄력저하": ["피부탄력","콜라겐촉진"],
    "각질":     ["각질제거","보습"],
    "피지과다": ["피지조절","모공축소","항염"],
    "피부재생": ["피부재생","피부장벽강화"],
}

# 피부타입 → 부적합 성분 경고
SKIN_TYPE_CAUTIONS = {
    "민감성":  ["레티놀","AHA","BHA","트라넥삼산","아젤라산"],
    "건성":    ["AHA","BHA"],
    "여드름성":["코코넛오일","라놀린"],
}

# 영어 효능 키워드 → 한국어 매핑
EFF_EN_TO_KO = {
    "moisturizing": "보습", "hydration": "보습",
    "whitening": "미백", "brightening": "미백",
    "anti-aging": "주름개선", "wrinkle": "주름개선",
    "soothing": "진정", "calming": "진정",
    "acne": "여드름개선",
    "antioxidant": "항산화",
    "barrier": "피부장벽강화",
}

def map_condition_to_effects(conditions: list[str]) -> list[str]:
    """피부 상태 목록 → 필요 효능 목록"""
    needed = []
    for cond in conditions:
        for eff in CONDITION_TO_EFFECTS.get(cond, [cond]):
            if eff not in needed: needed.append(eff)
    return needed


# ──────────────────────────────────────────────
# 그래프 로더 및 인덱스 구성
# ──────────────────────────────────────────────
class GraphIndex:
    def __init__(self, graph_path):
        logger.info("그래프 로딩 %s", graph_path)
        self.graph_path = graph_path
        with open(graph_path, "r", encoding="utf-8") as f:
            self.g = json.load(f)
        self.nodes = self.g.get("nodes", {})
        self.edges = self.g.get("edges", [])
        self._build_index()
        logger.info(
            "그래프 로딩 완료 nodes=%d edges=%d",
            len(self.node_by_id), len(self.edges),
        )

    def reload(self):
        """디스크에서 JSON 재로딩 + 인덱스 재구축"""
        logger.info("그래프 리로드 시작 %s", self.graph_path)
        with open(self.graph_path, "r", encoding="utf-8") as f:
            self.g = json.load(f)
        self.nodes = self.g.get("nodes", {})
        self.edges = self.g.get("edges", [])
        self._build_index()
        logger.info(
            "그래프 리로드 완료 nodes=%d edges=%d",
            len(self.node_by_id), len(self.edges),
        )

    def _build_index(self):
        # 노드 ID → 노드 객체
        self.node_by_id = {}
        for cat, nlist in self.nodes.items():
            for n in nlist:
                self.node_by_id[n["id"]] = n

        # 효능명 → 효능 ID
        self.eff_by_name = {n["name"]: n["id"]
                            for n in self.nodes.get("effects", [])}

        # 성분명 → 성분 ID
        self.ing_by_name = {}
        for n in self.nodes.get("ingredients", []):
            self.ing_by_name[n["name"]] = n["id"]
            self.ing_by_name[n["name"].lower()] = n["id"]

        # 피부타입명 → 피부타입 ID
        self.st_by_name = {n["name"]: n["id"]
                           for n in self.nodes.get("skin_types", [])}

        # 엣지 인덱스
        # src → [(type, tgt_id)]
        self.out_edges = defaultdict(list)
        # tgt → [(type, src_id)]
        self.in_edges  = defaultdict(list)
        # 엣지 속성 인덱스 (src_id, tgt_id, type) → {prop: value}
        self.edge_props = {}

        for e in self.edges:
            self.out_edges[e["source"]].append((e["type"], e["target"]))
            self.in_edges [e["target"]].append((e["type"], e["source"]))

            # 엣지 속성 캐싱 (source, target, type 제외한 나머지)
            src, tgt, etype = e["source"], e["target"], e["type"]
            props = {k: v for k, v in e.items() if k not in ("source", "target", "type")}
            if props:  # 속성이 있는 엣지만 저장
                self.edge_props[(src, tgt, etype)] = props

    def neighbors_out(self, node_id, etype=None):
        """node_id에서 나가는 이웃 (선택적으로 타입 필터)"""
        result = []
        for t, tgt in self.out_edges.get(node_id, []):
            if etype is None or t == etype:
                n = self.node_by_id.get(tgt)
                if n: result.append((t, n))
        return result

    def neighbors_in(self, node_id, etype=None):
        """node_id로 들어오는 이웃"""
        result = []
        for t, src in self.in_edges.get(node_id, []):
            if etype is None or t == etype:
                n = self.node_by_id.get(src)
                if n: result.append((t, n))
        return result


# ──────────────────────────────────────────────
# 추천 엔진
# ──────────────────────────────────────────────
class Recommender:
    def __init__(self, graph_path):
        print(f"  그래프 로딩: {graph_path}")
        self.idx = GraphIndex(graph_path)
        stats = self.idx.g.get("metadata", {}).get("stats", {})
        print(f"  노드: 성분 {stats.get('ingredients',0)}, "
              f"제품 {stats.get('review_products',0)}, "
              f"효능 {stats.get('effects',0)}")

    def reload(self):
        """GraphIndex 리로드"""
        self.idx.reload()
        stats = self.idx.g.get("metadata", {}).get("stats", {})
        print(f"  그래프 리로드 완료: 성분 {stats.get('ingredients',0)}, "
              f"제품 {stats.get('review_products',0)}")

    def recommend(self, vlm_result: dict, top_k=10) -> dict:
        """
        vlm_result:
          skin_type:   "지성"
          conditions:  ["여드름","모공"]
          concerns:    ["보습"]
          current_ingredients: ["레티놀"]
          sensitivity: "낮음"/"보통"/"높음"
        """
        skin_type   = vlm_result.get("skin_type", "")
        conditions  = vlm_result.get("conditions", [])
        concerns    = vlm_result.get("concerns", [])
        current_ings= vlm_result.get("current_ingredients", [])
        sensitivity = vlm_result.get("sensitivity", "보통")

        # ── 1. 필요 효능 목록 도출 ──
        all_conditions = conditions + concerns
        needed_effects = map_condition_to_effects(all_conditions)
        needed_effects_set = set(needed_effects)  # O(1) 검색을 위한 Set 변환
        print(f"\n  진단: {skin_type} / 상태={conditions} / 고민={concerns}")
        print(f"  필요 효능: {needed_effects}")

        # ── 2. 효능 → 성분 탐색 ──
        # effect → ingredient (HAS_EFFECT 역방향)
        ing_score = defaultdict(float)
        ing_matched_effects = defaultdict(list)

        for eff_name in needed_effects:
            eff_id = self.idx.eff_by_name.get(eff_name)
            if not eff_id: continue
            # 이 효능을 가진 성분들
            for etype, ing_node in self.idx.neighbors_in(eff_id, "HAS_EFFECT"):
                ing_id = ing_node["id"]
                ing_score[ing_id] += 1.0
                ing_matched_effects[ing_id].append(eff_name)

        # ── 3. 피부타입 필터 ──
        st_id = self.idx.st_by_name.get(skin_type)
        st_not_recommended_ings = set()
        st_recommended_ings = set()
        if st_id:
            for _, ing in self.idx.neighbors_in(st_id, "NOT_RECOMMENDED_FOR"):
                st_not_recommended_ings.add(ing["id"])
            for _, ing in self.idx.neighbors_in(st_id, "RECOMMENDED_FOR"):
                st_recommended_ings.add(ing["id"])

        # 민감도 높으면 자극 성분 페널티
        caution_ing_names = set()
        if sensitivity in ("높음",):
            caution_ing_names = set(SKIN_TYPE_CAUTIONS.get(skin_type, []))
            for cname in caution_ing_names:
                nid = self.idx.ing_by_name.get(cname)
                if nid: ing_score[nid] -= 2.0

        # 피부타입 추천 성분 보너스
        for ing_id in st_recommended_ings:
            ing_score[ing_id] += 0.5

        # ── 4. 현재 성분 고려 ──
        # 이미 사용 중이면 중복 추천 피하기 (약간 페널티)
        for cname in current_ings:
            nid = self.idx.ing_by_name.get(cname, self.idx.ing_by_name.get(cname.lower()))
            if nid: ing_score[nid] -= 0.3

        # ── 4-1. 성분 상호작용 체크 ──
        # BAD_COMBINATION: 현재 사용 중인 성분과 나쁜 조합인 성분 페널티
        # GOOD_COMBINATION: 현재 사용 중인 성분과 좋은 조합인 성분 보너스
        bad_combo_map = {}   # ing_id → [(상대 성분명, reason, tip)]
        good_combo_map = {}  # ing_id → [(상대 성분명, reason, tip)]
        for cname in current_ings:
            nid = self.idx.ing_by_name.get(cname, self.idx.ing_by_name.get(cname.lower()))
            if not nid:
                continue
            # 나쁜 조합 (나가는 + 들어오는 양방향 체크)
            for _, tgt_node in self.idx.neighbors_out(nid, "BAD_COMBINATION"):
                tid = tgt_node["id"]
                ing_score[tid] -= 2.0
                bad_combo_map.setdefault(tid, []).append(
                    (cname, self._get_edge_prop(nid, tid, "BAD_COMBINATION", "reason"),
                     self._get_edge_prop(nid, tid, "BAD_COMBINATION", "tip"))
                )
            for _, src_node in self.idx.neighbors_in(nid, "BAD_COMBINATION"):
                sid = src_node["id"]
                ing_score[sid] -= 2.0
                bad_combo_map.setdefault(sid, []).append(
                    (cname, self._get_edge_prop(sid, nid, "BAD_COMBINATION", "reason"),
                     self._get_edge_prop(sid, nid, "BAD_COMBINATION", "tip"))
                )
            # 좋은 조합
            for _, tgt_node in self.idx.neighbors_out(nid, "GOOD_COMBINATION"):
                tid = tgt_node["id"]
                ing_score[tid] += 1.5
                good_combo_map.setdefault(tid, []).append(
                    (cname, self._get_edge_prop(nid, tid, "GOOD_COMBINATION", "reason"),
                     self._get_edge_prop(nid, tid, "GOOD_COMBINATION", "tip"))
                )
            for _, src_node in self.idx.neighbors_in(nid, "GOOD_COMBINATION"):
                sid = src_node["id"]
                ing_score[sid] += 1.5
                good_combo_map.setdefault(sid, []).append(
                    (cname, self._get_edge_prop(sid, nid, "GOOD_COMBINATION", "reason"),
                     self._get_edge_prop(sid, nid, "GOOD_COMBINATION", "tip"))
                )

        # 상위 성분 정렬
        top_ings = sorted(ing_score.items(), key=lambda x: -x[1])[:20]

        # ── 5. 성분 → 제품 탐색 ──
        prod_score = defaultdict(float)
        prod_matched_ings = defaultdict(list)
        prod_matched_effects = defaultdict(set)
        prod_cautions = defaultdict(list)

        for ing_id, score in top_ings:
            ing_node = self.idx.node_by_id.get(ing_id, {})
            ing_name = ing_node.get("name", "")

            # CONTAINS_INGREDIENT 역방향: 이 성분을 가진 제품
            for etype, prod_node in self.idx.neighbors_in(ing_id, "CONTAINS_INGREDIENT"):
                pid = prod_node["id"]
                prod_score[pid] += score
                if ing_name not in prod_matched_ings[pid]:
                    prod_matched_ings[pid].append(ing_name)
                prod_matched_effects[pid].update(ing_matched_effects[ing_id])

            # FOUND_IN_PRODUCT도 확인
            for etype, prod_node in self.idx.neighbors_out(ing_id, "FOUND_IN_PRODUCT"):
                pid = prod_node["id"]
                prod_score[pid] += score * 0.8
                if ing_name not in prod_matched_ings[pid]:
                    prod_matched_ings[pid].append(ing_name)
                prod_matched_effects[pid].update(ing_matched_effects[ing_id])

        # 제품 직접 효능 추가 보너스
        for prod_node in self.idx.nodes.get("review_products", []):
            pid = prod_node["id"]
            for _, eff_node in self.idx.neighbors_out(pid, "PRODUCT_HAS_EFFECT"):
                if eff_node.get("name") in needed_effects_set:  # Set으로 O(1) 검색
                    prod_score[pid] += 0.5
                    prod_matched_effects[pid].add(eff_node["name"])

        # 부작용 주의사항 수집
        prod_combo_warnings = defaultdict(list)
        prod_combo_good = defaultdict(list)
        for pid in prod_score:
            for _, se_node in self.idx.neighbors_out(pid, "PRODUCT_HAS_SIDE_EFFECT"):
                prod_cautions[pid].append(se_node.get("name",""))
            # 성분의 부작용 + 조합 경고
            for ing_name in prod_matched_ings[pid]:
                ing_id = self.idx.ing_by_name.get(ing_name)
                if ing_id:
                    for _, se_node in self.idx.neighbors_out(ing_id, "HAS_SIDE_EFFECT"):
                        cname = se_node.get("name","")
                        if cname not in prod_cautions[pid]:
                            prod_cautions[pid].append(cname)
                    # BAD_COMBINATION 경고
                    if ing_id in bad_combo_map:
                        for cur_ing, reason, tip in bad_combo_map[ing_id]:
                            prod_score[pid] -= 1.5
                            prod_combo_warnings[pid].append({
                                "current": cur_ing,
                                "conflict": ing_name,
                                "reason": reason,
                                "tip": tip,
                            })
                    # GOOD_COMBINATION 보너스
                    if ing_id in good_combo_map:
                        for cur_ing, reason, tip in good_combo_map[ing_id]:
                            prod_score[pid] += 0.5
                            prod_combo_good[pid].append({
                                "current": cur_ing,
                                "synergy": ing_name,
                                "reason": reason,
                                "tip": tip,
                            })

        # 피부타입 부적합 제품 페널티
        for prod_node in self.idx.nodes.get("review_products", []):
            pid = prod_node["id"]
            for _, st_node in self.idx.neighbors_out(pid, "NOT_RECOMMENDED_FOR"):
                if st_node.get("name") == skin_type:
                    prod_score[pid] -= 3.0

        # ── 6. 상위 K개 제품 선정 ──
        top_prods = sorted(prod_score.items(), key=lambda x: -x[1])

        # ── 6.1. 카테고리 하드 필터링 ──
        # 근거: 사용자가 명시한 카테고리가 있으면 해당 카테고리 제품만 추천
        # 이전 soft 방식(점수 조정)과 달리, 다른 카테고리 제품은 완전히 제외
        preferred_category = vlm_result.get("preferred_category", "")
        if preferred_category:
            top_prods = [
                (pid, score) for pid, score in top_prods
                if preferred_category in self.idx.node_by_id.get(pid, {}).get("category", "")
            ]

        # 점수 0 이하 제외
        top_prods = [(pid, s) for pid, s in top_prods if s > 0][:top_k]

        # ── 6.4. 변별력 보조 점수 (동점 방지) ──
        # 근거: 매칭 성분이 같아 원점수가 동일한 제품들을, 매칭 효과의 다양성과
        #       제품이 보유한 기능성 성분 수로 미세 차등 → 정규화 후 순위 변별력 확보
        from core.ingredient_efficacy import get_efficacy
        adjusted = []
        for pid, s in top_prods:
            eff_diversity = len(prod_matched_effects[pid])  # 매칭된 효과 종류 수
            all_ings = [
                n.get("name", "")
                for _, n in self.idx.neighbors_out(pid, "CONTAINS_INGREDIENT")
                if n.get("name")
            ]
            func_count = sum(1 for ing in all_ings if get_efficacy(ing))  # 효과 있는 성분 수
            bonus = eff_diversity * 0.25 + func_count * 0.12
            adjusted.append((pid, s + bonus))
        adjusted.sort(key=lambda x: -x[1])
        top_prods = adjusted

        # ── 6.5. 점수 정규화 (3.0~10.0점) ──
        # 근거: 가드레일 최소 기준(0.3) 만족 + 사용자에게 직관적인 3-10점 범위
        if top_prods:
            max_score = top_prods[0][1]  # 최고 점수
            min_score = min(s for _, s in top_prods)
            score_range = max_score - min_score

            # Min-Max 정규화: 3.0 + (정규화 비율) * 7.0 → 3.0~10.0 범위
            # 단, 모든 점수가 같으면 10점 부여
            if score_range > 0:
                normalized_prods = [
                    (pid, 3.0 + ((s - min_score) / score_range) * 7.0)
                    for pid, s in top_prods
                ]
            else:
                normalized_prods = [(pid, 10.0) for pid, s in top_prods]
            top_prods = normalized_prods

        # ── 7. 결과 조합 ──
        recommendations = []
        for rank, (pid, score) in enumerate(top_prods, 1):
            prod_node = self.idx.node_by_id.get(pid, {})
            matched_effs = list(prod_matched_effects[pid])
            matched_ings = prod_matched_ings[pid]
            cautions     = prod_cautions[pid][:3]

            # 제품의 실제 전체 성분 목록 조회 (CONTAINS_INGREDIENT)
            # 근거: matched_ings는 점수 상위 공통 성분만 포함하므로 제품별로 동일하게 보임.
            #       제품 고유 성분을 보완하면 카드 간 구분이 명확해짐.
            all_prod_ing_names = [
                n.get("name", "")
                for _, n in self.idx.neighbors_out(pid, "CONTAINS_INGREDIENT")
                if n.get("name")
            ]
            # key_ingredients: 매칭 성분 우선, 나머지 제품 성분으로 최대 5개 보완
            seen = set(matched_ings)
            extra = [i for i in all_prod_ing_names if i not in seen]
            key_ings = matched_ings + extra
            key_ings = key_ings[:5]

            # 추천 이유 문장 생성
            # matched_ings(고민 매칭 성분) + extra(제품 고유 성분)를 구분 전달 →
            # 매칭 성분은 "왜 추천", 고유 성분은 "이 제품만의 차별점"으로 표현
            reason = self._build_reason(
                prod_node.get("name",""), skin_type,
                matched_ings, extra, matched_effs, cautions
            )

            rec_item = {
                "rank": rank,
                "id": pid,  # 제품 ID (이미지 파일명에 사용)
                "score": round(score, 1),  # 소수점 1자리로 변경
                "product": prod_node.get("name",""),
                "brand":   prod_node.get("brand",""),
                "category":prod_node.get("category",""),
                "description": prod_node.get("description",""),
                "image_url":   _resolve_image(prod_node.get("image_url","")),  # 로컬 우선, 없으면 CDN
                "product_link":prod_node.get("product_link",""),  # 제품 구매 링크
                "price":       prod_node.get("price",""),
                "matched_effects":    matched_effs,
                "key_ingredients":    key_ings,
                "ingredient_efficacy": _build_efficacy(key_ings),  # 성분 hover 툴팁용
                "reason":             reason,
                "cautions":           cautions,
                "source_file":        prod_node.get("source_file",""),
            }
            if prod_combo_warnings.get(pid):
                rec_item["combination_warnings"] = prod_combo_warnings[pid]
            if prod_combo_good.get(pid):
                rec_item["good_combinations"] = prod_combo_good[pid]
            recommendations.append(rec_item)

        # ── 7-1. 추천 제품 간 성분 충돌/시너지 감지 ──
        cross_warnings, cross_good = self._check_cross_product_combos(recommendations)
        if cross_warnings:
            for w in cross_warnings:
                # 해당 제품에 경고 추가
                for rec in recommendations:
                    if rec["product"] in (w["product_a"], w["product_b"]):
                        rec.setdefault("cross_product_warnings", []).append(w)
        if cross_good:
            for g in cross_good:
                for rec in recommendations:
                    if rec["product"] in (g["product_a"], g["product_b"]):
                        rec.setdefault("cross_product_synergies", []).append(g)

        # 사용된 성분 지식 요약
        ing_knowledge = []
        for ing_id, score in top_ings[:8]:
            ing_node = self.idx.node_by_id.get(ing_id, {})
            if not ing_node.get("name"): continue
            tips = []
            for _, tip_node in self.idx.neighbors_out(ing_id, "HAS_USAGE_TIP"):
                tips.append(tip_node.get("text",""))
            ing_knowledge.append({
                "ingredient": ing_node.get("name"),
                "mechanisms": ing_node.get("mechanisms",""),
                "matched_effects": ing_matched_effects[ing_id],
                "usage_tips": tips[:2],
            })

        logger.info(
            "추천 스코어링 완료: 후보 %d개 → 최종 %d개",
            len(prod_score), len(recommendations),
        )

        return {
            "input": vlm_result,
            "needed_effects": needed_effects,
            "recommendations": recommendations,
            "ingredient_knowledge": ing_knowledge,
            "cross_product_warnings": cross_warnings,
            "cross_product_synergies": cross_good,
        }

    def _get_edge_prop(self, src_id, tgt_id, etype, prop):
        """엣지의 특정 프로퍼티 값을 가져옴 (O(1) 해시 조회)"""
        key = (src_id, tgt_id, etype)
        return self.idx.edge_props.get(key, {}).get(prop, "")

    def _check_cross_product_combos(self, recommendations: list):
        """추천 제품 간 성분 충돌/시너지 감지"""
        warnings = []
        good = []
        seen_pairs = set()

        for i, rec_a in enumerate(recommendations):
            for rec_b in recommendations[i+1:]:
                for ing_a in rec_a.get("key_ingredients", []):
                    aid = self.idx.ing_by_name.get(ing_a, self.idx.ing_by_name.get(ing_a.lower()))
                    if not aid:
                        continue
                    for ing_b in rec_b.get("key_ingredients", []):
                        bid = self.idx.ing_by_name.get(ing_b, self.idx.ing_by_name.get(ing_b.lower()))
                        if not bid or aid == bid:
                            continue
                        pair_key = tuple(sorted([aid, bid]))
                        if pair_key in seen_pairs:
                            continue
                        # BAD_COMBINATION 체크 (양방향)
                        reason = self._get_edge_prop(aid, bid, "BAD_COMBINATION", "reason")
                        if not reason:
                            reason = self._get_edge_prop(bid, aid, "BAD_COMBINATION", "reason")
                            if reason:
                                aid, bid = bid, aid
                        if reason:
                            tip = self._get_edge_prop(aid, bid, "BAD_COMBINATION", "tip")
                            seen_pairs.add(pair_key)
                            warnings.append({
                                "product_a": rec_a["product"],
                                "product_b": rec_b["product"],
                                "ingredient_a": ing_a,
                                "ingredient_b": ing_b,
                                "reason": reason,
                                "tip": tip,
                            })
                            continue
                        # GOOD_COMBINATION 체크 (양방향)
                        reason = self._get_edge_prop(aid, bid, "GOOD_COMBINATION", "reason")
                        if not reason:
                            reason = self._get_edge_prop(bid, aid, "GOOD_COMBINATION", "reason")
                            if reason:
                                aid, bid = bid, aid
                        if reason:
                            tip = self._get_edge_prop(aid, bid, "GOOD_COMBINATION", "tip")
                            seen_pairs.add(pair_key)
                            good.append({
                                "product_a": rec_a["product"],
                                "product_b": rec_b["product"],
                                "ingredient_a": ing_a,
                                "ingredient_b": ing_b,
                                "reason": reason,
                                "tip": tip,
                            })

        return warnings, good

    # 제품 고유 성분의 차별 효과 힌트
    _EXTRA_HINT = {
        "세라마이드": "장벽 보습", "히알루론산": "깊은 수분", "소듐하이알루로네이트": "수분",
        "아데노신": "탄력", "펩타이드": "탄력·주름", "콜라겐": "탄력",
        "스쿠알란": "유수분 보호", "시어버터": "영양 보습", "알란토인": "진정",
        "글루타치온": "미백", "비타민C": "톤업", "판테놀": "진정 보습",
        "마데카소사이드": "재생 진정", "베타글루칸": "보습 진정", "센텔라": "진정",
    }

    def _build_reason(self, prod_name, skin_type, matched_ings, extra_ings, effs, cautions):
        parts = []
        # 1) 왜 추천 — 고민에 매칭된 성분과 효과
        if matched_ings:
            eff_str = ", ".join(effs[:2]) if effs else "맞춤 케어"
            parts.append(f"{', '.join(matched_ings[:2])} 성분이 {eff_str}에 작용")
        # 2) 이 제품만의 차별점 — 고유 성분 강조
        if extra_ings:
            first = extra_ings[0]
            hint = self._EXTRA_HINT.get(first)
            if hint:
                parts.append(f"여기에 {first}로 {hint}까지 보완")
            else:
                parts.append(f"{', '.join(extra_ings[:2])} 추가 함유")
        # 3) 피부 타입 + 주의
        if skin_type:
            parts.append(f"{skin_type} 피부에 적합")
        if cautions:
            parts.append(f"주의: {', '.join(cautions[:2])}")
        return ". ".join(parts) + "."


# ──────────────────────────────────────────────
# CLI / 서버
# ──────────────────────────────────────────────
def run_cli(args, rec: Recommender):
    if args.vlm:
        with open(args.vlm) as f:
            vlm = json.load(f)
    else:
        vlm = {
            "skin_type":  args.skin_type or "",
            "conditions": args.conditions or [],
            "concerns":   args.concerns   or [],
            "current_ingredients": args.current_ingredients or [],
            "sensitivity": args.sensitivity or "보통",
        }

    result = rec.recommend(vlm, top_k=args.top_k)

    print(f"\n{'='*60}")
    print(f"  📊 추천 결과 (상위 {len(result['recommendations'])}개)")
    print(f"{'='*60}")
    for r in result["recommendations"]:
        print(f"\n  [{r['rank']}위] {r['product']} {'('+r['brand']+')' if r['brand'] else ''}")
        print(f"    카테고리: {r['category']}")
        print(f"    이유:     {r['reason']}")
        print(f"    효능:     {', '.join(r['matched_effects'])}")
        if r['cautions']:
            print(f"    주의:     {', '.join(r['cautions'])}")
        if r.get('combination_warnings'):
            for w in r['combination_warnings']:
                print(f"    ⚠️ 나쁜조합: {w['current']}+{w['conflict']} → {w['reason']} ({w['tip']})")
        if r.get('good_combinations'):
            for g in r['good_combinations']:
                print(f"    ✅ 좋은조합: {g['current']}+{g['synergy']} → {g['reason']}")

    # 제품 간 성분 충돌/시너지 표시
    if result.get("cross_product_warnings"):
        print(f"\n{'─'*60}")
        print(f"  ⚠️ 제품 간 성분 충돌 주의")
        for w in result["cross_product_warnings"]:
            print(f"    {w['product_a']} × {w['product_b']}")
            print(f"    → {w['ingredient_a']}+{w['ingredient_b']}: {w['reason']}")
            print(f"    💡 {w['tip']}")
    if result.get("cross_product_synergies"):
        print(f"\n{'─'*60}")
        print(f"  ✅ 제품 간 성분 시너지")
        for g in result["cross_product_synergies"]:
            print(f"    {g['product_a']} × {g['product_b']}")
            print(f"    → {g['ingredient_a']}+{g['ingredient_b']}: {g['reason']}")
            print(f"    💡 {g['tip']}")

    print(f"\n{'─'*60}")
    print(f"  💊 관련 성분 지식")
    for ik in result["ingredient_knowledge"]:
        print(f"\n  [{ik['ingredient']}]")
        if ik["mechanisms"]:
            print(f"    작용: {ik['mechanisms'][:80]}")
        for tip in ik["usage_tips"]:
            print(f"    팁:   {tip[:70]}")

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print(f"\n  저장: {args.output}")


def run_server(rec: Recommender, port: int):
    """간단한 HTTP API 서버"""
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class Handler(BaseHTTPRequestHandler):
        recommender = rec

        def do_POST(self):
            if self.path != "/recommend":
                self.send_response(404); self.end_headers(); return
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length)
            try:
                vlm = json.loads(body)
                result = self.recommender.recommend(vlm)
                resp = json.dumps(result, ensure_ascii=False, indent=2).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type","application/json; charset=utf-8")
                self.send_header("Content-Length", len(resp))
                self.end_headers()
                self.wfile.write(resp)
            except Exception as e:
                err = json.dumps({"error": str(e)}).encode()
                self.send_response(500)
                self.send_header("Content-Type","application/json")
                self.end_headers()
                self.wfile.write(err)

        def do_GET(self):
            if self.path == "/health":
                self.send_response(200); self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
            else:
                self.send_response(404); self.end_headers()

        def log_message(self, fmt, *args): pass  # 로그 억제

    print(f"\n  🚀 API 서버 시작: http://0.0.0.0:{port}/recommend")
    print(f"  POST body: {{\"skin_type\":\"지성\",\"conditions\":[\"여드름\"],\"concerns\":[\"보습\"]}}")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


def main():
    parser = argparse.ArgumentParser(description="Graph RAG 화장품 추천 엔진")
    parser.add_argument("--graph",    default="graph_rag_final.json")
    parser.add_argument("--vlm",      help="VLM 진단 결과 JSON 파일")
    parser.add_argument("--skin-type",default="")
    parser.add_argument("--conditions",    nargs="*", default=[])
    parser.add_argument("--concerns",      nargs="*", default=[])
    parser.add_argument("--current-ingredients", nargs="*", default=[])
    parser.add_argument("--sensitivity",   default="보통",
                        choices=["낮음","보통","높음"])
    parser.add_argument("--top-k",    type=int, default=10)
    parser.add_argument("--output",   help="결과 JSON 저장 경로")
    parser.add_argument("--serve",    action="store_true", help="HTTP API 서버 실행")
    parser.add_argument("--port",     type=int, default=8000)
    args = parser.parse_args()

    if not Path(args.graph).exists():
        print(f"❌ 그래프 없음: {args.graph}")
        print(f"   먼저 실행: python3 build_unified_graph_v2.py")
        sys.exit(1)

    rec = Recommender(args.graph)

    if args.serve:
        run_server(rec, args.port)
    else:
        run_cli(args, rec)


if __name__ == "__main__":
    main()
