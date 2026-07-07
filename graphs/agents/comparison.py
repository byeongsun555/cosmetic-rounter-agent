"""
제품 비교 Agent
2~3개 제품의 성분/효능/적합도를 비교 분석합니다.
"""

import json
import re
from collections import Counter

from langchain_core.messages import AIMessage, HumanMessage

from graphs.state import AgentState
from graphs.utils import extract_json
from harness.context import get_observer
from harness.constraints.guardrails import ComparisonGuardrails, GuardrailViolation
from graphs.prompts.langfuse_client import fetch_prompt


_llm = None
_graph_index = None


def _get_llm():
    global _llm
    if _llm is None:
        from graphs.config import GRAPH_CONFIG
        from graphs.llm_factory import get_llm
        _llm = get_llm(temperature=GRAPH_CONFIG["comparison_temperature"])
    return _llm


def _get_graph_index():
    global _graph_index
    if _graph_index is None:
        from graphs.config import GRAPH_CONFIG
        from core.graph_rag_recommender import GraphIndex
        _graph_index = GraphIndex(GRAPH_CONFIG["graph_rag_path"])
    return _graph_index


# ──────────────────────────────────────────────
# Fallback 매칭: LLM 제품명 추출 실패 대비
# (네이버 SEO식 초장문 제품명이 조사 "와/과"로 결합되고 공유 단어가 많으면
#  추출 LLM이 경계를 잘못 잘라 엉뚱한 조각을 만든다 → 토큰 겹침 + 희소도
#  가중으로 원본 메시지에서 직접 재탐색하여 보정)
# ──────────────────────────────────────────────

_doc_freq = None      # token -> 토큰을 포함한 제품 수 (희소도 계산)
_prod_tokens = None   # product_id -> set(tokens)

_TOKEN_RE = re.compile(r"[0-9a-z가-힣]+")
# 비교 의도/잡음 — 제품 식별에 무의미한 토큰
_CMP_STOPWORDS = {
    "비교", "해줘", "제품", "차이", "그리고", "이랑", "둘다",
    "어떤", "뭐가", "좋아", "좋은", "추천", "주세요", "알려줘",
}
# 매칭 토큰 중 최소 하나는 df<=5 (전체 154개 중 5개 이하 등장)여야 후보 인정.
# 'EGF·재생크림' 같은 흔한 단어만 겹쳐 오매칭되는 것을 차단.
_DISTINCT_THRESH = 0.2


def _tokenize(text: str) -> list[str]:
    """제품명/메시지를 토큰화 (2자 이상, 잡음 제거)."""
    return [
        t for t in _TOKEN_RE.findall(text.lower())
        if len(t) >= 2 and t not in _CMP_STOPWORDS
    ]


def _ensure_token_index(idx) -> None:
    """제품명 토큰 인덱스 + 토큰별 등장 제품 수(df) 를 1회 구축."""
    global _doc_freq, _prod_tokens
    if _doc_freq is not None:
        return
    df: Counter = Counter()
    pt: dict = {}
    for prod in idx.nodes.get("review_products", []):
        toks = set(_tokenize(prod.get("name", "")))
        pt[prod["id"]] = toks
        for t in toks:
            df[t] += 1
    _prod_tokens = pt
    _doc_freq = df  # 마지막에 할당 → 가드(_doc_freq is None)가 곧 '준비 완료' 신호


def _token_overlap_match(idx, text: str, exclude_ids: set, top_k: int) -> list[dict]:
    """
    메시지 전체에서 제품을 토큰 겹침으로 직접 매칭 (LLM 추출 폴백, LLM 비의존).

    희소도(1/df) 가중 합으로 점수화하되, 매칭 토큰 중 하나 이상이
    충분히 distinctive(df 작음)해야 후보로 인정 → 흔한 단어 오매칭 차단.
    """
    _ensure_token_index(idx)
    msg = text.lower()
    if not msg.strip():
        return []

    scored = []
    for prod in idx.nodes.get("review_products", []):
        pid = prod["id"]
        if pid in exclude_ids:
            continue
        # 제품 토큰이 메시지에 '부분 문자열'로 등장하는지 검사.
        # 토큰 단위 교집합이 아니라 부분 문자열로 보는 이유: 한국어 조사 결합
        # ("살렉스와")으로 distinctive 토큰("살렉스")을 놓치는 것을 막기 위함.
        matched = [t for t in _prod_tokens.get(pid, ()) if t in msg]
        if not matched:
            continue
        if max(1.0 / _doc_freq[t] for t in matched) < _DISTINCT_THRESH:
            continue  # 흔한 토큰만 겹침 → 제외
        score = sum(1.0 / _doc_freq[t] for t in matched)
        scored.append((score, prod))

    scored.sort(key=lambda x: x[0], reverse=True)
    return [prod for _, prod in scored[:top_k]]


def _enrich_product(idx, node: dict) -> dict:
    """제품 노드에 성분/효능/부작용 상세를 부착."""
    pid = node["id"]

    # 성분 정보 (CONTAINS_INGREDIENT 는 제품→성분 방향 → neighbors_out)
    # 효능/부작용은 그래프에 제품 단위 엣지가 없으므로 성분들의 것을 집계
    ingredients = []
    effects, side_effects = [], []
    for _, ing_node in idx.neighbors_out(pid, "CONTAINS_INGREDIENT"):
        ing_effects = [e.get("name", "") for _, e in idx.neighbors_out(ing_node["id"], "HAS_EFFECT")]
        ing_side = [e.get("name", "") for _, e in idx.neighbors_out(ing_node["id"], "HAS_SIDE_EFFECT")]
        ingredients.append({
            "name": ing_node.get("name", ""),
            "effects": ing_effects,
            "side_effects": ing_side,
        })
        for e in ing_effects:
            if e and e not in effects:
                effects.append(e)
        for s in ing_side:
            if s and s not in side_effects:
                side_effects.append(s)

    return {
        **node,
        "ingredients_detail": ingredients,
        "effects": effects,
        "side_effects": side_effects,
    }


