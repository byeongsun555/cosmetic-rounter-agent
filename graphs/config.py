"""
LangGraph 멀티 에이전트 설정
"""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent

GRAPH_CONFIG = {
    # LLM 백엔드 선택: "ollama" or "gemma4"
    "llm_backend": os.getenv("LLM_BACKEND", "ollama"),  # 기본값: ollama

    # Ollama 설정 (llm_backend="ollama"일 때)
    "ollama_host": os.getenv("OLLAMA_HOST", "http://192.168.240.1:11113"),
    "ollama_model": os.getenv("OLLAMA_MODEL", "qwen3-vl:30b-a3b"),
    "ollama_num_ctx": int(os.getenv("OLLAMA_NUM_CTX", "16384")),  # KV 캐시 크기 (기본 262144 → 234GB → 16384 → 12GB)
    # reasoning 모델(gemma4 등)의 내부 chain-of-thought 억제 → 응답 토큰 낭비/지연 제거.
    # 라우팅·합성은 프롬프트에서 별도 thinking 필드를 받으므로 모델 내부 reasoning은 불필요.
    "ollama_reasoning": os.getenv("OLLAMA_REASONING", "false").lower() == "true",
    # 모델 idle 언로드 방지 — 기본 5분 후 언로드 시 다음 요청에 cold reload(~10초+) 발생.
    "ollama_keep_alive": os.getenv("OLLAMA_KEEP_ALIVE", "24h"),

    # Gemma 4 설정 (llm_backend="gemma4"일 때)
    "gemma4_model_path": os.getenv(
        "GEMMA4_MODEL_PATH",
        "/mnt/volume3/cosmetic-agent/models/gemma4-26b"
    ),

    # VLM 설정 (기존 파인튜닝 모델)
    "vlm_model_path": os.getenv(
        "VLM_MODEL_PATH",
        str(Path("/mnt/volume3/cosmetic-agent/training/qwen3_vl_skin_finetune_v10.2")),
    ),

    # Graph RAG 설정
    "graph_rag_path": str(PROJECT_ROOT / "data" / "graph_rag_unified_cleaned.json"),
    "products_image_path": str(PROJECT_ROOT / "data" / "products_with_images.json"),
    "recommender_backend": "json",  # "json" or "neo4j"

    # Neo4j (backend="neo4j"일 때)
    "neo4j_uri": os.getenv("NEO4J_URI", "bolt://localhost:7687"),
    "neo4j_username": os.getenv("NEO4J_USERNAME", "neo4j"),
    "neo4j_password": os.getenv("NEO4J_PASSWORD", ""),

    # 세션 설정
    "session_timeout_minutes": 30,
    "max_consultation_turns": 10,

    # 에이전트별 temperature
    "supervisor_temperature": 0.1,
    "consultation_temperature": 0.7,
    "comparison_temperature": 0.3,

    # 추천 설정
    "max_recommendations": 5,

    # vLLM 설정 (llm_backend="vllm"일 때)
    # vLLM은 OpenAI-compatible API를 /v1/chat/completions로 제공
    # GPU 4 전용, --enable-prefix-caching으로 반복 시스템 프롬프트 캐싱
    "vllm_host":  os.getenv("VLLM_HOST",  "http://vllm:8000"),
    "vllm_model": os.getenv("VLLM_MODEL", "gemma4"),

    # LLM 타임아웃 설정 (초)
    # 26B/30B 모델은 cold reload(~10초+) + 긴 합성 응답에서 30초로는 spurious timeout 발생.
    "llm_timeout": int(os.getenv("LLM_TIMEOUT", "120")),  # Ollama/vLLM 응답 대기 시간
}
