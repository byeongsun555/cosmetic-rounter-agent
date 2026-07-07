#!/usr/bin/env python3
"""
제품 정보를 Graph RAG에 통합

사용법:
    python scripts/integrate_to_graph_rag.py
    python scripts/integrate_to_graph_rag.py --dry-run
    python scripts/integrate_to_graph_rag.py \\
        --input data/naver_products_clean.json \\
        --output data/graph_rag_unified_cleaned.json \\
        --clean-start
"""

import json
import re
from pathlib import Path
from typing import Dict, List, Set, Tuple
import argparse
from collections import defaultdict


# 경로 설정 (CLI 플래그로 덮어쓸 수 있음)
CHECKLIST_FILE = Path("data/naver_products_checklist.json")
GRAPH_RAG_FILE = Path("data/graph_rag_unified_cleaned.json")
OUTPUT_FILE = Path("data/graph_rag_with_naver_products.json")

# 확장된 오타 사전
TYPO_CORRECTIONS = {
    # 성분 오타
    "콜라건": "콜라겐",
    "판테늘": "판테놀",
    "히아루론산": "히알루론산",
    "알란토인": "알란토인",

    # 효능/특징 오타
    "촉촉힘": "촉촉함",
    "축속함": "촉촉함",
    "축춧함": "촉촉함",
    "속춧함": "촉촉함",

    "흘수력": "흡수력",
    "흩수력": "흡수력",
    "음수력": "흡수력",

    "켜어": "케어",
    "키어": "케어",
    "광어": "케어",

    "안티에이장": "안티에이징",
    "엔티에이장": "안티에이징",

    "레어": "케어",
    "탤런스": "밸런스",

    # 용량
    "m11": "ml",
    "r11": "ml",
    "m1": "ml",
    "mI": "ml",
    "mi": "ml",
    "llg)": "ml",
    "Omll": "0ml",
}

# 피부 타입 매핑
SKIN_TYPE_MAPPING = {
    "지성": "지성",
    "건성": "건성",
    "복합성": "복합성",
    "민감성": "민감성",
    "지복합": "복합성",
    "모든피부": "모든피부",
    "모든 피부": "모든피부",
    "정상": "정상",
    "노화": "노화",
    "여드름": "여드름성",
    "여드름성": "여드름성",
}


def correct_text(text: str) -> str:
    """텍스트 오타 교정"""
    for typo, correct in TYPO_CORRECTIONS.items():
        text = text.replace(typo, correct)
    return text


def normalize_volume(volume_text: str) -> str:
    """용량 정규화"""
    if not volume_text:
        return ""

    # 오타 교정
    volume_text = correct_text(volume_text)

    # 숫자 + ml 패턴 추출
    match = re.search(r'(\d+)\s*ml', volume_text, re.IGNORECASE)
    if match:
        return match.group(1) + "ml"

    return volume_text


def parse_skin_types(skin_type_text: str) -> List[str]:
    """피부 타입 파싱"""
    if not skin_type_text:
        return []

    # 쉼표, 공백으로 분리
    parts = re.split(r'[,\s]+', skin_type_text)

    result = []
    for part in parts:
        part = part.strip()
        if not part:
            continue

        # 매핑 테이블에서 찾기
        mapped = SKIN_TYPE_MAPPING.get(part)
        if mapped and mapped not in result:
            result.append(mapped)

    return result


