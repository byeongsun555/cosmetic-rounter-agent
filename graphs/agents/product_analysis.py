"""
제품 분석 Agent
화장품 제품 사진에서 성분을 추출하고 Graph RAG 지식 그래프와 매칭하여 분석합니다.
"""

import re
from collections import defaultdict

from langchain_core.messages import AIMessage

from graphs.state import AgentState
from harness.context import get_observer
from harness.constraints.guardrails import ProductAnalysisGuardrails, GuardrailViolation
from graphs.prompts.langfuse_client import fetch_prompt


_llm = None


def _get_llm():
    global _llm
    if _llm is None:
        from graphs.llm_factory import get_llm
        _llm = get_llm(temperature=0.3)
    return _llm


def _extract_ingredients_from_text(raw_text: str) -> tuple[str, list[str]]:
    """VLM 출력에서 제품명과 성분 목록 파싱"""
    product_name = ""
    ingredients = []

    name_match = re.search(r"\*\*Product Name:\*\*\s*(.+)", raw_text)
    if name_match:
        product_name = name_match.group(1).strip()

    ing_match = re.search(r"\*\*Ingredients:\*\*\s*(.+)", raw_text, re.DOTALL)
    if ing_match:
        ing_text = ing_match.group(1).strip()
        if ing_text != "UNABLE_TO_READ":
            ingredients = [i.strip() for i in ing_text.split(",") if i.strip()]

    return product_name, ingredients


def _match_ingredients_to_graph(ingredients: list[str], idx) -> list[dict]:
    """추출된 성분명을 Graph RAG 지식 그래프와 매칭"""
    matched = []

    for ing_name in ingredients:
        ing_lower = ing_name.lower().strip()

        # 정확 매칭
        ing_id = idx.ing_by_name.get(ing_name) or idx.ing_by_name.get(ing_lower)

        # 부분 매칭
        if not ing_id:
            for graph_name, gid in idx.ing_by_name.items():
                if ing_lower in graph_name.lower() or graph_name.lower() in ing_lower:
                    ing_id = gid
                    break

        if ing_id:
            node = idx.node_by_id.get(ing_id, {})
            effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_id, "HAS_EFFECT")]
            side_effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_id, "HAS_SIDE_EFFECT")]
            rec_types = [st.get("name", "") for _, st in idx.neighbors_out(ing_id, "RECOMMENDED_FOR")]
            not_rec_types = [st.get("name", "") for _, st in idx.neighbors_out(ing_id, "NOT_RECOMMENDED_FOR")]
            tips = [t.get("text", "") for _, t in idx.neighbors_out(ing_id, "HAS_USAGE_TIP")]

            matched.append({
                "name": node.get("name", ing_name),
                "original_text": ing_name,
                "matched": True,
                "effects": effects,
                "side_effects": side_effects,
                "recommended_for": rec_types,
                "not_recommended_for": not_rec_types,
                "mechanisms": node.get("mechanisms", ""),
                "usage_tips": tips[:2],
            })
        else:
            matched.append({
                "name": ing_name,
                "original_text": ing_name,
                "matched": False,
            })

    return matched


def _check_ingredient_combinations(matched_ingredients: list[dict], idx) -> dict:
    """매칭된 성분 간 시너지/충돌 감지"""
    warnings = []
    synergies = []
    matched_ids = []

    for ing in matched_ingredients:
        if ing.get("matched"):
            iid = idx.ing_by_name.get(ing["name"]) or idx.ing_by_name.get(ing["name"].lower())
            if iid:
                matched_ids.append((iid, ing["name"]))

    seen = set()
    for i, (aid, aname) in enumerate(matched_ids):
        for bid, bname in matched_ids[i + 1:]:
            pair = tuple(sorted([aid, bid]))
            if pair in seen:
                continue

            # BAD_COMBINATION 체크
            for _, tgt in idx.neighbors_out(aid, "BAD_COMBINATION"):
                if tgt["id"] == bid:
                    seen.add(pair)
                    reason = _get_edge_prop(idx, aid, bid, "BAD_COMBINATION", "reason")
                    tip = _get_edge_prop(idx, aid, bid, "BAD_COMBINATION", "tip")
                    warnings.append({
                        "ingredient_a": aname,
                        "ingredient_b": bname,
                        "reason": reason,
                        "tip": tip,
                    })
                    break
            if pair in seen:
                continue

            # GOOD_COMBINATION 체크
            for _, tgt in idx.neighbors_out(aid, "GOOD_COMBINATION"):
                if tgt["id"] == bid:
                    seen.add(pair)
                    reason = _get_edge_prop(idx, aid, bid, "GOOD_COMBINATION", "reason")
                    tip = _get_edge_prop(idx, aid, bid, "GOOD_COMBINATION", "tip")
                    synergies.append({
                        "ingredient_a": aname,
                        "ingredient_b": bname,
                        "reason": reason,
                        "tip": tip,
                    })
                    break

    return {"warnings": warnings, "synergies": synergies}


