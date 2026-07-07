import { useState } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from "@/components/ui/tooltip"
import { ChevronDown, AlertTriangle } from "lucide-react"
import { cn } from "@/lib/utils"
import { getIngredientEfficacy } from "@/lib/ingredient-efficacy"
import type { Recommendation } from "@/api/types"

const INGREDIENT_LABELS: Record<string, string> = {
  retinol: "레티놀", niacinamide: "나이아신아마이드",
  "hyaluronic acid": "히알루론산", "salicylic acid": "살리실산",
  "glycolic acid": "글리콜산", "vitamin c": "비타민C",
  "ascorbic acid": "비타민C", ceramide: "세라마이드",
  peptide: "펩타이드", collagen: "콜라겐",
  "azelaic acid": "아젤라산", "centella asiatica": "센텔라",
  "tea tree": "티트리", "zinc oxide": "징크옥사이드",
  adenosine: "아데노신", "aloe vera": "알로에",
  squalane: "스쿠알란", panthenol: "판테놀",
  allantoin: "알란토인", "alpha arbutin": "알파알부틴",
  arbutin: "알부틴", "tranexamic acid": "트라넥삼산",
  "lactic acid": "락틱산", "benzoyl peroxide": "벤조일퍼옥사이드",
  "snail mucin": "달팽이 뮤신", propolis: "프로폴리스",
  "green tea": "녹차", madecassoside: "마데카소사이드",
  bakuchiol: "바쿠치올",
}

function getIngredientKorean(name: string): string {
  return INGREDIENT_LABELS[name.toLowerCase()] || name
}

function getScoreColor(score: number): string {
  if (score >= 8) return "bg-green-100 text-green-700 border-green-300"
  if (score >= 5) return "bg-yellow-100 text-yellow-700 border-yellow-300"
  return "bg-red-100 text-red-700 border-red-300"
}

interface RecommendationCardProps {
  rec: Recommendation
}

export function RecommendationCard({ rec }: RecommendationCardProps) {
  const [open, setOpen] = useState(false)

  return (
    <Card className="overflow-hidden">
      {/* 헤더: 항상 표시 — 순위, 제품 이미지, 제품명, 카테고리, 점수 */}
      <div className="flex items-start gap-3 px-4 pt-3 pb-0">
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-xs font-bold text-primary-foreground">
          {rec.rank}
        </span>
        {rec.image_url && (
          <img
            src={rec.image_url}
            alt={rec.product}
            loading="lazy"
            referrerPolicy="no-referrer"
            className="h-14 w-14 shrink-0 rounded-lg border bg-muted object-cover"
            onError={(e) => {
              // 이미지 로드 실패 시 영역 숨김
              ;(e.currentTarget as HTMLImageElement).style.display = "none"
            }}
          />
        )}
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold leading-tight">
            {rec.product}
          </p>
          <p className="text-xs text-muted-foreground">
            {rec.brand && <span>{rec.brand}</span>}
            {rec.brand && rec.category && <span> · </span>}
            {rec.category && <span>{rec.category}</span>}
          </p>
          {rec.product_link && (
            <a
              href={rec.product_link}
              target="_blank"
              rel="noopener noreferrer"
              className="mt-0.5 inline-block text-xs text-primary hover:underline"
            >
              제품 보러가기 →
            </a>
          )}
        </div>
        <Badge variant="outline" className={cn("shrink-0 text-xs font-bold", getScoreColor(rec.score))}>
          {rec.score?.toFixed?.(1) ?? rec.score}
        </Badge>
      </div>

      {/* 추천 이유: 항상 표시 — 가장 중요한 정보이므로 숨기지 않음 */}
      {rec.reason && (
        <p className="px-4 pt-2 text-sm text-muted-foreground leading-relaxed">
          {rec.reason}
        </p>
      )}

      {/* 핵심 성분: 항상 표시 — 성분에 마우스를 올리면 효능 툴팁 표시 */}
      {rec.key_ingredients?.length > 0 && (
        <TooltipProvider delay={150}>
          <div className="flex flex-wrap gap-1 px-4 pt-2 pb-3">
            {rec.key_ingredients.slice(0, 5).map((ing, i) => {
              const label = getIngredientKorean(ing)
              const eff =
                rec.ingredient_efficacy?.[ing] ?? getIngredientEfficacy(label)
              const badge = (
                <Badge
                  variant="secondary"
                  className={
                    eff
                      ? "cursor-help border-b border-dashed border-muted-foreground/40 text-xs"
                      : "text-xs"
                  }
                >
                  {label}
                </Badge>
              )
              return eff ? (
                <Tooltip key={i}>
                  <TooltipTrigger render={badge} />
                  <TooltipContent side="top" className="max-w-xs leading-relaxed">
                    {eff}
                  </TooltipContent>
                </Tooltip>
              ) : (
                <span key={i}>{badge}</span>
              )
            })}
          </div>
        </TooltipProvider>
      )}

      {/* 상세 정보: 접힘 — 기대 효과, 주의사항 */}
      {((rec.matched_effects?.length ?? 0) > 0 || (rec.cautions?.length ?? 0) > 0) && (
        <Collapsible open={open} onOpenChange={setOpen}>
          <CollapsibleTrigger
            render={
              <button className="flex w-full items-center justify-center gap-1 border-t py-2 text-xs text-muted-foreground hover:bg-muted/50" />
            }
          >
            <span>{open ? "접기" : "상세 보기"}</span>
            <ChevronDown className={cn("h-3 w-3 transition-transform", open && "rotate-180")} />
          </CollapsibleTrigger>
          <CollapsibleContent>
            <CardContent className="space-y-3 border-t px-4 pb-4 pt-3">
              {rec.matched_effects?.length > 0 && (
                <div>
                  <p className="mb-1 text-xs font-medium text-muted-foreground">기대 효과</p>
                  <div className="flex flex-wrap gap-1">
                    {rec.matched_effects.slice(0, 5).map((eff, i) => (
                      <Badge key={i} variant="outline" className="text-xs border-green-200 bg-green-50 text-green-700">
                        {eff}
                      </Badge>
                    ))}
                  </div>
                </div>
              )}
              {rec.cautions?.length > 0 && (
                <div className="flex items-start gap-2 rounded-md border border-yellow-200 bg-yellow-50 p-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-yellow-600" />
                  <p className="text-xs text-yellow-700">
                    {rec.cautions.slice(0, 3).join(", ")}
                  </p>
                </div>
              )}
            </CardContent>
          </CollapsibleContent>
        </Collapsible>
      )}
    </Card>
  )
}
