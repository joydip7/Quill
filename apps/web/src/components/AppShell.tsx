"use client"
import { motion, MotionConfig } from "framer-motion"
import { BriefcaseBusiness, Inbox, Mic, Sun, UserRound } from "lucide-react"
import Link from "next/link"
import { usePathname } from "next/navigation"
import type { ReactNode } from "react"
import { ConversationProvider } from "./ConversationProvider"
import { NoticeProvider } from "./NoticeProvider"
import ReminderAlerts from "./ReminderAlerts"
import { SessionProvider, useSession } from "./SessionProvider"
import { SPRING } from "./ui"
import VoiceDock from "./VoiceDock"
import { cn } from "@/lib/utils"

const PAGES = [
  { href: "/talk", label: "Talk", Icon: Mic },
  { href: "/today", label: "Today", Icon: Sun },
  { href: "/inbox", label: "Inbox", Icon: Inbox },
  { href: "/jobs", label: "Jobs", Icon: BriefcaseBusiness },
  { href: "/account", label: "Account", Icon: UserRound },
]

const Nav = ({ path }: { path: string }) => (
  <header className="z-10 flex shrink-0 items-center justify-between px-2 pb-[env(safe-area-inset-bottom)] md:px-8 md:py-3.5">
    <Link href="/talk" className="hidden text-2xl font-extrabold tracking-tight md:block">
      Quill
    </Link>
    <nav aria-label="Pages" className="flex w-full justify-around md:w-auto md:gap-1">
      {PAGES.map(({ href, label, Icon }) => (
        <Link
          key={href}
          href={href}
          aria-current={path === href ? "page" : undefined}
          className="relative flex min-h-14 min-w-14 flex-col items-center justify-center gap-0.5 rounded-full text-xs text-mute transition-colors hover:text-ink aria-[current=page]:text-ink md:min-h-11 md:flex-row md:gap-2 md:px-4 md:text-base"
        >
          {path === href && (
            <motion.span
              layoutId="page"
              transition={SPRING}
              style={{ borderRadius: 30 }}
              className="absolute inset-x-0 inset-y-1 bg-ink/12 md:inset-y-0"
            />
          )}
          <Icon size={19} aria-hidden className="relative" />
          <span className="relative">{label}</span>
        </Link>
      ))}
    </nav>
  </header>
)

const Reconnect = () =>
  useSession().user.mailbox === "reconnect" && (
    <Link
      href="/account"
      className="block shrink-0 bg-amber px-4 py-2 text-center font-semibold text-ground hover:underline"
    >
      Gmail needs to be connected again
    </Link>
  )

/** The frame around every signed-in page: talking on red, everything about mail on paper. */
const AppShell = ({ children }: { children: ReactNode }) => {
  const path = usePathname()
  return (
    <MotionConfig reducedMotion="user">
      <div className="lights h-dvh overflow-hidden">
        <SessionProvider>
          <ConversationProvider>
            <ReminderAlerts />
            <div className="relative flex h-full flex-col-reverse md:flex-col">
              <Nav path={path} />
              <VoiceDock />
              <main
                className={cn(
                  "min-h-0 flex-1",
                  path !== "/talk" && "paper overflow-hidden rounded-b-3xl md:mx-3 md:rounded-t-3xl md:rounded-b-none"
                )}
              >
                <Reconnect />
                <motion.div
                  key={path}
                  initial={{ opacity: 0, y: 14 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.35, ease: [0.2, 0.9, 0.25, 1] }}
                  className="scroll-soft h-full overflow-y-auto"
                >
                  <NoticeProvider>
                    {path === "/talk" || path === "/inbox" ? (
                      children
                    ) : (
                      <div className="mx-auto w-full max-w-6xl px-4 pt-7 pb-28 md:px-10 md:pt-12">
                        {children}
                      </div>
                    )}
                  </NoticeProvider>
                </motion.div>
              </main>
            </div>
          </ConversationProvider>
        </SessionProvider>
      </div>
    </MotionConfig>
  )
}

export default AppShell