def _get_edge_prop(idx, src_id, tgt_id, etype, prop):
    """엣지의 특정 프로퍼티 값 조회 — GraphIndex.edge_props O(1) 딕셔너리 사용"""
    return idx.edge_props.get((src_id, tgt_id, etype), {}).get(prop, "")


def _evaluate_skin_suitability(matched_ingredients: list[dict], vlm_input: dict) -> str:
    """이전 피부 분석 결과가 있으면 제품 적합도 평가"""
    if not vlm_input:
        return ""

    skin_type = vlm_input.get("skin_type", "")
    conditions = vlm_input.get("conditions", [])

    good_points = []
    caution_points = []

    for ing in matched_ingredients:
        if not ing.get("matched"):
            continue
        if skin_type in ing.get("not_recommended_for", []):
            caution_points.append(f"{ing['name']}은(는) {skin_type} 피부에 비추천")
        if skin_type in ing.get("recommended_for", []):
            good_points.append(f"{ing['name']}은(는) {skin_type} 피부에 추천")

        # 피부 고민에 맞는 효능 체크
        from core.graph_rag_recommender import CONDITION_TO_EFFECTS
        needed = set()
        for c in conditions:
            needed.update(CONDITION_TO_EFFECTS.get(c, []))
        matching_effs = set(ing.get("effects", [])) & needed
        if matching_effs:
            good_points.append(f"{ing['name']}의 {', '.join(matching_effs)} 효과가 도움")

    lines = []
    if good_points:
        lines.append("적합한 점: " + "; ".join(good_points[:5]))
    if caution_points:
        lines.append("주의할 점: " + "; ".join(caution_points[:5]))
    return "\n".join(lines)


def _find_similar_products(matched_ingredients: list[dict], idx, top_k: int = 5) -> list[dict]:
    """분석 제품의 성분을 공유하는 유사 제품 탐색"""
    matched_ids = set()
    matched_effects = set()

    for ing in matched_ingredients:
        if not ing.get("matched"):
            continue
        ing_id = idx.ing_by_name.get(ing["name"]) or idx.ing_by_name.get(ing["name"].lower())
        if ing_id:
            matched_ids.add(ing_id)
            for _, eff_node in idx.neighbors_out(ing_id, "HAS_EFFECT"):
                matched_effects.add(eff_node.get("name", ""))

    if not matched_ids:
        return []

    prod_info = defaultdict(lambda: {"shared_ings": [], "shared_effects": [], "score": 0.0})

    for ing_id in matched_ids:
        ing_node = idx.node_by_id.get(ing_id, {})
        for _, prod_node in idx.neighbors_in(ing_id, "CONTAINS_INGREDIENT"):
            pid = prod_node["id"]
            prod_info[pid]["shared_ings"].append(ing_node.get("name", ""))
            prod_info[pid]["score"] += 1.0

    for prod_node in idx.nodes.get("review_products", []):
        pid = prod_node["id"]
        if pid not in prod_info:
            continue
        for _, eff_node in idx.neighbors_out(pid, "PRODUCT_HAS_EFFECT"):
            if eff_node.get("name") in matched_effects:
                prod_info[pid]["shared_effects"].append(eff_node.get("name", ""))
                prod_info[pid]["score"] += 0.3

    sorted_prods = sorted(prod_info.items(), key=lambda x: -x[1]["score"])[:top_k]

    results = []
    for pid, info in sorted_prods:
        if info["score"] < 1.0:
            continue
        node = idx.node_by_id.get(pid, {})
        results.append({
            "product_id": pid,
            "product_name": node.get("name", ""),
            "brand": node.get("brand", ""),
            "category": node.get("category", ""),
            "shared_ingredients": list(set(info["shared_ings"])),
            "shared_effects": list(set(info["shared_effects"])),
            "similarity_score": round(info["score"], 2),
        })

    return results


