"""
Celery 애플리케이션 설정

VLM 이미지 분석 비동기 큐:
- GPU 병렬 요청으로 인한 블로킹 해소
- image_analysis 전용 큐로 우선순위 관리
"""

import logging
import os

from celery import Celery
from celery.signals import worker_ready, worker_shutdown

logger = logging.getLogger(__name__)

_session_ttl_secs = int(os.environ.get("SESSION_TTL_MINUTES", "60")) * 60

celery_app = Celery(
    "cosmetic_tasks",
    broker=os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0"),
    backend=os.environ.get("CELERY_RESULT_BACKEND", "redis://redis:6379/0"),
)

# tasks.py의 태스크를 자동 탐색
celery_app.autodiscover_tasks(["api"])

celery_app.conf.update(
    # 이미지 분석 전용 큐
    task_routes={"api.tasks.*": {"queue": "image_analysis"}},

    # 결과 만료: SESSION_TTL_MINUTES * 2 (세션 TTL과 연동)
    result_expires=_session_ttl_secs * 2,

    # 직렬화 (JSON — 보안 및 호환성)
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],

    # Worker 설정
    worker_prefetch_multiplier=1,  # GPU 큐잉 방지 (한 번에 하나씩)
    task_acks_late=True,           # 완료 후 acknowledge (재시작 안전성)

    timezone="Asia/Seoul",
    enable_utc=True,
)


@worker_ready.connect
def preload_vlm_on_startup(sender, **kwargs):
    """
    워커 준비 완료 시 VLM 준비

    VLM_BACKEND=sglang: SGLang 서버 연결 확인만 (로컬 로딩 불필요)
    VLM_BACKEND=local : 기존 방식 — GPU에 모델 직접 로딩
    """
    vlm_backend = os.environ.get("VLM_BACKEND", "sglang").lower()

    if vlm_backend == "sglang":
        try:
            from core.vlm_http_client import VLMHttpClient
            client = VLMHttpClient()
            logger.info("🔄 [워커 시작] SGLang 서버 연결 확인 중...")
            ready = client.wait_until_ready(max_wait=60, interval=5)
            if ready:
                logger.info("✅ [워커 시작] SGLang VLM 서버 연결 완료")
            else:
                logger.warning("⚠️ [워커 시작] SGLang 서버 미응답 — 요청 시 재시도")
        except Exception as e:
            logger.warning("⚠️ [워커 시작] SGLang 연결 확인 실패: %s", e)
    else:
        try:
            from graphs.config import GRAPH_CONFIG
            from graphs.agents.skin_analysis import _get_vlm
            logger.info("🔄 [워커 시작] VLM 로컬 모델 사전 로딩 시작...")
            vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])
            vlm.load_model()
            logger.info("✅ [워커 시작] VLM 사전 로딩 완료 — 이미지 분석 준비됨")
        except Exception as e:
            logger.warning("⚠️ [워커 시작] VLM 사전 로딩 실패 (첫 요청 시 로딩): %s", e)


@worker_shutdown.connect
def unload_vlm_on_shutdown(sender, **kwargs):
    """
    워커 종료 시 정리

    SGLang 모드: 서버는 별도 프로세스 — 워커에서 별도 처리 불필요
    로컬 모드: GPU 메모리 명시적 해제
    """
    vlm_backend = os.environ.get("VLM_BACKEND", "sglang").lower()
    if vlm_backend == "sglang":
        logger.info("ℹ️ [워커 종료] SGLang 모드 — 서버 종료는 별도 프로세스가 담당")
        return

    try:
        import graphs.agents.skin_analysis as sa
        if sa._vlm_instance is not None:
            logger.info("🔄 [워커 종료] VLM GPU 메모리 해제 중...")
            if hasattr(sa._vlm_instance, "unload_model"):
                sa._vlm_instance.unload_model()
            else:
                import torch
                del sa._vlm_instance
                torch.cuda.empty_cache()
            sa._vlm_instance = None
            logger.info("✅ [워커 종료] VLM GPU 메모리 해제 완료")
    except Exception as e:
        logger.warning("⚠️ [워커 종료] VLM 언로드 실패 (무시): %s", e)
