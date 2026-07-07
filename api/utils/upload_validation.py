"""
이미지 업로드 검증 유틸리티
파일 크기, MIME 타입, 확장자를 검증합니다.
"""

import os
from pathlib import Path

from fastapi import UploadFile, HTTPException

ALLOWED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

_MAGIC_SIGNATURES: dict[str, bytes] = {
    "image/jpeg": b"\xff\xd8\xff",
    "image/png":  b"\x89PNG\r\n\x1a\n",
}

def _magic_bytes_valid(content: bytes, content_type: str) -> bool:
    if content_type == "image/webp":
        return content[:4] == b"RIFF" and content[8:12] == b"WEBP"
    sig = _MAGIC_SIGNATURES.get(content_type)
    return sig is not None and content[:len(sig)] == sig


def get_max_upload_bytes() -> int:
    """환경변수에서 최대 업로드 크기(바이트) 반환"""
    mb = int(os.environ.get("MAX_UPLOAD_SIZE_MB", "10"))
    return mb * 1024 * 1024


def validate_image_upload(file: UploadFile) -> None:
    """
    업로드 이미지 파일 검증 (동기).

    검증 항목:
    1. Content-Type 헤더의 MIME 타입
    2. 파일 확장자
    3. 파일 크기

    실패 시 HTTPException 발생 (413 또는 415).
    성공 시 file.file 포인터를 0으로 리셋.
    """
    # 1. MIME 타입
    if file.content_type not in ALLOWED_MIME_TYPES:
        raise HTTPException(
            status_code=415,
            detail=(
                f"지원하지 않는 파일 타입: {file.content_type}. "
                f"허용: {', '.join(sorted(ALLOWED_MIME_TYPES))}"
            ),
        )

    # 2. 확장자
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"지원하지 않는 확장자: {ext}. "
                f"허용: {', '.join(sorted(ALLOWED_EXTENSIONS))}"
            ),
        )

    # 3. 파일 크기 (SpooledTemporaryFile 동기 읽기)
    max_bytes = get_max_upload_bytes()
    content = file.file.read()
    size = len(content)
    file.file.seek(0)  # 후속 copyfileobj를 위해 리셋

    if size > max_bytes:
        mb_limit = max_bytes / (1024 * 1024)
        raise HTTPException(
            status_code=413,
            detail=(
                f"파일이 너무 큽니다: {size / (1024 * 1024):.1f}MB. "
                f"최대: {mb_limit:.0f}MB"
            ),
        )

    # 4. 매직 바이트 (Content-Type 스푸핑 방지)
    if not _magic_bytes_valid(content, file.content_type):
        raise HTTPException(
            status_code=415,
            detail="파일 내용이 선언된 형식과 일치하지 않습니다.",
        )
