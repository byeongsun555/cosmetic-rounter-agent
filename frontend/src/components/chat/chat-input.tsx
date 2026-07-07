import { useState, useRef, type KeyboardEvent } from "react"
import { Button } from "@/components/ui/button"
import { Send, Paperclip, X } from "lucide-react"

// 파일 업로드 제한
const MAX_FILE_SIZE = 10 * 1024 * 1024 // 10MB
const ALLOWED_MIME_TYPES = ["image/jpeg", "image/png", "image/webp"]
const ALLOWED_EXTENSIONS = [".jpg", ".jpeg", ".png", ".webp"]

interface ChatInputProps {
  onSend: (text: string, image?: File) => void
  isLoading: boolean
}

export function ChatInput({ onSend, isLoading }: ChatInputProps) {
  const [text, setText] = useState("")
  const [image, setImage] = useState<File | null>(null)
  const [preview, setPreview] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  function handleSend() {
    const trimmed = text.trim()
    if (!trimmed && !image) return
    onSend(trimmed || "피부 분석해주세요", image ?? undefined)
    setText("")
    setImage(null)
    setPreview(null)
    setError(null)
  }

  function handleKeyDown(e: KeyboardEvent) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  function handleFile(file: File) {
    // 에러 초기화
    setError(null)

    // 1. 파일 크기 검증
    if (file.size > MAX_FILE_SIZE) {
      setError(`파일 크기는 ${MAX_FILE_SIZE / 1024 / 1024}MB 이하여야 합니다.`)
      return
    }

    // 2. MIME type 검증
    if (!ALLOWED_MIME_TYPES.includes(file.type)) {
      setError("JPG, PNG, WebP 파일만 업로드 가능합니다.")
      return
    }

    // 3. 파일 확장자 검증 (추가 보안)
    const ext = file.name.toLowerCase().match(/\.[^.]+$/)?.[0]
    if (!ext || !ALLOWED_EXTENSIONS.includes(ext)) {
      setError("지원하지 않는 파일 형식입니다.")
      return
    }

    // 검증 통과 - 이미지 설정
    setImage(file)
    const reader = new FileReader()
    reader.onload = () => setPreview(reader.result as string)
    reader.onerror = () => setError("이미지 파일을 읽을 수 없습니다.")
    reader.readAsDataURL(file)
  }

  function clearImage() {
    setImage(null)
    setPreview(null)
    setError(null)
    if (fileRef.current) fileRef.current.value = ""
  }

  return (
    <div className="border-t px-4 py-3">
      {error && (
        <div className="mb-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-600">
          {error}
        </div>
      )}
      {preview && (
        <div className="mb-2 flex items-start gap-2">
          <img
            src={preview}
            alt="미리보기"
            className="h-16 w-16 rounded-lg object-cover"
          />
          <Button
            variant="ghost"
            size="icon"
            className="h-6 w-6"
            onClick={clearImage}
          >
            <X className="h-4 w-4" />
          </Button>
        </div>
      )}
      <div className="mx-auto flex max-w-[1600px] items-end gap-2">
        <input
          ref={fileRef}
          type="file"
          accept="image/jpeg,image/png,image/webp"
          className="hidden"
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) handleFile(f)
          }}
        />
        <Button
          variant="ghost"
          size="icon"
          onClick={() => fileRef.current?.click()}
          disabled={isLoading}
        >
          <Paperclip className="h-5 w-5" />
        </Button>
        <textarea
          className="max-h-32 min-h-[40px] flex-1 resize-none rounded-xl border bg-background px-4 py-2.5 text-sm outline-none placeholder:text-muted-foreground focus:ring-1 focus:ring-ring"
          placeholder="피부 고민이나 질문을 입력하세요..."
          rows={1}
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={isLoading}
        />
        <Button
          size="icon"
          onClick={handleSend}
          disabled={isLoading || (!text.trim() && !image)}
        >
          <Send className="h-4 w-4" />
        </Button>
      </div>
    </div>
  )
}
