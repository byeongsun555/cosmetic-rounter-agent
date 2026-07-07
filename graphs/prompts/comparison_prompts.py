"""
제품 비교 Agent 프롬프트

※ 2026-04-17 Langfuse Prompt Management로 이관 완료.
  아래 상수는 긴급 폴백용으로 주석 보존.
  사용 시: 주석 해제 후 comparison.py에서 직접 import하여 .format() 호출.

Langfuse 등록 이름:
    comparison-compare        (COMPARISON_PROMPT)
    comparison-product-search (PRODUCT_SEARCH_PROMPT)
"""

# COMPARISON_PROMPT = """\
# 다음 제품 정보를 바탕으로 상세한 비교 분석을 제공하세요.
#
# ## 사용자 피부 정보
# - 피부 타입: {skin_type}
# - 피부 고민: {conditions}
#
# ## 제품 정보
# {product_details}
#
# ## 비교 항목 (반드시 모든 항목 포함)
# 1. **핵심 성분 비교**: 각 제품의 주요 성분과 함량/효과
# 2. **효능 비교**: 어떤 피부 고민에 효과적인지
# 3. **부작용/주의사항**: 민감 피부 사용 가능 여부, 주의할 성분
# 4. **피부 타입 적합도**: 사용자 피부 타입에 어떤 제품이 더 적합한지
# 5. **성분 간 시너지/충돌**: 함께 사용할 때 주의할 점
# 6. **최종 추천**: 사용자에게 가장 적합한 제품과 그 이유
#
# 한국어 존댓말로 상세하게 비교해주세요.
# """

# PRODUCT_SEARCH_PROMPT = """\
# 사용자가 비교를 원하는 제품 이름을 추출하세요.
#
# 사용자 메시지: {user_message}
#
# 반드시 다음 JSON 형식으로만 응답하세요:
# {{"products": ["제품이름1", "제품이름2"]}}
# """
