"""
제품 로컬 이미지 매핑

graph_rag 제품의 image_url(네이버 CDN)을 로컬에 수집된 제품 사진
(data/new/{id}.jpg)으로 연결한다. 매핑 키는 all_processed_products.json의
image_url이며, 같은 URL을 가진 제품의 id로 로컬 파일명을 결정한다.

로컬 이미지가 있으면 /product-images/{id}.jpg (API 정적 서빙 경로)를,
없으면 None을 반환 → 호출측이 CDN URL로 폴백.
"""

import json
import logging
import os
import threading

logger = logging.getLogger(__name__)

_map: dict | None = None
_lock = threading.Lock()


def _load() -> dict:
    """image_url → 로컬 파일명({id}.jpg) 매핑 (싱글톤)"""
    global _map
    if _map is not None:
        return _map
    with _lock:
        if _map is not None:
            return _map
        mapping: dict = {}
        try:
            from graphs.config import GRAPH_CONFIG
            data_dir = os.path.dirname(GRAPH_CONFIG["graph_rag_path"])
            new_dir = os.path.join(data_dir, "new")
            with open(
                os.path.join(data_dir, "all_processed_products.json"),
                encoding="utf-8",
            ) as f:
                products = json.load(f)["products"]
            for p in products:
                url = p.get("image_url", "")
                pid = p.get("id")
                fname = f"{pid}.jpg"
                if url and os.path.exists(os.path.join(new_dir, fname)):
                    mapping[url] = fname
            logger.info("[ProductImages] 로컬 이미지 매핑 %d개 로드", len(mapping))
        except Exception as e:
            logger.warning("[ProductImages] 매핑 로드 실패 (CDN 폴백): %s", e)
        _map = mapping
        return mapping


def local_image_path(image_url: str) -> str | None:
    """CDN image_url → 로컬 서빙 경로(/product-images/{id}.jpg). 없으면 None."""
    if not image_url:
        return None
    fname = _load().get(image_url)
    return f"/product-images/{fname}" if fname else None