def _check_conflicts_with_session_products(
    matched_ingredients: list[dict],
    session_recommendations: list[dict] | None,
    idx,
) -> dict:
    """분석 제품의 성분과 세션 추천 제품 성분 간 충돌/시너지 감지"""
    if not session_recommendations:
        return {"conflicts": [], "synergies": []}

    # 분석 제품 성분 ID
    analyzed_ids = {}
    for ing in matched_ingredients:
        if not ing.get("matched"):
            continue
        ing_id = idx.ing_by_name.get(ing["name"]) or idx.ing_by_name.get(ing["name"].lower())
        if ing_id:
            analyzed_ids[ing["name"]] = ing_id

    # 추천 제품 성분 ID
    rec_ing_ids = {}
    for rec in session_recommendations:
        prod_name = rec.get("product", "")
        for ing_name in rec.get("key_ingredients", []):
            ing_id = idx.ing_by_name.get(ing_name) or idx.ing_by_name.get(ing_name.lower())
            if ing_id:
                rec_ing_ids[ing_name] = (ing_id, prod_name)

    conflicts = []
    synergies = []
    seen_pairs = set()

    for a_name, a_id in analyzed_ids.items():
        for r_name, (r_id, r_prod) in rec_ing_ids.items():
            if a_id == r_id:
                continue
            pair = tuple(sorted([a_id, r_id]))
            if pair in seen_pairs:
                continue

            # BAD_COMBINATION (양방향)
            bad_found = False
            for _, tgt in idx.neighbors_out(a_id, "BAD_COMBINATION"):
                if tgt["id"] == r_id:
                    bad_found = True
                    reason = _get_edge_prop(idx, a_id, r_id, "BAD_COMBINATION", "reason")
                    tip = _get_edge_prop(idx, a_id, r_id, "BAD_COMBINATION", "tip")
                    conflicts.append({
                        "analyzed_ingredient": a_name,
                        "recommended_ingredient": r_name,
                        "recommended_product": r_prod,
                        "reason": reason,
                        "tip": tip,
                    })
                    break
            if not bad_found:
                for _, tgt in idx.neighbors_out(r_id, "BAD_COMBINATION"):
                    if tgt["id"] == a_id:
                        bad_found = True
                        reason = _get_edge_prop(idx, r_id, a_id, "BAD_COMBINATION", "reason")
                        tip = _get_edge_prop(idx, r_id, a_id, "BAD_COMBINATION", "tip")
                        conflicts.append({
                            "analyzed_ingredient": a_name,
                            "recommended_ingredient": r_name,
                            "recommended_product": r_prod,
                            "reason": reason,
                            "tip": tip,
                        })
                        break
            if bad_found:
                seen_pairs.add(pair)
                continue

            # GOOD_COMBINATION (양방향)
            for _, tgt in idx.neighbors_out(a_id, "GOOD_COMBINATION"):
                if tgt["id"] == r_id:
                    seen_pairs.add(pair)
                    reason = _get_edge_prop(idx, a_id, r_id, "GOOD_COMBINATION", "reason")
                    synergies.append({
                        "analyzed_ingredient": a_name,
                        "recommended_ingredient": r_name,
                        "recommended_product": r_prod,
                        "reason": reason,
                    })
                    break

    return {"conflicts": conflicts, "synergies": synergies}


