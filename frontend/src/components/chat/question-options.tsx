import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"
import type { QuestionOption } from "@/api/types"

interface QuestionOptionsProps {
  options: QuestionOption[]
  onSelect: (values: string[]) => void
  disabled?: boolean
  multiSelect?: boolean
}

/**
 * 선택지 버튼 컴포넌트 (상담 질문 응답용)
 *
 * 사용 예:
 * - 단일 선택: "어떤 제품을 찾고 계신가요?" → 🧴 크림 | 💧 세럼 | ⚡ 앰플
 * - 복수 선택: "어떤 피부 고민이 있으신가요?" → 📏 주름 | 💧 보습 | ... (여러 개 선택 가능)
 */
export function QuestionOptions({
  options,
  onSelect,
  disabled = false,
  multiSelect = false,
}: QuestionOptionsProps) {
  const [selectedValues, setSelectedValues] = useState<string[]>([])

  function handleClick(value: string) {
    if (multiSelect) {
      // 복수 선택 모드: 토글
      const newSelection = selectedValues.includes(value)
        ? selectedValues.filter((v) => v !== value)
        : [...selectedValues, value]
      setSelectedValues(newSelection)
    } else {
      // 단일 선택 모드: 즉시 전송
      onSelect([value])
    }
  }

  function handleConfirm() {
    if (selectedValues.length > 0) {
      onSelect(selectedValues)
      setSelectedValues([])
    }
  }

  // 옵션이 7개 이하면 Button, 8개 이상이면 Badge로 표시 (공간 절약)
  const useCompactMode = options.length > 7

  return (
    <div className="flex flex-col gap-3 py-2">
      <div className={cn(
        "flex flex-wrap gap-2",
        !useCompactMode && "grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4"
      )}>
        {options.map((option) => {
          const isSelected = selectedValues.includes(option.value)

          if (useCompactMode) {
            // Badge 스타일 (피부 고민 등 많은 선택지)
            return (
              <Badge
                key={option.value}
                variant="outline"
                className={cn(
                  "cursor-pointer px-3 py-2 text-sm transition-all",
                  isSelected
                    ? "border-blue-500 bg-blue-50 text-blue-700 ring-1 ring-blue-500"
                    : "opacity-70 hover:opacity-100",
                  disabled && "pointer-events-none opacity-40"
                )}
                onClick={() => handleClick(option.value)}
              >
                {option.icon && <span className="mr-1">{option.icon}</span>}
                {option.label}
              </Badge>
            )
          } else {
            // Button 스타일 (제품 카테고리, 피부 타입 등)
            return (
              <Button
                key={option.value}
                variant="outline"
                className={cn(
                  "flex h-auto flex-col gap-1 py-3",
                  isSelected && "border-blue-500 bg-blue-50 ring-1 ring-blue-500"
                )}
                onClick={() => handleClick(option.value)}
                disabled={disabled}
              >
                {option.icon && <span className="text-lg">{option.icon}</span>}
                <span className="text-sm font-medium">{option.label}</span>
              </Button>
            )
          }
        })}
      </div>

      {/* 복수 선택 모드: 확인 버튼 표시 */}
      {multiSelect && selectedValues.length > 0 && (
        <Button
          onClick={handleConfirm}
          disabled={disabled}
          className="mt-2 w-full"
          size="sm"
        >
          선택 완료 ({selectedValues.length}개)
        </Button>
      )}
    </div>
  )
}
