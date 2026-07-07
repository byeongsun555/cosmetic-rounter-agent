"""
LLM Factory - LLM 백엔드 선택 및 생성

지원 백엔드:
  ollama  — Ollama API (기본값, GGUF 양자화 모델)
  vllm    — vLLM OpenAI-compatible API (HF safetensors, prefix caching)
  gemma4  — HuggingFace transformers 직접 로딩 (로컬 전용)
"""

import logging
from graphs.config import GRAPH_CONFIG

logger = logging.getLogger(__name__)


def get_llm(temperature: float = 0.7):
    """
    설정에 따라 적절한 LLM 반환

    Args:
        temperature: 샘플링 온도

    Returns:
        LLM 인스턴스
    """
    backend = GRAPH_CONFIG["llm_backend"]

    if backend == "gemma4":
        from core.gemma4_llm import Gemma4ChatModel
        model_path = GRAPH_CONFIG["gemma4_model_path"]
        logger.info("[LLM Factory] Gemma 4 (HF transformers): %s", model_path)
        return Gemma4ChatModel(model_path=model_path, temperature=temperature)

    elif backend == "ollama":
        from langchain_ollama import ChatOllama
        host = GRAPH_CONFIG["ollama_host"]
        model = GRAPH_CONFIG["ollama_model"]
        timeout = GRAPH_CONFIG.get("llm_timeout", 120)
        num_ctx = GRAPH_CONFIG.get("ollama_num_ctx", 16384)
        reasoning = GRAPH_CONFIG.get("ollama_reasoning", False)
        keep_alive = GRAPH_CONFIG.get("ollama_keep_alive", "24h")
        logger.info("[LLM Factory] Ollama: %s @ %s", model, host)
        return ChatOllama(
            base_url=host,
            model=model,
            temperature=temperature,
            client_kwargs={"timeout": timeout},
            async_client_kwargs={"timeout": timeout},
            num_ctx=num_ctx,
            reasoning=reasoning,
            keep_alive=keep_alive,
        )

    elif backend == "vllm":
        from langchain_openai import ChatOpenAI
        host = GRAPH_CONFIG.get("vllm_host", "http://vllm:8000")
        model = GRAPH_CONFIG.get("vllm_model", "gemma4")
        timeout = GRAPH_CONFIG.get("llm_timeout", 120)
        logger.info("[LLM Factory] vLLM: %s @ %s", model, host)
        return ChatOpenAI(
            base_url=f"{host}/v1",
            model=model,
            api_key="not-needed",   # vLLM은 API 키 불필요
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    else:
        raise ValueError(
            f"Unknown LLM backend: {backend!r}. "
            "LLM_BACKEND 환경변수를 'ollama', 'vllm', 'gemma4' 중 하나로 설정하세요."
        )
