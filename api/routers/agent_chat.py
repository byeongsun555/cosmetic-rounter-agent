"""
멀티 에이전트 채팅 API 라우터
"""

import logging
import os
import uuid
import shutil
from typing import Optional
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Path as FPath
from fastapi.responses import StreamingResponse

from api.schemas.chat import ChatRequest, ChatResponse, ImageTaskSubmit, ImageTaskResult
from api.services.graph_agent_service import GraphAgentService
from api.utils.upload_validation import validate_image_upload

logger = logging.getLogger(__name__)

router = APIRouter()

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)


@router.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """텍스트 채팅 엔드포인트"""
    logger.info("채팅 요청 session=%s", request.session_id)
    service = GraphAgentService.get_instance()
    result = service.process_message(
        message=request.message,
        session_id=request.session_id,
        image_path=request.image_path,
        skin_type=request.skin_type,
        concerns=request.concerns,
        sensitivity=request.sensitivity,
        comparison_products=request.comparison_products,
        conditions=request.conditions,
    )
    logger.info("채팅 응답 session=%s agent=%s", result.get("session_id"), result.get("agent_used"))
    return ChatResponse(**result)


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):
    """텍스트 채팅 스트리밍 엔드포인트 (SSE)"""
    logger.info("채팅 스트리밍 요청 session=%s", request.session_id)
    service = GraphAgentService.get_instance()

    return StreamingResponse(
        service.process_message_stream(
            message=request.message,
            session_id=request.session_id,
            image_path=request.image_path,
            skin_type=request.skin_type,
            concerns=request.concerns,
            sensitivity=request.sensitivity,
            comparison_products=request.comparison_products,
            conditions=request.conditions,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # Nginx 버퍼링 비활성화
        },
    )


@router.post("/chat/image", response_model=ImageTaskSubmit)
def chat_with_image(
    message: str = Form("피부 분석해주세요"),
    image: UploadFile = File(...),
    session_id: Optional[str] = Form(None),
    skin_type: Optional[str] = Form(None),
    concerns: Optional[str] = Form(None),  # 쉼표 구분
    sensitivity: Optional[str] = Form(None),
):
    """
    이미지 업로드 채팅 엔드포인트 (비동기 Celery 큐)

    이미지를 저장하고 Celery 태스크로 제출한 뒤 즉시 task_id를 반환합니다.
    결과는 GET /tasks/{task_id} 로 폴링하세요.
    """
    if not session_id:
        session_id = str(uuid.uuid4())

    logger.info(
        "이미지 채팅(비동기) session=%s file=%s type=%s",
        session_id, image.filename, image.content_type,
    )

    # 이미지 검증 (크기/타입)
    validate_image_upload(image)

    # 이미지 저장
    ext = Path(image.filename).suffix or ".jpg"
    filename = f"{uuid.uuid4()}{ext}"
    save_path = UPLOAD_DIR / filename

    with open(save_path, "wb") as f:
        shutil.copyfileobj(image.file, f)

    # concerns 파싱
    concern_list = None
    if concerns:
        concern_list = [c.strip() for c in concerns.split(",") if c.strip()]

    # Celery 태스크 제출 (즉시 반환)
    from api.tasks import analyze_image_task
    task = analyze_image_task.delay(
        session_id=session_id,
        message=message,
        image_path=str(save_path),
        skin_type=skin_type,
        concerns=concern_list,
        sensitivity=sensitivity,
    )

    logger.info("이미지 분석 태스크 제출: task_id=%s session=%s", task.id, session_id)
    return ImageTaskSubmit(task_id=task.id, status="pending", session_id=session_id)


@router.get("/tasks/{task_id}", response_model=ImageTaskResult)
def get_task_result(task_id: str):
    """
    이미지 분석 태스크 상태 폴링 엔드포인트

    상태값:
    - pending: 큐 대기 중
    - running: 처리 중
    - done: 완료 (result 필드에 ChatResponse 데이터)
    - error: 실패 (error 필드에 오류 메시지)
    """
    from celery.result import AsyncResult
    from api.celery_app import celery_app

    result = AsyncResult(task_id, app=celery_app)

    if result.state == "PENDING":
        return ImageTaskResult(task_id=task_id, status="pending")
    elif result.state == "STARTED":
        return ImageTaskResult(task_id=task_id, status="running")
    elif result.state == "SUCCESS":
        task_data = result.get()
        if isinstance(task_data, dict):
            session_id = task_data.get("session_id")
            if session_id:
                from api.services.graph_agent_service import GraphAgentService
                from langchain_core.messages import HumanMessage, AIMessage
                service = GraphAgentService.get_instance()
                
                # 1. 세션 메타데이터 (vlm_input, skin_analysis 등) 동기화
                service._save_session_meta(session_id, task_data)
                
                # 2. 대화 기록 동기화 (다음 턴에서 supervisor가 전체 문맥을 이해할 수 있도록 구조만 추가)
                with service._sessions_lock:
                    history = service._sessions.setdefault(session_id, [])
                    if not history:
                        history.append(HumanMessage(content="[이미지 업로드] 피부 상태 분석 요청"))
                        history.append(AIMessage(content=task_data.get("response", "피부 분석 완료")))

        return ImageTaskResult(task_id=task_id, status="done", result=task_data)
    elif result.state == "FAILURE":
        return ImageTaskResult(task_id=task_id, status="error", error=str(result.info))
    else:
        return ImageTaskResult(task_id=task_id, status=result.state.lower())


def _require_uuid(session_id: str) -> str:
    try:
        uuid.UUID(session_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="유효하지 않은 세션 ID 형식")
    return session_id


@router.get("/session/{session_id}/status")
def session_status(session_id: str = FPath(...)):
    """세션 활성 여부 확인"""
    _require_uuid(session_id)
    service = GraphAgentService.get_instance()
    exists = session_id in service._sessions
    return {"session_id": session_id, "active": exists}


@router.delete("/session/{session_id}")
def clear_session(session_id: str = FPath(...)):
    """세션 초기화"""
    _require_uuid(session_id)
    logger.info("세션 초기화 session=%s", session_id)
    service = GraphAgentService.get_instance()
    service.clear_session(session_id)
    return {"status": "ok", "session_id": session_id}