def _lookup_product(idx, product_name: str) -> dict:
    """그래프에서 제품 상세 조회 (fuzzy matching)"""
    query = product_name.lower().strip()
    best_match = None
    best_score = 0

    for prod_node in idx.nodes.get("review_products", []):
        name_lower = prod_node.get("name", "").lower()
        # 정확 매칭
        if query == name_lower:
            best_match = prod_node
            break
        # 부분 매칭
        if query in name_lower or name_lower in query:
            score = len(query) / max(len(name_lower), 1)
            if score > best_score:
                best_score = score
                best_match = prod_node

    if not best_match:
        return {}
    return _enrich_product(idx, best_match)


def _format_product_detail(prod: dict) -> str:
    """제품 상세를 텍스트로 포맷팅"""
    lines = [f"### {prod.get('name', '')} ({prod.get('brand', '')})"]
    lines.append(f"- 카테고리: {prod.get('category', '')}")
    if prod.get("description"):
        lines.append(f"- 설명: {prod['description'][:200]}")

    ings = prod.get("ingredients_detail", [])
    if ings:
        lines.append("- 핵심 성분:")
        for ing in ings[:8]:
            effs = ", ".join(ing.get("effects", [])[:3])
            lines.append(f"  - {ing['name']}: {effs}")

    effects = prod.get("effects", [])
    if effects:
        lines.append(f"- 효능: {', '.join(effects)}")

    se = prod.get("side_effects", [])
    if se:
        lines.append(f"- 부작용/주의: {', '.join(se)}")

    return "\n".join(lines)


@get_observer().track("comparison")
def comparison_node(state: AgentState) -> dict:
    """
    제품 비교 노드

    1) 사용자 메시지에서 제품명 추출
    2) Graph RAG에서 제품 조회
    3) LLM으로 비교 분석 생성
    """
    llm = _get_llm()
    idx = _get_graph_index()

    # 마지막 사용자 메시지 (제품명 추출 + 폴백 재탐색에 공통 사용)
    last_msg = ""
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            last_msg = msg.content
            break

    # 사용자 메시지에서 제품명 추출
    product_names = state.get("comparison_products", [])
    if not product_names:
        prompt = fetch_prompt("comparison-product-search", user_message=last_msg)
        response = llm.invoke([{"role": "user", "content": prompt}])
        parsed = extract_json(response.content)
        product_names = parsed.get("products", [])

    try:
        ComparisonGuardrails().validate_products(product_names)
    except GuardrailViolation as e:
        # '제품 수 부족'은 아래 폴백 재탐색으로 복구 시도, 그 외(중복 등)는 즉시 안내
        if e.rule != "min_products":
            return {
                "final_response": e.message,
                "messages": [AIMessage(content=e.message)],
                "current_agent": "comparison",
                "consultation_complete": True,
            }

    # 제품 조회
    products = []
    not_found = []
    for name in product_names[:3]:
        prod = _lookup_product(idx, name)
        if prod:
            products.append(prod)
        else:
            not_found.append(name)

    # 폴백: LLM 추출이 긴 제품명을 잘못 쪼개 2개 미만만 찾았을 때,
    # 원본 메시지에서 토큰 겹침으로 제품을 직접 재탐색 (LLM 비의존)
    if len(products) < 2:
        have = {p["id"] for p in products}
        # 최소 2개까지만 보충 (노이즈 3번째 제품 유입 방지)
        for node in _token_overlap_match(idx, last_msg, have, top_k=2 - len(products)):
            products.append(_enrich_product(idx, node))
            have.add(node["id"])

    if len(products) < 2:
        found_names = [p.get("name", "") for p in products]
        error_msg = (
            f"비교할 제품을 충분히 찾지 못했습니다.\n"
            f"찾은 제품: {', '.join(found_names) if found_names else '없음'}\n"
            f"못 찾은 제품: {', '.join(not_found)}"
        )
        return {
            "final_response": error_msg,
            "messages": [AIMessage(content=error_msg)],
            "current_agent": "comparison",
            "consultation_complete": True,
        }

    # 비교 분석 생성
    product_details = "\n\n".join([_format_product_detail(p) for p in products])

    skin_type = "정상"
    conditions = []
    vlm_input = state.get("vlm_input", {})
    if vlm_input:
        skin_type = vlm_input.get("skin_type", "정상")
        conditions = vlm_input.get("conditions", [])

    prompt = fetch_prompt(
        "comparison-compare",
        skin_type=skin_type,
        conditions=", ".join(conditions) if conditions else "미지정",
        product_details=product_details,
    )

    response = llm.invoke([{"role": "user", "content": prompt}])

    comparison_result = {
        "products": [p.get("name", "") for p in products],
        "comparison_text": response.content,
    }

    return {
        "comparison_result": comparison_result,
        "final_response": response.content,
        "messages": [AIMessage(content=response.content)],
        "current_agent": "comparison",
        "consultation_complete": True,
    }
