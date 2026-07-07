"""
Admin API 스키마
"""

from typing import Optional
from pydantic import BaseModel


class AdminProductIngestionRequest(BaseModel):
    """수동 제품 적재 요청"""
    product_name: str
    brand: str
    category: str
    ingredients: list[str]
    description: Optional[str] = ""
    effects: Optional[list[str]] = None


class AdminProductIngestionResponse(BaseModel):
    """제품 적재 결과"""
    status: str
    product_id: str
    product_name: str
    matched_ingredients: list[dict]
    new_ingredients_created: list[dict]
    edges_created: int
    graph_stats: dict


class AdminGraphStatsResponse(BaseModel):
    """그래프 통계"""
    ingredients: int
    effects: int
    side_effects: int
    skin_types: int
    review_products: int
    skin_conditions: int
    edges: int
