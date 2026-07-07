import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

const SKIN_TYPES = [
  { value: "건성", icon: "🏜️", description: "당김, 각질" },
  { value: "지성", icon: "💧", description: "번들거림, 유분" },
  { value: "복합성", icon: "🔄", description: "T존 지성, 볼 건성" },
  { value: "중성", icon: "✨", description: "균형 잡힌 피부" },
]

const SENSITIVITY_LEVELS = [
  { value: "낮음", label: "낮음", color: "border-green-300 bg-green-50 text-green-700" },
  { value: "보통", label: "보통", color: "border-yellow-300 bg-yellow-50 text-yellow-700" },
  { value: "높음", label: "높음", color: "border-red-300 bg-red-50 text-red-700" },
]

const CONCERNS = [
  { value: "여드름", icon: "🔴" },
  { value: "주름", icon: "〰️" },
  { value: "모공", icon: "⭕" },
  { value: "색소침착", icon: "🟤" },
  { value: "건조", icon: "🏜️" },
  { value: "홍조", icon: "🩷" },
  { value: "탄력저하", icon: "📉" },
  { value: "칙칙함", icon: "😶‍🌫️" },
  { value: "각질", icon: "🧊" },
  { value: "블랙헤드", icon: "⚫" },
]

interface ConsultationSurveyProps {
  onSubmit: (text: string) => void
  disabled?: boolean
}

export function ConsultationSurvey({ onSubmit, disabled }: ConsultationSurveyProps) {
  const [skinType, setSkinType] = useState<string>("")
  const [sensitivity, setSensitivity] = useState<string>("")
  const [selectedConcerns, setSelectedConcerns] = useState<string[]>([])

  function toggleConcern(concern: string) {
    setSelectedConcerns((prev) =>
      prev.includes(concern)
        ? prev.filter((c) => c !== concern)
        : [...prev, concern]
    )
  }

  function handleSubmit() {
    const parts: string[] = []

    if (skinType) parts.push(`피부 타입: ${skinType}`)
    if (sensitivity) parts.push(`민감도: ${sensitivity}`)
    if (selectedConcerns.length > 0) parts.push(`주요 고민: ${selectedConcerns.join(", ")}`)

    if (parts.length === 0) {
      onSubmit("피부 고민 상담해주세요")
      return
    }

    onSubmit(`[피부 정보] ${parts.join(", ")}`)
  }

  const hasSelection = skinType || sensitivity || selectedConcerns.length > 0

  return (
    <Card className="mx-auto max-w-2xl border-blue-200 bg-blue-50/30">
      <CardHeader className="pb-3">
        <CardTitle className="text-base">&#x1F4CB; 피부 정보 설문</CardTitle>
        <p className="text-sm text-muted-foreground">
          아래 정보를 선택하시면 더 정확한 맞춤 상담이 가능합니다.
          건너뛰셔도 대화로 상담을 진행할 수 있어요.
        </p>
      </CardHeader>
      <CardContent className="space-y-5">
        {/* 피부 타입 */}
        <div>
          <p className="mb-2 text-sm font-medium">피부 타입</p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {SKIN_TYPES.map((type) => (
              <Button
                key={type.value}
                variant="outline"
                className={cn(
                  "flex h-auto flex-col gap-1 py-3",
                  skinType === type.value && "border-blue-500 bg-blue-50 ring-1 ring-blue-500"
                )}
                onClick={() => setSkinType(skinType === type.value ? "" : type.value)}
                disabled={disabled}
              >
                <span className="text-lg">{type.icon}</span>
                <span className="text-xs font-medium">{type.value}</span>
                <span className="text-[10px] text-muted-foreground">{type.description}</span>
              </Button>
            ))}
          </div>
        </div>

        {/* 민감도 */}
        <div>
          <p className="mb-2 text-sm font-medium">민감도</p>
          <div className="flex gap-2">
            {SENSITIVITY_LEVELS.map((level) => (
              <Badge
                key={level.value}
                variant="outline"
                className={cn(
                  "cursor-pointer px-4 py-2 text-sm transition-all",
                  level.color,
                  sensitivity === level.value
                    ? "ring-2 ring-offset-1 ring-blue-500"
                    : "opacity-60 hover:opacity-100",
                  disabled && "pointer-events-none"
                )}
                onClick={() => setSensitivity(sensitivity === level.value ? "" : level.value)}
              >
                {level.label}
              </Badge>
            ))}
          </div>
        </div>

        {/* 피부 고민 */}
        <div>
          <p className="mb-2 text-sm font-medium">
            피부 고민 <span className="font-normal text-muted-foreground">(복수 선택 가능)</span>
          </p>
          <div className="flex flex-wrap gap-2">
            {CONCERNS.map((concern) => (
              <Badge
                key={concern.value}
                variant="outline"
                className={cn(
                  "cursor-pointer px-3 py-1.5 text-sm transition-all",
                  selectedConcerns.includes(concern.value)
                    ? "border-blue-500 bg-blue-50 text-blue-700 ring-1 ring-blue-500"
                    : "opacity-60 hover:opacity-100",
                  disabled && "pointer-events-none"
                )}
                onClick={() => toggleConcern(concern.value)}
              >
                {concern.icon} {concern.value}
              </Badge>
            ))}
          </div>
        </div>

        {/* 제출 버튼 */}
        <div className="flex gap-2 pt-1">
          <Button onClick={handleSubmit} disabled={disabled} className="flex-1">
            {hasSelection ? "선택 완료 — 상담 시작" : "건너뛰기 — 대화로 상담"}
          </Button>
        </div>
      </CardContent>
    </Card>
  )
}
