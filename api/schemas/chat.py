"""
채팅 API 스키마
"""

from typing import Optional
from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    image_path: Optional[str] = None
    skin_type: Optional[str] = None
    concerns: Optional[list[str]] = None
    sensitivity: Optional[str] = None
    comparison_products: Optional[list[str]] = None
    # 클라이언트가 보관 중인 피부 분석 조건 (세션 휘발 시 추천 복원용)
    conditions: Optional[list[str]] = None


class ChatResponse(BaseModel):
    session_id: str
    response: str
    agent_used: str
    recommendations: Optional[list[dict]] = None
    comparison_result: Optional[dict] = None
    consultation_active: bool = False
    skin_analysis: Optional[dict] = None
    vlm_input: Optional[dict] = None
    product_analysis: Optional[dict] = None
    question_options: Optional[list[dict]] = None  # 선택지 데이터 (UI용)


class ImageTaskSubmit(BaseModel):
    """이미지 분석 태스크 제출 응답 (비동기)"""
    task_id: str
    status: str = "pending"
    session_id: str


class ImageTaskResult(BaseModel):
    """이미지 분석 태스크 상태 조회 응답"""
    task_id: str
    status: str  # pending | running | done | error
    result: Optional[dict] = None
    error: Optional[str] = None
