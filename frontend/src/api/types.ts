export interface ChatRequest {
  message: string
  session_id?: string
  image_path?: string
  skin_type?: string
  concerns?: string[]
  sensitivity?: string
  comparison_products?: string[]
  // 보관 중인 피부 분석 조건 (세션 휘발 시 추천 복원용)
  conditions?: string[]
}

export interface QuestionOption {
  label: string
  icon?: string
  value: string
}

export interface ChatResponse {
  session_id: string
  response: string
  agent_used: string
  recommendations?: Recommendation[]
  comparison_result?: ComparisonResult
  consultation_active: boolean
  skin_analysis?: SkinAnalysis
  vlm_input?: VlmInput
  product_analysis?: ProductAnalysis
  question_options?: QuestionOption[]
}

export interface SkinAnalysis {
  conditions_en: string[]
  severity: string
  recommended_ingredients_en: string[]
  condition_details?: ConditionDetail[]
  // 추천 성분별 효능 설명 (hover 툴팁용)
  ingredient_efficacy?: Record<string, string>
}

export interface ConditionDetail {
  condition: string
  severity: "Mild" | "Moderate" | "Severe"
  description?: string
}

export interface VlmInput {
  skin_type: string
  conditions: string[]
  sensitivity: string
}

export interface Recommendation {
  rank: number
  product: string
  brand: string
  score: number
  category: string
  reason: string
  key_ingredients: string[]
  matched_effects: string[]
  cautions: string[]
  image_url?: string
  product_link?: string
  price?: string
  ingredient_efficacy?: Record<string, string>
}

export interface ComparisonResult {
  products: string[]
  comparison_text: string
}

export interface MatchedIngredient {
  name: string
  original_text: string
  matched: boolean
  effects?: string[]
  side_effects?: string[]
  recommended_for?: string[]
  not_recommended_for?: string[]
  mechanisms?: string
  usage_tips?: string[]
}

export interface CombinationInfo {
  ingredient_a: string
  ingredient_b: string
  reason: string
  tip: string
}

export interface SimilarProduct {
  product_id: string
  product_name: string
  brand: string
  category: string
  shared_ingredients: string[]
  shared_effects: string[]
  similarity_score: number
}

export interface CrossProductConflict {
  analyzed_ingredient: string
  recommended_ingredient: string
  recommended_product: string
  reason: string
  tip?: string
}

export interface CrossProductSynergy {
  analyzed_ingredient: string
  recommended_ingredient: string
  recommended_product: string
  reason: string
}

export interface ProductAnalysis {
  product_name: string
  extracted_ingredients: string[]
  matched_ingredients: MatchedIngredient[]
  combinations: {
    warnings: CombinationInfo[]
    synergies: CombinationInfo[]
  }
  skin_suitability: string
  similar_products?: SimilarProduct[]
  cross_product_conflicts?: {
    conflicts: CrossProductConflict[]
    synergies: CrossProductSynergy[]
  }
}

// 이미지 분석 비동기 태스크 (Celery)
export interface ImageTaskSubmit {
  task_id: string
  status: "pending"
  session_id: string
}

export interface ImageTaskResult {
  task_id: string
  status: "pending" | "running" | "done" | "error"
  result?: ChatResponse
  error?: string
}

export interface SessionRecord {
  session_id: string
  title: string
  created_at: string
  updated_at: string
  messages: ChatMessage[]
  last_analysis?: SkinAnalysis
  last_vlm_input?: VlmInput
}

export interface ChatMessage {
  role: "user" | "assistant"
  content: string
  timestamp: string
  recommendations?: Recommendation[]
  comparison_result?: ComparisonResult
  skin_analysis?: SkinAnalysis
  vlm_input?: VlmInput
  product_analysis?: ProductAnalysis
  agent_used?: string
  image_data_url?: string
  question_options?: QuestionOption[]
}
