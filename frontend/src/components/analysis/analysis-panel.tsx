import { ScrollArea } from "@/components/ui/scroll-area"
import { SkinScoreCard } from "./skin-score-card"
import type { SkinAnalysis, VlmInput } from "@/api/types"

interface AnalysisPanelProps {
  analysis: SkinAnalysis | null
  vlmInput?: VlmInput | null
}

export function AnalysisPanel({ analysis, vlmInput }: AnalysisPanelProps) {
  if (!analysis) return null

  // 너비는 부모 ResizablePanel이 제어 — 여기서는 내용만 채운다
  return (
    <aside className="h-full border-l bg-background">
      <ScrollArea className="h-full p-4">
        <SkinScoreCard analysis={analysis} vlmInput={vlmInput} />
      </ScrollArea>
    </aside>
  )
}
