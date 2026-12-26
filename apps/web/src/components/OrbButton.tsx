"use client"
import Orb from "./Orb"
import { useConversation } from "./ConversationProvider"
import type { VoicePhase } from "@/lib/voiceSession"

/** What pressing the orb, or the button under it, does right now. */
export const ACTION: Record<VoicePhase, string> = {
  off: "Start talking",
  paused: "Carry on",
  speaking: "Interrupt",
  starting: "Pause",
  listening: "Pause",
  thinking: "Pause",
}

export const PHASE_TEXT: Record<VoicePhase, string> = {
  off: "",
  starting: "Getting ready",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  paused: "Paused. The microphone is off.",
}

const OrbButton = ({ className }: { className: string }) => {
  const { voice, talk } = useConversation()
  return (
    <button
      onClick={talk}
      tabIndex={-1} // the button with words does the same
      aria-hidden
      className={`shrink-0 cursor-pointer rounded-full transition-transform duration-300 ease-spring hover:scale-[1.03] active:scale-95 ${className}`}
    >
      <Orb phase={voice.phase} stream={voice.stream} className="size-full" />
    </button>
  )
}

export default OrbButton
