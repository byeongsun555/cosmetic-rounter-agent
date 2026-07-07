# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
# Cosmetic Multi-Agent: LangGraph + VLM + Graph RAG
# ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

FROM nvidia/cuda:12.4.1-cudnn-runtime-ubuntu22.04

LABEL maintainer="Cosmetic Agent Team"
LABEL description="LangGraph multi-agent system for skin analysis & cosmetic recommendation"

# ━━━━━━ System packages ━━━━━━
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3.10 python3-pip python3-dev \
    git wget curl \
    fonts-noto-cjk \
    libfreetype6-dev libjpeg-dev zlib1g-dev \
    build-essential pkg-config \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

RUN update-alternatives --install /usr/bin/python python /usr/bin/python3.10 1 && \
    update-alternatives --install /usr/bin/pip pip /usr/bin/pip3 1

WORKDIR /app

# ━━━━━━ Python dependencies ━━━━━━
RUN pip install --no-cache-dir --upgrade pip setuptools wheel

# PyTorch (CUDA 12.4)
RUN pip install --no-cache-dir \
    torch torchvision torchaudio \
    --index-url https://download.pytorch.org/whl/cu124

# LangGraph & LangChain
RUN pip install --no-cache-dir \
    langgraph==1.1.6 \
    langchain==1.2.15 \
    langchain-core>=0.3.0 \
    langchain-ollama>=0.2.0

# VLM & ML
RUN pip install --no-cache-dir \
    transformers==5.5.4 \
    accelerate==1.13.0 \
    peft==0.14.0 \
    pillow==12.0.0 \
    qwen-vl-utils>=0.0.8

# API & UI
RUN pip install --no-cache-dir \
    fastapi==0.135.3 \
    "uvicorn[standard]==0.44.0" \
    python-multipart>=0.0.9 \
    streamlit>=1.35.0 \
    pydantic==2.13.1 \
    python-dotenv>=1.0.0

# Graph DB (optional)
RUN pip install --no-cache-dir neo4j>=5.0.0

# Celery + Redis (이미지 분석 비동기 큐)
RUN pip install --no-cache-dir \
    "celery[redis]==5.6.3" \
    redis==6.4.0

# Testing
RUN pip install --no-cache-dir \
    pytest>=8.0.0 \
    httpx>=0.27.0

# Browser (Selenium 크롤링용 — collect_products_with_info.py)
RUN apt-get update && apt-get install -y --no-install-recommends \
    chromium-browser chromium-chromedriver \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

# Observability (LangSmith 대체)
# langfuse v2 SDK: REST API 사용 → Langfuse v2 자체 호스팅 서버와 호환
# langfuse v3/v4 SDK: OTLP 사용 → Langfuse v3 서버(ClickHouse+Redis) 필요
RUN pip install --no-cache-dir \
    "langfuse>=2.0.0,<3.0.0"

# langchain v1.x 호환성 심(shim): langfuse v2는 langchain.callbacks.base 등을 사용하나
# langchain v1.x에서 이 경로들이 langchain_core로 이동됨 → 리다이렉트 모듈 생성
RUN python -c "\
import os, langchain; \
lc = os.path.dirname(langchain.__file__); \
os.makedirs(lc+'/callbacks', exist_ok=True); \
open(lc+'/callbacks/__init__.py','w').write('from langchain_core.callbacks import *\n'); \
open(lc+'/callbacks/base.py','w').write('from langchain_core.callbacks.base import *\nfrom langchain_core.callbacks.base import BaseCallbackHandler, BaseCallbackManager\n'); \
os.makedirs(lc+'/schema', exist_ok=True); \
open(lc+'/schema/__init__.py','w').write(''); \
open(lc+'/schema/agent.py','w').write('from langchain_core.agents import AgentAction, AgentFinish\n'); \
open(lc+'/schema/document.py','w').write('from langchain_core.documents import Document\n'); \
print('langchain compat shims created') \
"

# ━━━━━━ Environment ━━━━━━
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    TZ=Asia/Seoul \
    LANG=C.UTF-8 \
    LC_ALL=C.UTF-8

# ━━━━━━ Copy project ━━━━━━
COPY . /app/

EXPOSE 8501 8000
