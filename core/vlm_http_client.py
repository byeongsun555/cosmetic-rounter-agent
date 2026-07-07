"""
VLM HTTP 클라이언트 — SGLang / vLLM OpenAI-compatible API

기존 VLMSkinAnalyzer(transformers 직접 로딩)의 드롭인 대체재.
analyze_skin() 인터페이스를 유지하면서 HTTP로 SGLang 서버에 위임.

이점:
  - Celery worker에서 GPU 점유 제거 (GPU 5,6,7 SGLang이 전담)
  - tp=3 텐서 병렬 → 추론 ~3배 가속
  - Celery 재시작 시 모델 재로딩 없음
"""

import base64
import logging
import os
import re
import time
from pathlib import Path
from typing import Dict

import httpx

logger = logging.getLogger(__name__)

# ── 설정 ────────────────────────────────────────────────────────
_VLM_HOST = os.getenv("VLM_SGLang_HOST", "http://vlm-sglang:30000")
_VLM_MODEL = os.getenv("VLM_SGLang_MODEL", "qwen3-vl-skin")
_VLM_TIMEOUT = int(os.getenv("VLM_TIMEOUT", "180"))   # 텐서 병렬 가속 후 ~20초 여유
_MAX_NEW_TOKENS = int(os.getenv("VLM_MAX_NEW_TOKENS", "900"))

# VLM 분석 프롬프트 (한국어 출력 + 표준 카테고리 강제)
# 근거: 진단명을 표준 한국어 카테고리로 제약하면 (1) 화면 표시가 모두 한글이고
#       (2) 추천 엔진의 CONDITION_TO_EFFECTS 키와 바로 매핑됨 → 영어/한글 혼재 해소
_SKIN_ANALYSIS_PROMPT = """피부 상태를 분석해주세요. 반드시 한국어로만 답변하세요.

**중요 규칙:**
1. 진단명(피부 상태명)은 반드시 다음 목록에서만 선택하세요:
   주름, 색소침착, 모공, 건조, 홍조, 여드름, 잡티, 탄력저하, 각질, 칙칙함, 민감성, 피지과다
2. 목록에 없는 상태는 가장 가까운 항목으로 분류하세요.
3. 설명은 자연스럽고 친근한 한국어로 작성하세요.

**출력 형식:**
**피부 타입:** [건성|지성|복합성|정상|민감성]

**관찰:** [전반적인 피부 상태 한 문장]

**진단:**
- **[목록 중 진단명]** (경미|중간|심각)
  [위치와 증상 설명 1~2문장]
(각 상태마다 반복)

**전반적 심각도:** [경미|중간|심각]

**추천 성분:** [성분1, 성분2, 성분3]"""


class VLMHttpClient:
    """
    SGLang (또는 vLLM) OpenAI-compatible API를 통한 VLM 피부 분석 클라이언트.
    VLMSkinAnalyzer와 동일한 인터페이스.
    """

    def __init__(
        self,
        host: str = _VLM_HOST,
        model: str = _VLM_MODEL,
        timeout: int = _VLM_TIMEOUT,
    ):
        self.host = host.rstrip("/")
        self.model = model
        self.timeout = timeout
        self._client = httpx.Client(timeout=timeout)

    def is_ready(self) -> bool:
        """SGLang 서버 준비 상태 확인"""
        try:
            r = self._client.get(f"{self.host}/v1/models", timeout=5)
            return r.status_code == 200
        except Exception:
            return False

    def wait_until_ready(self, max_wait: int = 300, interval: int = 5) -> bool:
        """서버 준비까지 대기 (최대 max_wait 초)"""
        deadline = time.time() + max_wait
        while time.time() < deadline:
            if self.is_ready():
                logger.info("[VLM HTTP] 서버 준비 완료: %s", self.host)
                return True
            time.sleep(interval)
        logger.error("[VLM HTTP] 서버 준비 타임아웃 (%ds)", max_wait)
        return False

    def analyze_skin(
        self,
        image_path: str,
        prompt: str = _SKIN_ANALYSIS_PROMPT,
    ) -> Dict:
        """
        피부 이미지 분석 (SGLang HTTP API 호출)

        Returns:
            VLMSkinAnalyzer.analyze_skin()과 동일한 형식 {
                'raw_response': str,
                'conditions': List[str],
                'severity': str,
                'recommendations': List[str],
                'condition_details': List[dict],
                'vlm_input': dict,
            }
        """
        # 이미지 → base64
        try:
            img_bytes = Path(image_path).read_bytes()
        except FileNotFoundError:
            logger.error("[VLM HTTP] 이미지 파일 없음: %s", image_path)
            return {"error": f"이미지 파일을 찾을 수 없습니다: {image_path}"}

        ext = Path(image_path).suffix.lower().lstrip(".")
        mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg",
                "png": "image/png", "webp": "image/webp"}.get(ext, "image/jpeg")
        b64 = base64.b64encode(img_bytes).decode()
        data_url = f"data:{mime};base64,{b64}"

        payload = {
            "model": self.model,
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "image_url", "image_url": {"url": data_url}},
                    {"type": "text", "text": prompt},
                ],
            }],
            "max_tokens": _MAX_NEW_TOKENS,
            "temperature": 0.0,   # 피부 진단은 일관성 우선 (greedy)
        }

        t0 = time.time()
        try:
            resp = self._client.post(
                f"{self.host}/v1/chat/completions",
                json=payload,
                timeout=self.timeout,
            )
            resp.raise_for_status()
        except httpx.TimeoutException:
            logger.error("[VLM HTTP] 타임아웃 (%ds)", self.timeout)
            return {"error": f"VLM 서버 응답 타임아웃 ({self.timeout}초)"}
        except httpx.HTTPStatusError as e:
            logger.error("[VLM HTTP] HTTP 오류: %s", e)
            return {"error": f"VLM 서버 오류: {e.response.status_code}"}
        except Exception as e:
            logger.error("[VLM HTTP] 요청 실패: %s", e)
            return {"error": str(e)}

        elapsed = time.time() - t0
        raw_response = resp.json()["choices"][0]["message"]["content"]
        logger.info("[VLM HTTP] 추론 완료 %.1fs | %d자", elapsed, len(raw_response))

        parsed = _parse_vlm_response(raw_response)
        parsed["raw_response"] = raw_response

        # VLM이 이미 한국어 표준 카테고리로 출력 → 별도 번역 불필요
        # skin_type/sensitivity만 구성
        from core.skin_condition_translator import SEVERITY_TO_SENSITIVITY
        sev = parsed.get("severity", "Unknown")
        parsed["vlm_input"] = {
            "skin_type": parsed.get("skin_type") or "정상",
            "conditions": parsed.get("conditions", []),  # 이미 한국어 표준
            "concerns": [],
            "current_ingredients": [],
            "sensitivity": SEVERITY_TO_SENSITIVITY.get(sev.lower(), "보통"),
        }

        return parsed

    def load_model(self):
        """VLMSkinAnalyzer 호환 인터페이스 (no-op: 서버가 이미 로드됨)"""
        logger.info("[VLM HTTP] 서버 모드 — 로컬 모델 로딩 불필요")

    def unload_model(self):
        """VLMSkinAnalyzer 호환 인터페이스 (no-op)"""
        pass


