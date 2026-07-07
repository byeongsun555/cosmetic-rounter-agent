"""
FastAPI 멀티 에이전트 API 서버
"""

import os
import threading
import time as _time
import logging
import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routers import agent_chat, admin, sessions

# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# 로깅 설정
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)8s] %(name)s — %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)

# 외부 라이브러리 로그 레벨 조정 (노이즈 감소)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("transformers").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

logger = logging.getLogger(__name__)


def _preload_vlm():
    """VLM 모델을 백그라운드 스레드에서 사전 로딩"""
    try:
        from graphs.config import GRAPH_CONFIG
        from graphs.agents.skin_analysis import _get_vlm

        logger.info("🔄 VLM 모델 사전 로딩 시작...")
        vlm = _get_vlm(GRAPH_CONFIG["vlm_model_path"])
        vlm.load_model()
        logger.info("✅ VLM 모델 사전 로딩 완료!")
    except Exception as e:
        logger.warning(f"⚠️ VLM 사전 로딩 실패 (첫 요청 시 로딩됩니다): {e}")


def _preload_gemma4():
    """Gemma 4 웜업 (백그라운드)"""
    try:
        from graphs.config import GRAPH_CONFIG

        # Ollama 사용 중이면 스킵 (Ollama는 별도 서버)
        if GRAPH_CONFIG.get("llm_backend") != "gemma4":
            logger.info("ℹ️ Gemma 4 웜업 스킵 (Ollama 사용 중)")
            return

        logger.info("🔄 Gemma 4 웜업 시작...")
        from core.gemma4_llm import Gemma4ChatModel

        # 모델 로드
        warmup_llm = Gemma4ChatModel(
            model_path=GRAPH_CONFIG["gemma4_model_path"],
            temperature=0.7
        )

        # 테스트 추론 (모델이 정상 작동하는지 확인)
        warmup_llm.invoke([{"role": "user", "content": "안녕"}])

        logger.info("✅ Gemma 4 웜업 완료!")
    except Exception as e:
        logger.warning(f"⚠️ Gemma 4 웜업 실패 (첫 요청 시 로딩됩니다): {e}")


def _preload_ollama():
    """Ollama 모델 웜업 (백그라운드).

    keep_alive=24h와 짝을 이뤄 첫 사용자 요청이 cold 모델을 맞지 않게 한다.
    Ollama 백엔드일 때만 동작 (gemma4 백엔드는 _preload_gemma4가 담당).
    """
    try:
        from graphs.config import GRAPH_CONFIG

        if GRAPH_CONFIG.get("llm_backend") != "ollama":
            logger.info("ℹ️ Ollama 웜업 스킵 (Ollama 백엔드 아님)")
            return

        from graphs.llm_factory import get_llm

        logger.info("🔄 Ollama 웜업 시작...")
        warmup_llm = get_llm(temperature=GRAPH_CONFIG["supervisor_temperature"])
        warmup_llm.invoke([{"role": "user", "content": "안녕"}])
        logger.info("✅ Ollama 웜업 완료!")
    except Exception as e:
        logger.warning(f"⚠️ Ollama 웜업 실패 (첫 요청 시 로딩됩니다): {e}")


def _session_cleanup_loop():
    """SESSION_TTL_MINUTES/2 주기로 만료 세션 정리 (최소 5분)"""
    interval = max(int(os.environ.get("SESSION_TTL_MINUTES", "60")) * 30, 300)
    while True:
        _time.sleep(interval)
        try:
            from api.services.graph_agent_service import GraphAgentService
            service = GraphAgentService.get_instance()
            service.cleanup_expired_sessions()
        except Exception:
            logger.exception("세션 cleanup 실패 (%d초 후 재시도)", interval)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # VLM 사전 로딩 (백그라운드) - Celery 워커에서 로딩하므로 API 서버에서는 비활성화 (VRAM 충돌 방지)
    # t_vlm = threading.Thread(target=_preload_vlm, daemon=True)
    # t_vlm.start()

    # Gemma 4 웜업 (백그라운드)
    t_gemma = threading.Thread(target=_preload_gemma4, daemon=True)
    t_gemma.start()

    # Ollama 웜업 (백그라운드) — keep_alive와 짝을 이뤄 첫 요청 cold start 제거
    t_ollama = threading.Thread(target=_preload_ollama, daemon=True)
    t_ollama.start()

    # 세션 정리 스레드 (5분 주기)
    cleanup = threading.Thread(target=_session_cleanup_loop, daemon=True)
    cleanup.start()

    yield


app = FastAPI(
    title="AI 피부 분석 & 화장품 추천 멀티 에이전트 API",
    version="2.0.0",
    description="LangGraph 기반 멀티 에이전트 시스템 (Supervisor + 피부분석 + 추천 + 상담 + 비교)",
    lifespan=lifespan,
)

# ── CORS 설정 ──────────────────────────────────────────────────
# CORS_ORIGINS 환경변수로 허용 오리진 설정 (쉼표 구분)
# 미설정 시 개발용 기본값, "*" 시 credentials 비활성화
_cors_raw = os.environ.get("CORS_ORIGINS", "")
if _cors_raw:
    _cors_origins = [o.strip() for o in _cors_raw.split(",") if o.strip()]
else:
    _cors_origins = ["http://localhost:5173", "http://localhost:3000"]

_allow_creds = "*" not in _cors_origins
if not _allow_creds:
    logger.warning("CORS origins에 '*' 포함 — credentials 비활성화 (브라우저 정책)")

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_allow_creds,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 제품 이미지 정적 서빙 (로컬 수집 제품 사진 — data/new/{id}.jpg)
_product_img_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "new")
if os.path.isdir(_product_img_dir):
    from fastapi.staticfiles import StaticFiles
    app.mount(
        "/product-images",
        StaticFiles(directory=_product_img_dir),
        name="product-images",
    )

# 세션 영구 저장소(SQLite) 초기화
from api.services import session_db
session_db.init_db()

# 라우터 등록
app.include_router(agent_chat.router, prefix="/api/v1/agent", tags=["Agent Chat"])
app.include_router(admin.router, prefix="/api/v1/admin", tags=["Admin"])
app.include_router(sessions.router, prefix="/api/v1", tags=["Sessions"])


@app.get("/health")
def health():
    from fastapi.responses import JSONResponse
    result: dict = {"status": "ok", "version": "2.0.0"}

    # Graph RAG 파일 존재 확인
    from graphs.config import GRAPH_CONFIG
    if not os.path.exists(GRAPH_CONFIG["graph_rag_path"]):
        result["status"] = "degraded"
        result["graph_rag"] = "missing"

    # Redis 연결 확인
    try:
        import redis as _redis
        _r = _redis.from_url(
            os.environ.get("CELERY_BROKER_URL", "redis://redis:6379/0"),
            socket_timeout=1,
        )
        _r.ping()
        result["redis"] = "ok"
    except Exception:
        result["status"] = "degraded"
        result["redis"] = "unavailable"

    status_code = 200 if result["status"] == "ok" else 503
    return JSONResponse(content=result, status_code=status_code)
