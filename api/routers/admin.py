"""
Admin API 라우터
제품 적재, 그래프 통계/리로드 엔드포인트
API 키 인증 필수 (ADMIN_API_KEY 환경변수)
"""

import json
import os
import secrets
import uuid
import shutil
import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Header, Depends

from api.schemas.admin import (
    AdminProductIngestionRequest,
    AdminProductIngestionResponse,
    AdminGraphStatsResponse,
)
from api.utils.upload_validation import validate_image_upload

logger = logging.getLogger(__name__)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


# ── Admin API 키 인증 ──────────────────────────────────────────

def verify_admin_key(x_admin_key: str = Header(...)):
    """Admin API 키 검증. ADMIN_API_KEY 미설정 시 403, 불일치 시 401."""
    expected = os.environ.get("ADMIN_API_KEY", "")
    if not expected:
        raise HTTPException(
            status_code=403,
            detail="Admin API가 비활성화되어 있습니다 (ADMIN_API_KEY 미설정)",
        )
    if not secrets.compare_digest(x_admin_key, expected):
        raise HTTPException(status_code=401, detail="유효하지 않은 Admin API 키")


router = APIRouter(dependencies=[Depends(verify_admin_key)])


# ── 헬퍼 ───────────────────────────────────────────────────────

def _get_graph_mutator():
    from graphs.config import GRAPH_CONFIG
    from core.graph_mutator import GraphMutator
    return GraphMutator(GRAPH_CONFIG["graph_rag_path"])


def _reload_graph():
    from core.graph_reload import reload_all_graph_singletons
    return reload_all_graph_singletons()


# ── 엔드포인트 ─────────────────────────────────────────────────

@router.post("/ingest/manual", response_model=AdminProductIngestionResponse)
def ingest_product_manual(request: AdminProductIngestionRequest):
    """구조화된 JSON으로 제품 적재 (VLM 불필요)"""
    mutator = _get_graph_mutator()
    result = mutator.add_product(
        name=request.product_name,
        brand=request.brand,
        category=request.category,
        ingredient_names=request.ingredients,
        description=request.description or "",
        effect_names=request.effects,
    )

    if result.get("status") == "error":
        raise HTTPException(status_code=400, detail=result.get("message", "알 수 없는 오류"))

    reloaded = _reload_graph()
    logger.info(f"수동 적재 완료: {result['product_id']}. 리로드: {reloaded}")

    return AdminProductIngestionResponse(**result)


@router.post("/ingest/images", response_model=AdminProductIngestionResponse)
def ingest_product_from_images(
    images: list[UploadFile] = File(...),
    effects: Optional[str] = Form(None),
):
    """
    1~N장 이미지 업로드 → VLM 추출 → 그래프 적재

    이미지: 제품 앞면, 성분표 라벨, 웹사이트 캡쳐 등
    effects: 쉼표 구분 한국어 효능명 (선택)
    """
    if not images:
        raise HTTPException(status_code=400, detail="이미지가 최소 1장 필요합니다.")

    # 이미지 검증 + 저장
    image_paths = []
    for img in images:
        validate_image_upload(img)
        ext = Path(img.filename).suffix or ".jpg"
        filename = f"admin_{uuid.uuid4()}{ext}"
        save_path = UPLOAD_DIR / filename
        with open(save_path, "wb") as f:
            shutil.copyfileobj(img.file, f)
        image_paths.append(str(save_path))

    try:
        # VLM 추출
        from graphs.config import GRAPH_CONFIG
        from graphs.agents.skin_analysis import _get_vlm, _gpu_lock
        from core.admin_vlm_extractor import extract_product_from_images

        llm = None
        if len(image_paths) > 1:
            from langchain_ollama import ChatOllama
            llm = ChatOllama(
                model=GRAPH_CONFIG["ollama_model"],
                base_url=GRAPH_CONFIG["ollama_host"],
                temperature=0.1,
            )

        extracted = extract_product_from_images(
            image_paths=image_paths,
            vlm_getter=_get_vlm,
            model_path=GRAPH_CONFIG["vlm_model_path"],
            gpu_lock=_gpu_lock,
            llm=llm,
        )

        if not extracted.get("product_name"):
            raise HTTPException(
                status_code=422,
                detail="제품명을 추출할 수 없습니다. 더 선명한 이미지를 사용하거나 /ingest/manual을 이용하세요.",
            )
        if not extracted.get("ingredients"):
            raise HTTPException(
                status_code=422,
                detail="성분을 추출할 수 없습니다. 성분표 이미지를 포함하거나 /ingest/manual을 이용하세요.",
            )

        effect_list = None
        if effects:
            effect_list = [e.strip() for e in effects.split(",") if e.strip()]

        mutator = _get_graph_mutator()
        result = mutator.add_product(
            name=extracted["product_name"],
            brand=extracted.get("brand", ""),
            category=extracted.get("category", "기타"),
            ingredient_names=extracted["ingredients"],
            description=extracted.get("description", ""),
            effect_names=effect_list,
        )

        if result.get("status") == "error":
            raise HTTPException(status_code=400, detail=result.get("message", "알 수 없는 오류"))

        reloaded = _reload_graph()
        logger.info(f"VLM 적재 완료: {result['product_id']}. 리로드: {reloaded}")

        return AdminProductIngestionResponse(**result)

    finally:
        for p in image_paths:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except OSError as e:
                logger.warning("admin 이미지 삭제 실패 (무시): %s", e)


@router.get("/graph/stats", response_model=AdminGraphStatsResponse)
def get_graph_stats():
    """현재 그래프 통계 반환"""
    from graphs.config import GRAPH_CONFIG
    try:
        with open(GRAPH_CONFIG["graph_rag_path"], "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        raise HTTPException(status_code=503, detail="그래프 데이터 파일이 없습니다")
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=503, detail=f"그래프 데이터 파싱 실패: {e}")
    stats = data.get("metadata", {}).get("stats", {})
    return AdminGraphStatsResponse(
        ingredients=stats.get("ingredients", 0),
        effects=stats.get("effects", 0),
        side_effects=stats.get("side_effects", 0),
        skin_types=stats.get("skin_types", 0),
        review_products=stats.get("review_products", 0),
        skin_conditions=stats.get("skin_conditions", 0),
        edges=stats.get("edges", 0),
    )


@router.post("/graph/reload")
def trigger_graph_reload():
    """그래프 싱글톤 수동 리로드"""
    reloaded = _reload_graph()
    return {"status": "ok", "reloaded": reloaded}


@router.get("/metrics")
def get_performance_metrics():
    """
    성능 메트릭 조회 (Observability)

    Returns:
        {
            "status": "ok",
            "metrics": {
                "supervisor": {
                    "calls": 150,
                    "avg_duration_ms": 45.3,
                    "errors": 2,
                    "error_rate": 0.013,
                    "cache_hit_rate": 0.42
                },
                ...
            }
        }
    """
    from harness.context.observability import get_observer
    from datetime import datetime

    observer = get_observer()
    metrics = observer.get_metrics()

    return {
        "status": "ok",
        "metrics": metrics,
        "timestamp": datetime.now().isoformat()
    }
