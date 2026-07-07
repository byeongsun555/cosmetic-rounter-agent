import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

interface UserCodeDialogProps {
  onSubmit: (code: string) => void
}

/**
 * 사용자 코드 입력 화면.
 * 코드를 입력하면 해당 코드의 대화가 서버에서 복원되어, 어느 기기에서든
 * 같은 코드로 이어서 사용할 수 있다. (비밀번호 없는 간단 식별)
 */
export function UserCodeDialog({ onSubmit }: UserCodeDialogProps) {
  const [code, setCode] = useState("")
  const [error, setError] = useState("")

  function handleSubmit() {
    const c = code.trim()
    if (c.length < 2) {
      setError("2자 이상 입력해주세요.")
      return
    }
    if (!/^[\w가-힣.\-]{2,50}$/.test(c)) {
      setError("한글·영문·숫자만 사용할 수 있습니다 (2~50자).")
      return
    }
    onSubmit(c)
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-background/80 backdrop-blur-sm">
      <Card className="mx-4 w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-lg">👋 사용자 코드를 입력해주세요</CardTitle>
          <p className="text-sm text-muted-foreground">
            나만의 코드(예: 이름, 닉네임)를 입력하면 어느 기기에서든
            같은 코드로 대화 기록을 이어서 볼 수 있어요. 비밀번호는 필요 없습니다.
          </p>
        </CardHeader>
        <CardContent className="space-y-3">
          <input
            type="text"
            autoFocus
            value={code}
            onChange={(e) => {
              setCode(e.target.value)
              setError("")
            }}
            onKeyDown={(e) => e.key === "Enter" && handleSubmit()}
            placeholder="예: hong_gildong"
            className="w-full rounded-lg border bg-background px-4 py-2.5 text-sm outline-none focus:ring-1 focus:ring-ring"
          />
          {error && <p className="text-xs text-red-600">{error}</p>}
          <Button onClick={handleSubmit} className="w-full">
            시작하기
          </Button>
          <p className="text-center text-xs text-muted-foreground">
            ⚠️ 코드를 잊으면 해당 대화를 불러올 수 없으니 기억해주세요.
          </p>
        </CardContent>
      </Card>
    </div>
  )
}
