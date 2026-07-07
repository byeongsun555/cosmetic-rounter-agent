import { useState } from "react"
import { Card, CardContent } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible"
import { ChevronDown, AlertTriangle, Sparkles, CheckCircle, XCircle, Package, ShieldAlert } from "lucide-react"
import { cn } from "@/lib/utils"
import type { ProductAnalysis, MatchedIngredient } from "@/api/types"

interface ProductAnalysisPanelProps {
  analysis: ProductAnalysis
}

function IngredientItem({ ing }: { ing: MatchedIngredient }) {
  const [open, setOpen] = useState(false)

  if (!ing.matched) {
    return (
      <div className="flex items-center gap-2 px-3 py-1.5 text-sm text-muted-foreground">
        <XCircle className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50" />
        <span>{ing.name}</span>
        <span className="text-xs">(DB 미등록)</span>
      </div>
    )
  }

  return (
    <Collapsible open={open} onOpenChange={setOpen}>
      <CollapsibleTrigger
        render={
          <button className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm hover:bg-muted/50" />
        }
      >
        <CheckCircle className="h-3.5 w-3.5 shrink-0 text-green-500" />
        <span className="flex-1 font-medium">{ing.name}</span>
        {ing.effects && ing.effects.length > 0 && (
          <Badge variant="secondary" className="text-[10px]">
            {ing.effects[0]}
            {ing.effects.length > 1 && ` +${ing.effects.length - 1}`}
          </Badge>
        )}
        <ChevronDown
          className={cn(
            "h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform",
            open && "rotate-180"
          )}
        />
      </CollapsibleTrigger>
      <CollapsibleContent>
        <div className="space-y-2 px-3 pb-2 pl-8">
          {ing.effects && ing.effects.length > 0 && (
            <div>
              <p className="mb-1 text-[10px] font-medium text-muted-foreground">효능</p>
              <div className="flex flex-wrap gap-1">
                {ing.effects.map((e, i) => (
                  <Badge key={i} variant="secondary" className="text-[10px]">
                    {e}
                  </Badge>
                ))}
              </div>
            </div>
          )}
          {ing.side_effects && ing.side_effects.length > 0 && (
            <div>
              <p className="mb-1 text-[10px] font-medium text-muted-foreground">주의사항</p>
              <div className="flex flex-wrap gap-1">
                {ing.side_effects.map((s, i) => (
                  <Badge key={i} variant="outline" className="border-yellow-300 text-[10px] text-yellow-700">
                    {s}
                  </Badge>
                ))}
              </div>
            </div>
          )}
          {ing.usage_tips && ing.usage_tips.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Tip: {ing.usage_tips[0]}
            </p>
          )}
        </div>
      </CollapsibleContent>
    </Collapsible>
  )
}

