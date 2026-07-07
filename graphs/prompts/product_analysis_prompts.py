"""
제품 분석 Agent 프롬프트

※ 2026-04-17 Langfuse Prompt Management로 이관 완료.
  아래 상수는 긴급 폴백용으로 주석 보존.
  사용 시: 주석 해제 후 product_analysis.py에서 직접 import하여 사용.

Langfuse 등록 이름:
    product-ingredient-extraction (PRODUCT_INGREDIENT_EXTRACTION_PROMPT)
    product-analysis-synthesis    (PRODUCT_ANALYSIS_SYNTHESIS_PROMPT)
"""

# PRODUCT_INGREDIENT_EXTRACTION_PROMPT = """\
# You are analyzing a cosmetic product label image.
# Extract ALL ingredient names visible on the product label/packaging.
#
# Instructions:
# - List every ingredient you can read from the label
# - Use the original language if Korean, otherwise use English
# - Separate each ingredient clearly
# - If you can read the product name, include it too
#
# Output format:
# **Product Name:** [name if visible]
# **Ingredients:** ingredient1, ingredient2, ingredient3, ...
#
# If you cannot read any ingredients clearly, say "UNABLE_TO_READ".
# """

# PRODUCT_ANALYSIS_SYNTHESIS_PROMPT = """\
# 다음은 화장품 제품의 성분 분석 결과입니다. 사용자에게 친근하고 전문적인 한국어로 분석 결과를 설명해주세요.
#
# ## 제품 정보
# {product_info}
#
# ## 성분 분석
# {ingredient_analysis}
#
# {skin_context}
#
# ## 유사 제품
# {similar_products_text}
#
# ## 기존 추천 제품과의 호환성
# {cross_product_text}
#
# ## 응답 규칙
# 1. 주요 성분과 그 효능을 설명하세요
# 2. 주의해야 할 성분이 있으면 반드시 언급하세요
# 3. 성분 간 좋은/나쁜 조합이 있으면 설명하세요
# 4. 피부 분석 결과가 있으면 해당 피부에 대한 적합도를 평가하세요
# 5. 유사 제품이 있으면 간단히 비교 언급하세요
# 6. 기존 추천 제품과 충돌이 있으면 반드시 경고하세요
# 7. 한국어 존댓말을 사용하세요
# """
