import { useState, useCallback, useEffect } from "react"
import { MainLayout } from "@/components/layout/main-layout"
import { Sidebar } from "@/components/layout/sidebar"
import { Header } from "@/components/layout/header"
import { ChatContainer } from "@/components/chat/chat-container"
import { AnalysisPanel } from "@/components/analysis/analysis-panel"
import {
  ResizablePanelGroup,
  ResizablePanel,
  ResizableHandle,
} from "@/components/ui/resizable"
import { useChat } from "@/hooks/use-chat"
import {
  getAllSessions,
  createNewSession,
  deleteSession as removeSession,
  hasUserCode,
  setUserCode,
  loadSessionsFromServer,
} from "@/stores/session-store"
import { clearSession as clearBackendSession } from "@/api/client"
import { UserCodeDialog } from "@/components/session/user-code-dialog"
import type { SessionRecord } from "@/api/types"

export function ChatPage() {
  const [needsCode, setNeedsCode] = useState(() => !hasUserCode())
  const [ready, setReady] = useState(false)
  const [sessions, setSessions] = useState<SessionRecord[]>([])
  const [currentSessionId, setCurrentSessionId] = useState<string>("")

  // 코드 확정 후 서버에서 세션 로드 → 초기화
  useEffect(() => {
    if (needsCode) return
    let cancelled = false
    ;(async () => {
      await loadSessionsFromServer()
      if (cancelled) return
      let all = getAllSessions()
      if (all.length === 0) {
        const ns = createNewSession()
        all = getAllSessions()
        setCurrentSessionId(ns.session_id)
      } else {
        setCurrentSessionId(all[0].session_id)
      }
      setSessions(all)
      setReady(true)
    })()
    return () => {
      cancelled = true
    }
  }, [needsCode])

  const handleCodeSubmit = useCallback((code: string) => {
    setUserCode(code)
    setNeedsCode(false)
  }, [])

  const {
    messages,
    isLoading,
    lastAnalysis,
    lastVlmInput,
    consultationActive,
    sendMessage,
  } = useChat(currentSessionId)

  const refreshSessions = useCallback(() => {
    setSessions(getAllSessions())
  }, [])

  useEffect(() => {
    refreshSessions()
  }, [messages, refreshSessions])

  const handleNewSession = useCallback(() => {
    const session = createNewSession()
    setCurrentSessionId(session.session_id)
    refreshSessions()
  }, [refreshSessions])

  const handleSelectSession = useCallback((id: string) => {
    setCurrentSessionId(id)
  }, [])

  const handleDeleteSession = useCallback(
    (id: string) => {
      clearBackendSession(id).catch(() => {})
      removeSession(id)
      const updated = getAllSessions()
      setSessions(updated)
      if (id === currentSessionId) {
        if (updated.length > 0) {
          setCurrentSessionId(updated[0].session_id)
        } else {
          const newSession = createNewSession()
          setSessions(getAllSessions())
          setCurrentSessionId(newSession.session_id)
        }
      }
    },
    [currentSessionId]
  )

  const handleSend = useCallback(
    (text: string, image?: File) => {
      sendMessage(text, { image })
    },
    [sendMessage]
  )

  // 코드 미입력 → 코드 입력 화면
  if (needsCode) {
    return <UserCodeDialog onSubmit={handleCodeSubmit} />
  }
  // 서버에서 세션 로드 중
  if (!ready) {
    return (
      <div className="flex h-screen items-center justify-center text-muted-foreground">
        대화를 불러오는 중...
      </div>
    )
  }

  const sidebarContent = (
    <Sidebar
      sessions={sessions}
      currentSessionId={currentSessionId}
      onSelectSession={handleSelectSession}
      onNewSession={handleNewSession}
      onDeleteSession={handleDeleteSession}
    />
  )

  return (
    <MainLayout sidebar={sidebarContent}>
      <Header
        sessions={sessions}
        currentSessionId={currentSessionId}
        onSelectSession={handleSelectSession}
        onNewSession={handleNewSession}
        onDeleteSession={handleDeleteSession}
      />
      <div className="flex-1 overflow-hidden">
        {lastAnalysis ? (
          // 분석 결과가 있으면 채팅 ↔ 분석 패널을 드래그로 너비 조절
          <ResizablePanelGroup orientation="horizontal">
            <ResizablePanel id="chat" defaultSize="68%" minSize="45%">
              <ChatContainer
                messages={messages}
                isLoading={isLoading}
                consultationActive={consultationActive}
                onSend={handleSend}
              />
            </ResizablePanel>
            <ResizableHandle withHandle className="hidden lg:flex" />
            <ResizablePanel
              id="analysis"
              defaultSize="32%"
              minSize="22%"
              maxSize="45%"
              className="hidden lg:block"
            >
              <AnalysisPanel analysis={lastAnalysis} vlmInput={lastVlmInput} />
            </ResizablePanel>
          </ResizablePanelGroup>
        ) : (
          // 분석 결과 없으면 채팅이 전체 폭 사용
          <ChatContainer
            messages={messages}
            isLoading={isLoading}
            consultationActive={consultationActive}
            onSend={handleSend}
          />
        )}
      </div>
    </MainLayout>
  )
}