export function ProductAnalysisPanel({ analysis }: ProductAnalysisPanelProps) {
  const matchedCount = analysis.matched_ingredients.filter((i) => i.matched).length
  const totalCount = analysis.matched_ingredients.length
  const { warnings, synergies } = analysis.combinations

  return (
    <div className="mt-3 space-y-3">
      <div className="flex items-center gap-2">
        <p className="text-sm font-semibold">&#x1F9EA; 성분 분석 결과</p>
        <Badge variant="secondary" className="text-xs">
          {matchedCount}/{totalCount} 매칭
        </Badge>
      </div>

      {/* 매칭된 성분 목록 */}
      <Card>
        <CardContent className="divide-y p-0">
          {analysis.matched_ingredients.map((ing, i) => (
            <IngredientItem key={i} ing={ing} />
          ))}
        </CardContent>
      </Card>

      {/* 성분 충돌 경고 */}
      {warnings.length > 0 && (
        <Card className="border-yellow-200 bg-yellow-50">
          <CardContent className="space-y-2 p-3">
            <div className="flex items-center gap-1.5">
              <AlertTriangle className="h-4 w-4 text-yellow-600" />
              <p className="text-xs font-semibold text-yellow-700">
                성분 충돌 주의 ({warnings.length}건)
              </p>
            </div>
            {warnings.map((w, i) => (
              <div key={i} className="text-xs text-yellow-700">
                <span className="font-medium">
                  {w.ingredient_a} + {w.ingredient_b}
                </span>
                : {w.reason}
                {w.tip && (
                  <p className="mt-0.5 text-yellow-600">Tip: {w.tip}</p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* 성분 시너지 */}
      {synergies.length > 0 && (
        <Card className="border-green-200 bg-green-50">
          <CardContent className="space-y-2 p-3">
            <div className="flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-green-600" />
              <p className="text-xs font-semibold text-green-700">
                성분 시너지 ({synergies.length}건)
              </p>
            </div>
            {synergies.map((s, i) => (
              <div key={i} className="text-xs text-green-700">
                <span className="font-medium">
                  {s.ingredient_a} + {s.ingredient_b}
                </span>
                : {s.reason}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* 유사 제품 */}
      {analysis.similar_products && analysis.similar_products.length > 0 && (
        <Card>
          <CardContent className="space-y-2 p-3">
            <div className="flex items-center gap-1.5">
              <Package className="h-4 w-4 text-blue-500" />
              <p className="text-xs font-semibold">
                유사 제품 ({analysis.similar_products.length}건)
              </p>
            </div>
            {analysis.similar_products.map((sp, i) => (
              <div key={i} className="space-y-1 text-xs">
                <p className="font-medium">
                  {sp.product_name}
                  {sp.brand && <span className="ml-1 text-muted-foreground">({sp.brand})</span>}
                </p>
                <div className="flex flex-wrap gap-1">
                  {sp.shared_ingredients.slice(0, 4).map((ing, j) => (
                    <Badge key={j} variant="secondary" className="text-[10px]">
                      {ing}
                    </Badge>
                  ))}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* 추천 제품과의 충돌 */}
      {analysis.cross_product_conflicts?.conflicts &&
        analysis.cross_product_conflicts.conflicts.length > 0 && (
        <Card className="border-red-200 bg-red-50">
          <CardContent className="space-y-2 p-3">
            <div className="flex items-center gap-1.5">
              <ShieldAlert className="h-4 w-4 text-red-600" />
              <p className="text-xs font-semibold text-red-700">
                추천 제품과 성분 충돌 ({analysis.cross_product_conflicts.conflicts.length}건)
              </p>
            </div>
            {analysis.cross_product_conflicts.conflicts.map((c, i) => (
              <div key={i} className="text-xs text-red-700">
                <span className="font-medium">
                  {c.analyzed_ingredient} + {c.recommended_ingredient}
                </span>
                <span className="ml-1 text-red-500">({c.recommended_product})</span>
                : {c.reason}
                {c.tip && (
                  <p className="mt-0.5 text-red-600">Tip: {c.tip}</p>
                )}
              </div>
            ))}
          </CardContent>
        </Card>
      )}

      {/* 추천 제품과의 시너지 */}
      {analysis.cross_product_conflicts?.synergies &&
        analysis.cross_product_conflicts.synergies.length > 0 && (
        <Card className="border-emerald-200 bg-emerald-50">
          <CardContent className="space-y-2 p-3">
            <div className="flex items-center gap-1.5">
              <Sparkles className="h-4 w-4 text-emerald-600" />
              <p className="text-xs font-semibold text-emerald-700">
                추천 제품과 시너지 ({analysis.cross_product_conflicts.synergies.length}건)
              </p>
            </div>
            {analysis.cross_product_conflicts.synergies.map((s, i) => (
              <div key={i} className="text-xs text-emerald-700">
                <span className="font-medium">
                  {s.analyzed_ingredient} + {s.recommended_ingredient}
                </span>
                <span className="ml-1 text-emerald-500">({s.recommended_product})</span>
                : {s.reason}
              </div>
            ))}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
