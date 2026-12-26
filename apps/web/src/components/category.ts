import type { Category } from "@/types/mail"

export const CATEGORY: Record<Category, { name: string; dot: string; badge: string }> = {
  urgent: { name: "Urgent", dot: "bg-rose", badge: "bg-rose/14 text-rose" },
  job: { name: "Job mail", dot: "bg-cyan", badge: "bg-cyan/14 text-cyan" },
  meeting: { name: "Meetings", dot: "bg-mint", badge: "bg-mint/14 text-mint" },
  promotion: { name: "Promotions", dot: "bg-amber", badge: "bg-amber/14 text-amber" },
  general: { name: "General", dot: "bg-mute", badge: "bg-mute/14 text-mute" },
}
