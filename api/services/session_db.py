"""
세션 영구 저장소 (SQLite)

브라우저 localStorage 대신 서버에 대화 기록을 저장하여, 사용자 코드만 알면
어느 기기에서든 동일한 대화 목록을 불러올 수 있게 한다.

스키마: sessions(session_id PK, user_code, title, data(JSON), created_at, updated_at)
  - data: 프론트 SessionRecord 전체를 JSON 문자열로 보관 (messages, last_analysis 등)
  - user_code로 조회 (인덱스)
"""

import json
import logging
import os
import sqlite3
import threading
from datetime import datetime, timezone

logger = logging.getLogger(__name__)

# data/ 디렉토리에 저장 → docker .:/app 마운트로 호스트에 영속
_DB_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "data", "sessions.db"
)
_lock = threading.Lock()


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(_DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    """테이블 생성 (앱 시작 시 1회)"""
    os.makedirs(os.path.dirname(_DB_PATH), exist_ok=True)
    with _lock, _conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                session_id  TEXT PRIMARY KEY,
                user_code   TEXT NOT NULL,
                title       TEXT,
                data        TEXT,
                created_at  TEXT,
                updated_at  TEXT
            )
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_user_code ON sessions(user_code)"
        )
    logger.info("[SessionDB] 초기화 완료: %s", _DB_PATH)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_sessions(user_code: str) -> list[dict]:
    """해당 사용자 코드의 모든 세션 (최신순). data(JSON)를 풀어서 반환."""
    with _lock, _conn() as conn:
        rows = conn.execute(
            "SELECT data FROM sessions WHERE user_code = ? ORDER BY updated_at DESC",
            (user_code,),
        ).fetchall()
    result = []
    for r in rows:
        try:
            result.append(json.loads(r["data"]))
        except (json.JSONDecodeError, TypeError):
            continue
    return result


def upsert_session(user_code: str, session: dict) -> None:
    """세션 저장/갱신 (session_id 기준 upsert)"""
    sid = session.get("session_id")
    if not sid:
        return
    title = session.get("title", "")
    data = json.dumps(session, ensure_ascii=False)
    created = session.get("created_at") or _now()
    updated = session.get("updated_at") or _now()
    with _lock, _conn() as conn:
        conn.execute(
            """
            INSERT INTO sessions (session_id, user_code, title, data, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(session_id) DO UPDATE SET
                user_code = excluded.user_code,
                title     = excluded.title,
                data      = excluded.data,
                updated_at= excluded.updated_at
            """,
            (sid, user_code, title, data, created, updated),
        )


def delete_session(user_code: str, session_id: str) -> None:
    """세션 삭제 (본인 코드 소유만)"""
    with _lock, _conn() as conn:
        conn.execute(
            "DELETE FROM sessions WHERE session_id = ? AND user_code = ?",
            (session_id, user_code),
        )
