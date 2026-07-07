#!/usr/bin/env python3
"""
매칭된 제품 데이터를 Graph RAG 형식으로 변환

사용법:
    python scripts/convert_to_graph_rag.py

입력:
    - data/matched/matched_products.json
    - data/graph_rag_unified_cleaned.json (기존 Graph RAG)

출력:
    - data/graph_rag_unified_cleaned.json (업데이트됨)
    - data/graph_rag_backup_YYYYMMDD.json (백업)
"""

import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict
from collections import defaultdict


# 입출력 경로
MATCHED_FILE = Path("data/matched/matched_products.json")
GRAPH_RAG_FILE = Path("data/graph_rag_unified_cleaned.json")
BACKUP_DIR = Path("data/backups")

BACKUP_DIR.mkdir(parents=True, exist_ok=True)


def load_json(file_path: Path) -> Dict:
    """JSON 파일 로드"""
    if not file_path.exists():
        print(f"❌ 파일을 찾을 수 없습니다: {file_path}")
        return {}

    with open(file_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    print(f"✅ {file_path.name}: 로드 완료")
    return data


def backup_graph_rag(graph_data: Dict):
    """기존 Graph RAG 백업"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_file = BACKUP_DIR / f"graph_rag_backup_{timestamp}.json"

    with open(backup_file, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, ensure_ascii=False, indent=2)

    print(f"💾 백업 완료: {backup_file}")


def get_next_product_id(graph_data: Dict) -> int:
    """다음 제품 ID 번호 가져오기"""
    products = graph_data.get("nodes", {}).get("review_products", [])
    if not products:
        return 1

    # 기존 ID에서 최대값 찾기
    max_id = 0
    for product in products:
        prod_id = product.get("id", "prod_0")
        try:
            num = int(prod_id.split("_")[1])
            max_id = max(max_id, num)
        except (IndexError, ValueError):
            continue

    return max_id + 1


def get_next_ingredient_id(graph_data: Dict) -> int:
    """다음 성분 ID 번호 가져오기"""
    ingredients = graph_data.get("nodes", {}).get("ingredients", [])
    if not ingredients:
        return 0

    max_id = 0
    for ing in ingredients:
        ing_id = ing.get("id", "ing_0")
        try:
            num = int(ing_id.split("_")[1])
            max_id = max(max_id, num)
        except (IndexError, ValueError):
            continue

    return max_id + 1


def get_ingredient_id_map(graph_data: Dict) -> Dict[str, str]:
    """성분명 → 성분 ID 매핑"""
    ingredients = graph_data.get("nodes", {}).get("ingredients", [])
    return {ing["name"]: ing["id"] for ing in ingredients}


def create_product_node(
    product: Dict,
    product_id: str,
) -> Dict:
    """제품 노드 생성"""
    return {
        "id": product_id,
        "name": product["product_name"],
        "brand": product.get("brand", ""),
        "category": product.get("category", ""),
        "description": f"{product.get('effect', '')} (가격: {product.get('price', 0):,}원)",
        "source_file": "naver_shopping_api",
        "mention_count": 1,
        "price": product.get("price", 0),
        "image": product.get("image", ""),
        "link": product.get("link", ""),
    }


def create_ingredient_node(
    ingredient_name: str,
    ingredient_id: str,
) -> Dict:
    """성분 노드 생성 (신규 성분인 경우)"""
    return {
        "id": ingredient_id,
        "name": ingredient_name,
        "mention_count": 1,
        "sources": ["naver_mfds_matching"],
        "mechanisms": "",
        "summary": "",
        "effects": [],
        "side_effects": [],
        "usage_tips_raw": [],
        "recommended_skin_types": [],
    }


def create_edge(
    source_id: str,
    target_id: str,
    edge_type: str,
    evidence: str = "",
) -> Dict:
    """엣지 생성"""
    return {
        "source": source_id,
        "target": target_id,
        "type": edge_type,
        "evidence": evidence,
        "weight": 1.0,
    }


def convert_products_to_graph(
    matched_products: List[Dict],
    graph_data: Dict,
) -> Dict:
    """매칭된 제품을 Graph RAG 형식으로 변환"""
    print()
    print("🔄 Graph RAG 형식 변환 시작...")
    print()

    # 기존 데이터 가져오기
    existing_products = graph_data.get("nodes", {}).get("review_products", [])
    existing_ingredients = graph_data.get("nodes", {}).get("ingredients", [])
    existing_edges = graph_data.get("edges", [])

    # ID 매핑
    ingredient_id_map = get_ingredient_id_map(graph_data)
    next_product_id = get_next_product_id(graph_data)
    next_ingredient_id = get_next_ingredient_id(graph_data)

    # 새로운 노드 및 엣지
    new_products = []
    new_ingredients = []
    new_edges = []

    # 통계
    stats = {
        "products_added": 0,
        "ingredients_new": 0,
        "edges_added": 0,
        "skipped": 0,
    }

    # 제품별 처리
    for i, product in enumerate(matched_products, 1):
        if i % 50 == 0:
            print(f"   진행: {i}/{len(matched_products)}")

        # 제품 노드 생성
        product_id = f"prod_{next_product_id}"
        product_node = create_product_node(product, product_id)
        new_products.append(product_node)
        stats["products_added"] += 1
        next_product_id += 1

        # 성분별 처리
        for ingredient_name in product.get("ingredients", []):
            ingredient_name = ingredient_name.strip()
            if not ingredient_name:
                continue

            # 기존 성분인지 확인
            if ingredient_name in ingredient_id_map:
                ingredient_id = ingredient_id_map[ingredient_name]
                # mention_count 증가 (기존 노드 수정)
                for ing in existing_ingredients:
                    if ing["id"] == ingredient_id:
                        ing["mention_count"] += 1
                        break
            else:
                # 신규 성분 생성
                ingredient_id = f"ing_{next_ingredient_id}"
                ingredient_node = create_ingredient_node(ingredient_name, ingredient_id)
                new_ingredients.append(ingredient_node)
                ingredient_id_map[ingredient_name] = ingredient_id
                stats["ingredients_new"] += 1
                next_ingredient_id += 1

            # 엣지 생성: 제품 → 성분
            edge = create_edge(
                product_id,
                ingredient_id,
                "CONTAINS_INGREDIENT",
                f"{product['product_name']}에 {ingredient_name} 성분 포함",
            )
            new_edges.append(edge)
            stats["edges_added"] += 1

    # 데이터 병합
    print()
    print("🔗 데이터 병합 중...")

    all_products = existing_products + new_products
    all_ingredients = existing_ingredients + new_ingredients
    all_edges = existing_edges + new_edges

    # Graph RAG 업데이트
    graph_data["nodes"]["review_products"] = all_products
    graph_data["nodes"]["ingredients"] = all_ingredients
    graph_data["edges"] = all_edges

    # 메타데이터 업데이트
    graph_data["metadata"]["created_at"] = datetime.now().isoformat()
    graph_data["metadata"]["stats"]["review_products"] = len(all_products)
    graph_data["metadata"]["stats"]["ingredients"] = len(all_ingredients)
    graph_data["metadata"]["stats"]["edges"] = len(all_edges)

    print(f"✅ 병합 완료")
    print()
    print("=" * 60)
    print("📊 변환 결과")
    print("=" * 60)
    print(f"🆕 추가된 제품: {stats['products_added']}개")
    print(f"🆕 추가된 성분: {stats['ingredients_new']}개")
    print(f"🆕 추가된 엣지: {stats['edges_added']}개")
    print()
    print(f"📦 총 제품: {len(all_products)}개 (기존 {len(existing_products)}개 + 신규 {stats['products_added']}개)")
    print(f"🧪 총 성분: {len(all_ingredients)}개 (기존 {len(existing_ingredients)}개 + 신규 {stats['ingredients_new']}개)")
    print(f"🔗 총 엣지: {len(all_edges)}개 (기존 {len(existing_edges)}개 + 신규 {stats['edges_added']}개)")

    return graph_data


def save_graph_rag(graph_data: Dict):
    """Graph RAG 저장"""
    with open(GRAPH_RAG_FILE, "w", encoding="utf-8") as f:
        json.dump(graph_data, f, ensure_ascii=False, indent=2)

    print()
    print(f"💾 저장 완료: {GRAPH_RAG_FILE}")
    print(f"   파일 크기: {GRAPH_RAG_FILE.stat().st_size / 1024:.1f} KB")


def main():
    """메인 실행 함수"""
    print("🔄 Graph RAG 형식 변환")
    print()

    # 데이터 로드
    matched_products = load_json(MATCHED_FILE)
    graph_data = load_json(GRAPH_RAG_FILE)

    if not matched_products:
        print("❌ 매칭된 제품 데이터가 없습니다.")
        print("   실행: python scripts/match_products.py")
        return

    if not graph_data:
        print("❌ 기존 Graph RAG 데이터가 없습니다.")
        return

    # 백업
    backup_graph_rag(graph_data)

    # 변환
    updated_graph = convert_products_to_graph(matched_products, graph_data)

    # 저장
    save_graph_rag(updated_graph)

    print()
    print("✅ 모든 작업 완료!")
    print()
    print("📋 다음 단계:")
    print("   1. 백엔드 재시작: docker compose restart api")
    print("   2. 프론트엔드에서 새 제품 추천 테스트")


if __name__ == "__main__":
    main()
