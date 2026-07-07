import { Button } from "@/components/ui/button"

const CATEGORIES = [
  { label: "세럼", icon: "💧", description: "집중 케어" },
  { label: "크림", icon: "🧴", description: "보습/영양" },
  { label: "앰플", icon: "💉", description: "고농축 케어" },
  { label: "토너", icon: "🫧", description: "기초 정돈" },
  { label: "마스크/팩", icon: "🎭", description: "스페셜 케어" },
  { label: "클렌징", icon: "🧼", description: "세정" },
]

interface CategorySelectorProps {
  onSelect: (category: string) => void
  disabled?: boolean
}

export function CategorySelector({ onSelect, disabled }: CategorySelectorProps) {
  return (
    <div className="mx-auto max-w-3xl py-2">
      <div className="rounded-2xl border bg-background p-4">
        <p className="mb-3 text-sm font-medium text-muted-foreground">
          어떤 종류의 제품을 추천받으시겠어요?
        </p>
        <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
          {CATEGORIES.map((cat) => (
            <Button
              key={cat.label}
              variant="outline"
              className="flex h-auto flex-col gap-1 py-3"
              onClick={() => onSelect(cat.label)}
              disabled={disabled}
            >
              <span className="text-lg">{cat.icon}</span>
              <span className="text-xs font-medium">{cat.label}</span>
            </Button>
          ))}
        </div>
      </div>
    </div>
  )
}
