const DAY = 24 * 60 * 60 * 1000

const midnight = (date: Date) => new Date(date).setHours(0, 0, 0, 0)

/** "Today, 6:00 PM", "Tomorrow", "Mon 28 Dec, 4:00 PM". 11:59 PM means the whole day. */
export function formatWhen(iso: string, now = new Date()): string {
  const date = new Date(iso)
  const days = Math.round((midnight(date) - midnight(now)) / DAY)
  const near = { [-1]: "Yesterday", 0: "Today", 1: "Tomorrow" }[days]
  const day =
    near ?? date.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" })
  if (date.getHours() === 23 && date.getMinutes() === 59) return day
  const time = date.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
  return `${day}, ${time}`
}

/** Which part of a list a date belongs to. */
export function dayGroup(iso: string, now = new Date()): string {
  const days = Math.round((midnight(now) - midnight(new Date(iso))) / DAY)
  if (days <= 0) return "Today"
  if (days === 1) return "Yesterday"
  return days < 7 ? "This week" : "Earlier"
}

/** Short enough for a list: "6:00 PM" today, "28 Dec" on other days. */
export function formatShort(iso: string, now = new Date()): string {
  const date = new Date(iso)
  return midnight(date) === midnight(now)
    ? date.toLocaleTimeString("en-US", { hour: "numeric", minute: "2-digit" })
    : date.toLocaleDateString("en-GB", { day: "numeric", month: "short" })
}

/** "Meera Nair" from "Meera Nair <meera@site.com>" */
export function senderName(sender: string): string {
  return sender.replace(/<[^>]*>/, "").replaceAll('"', "").trim() || sender.replace(/[<>]/g, "")
}
