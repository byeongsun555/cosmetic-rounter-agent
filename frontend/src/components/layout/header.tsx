import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet"
import { Sidebar } from "./sidebar"
import { Menu } from "lucide-react"
import type { SessionRecord } from "@/api/types"

interface HeaderProps {
  sessions: SessionRecord[]
  currentSessionId: string
  onSelectSession: (id: string) => void
  onNewSession: () => void
  onDeleteSession: (id: string) => void
}

export function Header({
  sessions,
  currentSessionId,
  onSelectSession,
  onNewSession,
  onDeleteSession,
}: HeaderProps) {
  return (
    <header className="flex items-center gap-3 border-b px-4 py-3">
      <Sheet>
        <SheetTrigger
          render={
            <Button variant="ghost" size="icon" className="md:hidden">
              <Menu className="h-5 w-5" />
            </Button>
          }
        />
        <SheetContent side="left" className="w-72 p-0">
          <Sidebar
            sessions={sessions}
            currentSessionId={currentSessionId}
            onSelectSession={onSelectSession}
            onNewSession={onNewSession}
            onDeleteSession={onDeleteSession}
          />
        </SheetContent>
      </Sheet>

      <h1 className="mr-auto text-lg font-bold">AI 피부 분석 & 화장품 추천</h1>
    </header>
  )
}