# ── 응답 파싱 (한국어 출력 기반) ──────────────────────────────────
_SEV_KO_TO_EN = {"경미": "Mild", "중간": "Moderate", "심각": "Severe"}
_SKIN_TYPE_KO = {"건성", "지성", "복합성", "정상", "민감성"}


def _parse_vlm_response(response: str) -> dict:
    """한국어 VLM 출력을 파싱.

    severity는 기존 파이프라인 호환을 위해 영어(Mild/Moderate/Severe)로 정규화하고,
    conditions·desc·skin_type·recommendations는 한국어 그대로 유지한다.
    """
    result = {
        "skin_type": "",
        "conditions": [],
        "severity": "Unknown",
        "recommendations": [],
        "condition_details": [],
    }

    # 피부 타입
    st_match = re.search(r"\*\*피부\s*타입:\*\*\s*([가-힣]+)", response)
    if st_match:
        st = st_match.group(1).strip()
        # "건성 피부" 같은 표현에서 표준 타입만 추출
        for t in _SKIN_TYPE_KO:
            if t in st:
                result["skin_type"] = t
                break

    # 전반적 심각도 → 영어 정규화
    sev_match = re.search(r"\*\*전반적\s*심각도:\*\*\s*(경미|중간|심각)", response)
    if sev_match:
        result["severity"] = _SEV_KO_TO_EN[sev_match.group(1)]

    # 진단 섹션: - **진단명** (심각도)\n  설명
    diag_section = re.search(
        r"\*\*진단:\*\*(.*?)(?:\*\*전반적|\*\*추천|\Z)",
        response, re.DOTALL,
    )
    if diag_section:
        diag_text = diag_section.group(1)
        blocks = re.findall(
            r"-\s*\*\*(.+?)\*\*\s*\((경미|중간|심각)\)(.*?)(?=-\s*\*\*|\Z)",
            diag_text, re.DOTALL,
        )
        details = []
        for name, sev_ko, desc_raw in blocks:
            desc = desc_raw.strip()
            # 첫 1~2문장만 (불릿/마크다운 잔여 제거)
            desc = re.sub(r"^\s*[-*]\s*", "", desc).strip()
            sentences = re.split(r"(?<=[.!?。])\s+", desc)
            short = " ".join(s.strip() for s in sentences[:2] if s.strip())
            details.append({
                "condition": name.strip(),
                "severity": _SEV_KO_TO_EN[sev_ko],
                "description": short or "분석 결과를 확인하세요.",
            })
        result["condition_details"] = details
        result["conditions"] = [d["condition"] for d in details]

    # 추천 성분
    rec_match = re.search(r"\*\*추천\s*성분:\*\*\s*(.+?)(?:\n\n|\Z)", response, re.DOTALL)
    if rec_match:
        rec_text = re.sub(r"[\*\[\]]", "", rec_match.group(1))
        ings = [i.strip() for i in re.split(r"[,、]", rec_text) if i.strip()]
        result["recommendations"] = ings[:8]

    return result
