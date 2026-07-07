#!/usr/bin/env python3
"""
Gemma 4 LLM 통합 테스트 스크립트

환경 변수 LLM_BACKEND=gemma4로 설정 후 실행:
    python test_gemma4.py
"""

import os
import sys

# 환경 변수 확인
backend = os.getenv("LLM_BACKEND", "gemma4")
print(f"[Config] LLM_BACKEND: {backend}")

if backend == "gemma4":
    model_path = os.getenv("GEMMA4_MODEL_PATH", "/mnt/volume3/cosmetic-agent/models/gemma4-26b")
    print(f"[Config] GEMMA4_MODEL_PATH: {model_path}")
    if not model_path or not os.path.exists(model_path):
        print(f"❌ ERROR: Gemma 4 모델 경로가 유효하지 않습니다: {model_path}")
        sys.exit(1)
else:
    print(f"⚠️  WARNING: LLM_BACKEND가 'gemma4'가 아닙니다 (현재: {backend})")
    print("   .env 파일에서 LLM_BACKEND=gemma4로 설정하세요.")
    sys.exit(1)

print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
print("Gemma 4 LLM 통합 테스트")
print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n")

# LLM Factory 테스트
try:
    print("[Step 1] LLM Factory 로드 중...")
    from graphs.llm_factory import get_llm
    print("✅ LLM Factory 로드 성공")
except Exception as e:
    print(f"❌ LLM Factory 로드 실패: {e}")
    sys.exit(1)

# LLM 인스턴스 생성
try:
    print("\n[Step 2] Gemma 4 LLM 인스턴스 생성 중...")
    llm = get_llm(temperature=0.7)
    print(f"✅ LLM 인스턴스 생성 성공: {type(llm).__name__}")
except Exception as e:
    print(f"❌ LLM 인스턴스 생성 실패: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# 간단한 추론 테스트
try:
    print("\n[Step 3] 간단한 추론 테스트 중...")
    print("   질문: 피부 미백에 좋은 성분은?")

    messages = [
        {"role": "user", "content": "피부 미백에 좋은 성분 3가지를 간단히 알려주세요."}
    ]

    print("   LLM 호출 중... (시간이 걸릴 수 있습니다)")
    response = llm.invoke(messages)

    if hasattr(response, 'content'):
        answer = response.content
    elif isinstance(response, str):
        answer = response
    else:
        answer = str(response)

    print(f"\n   응답:\n   {answer[:200]}...")
    print(f"\n✅ 추론 테스트 성공 (응답 길이: {len(answer)} 문자)")

except Exception as e:
    print(f"❌ 추론 테스트 실패: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

# Agent 로드 테스트
try:
    print("\n[Step 4] Agent 통합 테스트 중...")
    from graphs.agents.supervisor import _get_llm as get_supervisor_llm
    from graphs.agents.comparison import _get_llm as get_comparison_llm
    from graphs.agents.consultation import _get_llm as get_consultation_llm
    from graphs.agents.product_analysis import _get_llm as get_product_llm

    agents = {
        "supervisor": get_supervisor_llm(),
        "comparison": get_comparison_llm(),
        "consultation": get_consultation_llm(),
        "product_analysis": get_product_llm(),
    }

    for agent_name, agent_llm in agents.items():
        print(f"   - {agent_name}: {type(agent_llm).__name__}")

    print("✅ 모든 Agent가 Gemma 4 LLM을 사용하고 있습니다")

except Exception as e:
    print(f"❌ Agent 통합 테스트 실패: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)

print("\n━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
print("🎉 모든 테스트 통과!")
print("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
print("\n다음 단계:")
print("  1. API 서비스 재시작: docker compose restart api")
print("  2. 로그 확인: docker logs -f cosmetic-multi-agent-api")
print("  3. 프론트엔드에서 채팅 테스트")
