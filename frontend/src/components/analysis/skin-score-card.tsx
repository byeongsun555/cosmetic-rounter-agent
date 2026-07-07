import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { Separator } from "@/components/ui/separator"
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from "@/components/ui/tooltip"
import { SeverityBar } from "./severity-bar"
import { ConditionBadge } from "./condition-badge"
import { getIngredientEfficacy } from "@/lib/ingredient-efficacy"
import type { SkinAnalysis, VlmInput } from "@/api/types"

const CONDITION_LABELS: Record<string, string> = {
  wrinkle: "주름", wrinkles: "주름", "fine line": "잔주름",
  "enlarged pore": "모공", pore: "모공", "open pore": "모공",
  acne: "여드름", pimple: "여드름", blackhead: "블랙헤드",
  pigmentation: "색소침착", hyperpigmentation: "색소침착", melasma: "기미",
  "dark spot": "잡티", "age spot": "잡티", freckle: "주근깨",
  dullness: "칙칙함", "uneven skin tone": "칙칙함",
  redness: "홍조", rosacea: "홍조", flushing: "홍조",
  dryness: "건조", "dry skin": "건조", dehydration: "건조",
  sagging: "탄력저하", "skin laxity": "탄력저하",
  sensitivity: "민감성", irritation: "민감성",
  flakiness: "각질", "rough texture": "각질",
}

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
}

function getKoreanLabel(condition: string): string {
  const lower = condition.toLowerCase()
  return CONDITION_LABELS[lower] || condition
}

function getIngredientKorean(ingredient: string): string {
  const lower = ingredient.toLowerCase()
  return INGREDIENT_LABELS[lower] || ingredient
}

const SEVERITY_PENALTY: Record<string, number> = {
  Mild: 0.3,
  Moderate: 0.6,
  Severe: 1.0,
}

function calcSkinScore(analysis: SkinAnalysis): number {
  const details = analysis.condition_details ?? []
  if (details.length > 0) {
    const penalty = details.reduce(
      (sum, d) => sum + (SEVERITY_PENALTY[d.severity] ?? 0.5),
      0
    )
    return Math.max(1.0, Math.round((5.0 - penalty) * 10) / 10)
  }
  // condition_details가 없으면 전체 severity로 계산
  const count = analysis.conditions_en.length || 1
  const per = SEVERITY_PENALTY[analysis.severity] ?? 0.5
  return Math.max(1.0, Math.round((5.0 - count * per) * 10) / 10)
}

function getScoreColor(score: number): string {
  if (score >= 4.0) return "text-green-600"
  if (score >= 3.0) return "text-yellow-600"
  return "text-red-600"
}

function getScoreBg(score: number): string {
  if (score >= 4.0) return "bg-green-50 border-green-200"
  if (score >= 3.0) return "bg-yellow-50 border-yellow-200"
  return "bg-red-50 border-red-200"
}

interface SkinScoreCardProps {
  analysis: SkinAnalysis
  vlmInput?: VlmInput | null
}

export function SkinScoreCard({ analysis, vlmInput }: SkinScoreCardProps) {
  const details = analysis.condition_details ?? []
  const hasDetails = details.length > 0
  const score = calcSkinScore(analysis)

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">&#x1F50D; 피부 분석 결과</CardTitle>
        {/* 점수 표시 */}
        <div className={`mt-2 flex items-center justify-center gap-2 rounded-lg border p-3 ${getScoreBg(score)}`}>
          <span className={`text-3xl font-bold ${getScoreColor(score)}`}>
            {score.toFixed(1)}
          </span>
          <span className="text-sm text-muted-foreground">/ 5.0</span>
        </div>
        {vlmInput?.skin_type && (
          <p className="text-sm text-muted-foreground">
            피부 타입: <span className="font-medium text-foreground">{vlmInput.skin_type}</span>
            {vlmInput.sensitivity && (
              <> &middot; 민감도: <span className="font-medium text-foreground">{vlmInput.sensitivity}</span></>
            )}
          </p>
        )}
      </CardHeader>
      <CardContent className="space-y-4">
        {hasDetails ? (
          <div className="space-y-3">
            {details.map((d) => (
              <div key={d.condition}>
                <div className="mb-1 flex items-center justify-between">
                  <span className="text-sm font-medium">
                    {getKoreanLabel(d.condition)}
                  </span>
                  <ConditionBadge condition={d.condition} severity={d.severity} showSeverity />
                </div>
                <SeverityBar severity={d.severity} />
              </div>
            ))}
          </div>
        ) : (
          <div className="space-y-2">
            <div className="flex flex-wrap gap-1.5">
              {(vlmInput?.conditions ?? analysis.conditions_en).map((c) => (
                <ConditionBadge
                  key={c}
                  condition={getKoreanLabel(c)}
                  severity={analysis.severity as "Mild" | "Moderate" | "Severe"}
                />
              ))}
            </div>
            <SeverityBar
              severity={analysis.severity as "Mild" | "Moderate" | "Severe"}
            />
          </div>
        )}

        {analysis.recommended_ingredients_en.length > 0 && (
          <>
            <Separator />
            <div>
              <p className="mb-2 text-sm font-medium">추천 성분</p>
              <TooltipProvider delay={150}>
                <div className="flex flex-wrap gap-1.5">
                  {analysis.recommended_ingredients_en.map((ing) => {
                    const label = getIngredientKorean(ing)
                    const eff =
                      analysis.ingredient_efficacy?.[ing] ??
                      getIngredientEfficacy(label)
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
                      <Tooltip key={ing}>
                        <TooltipTrigger render={badge} />
                        <TooltipContent side="top" className="max-w-xs leading-relaxed">
                          {eff}
                        </TooltipContent>
                      </Tooltip>
                    ) : (
                      <span key={ing}>{badge}</span>
                    )
                  })}
                </div>
              </TooltipProvider>
            </div>
          </>
        )}
      </CardContent>
    </Card>
  )
}
