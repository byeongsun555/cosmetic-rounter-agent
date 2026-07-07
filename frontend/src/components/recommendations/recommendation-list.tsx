import { RecommendationCard } from "./recommendation-card"
import type { Recommendation } from "@/api/types"

interface RecommendationListProps {
  recommendations: Recommendation[]
}

export function RecommendationList({ recommendations }: RecommendationListProps) {
  if (!recommendations.length) return null

  return (
    <div className="mt-3 space-y-2">
      <p className="text-sm font-semibold">&#x1F6CD;&#xFE0F; 추천 제품</p>
      {recommendations.slice(0, 5).map((rec) => (
        <RecommendationCard key={`${rec.rank}-${rec.product}`} rec={rec} />
      ))}
    </div>
  )
}