def load_graph_rag(path: Path = None) -> Dict:
    """Graph RAG 로드"""
    with open(path or GRAPH_RAG_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def load_checklist(path: Path = None) -> Dict:
    """체크리스트 로드 (기존 checklist 포맷 및 collect_products_with_info 출력 포맷 모두 지원)"""
    with open(path or CHECKLIST_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def clean_graph_for_rebuild(graph: Dict) -> None:
    """
    --clean-start 옵션: 유튜브 기반 노드 및 연결 엣지 제거.
    제거 대상: review_products, videos, usage_tips (유튜브 리뷰 기반)
    보존 대상: ingredients, effects, side_effects, skin_types, skin_conditions (성분 지식 베이스)
    """
    import datetime

    removed_product_ids = {
        p["id"] for p in graph["nodes"].get("review_products", [])
    }

    # 유튜브 기반 노드 제거
    graph["nodes"]["review_products"] = []
    graph["nodes"].pop("videos", None)
    graph["nodes"].pop("usage_tips", None)

    # 제거된 제품과 연결된 edges 제거
    before = len(graph["edges"])
    graph["edges"] = [
        e for e in graph["edges"]
        if e.get("source") not in removed_product_ids
    ]
    after = len(graph["edges"])

    print(f"   🗑️  review_products {len(removed_product_ids)}개 제거")
    print(f"   🗑️  관련 edges {before - after}개 제거")
    print(f"   ✅ 보존: ingredients, effects, side_effects, skin_types, skin_conditions")


def find_or_create_ingredient(graph: Dict, ingredient_name: str) -> str:
    """성분 노드 찾기 또는 생성"""
    # 기존 성분 찾기
    for ing in graph["nodes"]["ingredients"]:
        if ing["name"] == ingredient_name:
            return ing["id"]

    # 새 성분 생성
    new_id = f"ing_{len(graph['nodes']['ingredients'])}"
    new_ingredient = {
        "id": new_id,
        "name": ingredient_name,
        "mention_count": 1,
        "sources": ["naver_shopping_ocr"],
        "mechanisms": "",
        "summary": f"{ingredient_name} - 네이버 쇼핑에서 수집된 성분",
        "effects": [],
        "side_effects": [],
        "usage_tips_raw": [],
        "recommended_skin_types": []
    }

    graph["nodes"]["ingredients"].append(new_ingredient)
    return new_id


def find_effect(graph: Dict, effect_name: str) -> str:
    """효능 노드 찾기"""
    for eff in graph["nodes"]["effects"]:
        if eff["name"] == effect_name:
            return eff["id"]
    return None


def find_skin_type(graph: Dict, skin_type_name: str) -> str:
    """피부 타입 노드 찾기"""
    for st in graph["nodes"]["skin_types"]:
        if st["name"] == skin_type_name:
            return st["id"]
    return None


def integrate_products(graph: Dict, checklist: Dict, dry_run: bool = False) -> Tuple[int, int, int]:
    """제품 통합"""

    print("🔄 제품 통합 시작...")

    # 현재 제품 수
    current_product_count = len(graph["nodes"]["review_products"])
    print(f"   기존 제품: {current_product_count}개")

    # 수집된 제품만 필터링
    collected_products = [
        p for p in checklist["products"]
        if p.get("collected", False) and p.get("parsed_info")
    ]

    print(f"   통합 대상: {len(collected_products)}개")
    print()

    # 통계
    stats = {
        "new_products": 0,
        "new_ingredients": 0,
        "new_edges": 0,
    }

    # 제품 추가
    for i, product in enumerate(collected_products, 1):
        product_id = product["id"]
        product_name = product["product_name"]
        parsed_info = product["parsed_info"]

        print(f"[{i}/{len(collected_products)}] ID {product_id}: {product_name[:50]}...")

        # 데이터 정제
        brand = parsed_info.get("brand") or "브랜드 미상"
        category = parsed_info.get("product_type") or "기타"

        # Features를 description으로 변환
        features = parsed_info.get("features", [])
        features_corrected = [correct_text(f) for f in features if f]
        description = ", ".join(features_corrected[:10]) if features_corrected else ""

        # 오타 교정
        key_ingredients = [correct_text(ing) for ing in parsed_info.get("key_ingredients", [])]
        functions = [correct_text(f) for f in parsed_info.get("functions", [])]

        # 피부 타입 파싱
        skin_types = parse_skin_types(parsed_info.get("skin_type", ""))

        # 새 제품 노드 생성
        new_product_id = f"prod_{current_product_count + stats['new_products'] + 1}"

        new_product = {
            "id": new_product_id,
            "name": product_name,
            "brand": brand,
            "category": category,
            "description": description,
            "price": product.get("price") or 0,
            "image_url": product.get("image_url") or "",
            "product_link": product.get("product_link") or "",
            "volume": parsed_info.get("volume") or "",
            "source_file": "naver_shopping_ocr",
            "mention_count": 1
        }

        if not dry_run:
            graph["nodes"]["review_products"].append(new_product)

        stats["new_products"] += 1

        print(f"   ✅ 제품 노드: {new_product_id}")
        print(f"      브랜드: {brand}")
        print(f"      카테고리: {category}")

        # 성분 엣지 생성
        for ing_name in key_ingredients:
            if not ing_name or len(ing_name) < 2:
                continue

            ing_id = find_or_create_ingredient(graph, ing_name)

            # 성분이 새로 생성되었는지 확인
            if ing_id.startswith(f"ing_{len(graph['nodes']['ingredients']) - 1}"):
                stats["new_ingredients"] += 1

            # CONTAINS_INGREDIENT 엣지
            edge = {
                "source": new_product_id,
                "target": ing_id,
                "type": "CONTAINS_INGREDIENT"
            }

            if not dry_run:
                graph["edges"].append(edge)

            stats["new_edges"] += 1

        if key_ingredients:
            print(f"      성분: {len(key_ingredients)}개")

        # 효능 엣지 생성
        for func in functions:
            if not func:
                continue

            eff_id = find_effect(graph, func)
            if eff_id:
                edge = {
                    "source": new_product_id,
                    "target": eff_id,
                    "type": "PRODUCT_HAS_EFFECT"
                }

                if not dry_run:
                    graph["edges"].append(edge)

                stats["new_edges"] += 1

        if functions:
            print(f"      효능: {', '.join(functions)}")

        # 피부 타입 엣지 생성
        for st_name in skin_types:
            st_id = find_skin_type(graph, st_name)
            if st_id:
                edge = {
                    "source": new_product_id,
                    "target": st_id,
                    "type": "RECOMMENDED_FOR"
                }

                if not dry_run:
                    graph["edges"].append(edge)

                stats["new_edges"] += 1

        if skin_types:
            print(f"      추천 피부: {', '.join(skin_types)}")

        print()

    return stats["new_products"], stats["new_ingredients"], stats["new_edges"]


def update_metadata(graph: Dict, new_products: int, new_ingredients: int, new_edges: int):
    """메타데이터 업데이트"""
    import datetime

    graph["metadata"]["version"] = "2.1"
    graph["metadata"]["updated_at"] = datetime.datetime.now().isoformat()

    # 통계 업데이트
    graph["metadata"]["stats"]["review_products"] = len(graph["nodes"]["review_products"])
    graph["metadata"]["stats"]["ingredients"] = len(graph["nodes"]["ingredients"])
    graph["metadata"]["stats"]["edges"] = len(graph["edges"])

    # 변경사항 기록
    if "changes" not in graph["metadata"]:
        graph["metadata"]["changes"] = []

    graph["metadata"]["changes"].append({
        "date": datetime.datetime.now().isoformat(),
        "description": "네이버 쇼핑 OCR 데이터 통합",
        "new_products": new_products,
        "new_ingredients": new_ingredients,
        "new_edges": new_edges
    })


def main():
    """메인 실행"""
    parser = argparse.ArgumentParser(description="제품 정보 Graph RAG 통합")
    parser.add_argument("--dry-run", action="store_true", help="테스트 모드 (변경사항 미리보기)")
    parser.add_argument(
        "--input", type=Path, default=None,
        help=f"입력 파일 경로 (기본: {CHECKLIST_FILE})"
    )
    parser.add_argument(
        "--output", type=Path, default=None,
        help=f"출력 파일 경로 (기본: {OUTPUT_FILE})"
    )
    parser.add_argument(
        "--clean-start", action="store_true",
        help="기존 review_products/videos/usage_tips 제거 후 새로 구축 (Graph RAG 재구축용)"
    )
    args = parser.parse_args()

    input_file = args.input or CHECKLIST_FILE
    output_file = args.output or OUTPUT_FILE

    print("🔬 Graph RAG 통합 시작")
    print("=" * 70)

    # 데이터 로드
    print("\n📋 데이터 로딩...")
    graph = load_graph_rag()
    checklist = load_checklist(input_file)

    print(f"   Graph RAG: {GRAPH_RAG_FILE}")
    print(f"   입력 파일: {input_file}")
    print(f"   출력 파일: {output_file}")

    if args.dry_run:
        print("\n🧪 테스트 모드: 변경사항을 저장하지 않습니다")

    # --clean-start: 유튜브 기반 데이터 제거
    if args.clean_start:
        print("\n🧹 Clean-start: 유튜브 기반 노드 제거 중...")
        clean_graph_for_rebuild(graph)

    # 통합
    new_products, new_ingredients, new_edges = integrate_products(
        graph, checklist, dry_run=args.dry_run
    )

    # 결과
    print("=" * 70)
    print("📊 통합 결과")
    print("=" * 70)

    print(f"\n✅ 새 제품: {new_products}개")
    print(f"✅ 새 성분: {new_ingredients}개")
    print(f"✅ 새 엣지: {new_edges}개")

    print(f"\n📈 최종 통계:")
    print(f"   제품: {len(graph['nodes']['review_products'])}개")
    print(f"   성분: {len(graph['nodes']['ingredients'])}개")
    print(f"   엣지: {len(graph['edges'])}개")

    # 저장
    if not args.dry_run:
        print(f"\n💾 저장 중...")

        update_metadata(graph, new_products, new_ingredients, new_edges)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(graph, f, ensure_ascii=False, indent=2)

        print(f"   ✅ 저장 완료: {output_file}")
        file_size = output_file.stat().st_size / 1024
        print(f"   파일 크기: {file_size:.1f} KB")
    else:
        print(f"\n⚠️  테스트 모드: 변경사항이 저장되지 않았습니다")
        print(f"   실제 적용하려면: python {__file__} --input {input_file} --output {output_file}")

    print(f"\n✅ 모든 작업 완료!")


if __name__ == "__main__":
    main()
