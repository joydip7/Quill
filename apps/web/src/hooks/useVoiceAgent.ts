import { useEffect, useState } from "react"
import { VOICE_OFF, VoiceSession } from "@/lib/voiceSession"

export function useVoiceAgent(
  respond: (text: string) => Promise<string>,
  useDeepgram: boolean,
  dictating: boolean
) {
  const [state, setState] = useState(VOICE_OFF)
  const [session] = useState(() => new VoiceSession(setState))

  useEffect(() => {
    session.configure(respond, useDeepgram, dictating)
  }, [session, respond, useDeepgram, dictating])

  useEffect(() => () => session.stop(), [session])

  return { ...state, session }
}
