import { cn } from "@/lib/utils"

const SEVERITY_CONFIG = {
  Mild: { width: "w-1/3", color: "bg-green-500", label: "경미", percent: 33 },
  Moderate: { width: "w-2/3", color: "bg-yellow-500", label: "보통", percent: 66 },
  Severe: { width: "w-full", color: "bg-red-500", label: "심각", percent: 100 },
} as const

interface SeverityBarProps {
  severity: "Mild" | "Moderate" | "Severe"
}

export function SeverityBar({ severity }: SeverityBarProps) {
  const config = SEVERITY_CONFIG[severity] || SEVERITY_CONFIG.Moderate

  return (
    <div className="flex items-center gap-2">
      <div className="h-2 flex-1 overflow-hidden rounded-full bg-muted">
        <div
          className={cn("h-full rounded-full transition-all", config.color, config.width)}
        />
      </div>
      <span className="min-w-[2rem] text-xs text-muted-foreground">
        {config.label}
      </span>
    </div>
  )
}
