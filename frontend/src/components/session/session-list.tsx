import { SessionItem } from "./session-item"
import type { SessionRecord } from "@/api/types"

interface SessionListProps {
  sessions: SessionRecord[]
  currentSessionId: string
  onSelect: (id: string) => void
  onDelete: (id: string) => void
}

export function SessionList({
  sessions,
  currentSessionId,
  onSelect,
  onDelete,
}: SessionListProps) {
  if (sessions.length === 0) {
    return (
      <div className="p-4 text-center text-sm text-muted-foreground">
        대화 기록이 없습니다
      </div>
    )
  }

  return (
    <div className="space-y-1 p-2">
      {sessions.map((s) => (
        <SessionItem
          key={s.session_id}
          session={s}
          isActive={s.session_id === currentSessionId}
          onSelect={() => onSelect(s.session_id)}
          onDelete={() => onDelete(s.session_id)}
        />
      ))}
    </div>
  )
}
