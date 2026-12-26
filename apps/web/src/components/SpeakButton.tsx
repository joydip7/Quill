"use client"
import { Square, Volume2 } from "lucide-react"
import { useContext, useEffect, useState } from "react"
import { ConversationContext } from "./ConversationProvider"
import { SECONDARY } from "./ui"
import { speak, stopSpeaking } from "@/lib/tts"

const SpeakButton = ({ text }: { text: string }) => {
  const [speaking, setSpeaking] = useState(false)
  const voice = useContext(ConversationContext)?.voice

  useEffect(() => {
    if (speaking) return stopSpeaking
  }, [speaking])

  const toggle = async () => {
    if (speaking) return stopSpeaking()
    if (voice && voice.phase !== "off") voice.session.stop() // or Quill would answer itself
    setSpeaking(true)
    await speak(text)
    setSpeaking(false)
  }

  const Icon = speaking ? Square : Volume2
  return (
    <button onClick={() => void toggle()} className={SECONDARY}>
      <Icon size={18} aria-hidden />
      {speaking ? "Stop" : "Listen"}
    </button>
  )
}

export default SpeakButton
