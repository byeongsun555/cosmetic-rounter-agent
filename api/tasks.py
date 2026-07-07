"""
Celery 태스크 정의

VLM 이미지 분석 태스크:
- FastAPI에서 즉시 task_id 반환
- Celery Worker가 GPU 큐에서 순차 처리
"""

import logging
import os
from typing import Optional

from api.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(
    bind=True,
    name="api.tasks.analyze_image",
    max_retries=2,
    default_retry_delay=5,
    reject_on_worker_lost=True,  # SIGKILL/워커 손실 시 task 유실 대신 재배달 (acks_late와 짝)
)
def analyze_image_task(
    self,
    session_id: str,
    message: str,
    image_path: str,
    skin_type: Optional[str] = None,
    concerns: Optional[list] = None,
    sensitivity: Optional[str] = None,
) -> dict:
    """
    VLM 이미지 분석 + 에이전트 처리 태스크

    Celery Worker에서 실행 — GPU Lock을 직렬화하여 블로킹 방지.
    실패 시 최대 2회 재시도 (5초 간격).
    """
    _will_retry = False

    # Idempotency 가드: 성공한 실행은 finally에서 image_path를 삭제한다. reject_on_worker_lost로
    # 재배달된 task가 이미 완료된 실행이라면 image_path가 없으므로 즉시 반환해 GPU 중복 처리를 막는다.
    # (재시도 경로는 _will_retry=True로 이미지를 보존하므로 여기서 잘못 스킵되지 않는다.)
    if image_path and not os.path.exists(image_path):
        logger.info(f"[analyze_image_task] 이미지 없음 → 이미 처리된 task로 판단, 스킵: session={session_id}")
        return {"status": "already_processed", "session_id": session_id}

    try:
        from api.services.graph_agent_service import GraphAgentService

        logger.info(f"[analyze_image_task] 시작: session={session_id}, image={image_path}")
        service = GraphAgentService.get_instance()

        result = service.process_message(
            message=message,
            session_id=session_id,
            image_path=image_path,
            skin_type=skin_type,
            concerns=concerns,
            sensitivity=sensitivity,
        )

        logger.info(f"[analyze_image_task] 완료: session={session_id}")
        return result

    except Exception as exc:
        logger.error(f"[analyze_image_task] 오류: {exc}")
        # 재시도 여부 판단: 남은 재시도 횟수가 있으면 이미지 보존
        _will_retry = self.request.retries < self.max_retries
        raise self.retry(exc=exc)

    finally:
        # 성공 또는 최종 실패(재시도 소진)일 때만 이미지 삭제
        # 재시도 예정(_will_retry=True)이면 다음 시도에서 파일이 필요하므로 보존
        if not _will_retry:
            try:
                if image_path and os.path.exists(image_path):
                    os.remove(image_path)
                    logger.debug(f"[analyze_image_task] 임시 이미지 삭제: {image_path}")
            except OSError as e:
                logger.warning(f"[analyze_image_task] 이미지 삭제 실패 (무시): {e}")
