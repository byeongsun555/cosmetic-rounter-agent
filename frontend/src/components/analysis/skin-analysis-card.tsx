import { Card, CardContent } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import {
  Tooltip,
  TooltipTrigger,
  TooltipContent,
  TooltipProvider,
} from "@/components/ui/tooltip"
import { SeverityBar } from "./severity-bar"
import { getIngredientEfficacy } from "@/lib/ingredient-efficacy"
import type { SkinAnalysis, VlmInput } from "@/api/types"

// 표준 카테고리별 이모지 (백엔드 supervisor._COND_EMOJI와 동일)
const COND_EMOJI: Record<string, string> = {
  주름: "👵", 색소침착: "✨", 잡티: "✨", 모공: "🔍",
  건조: "💧", 홍조: "🌹", 여드름: "🔴", 탄력저하: "🎈",
  각질: "🌫️", 칙칙함: "🌥️", 민감성: "⚠️", 피지과다: "💦",
}

const SEV_EMOJI: Record<string, string> = {
  Mild: "🟡", Moderate: "🟠", Severe: "🔴",
}
const SEV_LABEL: Record<string, string> = {
  Mild: "경미", Moderate: "중간", Severe: "심각",
}

interface SkinAnalysisCardProps {
  analysis: SkinAnalysis
  vlmInput?: VlmInput | null
}

/**
 * 채팅 버블 안에서 피부 분석 결과를 구조화된 카드로 표시.
 * 마크다운 표 대신 진행바·배지·설명으로 렌더링 → 한글/이모지 깨짐 없음.
 */
export function SkinAnalysisCard({ analysis, vlmInput }: SkinAnalysisCardProps) {
  const details = analysis.condition_details ?? []
  const skinType = vlmInput?.skin_type || "미확인"
  const severity = (analysis.severity as "Mild" | "Moderate" | "Severe") || "Moderate"
  const ings = analysis.recommended_ingredients_en ?? []
  const efficacy = analysis.ingredient_efficacy ?? {}

  return (
    <Card className="border-primary/20 bg-card">
      <CardContent className="space-y-4 p-4">
        {/* 헤더 */}
        <div className="space-y-1.5">
          <h3 className="flex items-center gap-1.5 text-base font-semibold">
            🔬 피부 분석 결과
          </h3>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-muted-foreground">
            <span>
              피부 타입{" "}
              <span className="font-semibold text-foreground">{skinType}</span>
            </span>
            <span>
              전반적 심각도{" "}
              <span className="font-semibold text-foreground">
                {SEV_EMOJI[severity]} {SEV_LABEL[severity]}
              </span>
            </span>
          </div>
        </div>

        {/* 항목별 진단 */}
        {details.length > 0 && (
          <div className="grid gap-2.5 sm:grid-cols-2">
            {details.map((d) => (
              <div
                key={d.condition}
                className="rounded-xl border bg-muted/30 p-3"
              >
                <div className="mb-2 flex items-center justify-between gap-2">
                  <span className="flex items-center gap-1.5 whitespace-nowrap text-sm font-semibold">
                    <span>{COND_EMOJI[d.condition] || "•"}</span>
                    {d.condition}
                  </span>
                  <div className="w-24 shrink-0">
                    <SeverityBar severity={d.severity} />
                  </div>
                </div>
                {d.description && (
                  <p className="text-xs leading-relaxed text-muted-foreground">
                    {d.description}
                  </p>
                )}
              </div>
            ))}
          </div>
        )}

        {/* 추천 성분 */}
        {ings.length > 0 && (
          <div className="rounded-xl border border-dashed bg-background/50 p-3">
            <p className="mb-2 flex items-center gap-1.5 text-sm font-medium">
              💊 추천 관리 성분
              <span className="text-xs font-normal text-muted-foreground">
                (성분에 마우스를 올리면 효능이 표시됩니다)
              </span>
            </p>
            <TooltipProvider delay={150}>
              <div className="flex flex-wrap gap-1.5">
                {ings.map((ing) => {
                  const eff = getIngredientEfficacy(ing, efficacy)
                  const badge = (
                    <Badge
                      variant="secondary"
                      className={
                        eff
                          ? "cursor-help border-b border-dashed border-muted-foreground/40 text-xs"
                          : "text-xs"
                      }
                    >
                      {ing}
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
            <p className="mt-2 text-xs text-muted-foreground">
              충분한 수분 공급과 자외선 차단을 함께 병행하시면 좋습니다.
            </p>
          </div>
        )}

        {severity === "Severe" && (
          <p className="rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
            🏥 심각 단계로 측정되었습니다. 정확한 진단과 치료를 위해 피부과 전문의 상담을 권장합니다.
          </p>
        )}

        <p className="border-t pt-2 text-xs text-muted-foreground">
          ⚠️ 본 분석은 AI 기반 참고 자료로, 개인 컨디션에 따라 차이가 있을 수 있습니다.
        </p>
      </CardContent>
    </Card>
  )
}
