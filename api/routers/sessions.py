"""
세션 동기화 API 라우터

사용자 코드(user_code)별로 대화 세션을 서버에 영구 저장/조회/삭제한다.
프론트는 localStorage 대신 이 API로 세션을 동기화하여, 어느 기기에서든
같은 코드로 동일한 대화 목록을 불러올 수 있다.
"""

import logging
import re

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from api.services import session_db

logger = logging.getLogger(__name__)
router = APIRouter()

# 사용자 코드 형식: 영문/숫자/일부 기호 2~50자
_CODE_RE = re.compile(r"^[\w가-힣.\-]{2,50}$")


class SessionSyncRequest(BaseModel):
    user_code: str
    session: dict  # 프론트 SessionRecord 전체


def _validate_code(code: str) -> str:
    code = (code or "").strip()
    if not _CODE_RE.match(code):
        raise HTTPException(status_code=400, detail="유효하지 않은 사용자 코드 형식입니다 (2~50자).")
    return code


@router.get("/sessions")
def get_sessions(user_code: str):
    """해당 코드의 모든 세션 (최신순)"""
    code = _validate_code(user_code)
    return {"sessions": session_db.list_sessions(code)}


@router.put("/sessions/{session_id}")
def put_session(session_id: str, body: SessionSyncRequest):
    """세션 저장/갱신 (upsert)"""
    code = _validate_code(body.user_code)
    sess = body.session
    if sess.get("session_id") != session_id:
        raise HTTPException(status_code=400, detail="session_id 불일치")
    session_db.upsert_session(code, sess)
    return {"status": "ok"}


@router.delete("/sessions/{session_id}")
def remove_session(session_id: str, user_code: str):
    """세션 삭제 (본인 코드 소유만)"""
    code = _validate_code(user_code)
    session_db.delete_session(code, session_id)
    return {"status": "ok"}
