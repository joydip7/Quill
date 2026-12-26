"use client"
import { AnimatePresence, motion } from "framer-motion"
import { Bell, X } from "lucide-react"
import { useState } from "react"
import { ICON } from "./ui"
import { useLive } from "@/hooks/useLive"
import { dismissReminder, errorText, getReminders } from "@/lib/api"
import { cn } from "@/lib/utils"

const canAsk = () => typeof Notification !== "undefined" && Notification.permission === "default"

/** Interviews and deadlines. Emails that need you are already listed on the page itself. */
const Reminders = () => {
  const { data, refresh, error, setError } = useLive(getReminders)
  const [asking, setAsking] = useState(canAsk)
  const shown = data?.filter(({ kind }) => kind === "interview" || kind === "deadline") ?? []
  if (shown.length === 0 && !(asking && data?.length)) {
    return error ? <p className="text-rose">{error}</p> : null
  }

  const dismiss = async (key: string) => {
    try {
      await dismissReminder(key)
      await refresh()
    } catch (problem) {
      setError(errorText(problem))
    }
  }

  const allow = async () => {
    await Notification.requestPermission()
    setAsking(false)
  }

  return (
    <section aria-label="Reminders" className="space-y-2">
      <AnimatePresence initial={false}>
        {shown.map(({ key, text }) => (
          <motion.div
            key={key}
            exit={{ opacity: 0, height: 0, marginTop: 0 }}
            className="flex items-center gap-3 overflow-hidden rounded-3xl bg-amber/14 pl-5 text-amber"
          >
            <Bell size={18} aria-hidden className="shrink-0" />
            <p className="flex-1 py-3 font-semibold">{text}</p>
            <button
              onClick={() => void dismiss(key)}
              aria-label={`Dismiss: ${text}`}
              className={cn(ICON, "text-amber")}
            >
              <X size={18} aria-hidden />
            </button>
          </motion.div>
        ))}
      </AnimatePresence>
      {error && <p className="text-rose">{error}</p>}
      {asking && (
        <button
          onClick={() => void allow()}
          className="min-h-11 cursor-pointer text-mute underline underline-offset-4 hover:text-ink"
        >
          Also show reminders as notifications while Quill is open
        </button>
      )}
    </section>
  )
}

export default Reminders
