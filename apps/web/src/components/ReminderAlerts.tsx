"use client"
import { useEffect } from "react"
import { getReminders } from "@/lib/api"

const EVERY = 60_000
const SHOWN = "cyra-shown-reminders"

/** Shows new reminders as notifications while Quill is open in any tab. */
async function showNew() {
  if (typeof Notification === "undefined" || Notification.permission !== "granted") return
  const reminders = await getReminders()
  const shown: string[] = JSON.parse(localStorage.getItem(SHOWN) ?? "[]")
  for (const { key, text } of reminders) {
    if (!shown.includes(key)) new Notification("Quill", { body: text, tag: key })
  }
  localStorage.setItem(SHOWN, JSON.stringify(reminders.map(({ key }) => key)))
}

const ReminderAlerts = () => {
  useEffect(() => {
    const check = () => void showNew().catch(() => {}) // the next check tries again
    check()
    const timer = setInterval(check, EVERY)
    return () => clearInterval(timer)
  }, [])
  return null
}

export default ReminderAlerts
