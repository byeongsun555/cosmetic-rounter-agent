import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { Separator } from "@/components/ui/separator"
import { SessionList } from "@/components/session/session-list"
import type { SessionRecord } from "@/api/types"
import { Plus } from "lucide-react"

interface SidebarProps {
  sessions: SessionRecord[]
  currentSessionId: string
  onSelectSession: (id: string) => void
  onNewSession: () => void
  onDeleteSession: (id: string) => void
}

export function Sidebar({
  sessions,
  currentSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
}: SidebarProps) {
  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between p-4">
        <h2 className="text-lg font-semibold">대화 목록</h2>
        <Button size="sm" variant="outline" onClick={onNewSession}>
          <Plus className="mr-1 h-4 w-4" />
          새 대화
        </Button>
      </div>
      <Separator />
      <ScrollArea className="flex-1">
        <SessionList
          sessions={sessions}
          currentSessionId={currentSessionId}
          onSelect={onSelectSession}
          onDelete={onDeleteSession}
        />
      </ScrollArea>
    </div>
  )
}
