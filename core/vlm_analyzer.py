#!/usr/bin/env python3
"""
VLM 피부 분석기
학습된 Qwen2-VL / Qwen3-VL 모델을 사용하여 피부 상태를 분석하고,
결과를 graph_rag_recommender.Recommender가 바로 사용할 수 있는
한국어 형식(vlm_input)으로 변환합니다.
"""

import os
import torch
from PIL import Image
from pathlib import Path
from typing import Dict, List, Optional
import json
import re

from core.skin_condition_translator import translate_vlm_output


class VLMSkinAnalyzer:
    """Qwen2-VL / Qwen3-VL 기반 피부 분석기"""

    def __init__(
        self,
        model_path: str = "training/qwen3_vl_skin_finetune_v10.2",
        base_model: str = None,
        device: str = "cuda" if torch.cuda.is_available() else "cpu"
    ):
        """
        Args:
            model_path: 학습된 LoRA 어댑터 경로
            base_model: 베이스 모델 ID (None이면 adapter_config.json에서 자동 감지)
            device: 실행 디바이스 (cuda/cpu)
        """
        self.model_path = model_path
        self.base_model = base_model
        self.device = device
        self.model = None
        self.processor = None

    def _detect_base_model(self) -> str:
        """adapter_config.json에서 베이스 모델 자동 감지"""
        adapter_config_path = os.path.join(self.model_path, "adapter_config.json")
        if os.path.exists(adapter_config_path):
            with open(adapter_config_path, 'r') as f:
                config = json.load(f)
            base = config.get("base_model_name_or_path", "")
            if base:
                print(f"  [Auto-detect] base_model: {base}")
                return base
        return "Qwen/Qwen2-VL-7B-Instruct"

    def load_model(self):
        """모델 로드 (Qwen2-VL / Qwen3-VL 자동 감지)"""
        print(f"🔄 VLM 모델 로딩 중... ({self.model_path})")

        # 베이스 모델 결정
        base_model_id = self.base_model or self._detect_base_model()
        is_qwen3 = "qwen3" in base_model_id.lower()

        try:
            # 모델 클래스 선택
            if is_qwen3:
                from transformers import Qwen3VLForConditionalGeneration as ModelClass
                from transformers import Qwen3VLProcessor as ProcessorClass
                print(f"  [Model] Qwen3-VL detected: {base_model_id}")
            else:
                from transformers import Qwen2VLForConditionalGeneration as ModelClass
                from transformers import Qwen2VLProcessor as ProcessorClass
                print(f"  [Model] Qwen2-VL detected: {base_model_id}")

            # 베이스 모델 로드
            # device_map="balanced": 가용 CUDA GPU 전체에 레이어를 균등 분산
            # (GPU 5,6,7 — 각 80GB → 32B 모델 ~22GB/GPU, KV 캐시 여유 확보)
            device_map = "balanced" if self.device == "cuda" else None
            base_model = ModelClass.from_pretrained(
                base_model_id,
                torch_dtype=torch.bfloat16 if self.device == "cuda" else torch.float32,
                device_map=device_map,
                trust_remote_code=True
            )

            # LoRA 어댑터 적용
            adapter_config_path = os.path.join(self.model_path, "adapter_config.json")
            model_dtype = torch.bfloat16 if self.device == "cuda" else torch.float32
            if os.path.exists(adapter_config_path):
                from peft import PeftModel
                print(f"  [LoRA] Loading adapter: {self.model_path}")
                self.model = PeftModel.from_pretrained(
                    base_model, self.model_path, torch_dtype=model_dtype
                )
                # LoRA 가중치가 학습 시 float32로 저장된 경우
                # 베이스 모델(bfloat16)과 dtype 불일치 방지
                self.model = self.model.to(dtype=model_dtype)
            else:
                self.model = base_model
            self._model_dtype = model_dtype

            # 프로세서 로드
            proc_path = self.model_path if (
                os.path.exists(os.path.join(self.model_path, "processor_config.json")) or
                os.path.exists(os.path.join(self.model_path, "preprocessor_config.json"))
            ) else base_model_id
            self.processor = ProcessorClass.from_pretrained(proc_path, trust_remote_code=True)

            if self.device == "cpu":
                self.model = self.model.to(self.device)

            print(f"✅ 모델 로드 완료 (device: {self.device}, qwen3={is_qwen3})")

        except Exception as e:
            import traceback
            print(f"❌ 모델 로드 실패: {e}")
            traceback.print_exc()
            raise

    def unload_model(self):
        """모델을 GPU 메모리에서 명시적으로 해제"""
        if self.model is not None:
            del self.model
            self.model = None
        if self.processor is not None:
            del self.processor
            self.processor = None
        
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
            torch.cuda.ipc_collect()
            print("🗑️ VLM 모델 VRAM 해제 완료")

    def analyze_skin(
        self,
        image_path: str,
        prompt: str = None,
    ) -> Dict:
        """
        피부 이미지 분석

        Args:
            image_path: 이미지 파일 경로
            prompt: 분석 프롬프트

        Returns:
            분석 결과 딕셔너리 {
                'raw_response': str,
                'conditions': List[str],
                'severity': str,
                'recommendations': List[str]
            }
        """
        if self.model is None:
            self.load_model()

        # 한국어 표준 카테고리 프롬프트 (SGLang 모드와 동일 — vlm_http_client에서 공유)
        if prompt is None:
            from core.vlm_http_client import _SKIN_ANALYSIS_PROMPT
            prompt = _SKIN_ANALYSIS_PROMPT

        # 이미지 로드
        try:
            image = Image.open(image_path).convert("RGB")
        except Exception as e:
            return {"error": f"이미지 로드 실패: {e}"}

        # 입력 준비
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": prompt}
                ]
            }
        ]

        # 텍스트 생성
        text = self.processor.apply_chat_template(
            messages,
            tokenize=False,
            add_generation_prompt=True
        )

        inputs = self.processor(
            text=[text],
            images=[image],
            padding=True,
            return_tensors="pt"
        ).to(self.device)
        # float 텐서만 모델 dtype으로 캐스팅 (input_ids 등 정수 텐서는 유지)
        for k, v in inputs.items():
            if v.is_floating_point():
                inputs[k] = v.to(dtype=self._model_dtype)

        # 추론
        # max_new_tokens: 실제 피부 분석 응답은 700~1000 토큰 수준
        # 2048 → 1100으로 축소하면 최악의 경우 생성 시간 절반
        # do_sample=False (greedy): 속도 ~15% 향상, 피부 진단은 일관성이 더 중요
        with torch.no_grad():
            generated_ids = self.model.generate(
                **inputs,
                max_new_tokens=1100,
                do_sample=False,
            )

        # 디코딩
        generated_ids_trimmed = [
            out_ids[len(in_ids):]
            for in_ids, out_ids in zip(inputs.input_ids, generated_ids)
        ]

        response = self.processor.batch_decode(
            generated_ids_trimmed,
            skip_special_tokens=True,
            clean_up_tokenization_spaces=False
        )[0]

        # 응답 파싱 (SGLang 모드와 동일한 한국어 파서 재사용)
        from core.vlm_http_client import _parse_vlm_response
        from core.skin_condition_translator import SEVERITY_TO_SENSITIVITY
        parsed = _parse_vlm_response(response)
        parsed['raw_response'] = response

        sev = parsed.get("severity", "Unknown")
        parsed['vlm_input'] = {
            "skin_type": parsed.get("skin_type") or "정상",
            "conditions": parsed.get("conditions", []),
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": SEVERITY_TO_SENSITIVITY.get(sev.lower(), "보통"),
        }

        return parsed

    def _parse_response(self, response: str) -> Dict:
        """
        VLM 응답 파싱하여 구조화

        Returns:
            {
                'conditions': List[str],      # 진단된 피부 문제 (영어)
                'severity': str,              # Mild/Moderate/Severe
                'recommendations': List[str], # 추천 성분 (영어)
                'raw_sections': Dict,         # 원본 섹션
                'vlm_input': Dict,            # Recommender 입력 형식 (한국어)
            }
        """
        result = {
            'conditions': [],
            'severity': 'Unknown',
            'recommendations': [],
            'raw_sections': {}
        }

        # ── Severity 추출 (여러 패턴 지원) ──
        # 패턴 1: **Severity:** Mild
        severity_match = re.search(
            r'\*\*Severity:\*\*\s*(Mild|Moderate|Severe)',
            response, re.IGNORECASE
        )
        # 패턴 2: - **Severity:** 다음 줄에 값
        if not severity_match:
            severity_match = re.search(
                r'\*\*Severity\*\*[:\s]+(Mild|Moderate|Severe)',
                response, re.IGNORECASE
            )
        # 패턴 3: - Mild/Moderate/Severe (단독 줄)
        if not severity_match:
            severity_match = re.search(
                r'^[-\s]*(Mild|Moderate|Severe)\s*$',
                response, re.MULTILINE | re.IGNORECASE
            )
        if severity_match:
            result['severity'] = severity_match.group(1).capitalize()

        # ── Diagnosis 섹션 추출 ──
        diagnosis_section = re.search(
            r'\*\*(?:Diagnosis|Observation):\*\*(.*?)(?:\*\*(?:Severity|Recommendation|Overall)|$)',
            response, re.DOTALL | re.IGNORECASE
        )

        if diagnosis_section:
            diagnosis_text = diagnosis_section.group(1)
            result['raw_sections']['diagnosis'] = diagnosis_text.strip()

            # 패턴 A: - **Condition Name** (Mild|Moderate|Severe)
            conditions = re.findall(
                r'-\s*\*\*(.+?)\*\*\s*\((?:Mild|Moderate|Severe)\)',
                diagnosis_text
            )

            # 개별 조건별 심각도 추출
            condition_details = re.findall(
                r'-\s*\*\*(.+?)\*\*\s*\((Mild|Moderate|Severe)\)',
                diagnosis_text
            )
            result['condition_details'] = [
                {"condition": name.strip(), "severity": sev.capitalize()}
                for name, sev in condition_details
                if len(name.strip()) > 2
            ]

            # 패턴 B: 1. **Condition Name:**
            if not conditions:
                conditions = re.findall(r'\d+\.\s*\*\*([^:*]+)[:\*]', diagnosis_text)
            # 패턴 C: **Condition Name:**
            if not conditions:
                conditions = re.findall(r'\*\*([A-Za-z][A-Za-z\s/]+?)\*\*[:\s]', diagnosis_text)

            result['conditions'] = [c.strip() for c in conditions if len(c.strip()) > 2]

        # ── Observation 섹션에서 추가 조건 보완 ──
        observation_section = re.search(
            r'\*\*Observation:\*\*(.*?)(?:\*\*Diagnosis|$)',
            response, re.DOTALL | re.IGNORECASE
        )
        if observation_section:
            result['raw_sections']['observation'] = observation_section.group(1).strip()

        # ── Recommendation 섹션에서 성분 추출 ──
        recommendation_section = re.search(
            r'\*\*Recommendation(?:\s+Basis)?[:\*]\*?(.*?)$',
            response, re.DOTALL | re.IGNORECASE
        )

        if recommendation_section:
            rec_text = recommendation_section.group(1)
            result['raw_sections']['recommendation'] = rec_text.strip()

            # 볼드체 성분 추출: **ingredient1, ingredient2**
            bold_ings = re.findall(r'\*\*([^*]+)\*\*', rec_text)
            ingredients = []
            for bi in bold_ings:
                ingredients.extend([i.strip() for i in bi.split(',')])

            # 일반 성분명 추출
            plain_ings = re.findall(
                r'\b(retinol|retinoid|niacinamide|ceramide|peptide|hyaluronic acid|'
                r'vitamin c|vitamin e|salicylic acid|glycolic acid|lactic acid|'
                r'kojic acid|tranexamic acid|alpha.arbutin|azelaic acid|adenosine|'
                r'caffeine|bakuchiol|centella|madecassoside|panthenol)s?\b',
                rec_text.lower()
            )
            ingredients.extend(plain_ings)

            # 중복 제거
            seen = set()
            unique = []
            for ing in ingredients:
                ing_clean = ing.strip().lower()
                if ing_clean not in seen and len(ing_clean) > 3:
                    unique.append(ing.strip())
                    seen.add(ing_clean)

            result['recommendations'] = unique[:8]

        return result

    def batch_analyze(
        self,
        image_paths: List[str],
        save_path: Optional[str] = None
    ) -> List[Dict]:
        """여러 이미지 배치 분석"""
        results = []

        for i, img_path in enumerate(image_paths, 1):
            print(f"분석 중... ({i}/{len(image_paths)}): {img_path}")
            result = self.analyze_skin(img_path)
            result['image_path'] = img_path
            results.append(result)

        if save_path:
            with open(save_path, 'w', encoding='utf-8') as f:
                json.dump(results, f, ensure_ascii=False, indent=2)
            print(f"💾 결과 저장: {save_path}")

        return results


if __name__ == "__main__":
    # 테스트
    import sys

    if len(sys.argv) < 2:
        print("Usage: python vlm_analyzer.py <image_path>")
        sys.exit(1)

    analyzer = VLMSkinAnalyzer(
        model_path="../training/qwen3_vl_skin_finetune_v10.2"
    )

    result = analyzer.analyze_skin(sys.argv[1])

    print("\n" + "="*60)
    print("🔍 피부 분석 결과")
    print("="*60)
    print(f"피부 문제: {', '.join(result['conditions'])}")
    print(f"심각도: {result['severity']}")
    print(f"추천 성분: {', '.join(result['recommendations'])}")
    print("\n📝 상세 분석:")
    print(result['raw_response'])
