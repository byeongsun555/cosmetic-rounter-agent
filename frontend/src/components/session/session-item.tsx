import { Button } from "@/components/ui/button"
import { cn } from "@/lib/utils"
import { Trash2, MessageSquare } from "lucide-react"
import type { SessionRecord } from "@/api/types"

interface SessionItemProps {
  session: SessionRecord
  isActive: boolean
  onSelect: () => void
  onDelete: () => void
}

export function SessionItem({ session, isActive, onSelect, onDelete }: SessionItemProps) {
  const msgCount = session.messages.length
  const date = new Date(session.updated_at)
  const dateStr = date.toLocaleDateString("ko-KR", {
    month: "short",
    day: "numeric",
  })

  return (
    <button
      onClick={onSelect}
      className={cn(
        "group flex w-full items-start gap-3 rounded-lg px-3 py-2.5 text-left transition-colors hover:bg-accent",
        isActive && "bg-accent"
      )}
    >
      <MessageSquare className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" />
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{session.title}</p>
        <p className="text-xs text-muted-foreground">
          {dateStr} &middot; {msgCount}개 메시지
        </p>
      </div>
      <Button
        variant="ghost"
        size="icon"
        className="h-6 w-6 shrink-0 opacity-0 group-hover:opacity-100"
        onClick={(e) => {
          e.stopPropagation()
          onDelete()
        }}
      >
        <Trash2 className="h-3.5 w-3.5 text-muted-foreground" />
      </Button>
    </button>
  )
}
