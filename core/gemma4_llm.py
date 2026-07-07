#!/usr/bin/env python3
"""
Gemma 4 LLM 래퍼
LangChain 호환 인터페이스로 Gemma 4 멀티모달 모델 사용
"""

import torch
import time
import logging
from transformers import AutoModelForCausalLM, AutoTokenizer
from typing import List, Dict, Any, Optional
from langchain_core.language_models.llms import LLM
from langchain_core.callbacks.manager import CallbackManagerForLLMRun

logger = logging.getLogger(__name__)


class Gemma4LLM(LLM):
    """
    Gemma 4 모델을 LangChain LLM 인터페이스로 래핑

    Args:
        model_path: Gemma 4 모델 경로
        device: 실행 디바이스 (cuda/cpu)
        max_new_tokens: 최대 생성 토큰 수
        temperature: 샘플링 온도
    """

    # 클래스 변수: 글로벌 싱글톤 캐시
    _global_model_cache: Dict[str, tuple[Any, Any]] = {}

    model_path: str
    device: str = "cuda" if torch.cuda.is_available() else "cpu"
    max_new_tokens: int = 2048
    temperature: float = 0.7
    top_p: float = 0.9

    model: Any = None
    tokenizer: Any = None

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._load_model()

    def _load_model(self):
        """Gemma 4 모델 로드 (싱글톤 캐시)"""
        if self.model is not None:
            return

        # 글로벌 캐시 확인
        cache_key = f"{self.model_path}:{self.device}"
        if cache_key in Gemma4LLM._global_model_cache:
            logger.info("✅ Gemma 4 캐시 재사용 (로딩 생략)")
            self.model, self.tokenizer = Gemma4LLM._global_model_cache[cache_key]
            return

        logger.info(f"🔄 Gemma 4 로딩 중... ({self.model_path})")
        start_time = time.time()

        # Tokenizer 로드
        self.tokenizer = AutoTokenizer.from_pretrained(
            self.model_path,
            trust_remote_code=True
        )

        # 모델 로드
        self.model = AutoModelForCausalLM.from_pretrained(
            self.model_path,
            torch_dtype=torch.bfloat16 if self.device == "cuda" else torch.float32,
            device_map="auto" if self.device == "cuda" else None,
            trust_remote_code=True
        )

        # 캐시 저장
        Gemma4LLM._global_model_cache[cache_key] = (self.model, self.tokenizer)

        elapsed = time.time() - start_time
        logger.info(f"✅ Gemma 4 로드 완료 ({elapsed:.1f}초, device: {self.device})")

    @property
    def _llm_type(self) -> str:
        """LLM 타입 반환"""
        return "gemma4"

    def _call(
        self,
        prompt: str,
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> str:
        """
        프롬프트를 받아 응답 생성

        Args:
            prompt: 입력 프롬프트
            stop: 정지 토큰 리스트
            run_manager: 콜백 매니저

        Returns:
            생성된 텍스트
        """
        # Tokenize
        inputs = self.tokenizer(
            prompt,
            return_tensors="pt",
            truncation=True,
            max_length=8192  # Gemma 4 컨텍스트 제한
        ).to(self.device)

        # Generate
        with torch.inference_mode():
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=self.max_new_tokens,
                temperature=self.temperature,
                top_p=self.top_p,
                do_sample=self.temperature > 0,
                pad_token_id=self.tokenizer.pad_token_id,
                eos_token_id=self.tokenizer.eos_token_id,
            )

        # Decode
        generated_text = self.tokenizer.decode(
            outputs[0][inputs.input_ids.shape[1]:],
            skip_special_tokens=True
        )

        # Apply stop tokens
        if stop:
            for stop_token in stop:
                if stop_token in generated_text:
                    generated_text = generated_text.split(stop_token)[0]

        return generated_text

    def invoke(self, messages: List[Dict[str, str]], **kwargs) -> Dict[str, Any]:
        """
        LangChain invoke 인터페이스

        Args:
            messages: [{"role": "system/user/assistant", "content": "..."}]

        Returns:
            {"content": "생성된 텍스트"}
        """
        # Messages를 프롬프트로 변환
        prompt = self._messages_to_prompt(messages)

        # 응답 생성
        response = self._call(prompt, **kwargs)

        # LangChain 형식으로 반환
        class Response:
            def __init__(self, content):
                self.content = content

        return Response(response)

    def _messages_to_prompt(self, messages: List[Dict[str, str]]) -> str:
        """
        Messages를 Gemma 4 프롬프트 형식으로 변환

        Gemma 4 instruction format:
        <start_of_turn>user
        {content}<end_of_turn>
        <start_of_turn>model
        {response}<end_of_turn>
        """
        prompt_parts = []

        for message in messages:
            role = message.get("role", "user")
            content = message.get("content", "")

            if role == "system":
                # System 메시지를 user 메시지로 포함
                prompt_parts.append(f"<start_of_turn>user\n{content}<end_of_turn>")
            elif role == "user":
                prompt_parts.append(f"<start_of_turn>user\n{content}<end_of_turn>")
            elif role == "assistant":
                prompt_parts.append(f"<start_of_turn>model\n{content}<end_of_turn>")

        # 마지막에 model turn 시작 추가
        prompt_parts.append("<start_of_turn>model\n")

        return "\n".join(prompt_parts)


class Gemma4ChatModel:
    """
    Gemma 4를 LangChain ChatOllama 스타일로 사용하기 위한 래퍼
    기존 코드와의 호환성 유지
    """

    def __init__(self, model_path: str, temperature: float = 0.7):
        self.llm = Gemma4LLM(
            model_path=model_path,
            temperature=temperature
        )

    def invoke(self, messages: List[Dict[str, str]], **kwargs):
        """ChatOllama 스타일 invoke"""
        return self.llm.invoke(messages, **kwargs)

    def __call__(self, messages: List[Dict[str, str]], **kwargs):
        """직접 호출 지원"""
        return self.invoke(messages, **kwargs)
