import ReactMarkdown from "react-markdown"
import remarkGfm from "remark-gfm"
import { cn } from "@/lib/utils"
import { RecommendationList } from "@/components/recommendations/recommendation-list"
import { ProductAnalysisPanel } from "@/components/analysis/product-analysis-panel"
import { SkinAnalysisCard } from "@/components/analysis/skin-analysis-card"
import { QuestionOptions } from "@/components/chat/question-options"
import type { ChatMessage as ChatMessageType } from "@/api/types"
import { User, Bot } from "lucide-react"

interface ChatMessageProps {
  message: ChatMessageType
  onSend?: (text: string) => void
}

export function ChatMessage({ message, onSend }: ChatMessageProps) {
  const isUser = message.role === "user"
  // 피부 분석 결과는 전용 카드로 렌더링 (마크다운 표 깨짐 방지)
  const hasSkinAnalysis =
    !!message.skin_analysis &&
    (message.skin_analysis.condition_details?.length ?? 0) > 0
  const hasStructuredData =
    hasSkinAnalysis ||
    (message.recommendations && message.recommendations.length > 0) ||
    message.product_analysis ||
    (message.question_options && message.question_options.length > 0)

  // 피부 분석 카드가 렌더링되면 본문의 마크다운 표는 중복이므로 제거
  // (이전 버전 응답이 localStorage에 표 형태로 남아있는 경우 대응)
  const displayContent = hasSkinAnalysis
    ? message.content
        .split("\n")
        .filter((line) => !/^\s*\|.*\|\s*$/.test(line))
        .join("\n")
        .replace(/\n{3,}/g, "\n\n")
        .trim()
    : message.content

  return (
    <div className="space-y-2">
      {/* 텍스트 메시지 버블 */}
      <div className={cn("flex gap-3", isUser && "flex-row-reverse")}>
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-full",
            isUser
              ? "bg-primary text-primary-foreground"
              : "bg-muted text-muted-foreground"
          )}
        >
          {isUser ? <User className="h-4 w-4" /> : <Bot className="h-4 w-4" />}
        </div>

        <div
          className={cn(
            "space-y-2 rounded-2xl px-4 py-3 max-w-[85%]",
            isUser
              ? "bg-primary text-primary-foreground"
              : "bg-muted"
          )}
        >
          {message.image_data_url && (
            <img
              src={message.image_data_url}
              alt="업로드 이미지"
              className="max-h-48 rounded-lg object-cover"
            />
          )}

          <div className={cn("prose prose-sm max-w-none", isUser && "prose-invert")}>
            <ReactMarkdown
              remarkPlugins={[remarkGfm]}
              components={{
                table: (props) => (
                  <div className="my-2 overflow-x-auto">
                    <table
                      className="w-full border-collapse text-xs"
                      {...props}
                    />
                  </div>
                ),
                thead: (props) => <thead className="bg-background/70" {...props} />,
                th: (props) => (
                  <th
                    className="border border-border px-2 py-1.5 text-left font-semibold whitespace-nowrap"
                    {...props}
                  />
                ),
                td: (props) => (
                  <td
                    className="border border-border px-2 py-1.5 align-top leading-relaxed"
                    {...props}
                  />
                ),
              }}
            >
              {displayContent || " "}
            </ReactMarkdown>
          </div>
        </div>
      </div>

      {/* 구조화된 데이터: 버블 바깥에 넓게 표시 */}
      {/* 근거: 추천 카드와 성분 분석은 정보 밀도가 높아 80% 제한 없이 전체 너비 활용 */}
      {hasStructuredData && (
        <div className="ml-11 space-y-3">
          {hasSkinAnalysis && message.skin_analysis && (
            <SkinAnalysisCard
              analysis={message.skin_analysis}
              vlmInput={message.vlm_input}
            />
          )}

          {message.recommendations && message.recommendations.length > 0 && (
            <RecommendationList recommendations={message.recommendations} />
          )}

          {message.product_analysis && (
            <ProductAnalysisPanel analysis={message.product_analysis} />
          )}

          {/* 선택지 버튼 (상담 질문) */}
          {message.question_options && message.question_options.length > 0 && onSend && (
            <QuestionOptions
              options={message.question_options}
              onSelect={(values) => {
                // 선택된 값을 메시지로 전송
                const text = values.join(", ")
                onSend(text)
              }}
              // 피부 고민(8개)만 복수 선택 가능하도록 판단
              multiSelect={message.question_options.length > 7}
            />
          )}
        </div>
      )}
    </div>
  )
}
