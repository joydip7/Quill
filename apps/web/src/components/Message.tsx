import ReactMarkdown from "react-markdown"
import type { ChatMessage } from "@/types/chat"

type MessageProps = Pick<ChatMessage, "role" | "text"> & { latest: boolean }

const Message = ({ role, text, latest }: MessageProps) =>
  role === "user" ? (
    <p className="max-w-[85%] self-end rounded-3xl rounded-br-lg bg-seal px-5 py-3 wrap-anywhere animate-rise">
      {text}
    </p>
  ) : (
    <div
      className={`max-w-[95%] self-start text-lg leading-relaxed wrap-anywhere md:text-xl md:leading-relaxed ${latest ? "spoken animate-reveal" : "text-soft"}`}
    >
      <ReactMarkdown
        components={{
          p: ({ children }) => <p className="mb-2 last:mb-0">{children}</p>,
          ul: ({ children }) => <ul className="mb-2 list-disc space-y-1 pl-5">{children}</ul>,
          ol: ({ children }) => <ol className="mb-2 list-decimal space-y-1 pl-5">{children}</ol>,
        }}
      >
        {text}
      </ReactMarkdown>
    </div>
  )

export default Message
