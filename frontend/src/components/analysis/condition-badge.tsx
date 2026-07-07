import { Badge } from "@/components/ui/badge"
import { cn } from "@/lib/utils"

const SEVERITY_VARIANT = {
  Mild: "border-green-300 bg-green-50 text-green-700",
  Moderate: "border-yellow-300 bg-yellow-50 text-yellow-700",
  Severe: "border-red-300 bg-red-50 text-red-700",
} as const

const SEVERITY_LABEL: Record<string, string> = {
  Mild: "경미",
  Moderate: "보통",
  Severe: "심각",
}

interface ConditionBadgeProps {
  condition: string
  severity: "Mild" | "Moderate" | "Severe"
  showSeverity?: boolean
}

export function ConditionBadge({ condition, severity, showSeverity }: ConditionBadgeProps) {
  const label = showSeverity
    ? `${condition} (${SEVERITY_LABEL[severity] || severity})`
    : condition

  return (
    <Badge
      variant="outline"
      className={cn("text-xs", SEVERITY_VARIANT[severity] || SEVERITY_VARIANT.Moderate)}
    >
      {label}
    </Badge>
  )
}
