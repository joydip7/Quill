"use client"
import { Stamp } from "lucide-react"
import { useRouter } from "next/navigation"
import { useContext } from "react"
import { ConversationContext } from "./ConversationProvider"

/** Starts going through the inbox by voice, from any page. */
const ClearButton = ({ className }: { className: string }) => {
  const conversation = useContext(ConversationContext)
  const router = useRouter()
  if (!conversation) return null
  return (
    <button
      onClick={() => {
        router.push("/talk")
        conversation.clearInbox()
      }}
      disabled={conversation.busy}
      className={className}
    >
      <Stamp size={18} aria-hidden />
      Clear my inbox
    </button>
  )
}

export default ClearButton