@get_observer().track("product_analysis")
def product_analysis_node(state: AgentState) -> dict:
    """
    제품 분석 노드

    1) VLM으로 제품 사진에서 성분 추출
    2) Graph RAG 지식 그래프와 매칭
    3) 성분 효능/부작용/적합도 분석
    4) 유사 제품 탐색 + 세션 추천 제품 충돌 체크
    5) LLM으로 최종 분석 응답 생성
    """
    image_path = state.get("image_path")
    if not image_path:
        return {
            "error": "분석할 제품 이미지가 제공되지 않았습니다.",
            "current_agent": "product_analysis",
        }

    # 1) VLM으로 성분 추출
    from graphs.config import GRAPH_CONFIG
    from graphs.agents.skin_analysis import _get_vlm, _acquire_gpu, _gpu_lock

    vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])

    _acquire_gpu()
    try:
        result = vlm.analyze_skin(image_path, prompt=fetch_prompt("product-ingredient-extraction"))
    finally:
        _gpu_lock.release()

    raw_text = result.get("raw_response", "")
    if "UNABLE_TO_READ" in raw_text:
        return {
            "error": "제품 라벨의 성분을 읽을 수 없습니다. 더 선명한 이미지를 업로드해주세요.",
            "current_agent": "product_analysis",
        }

    product_name, ingredients = _extract_ingredients_from_text(raw_text)

    try:
        ProductAnalysisGuardrails().validate_vlm_result(product_name, ingredients)
    except GuardrailViolation as e:
        error_msg = e.message
        return {
            "final_response": error_msg,
            "messages": [AIMessage(content=error_msg)],
            "current_agent": "product_analysis",
        }

    # 2) Graph RAG 매칭
    from graphs.agents.comparison import _get_graph_index
    idx = _get_graph_index()
    matched = _match_ingredients_to_graph(ingredients, idx)
    combos = _check_ingredient_combinations(matched, idx)

    # 3) 피부 적합도 평가 (이전 분석 결과가 있으면)
    vlm_input = state.get("vlm_input")
    skin_suitability = _evaluate_skin_suitability(matched, vlm_input)

    # 4) 유사 제품 탐색 + 세션 추천 제품 충돌 체크
    similar_products = _find_similar_products(matched, idx, top_k=5)
    cross_conflicts = _check_conflicts_with_session_products(
        matched, state.get("recommendations"), idx
    )

    # 5) LLM으로 분석 응답 합성
    product_info = f"제품명: {product_name or '확인 불가'}\n추출된 성분: {', '.join(ingredients)}"

    matched_lines = []
    for m in matched:
        if m.get("matched"):
            effs = ", ".join(m.get("effects", [])[:3])
            se = ", ".join(m.get("side_effects", [])[:2])
            line = f"- {m['name']}: 효능={effs}"
            if se:
                line += f" / 주의={se}"
            matched_lines.append(line)
        else:
            matched_lines.append(f"- {m['name']}: (지식 그래프에 없음)")

    ingredient_analysis = "\n".join(matched_lines)

    if combos["warnings"]:
        ingredient_analysis += "\n\n성분 충돌 경고:"
        for w in combos["warnings"]:
            ingredient_analysis += f"\n- {w['ingredient_a']} + {w['ingredient_b']}: {w['reason']}"

    if combos["synergies"]:
        ingredient_analysis += "\n\n성분 시너지:"
        for s in combos["synergies"]:
            ingredient_analysis += f"\n- {s['ingredient_a']} + {s['ingredient_b']}: {s['reason']}"

    skin_context = ""
    if skin_suitability:
        skin_context = f"## 사용자 피부 적합도 분석\n{skin_suitability}"

    # 유사 제품 텍스트
    similar_text = ""
    if similar_products:
        lines = []
        for sp in similar_products[:3]:
            shared = ", ".join(sp["shared_ingredients"][:3])
            lines.append(f"- {sp['product_name']} ({sp['brand']}): 공유 성분 {shared}")
        similar_text = "\n".join(lines)

    # 추천 제품 충돌 텍스트
    cross_text = ""
    if cross_conflicts["conflicts"]:
        cross_lines = []
        for c in cross_conflicts["conflicts"]:
            cross_lines.append(
                f"- {c['analyzed_ingredient']} + {c['recommended_ingredient']} "
                f"({c['recommended_product']}): {c['reason']}"
            )
        cross_text = "충돌:\n" + "\n".join(cross_lines)
    if cross_conflicts["synergies"]:
        syn_lines = []
        for s in cross_conflicts["synergies"]:
            syn_lines.append(
                f"- {s['analyzed_ingredient']} + {s['recommended_ingredient']} "
                f"({s['recommended_product']}): {s['reason']}"
            )
        cross_text += ("\n" if cross_text else "") + "시너지:\n" + "\n".join(syn_lines)

    llm = _get_llm()
    prompt = fetch_prompt(
        "product-analysis-synthesis",
        product_info=product_info,
        ingredient_analysis=ingredient_analysis,
        skin_context=skin_context,
        similar_products_text=similar_text or "없음",
        cross_product_text=cross_text or "없음",
    )
    response = llm.invoke([{"role": "user", "content": prompt}])

    analysis_result = {
        "product_name": product_name,
        "extracted_ingredients": ingredients,
        "matched_ingredients": matched,
        "combinations": combos,
        "skin_suitability": skin_suitability,
        "similar_products": similar_products,
        "cross_product_conflicts": cross_conflicts,
    }

    return {
        "product_analysis": analysis_result,
        "final_response": response.content,
        "messages": [AIMessage(content=response.content)],
        "current_agent": "product_analysis",
        "image_path": None,
    }
