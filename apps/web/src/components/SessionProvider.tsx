"use client"
import { useRouter } from "next/navigation"
import { createContext, type ReactNode, useCallback, useContext, useEffect, useState } from "react"
import { SECONDARY } from "./ui"
import { errorText, getStatus, updateAccount } from "@/lib/api"
import type { Status, User } from "@/types/account"

type Session = Omit<Status, "user"> & { user: User; refresh: () => Promise<void> }

const SessionContext = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(SessionContext)
  if (!session) throw new Error("useSession needs a SessionProvider")
  return session
}

/** Loads who is signed in. Without a session, the person goes back to the front page. */
export function SessionProvider({ children }: { children: ReactNode }) {
  const router = useRouter()
  const [status, setStatus] = useState<Status | null>(null)
  const [error, setError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      const next = await getStatus()
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone
      if (next.user && next.user.timezone !== timezone) {
        next.user = await updateAccount({ timezone }).catch(() => next.user)
      }
      setError(null)
      setStatus(next)
      if (!next.user) router.replace("/")
    } catch (problem) {
      setError(errorText(problem))
    }
  }, [router])

  useEffect(() => {
    // The state changes only after the server has answered.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh()
  }, [refresh])

  if (!status?.user) {
    return (
      <div className="h-full grid place-content-center justify-items-center gap-4 text-soft">
        <p role="status">{error ?? "Loading..."}</p>
        {error && (
          <button onClick={() => void refresh()} className={SECONDARY}>
            Try again
          </button>
        )}
      </div>
    )
  }
  return (
    <SessionContext value={{ ...status, user: status.user, refresh }}>{children}</SessionContext>
  )
}
