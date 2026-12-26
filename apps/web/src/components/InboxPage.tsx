"use client"
import { motion } from "framer-motion"
import { PenLine, Search } from "lucide-react"
import { useCallback, useState } from "react"
import { CATEGORY } from "./category"
import Composer from "./Composer"
import EmailList from "./EmailList"
import EmailSheet from "./EmailSheet"
import EmailView from "./EmailView"
import PageState, { ConnectFirst, Empty } from "./PageState"
import { useSession } from "./SessionProvider"
import Sheet from "./Sheet"
import { PRIMARY, SPRING } from "./ui"
import { useLive } from "@/hooks/useLive"
import { useWide } from "@/hooks/useWide"
import { getInbox } from "@/lib/api"
import { dayGroup } from "@/lib/format"
import { cn } from "@/lib/utils"
import { CATEGORIES, type Category, type Email, type Inbox as InboxData } from "@/types/mail"

const DAYS = ["Today", "Yesterday", "This week", "Earlier"]

const matches = (email: Email, words: string) =>
  `${email.sender} ${email.subject} ${email.summary}`.toLowerCase().includes(words)

type FoldersProps = {
  counts: InboxData["counts"]
  folder: Category | null
  onPick: (folder: Category | null) => void
}

/** A column on a computer, a row to swipe on a phone. */
const Folders = ({ counts, folder, onPick }: FoldersProps) => {
  const total = Object.values(counts).reduce((sum, count) => sum + count, 0)
  const folders = [
    { key: null, name: "All mail", dot: "bg-ink", count: total },
    ...CATEGORIES.map((key) => ({ key, ...CATEGORY[key], count: counts[key] })),
  ]
  return (
    <div className="-mx-4 flex gap-1 overflow-x-auto px-4 [scrollbar-width:none] lg:mx-0 lg:flex-col lg:px-0">
      {folders.map(({ key, name, dot, count }) => (
        <button
          key={name}
          onClick={() => onPick(key)}
          aria-pressed={folder === key}
          className="group relative flex min-h-11 shrink-0 cursor-pointer items-center gap-2.5 rounded-full px-4 text-soft transition-colors hover:text-ink aria-pressed:text-ink"
        >
          {folder === key && (
            <motion.span
              layoutId="folder"
              transition={SPRING}
              style={{ borderRadius: 30 }}
              className="absolute inset-0 bg-raised"
            />
          )}
          <span
            aria-hidden
            className={cn(
              "relative size-2.5 rounded-full transition-transform duration-300 ease-spring group-hover:scale-140",
              dot
            )}
          />
          <span className="relative font-semibold">{name}</span>
          <span className="relative ml-auto text-mute">{count}</span>
        </button>
      ))}
    </div>
  )
}

const Inbox = () => {
  const [folder, setFolder] = useState<Category | null>(null)
  const [search, setSearch] = useState("")
  const [picked, setPicked] = useState<Email | null>(null)
  const [writing, setWriting] = useState(false)
  const wide = useWide()
  const load = useCallback(() => getInbox(folder), [folder])
  const { data, error, refresh } = useLive(load)
  if (!data) return <PageState error={error} />

  const words = search.trim().toLowerCase()
  // Also filtered here, so a folder opens at once, before the server answers.
  const emails = data.emails.filter(
    (email) => (!folder || email.category === folder) && matches(email, words)
  )
  // With room beside the list, the newest email is open from the start.
  if (wide && !picked && emails.length > 0) setPicked(emails[0])
  const open = picked && (data.emails.find((email) => email.id === picked.id) ?? picked)

  const pick = (email: Email | null) => {
    setWriting(false)
    setPicked(email)
  }
  const next = () => {
    const index = emails.findIndex((email) => email.id === open?.id)
    pick(emails[index + 1] ?? emails[index - 1] ?? null)
  }

  return (
    <div className="scroll-soft h-full overflow-y-auto lg:grid lg:grid-cols-[13.5rem_minmax(20rem,25rem)_minmax(0,1fr)] lg:overflow-hidden">
      <div className="space-y-4 px-4 pt-5 lg:space-y-5 lg:px-4 lg:pt-7">
        <div className="flex items-center justify-between gap-4 lg:flex-col lg:items-stretch lg:gap-5">
          <h1 className="text-4xl font-extrabold tracking-tight lg:px-3">Inbox</h1>
          <button onClick={() => setWriting(true)} className={cn(PRIMARY, "bg-seal text-white hover:bg-ink")}>
            <PenLine size={18} aria-hidden />
            Write
          </button>
        </div>
        <Folders
          counts={data.counts}
          folder={folder}
          onPick={(next) => {
            setFolder(next)
            pick(null)
          }}
        />
      </div>

      <div className="scroll-soft px-4 pt-4 pb-28 lg:overflow-y-auto lg:border-x lg:border-ink/10 lg:px-5 lg:pt-7 lg:pb-10">
        <label className="flex min-h-11 items-center gap-2.5 rounded-full bg-raised px-4 text-mute focus-within:ring-2 focus-within:ring-glow">
          <Search size={18} aria-hidden />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            aria-label="Search your mail"
            placeholder="Search"
            className="min-w-0 flex-1 bg-transparent text-base text-ink outline-none placeholder:text-mute"
          />
        </label>
        {error && <p className="pt-4 text-rose">{error}</p>}
        {data.waiting > 0 && (
          <p role="status" className="pt-4 text-sm text-mute">
            {data.waiting} more {data.waiting === 1 ? "email waits" : "emails wait"} to be sorted.
          </p>
        )}
        {emails.length === 0 ? (
          <Empty>
            {words
              ? "No email matches that."
              : data.waiting > 0
                ? "Quill is reading your mail."
                : "Nothing here."}
          </Empty>
        ) : (
          <div key={folder} className="animate-rise">
            {DAYS.map((day) => {
              const group = emails.filter((email) => dayGroup(email.received_at) === day)
              return (
                group.length > 0 && (
                  <section key={day} aria-label={day} className="pt-5">
                    <h2 className="pb-1 text-sm font-semibold text-mute">{day}</h2>
                    <EmailList
                      emails={group}
                      openId={wide && !writing ? open?.id : undefined}
                      onOpen={pick}
                      onChanged={refresh}
                    />
                  </section>
                )
              )
            })}
          </div>
        )}
      </div>

      {wide ? (
        <div className="min-h-0">
          {writing ? (
            <div className="scroll-soft h-full overflow-y-auto p-8">
              <Composer onClose={() => setWriting(false)} />
            </div>
          ) : open ? (
            <EmailView
              key={open.id}
              email={open}
              onChanged={refresh}
              onFinished={(how) => {
                if (how === "trashed") next()
              }}
            />
          ) : (
            <Empty>Pick an email to read it.</Empty>
          )}
        </div>
      ) : (
        <>
          {open && <EmailSheet email={open} onChanged={refresh} onClose={() => pick(null)} />}
          {writing && (
            <Sheet label="New email" onClose={() => setWriting(false)}>
              {(close) => (
                <div className="scroll-soft h-full overflow-y-auto p-4 md:p-8">
                  <Composer onClose={close} />
                </div>
              )}
            </Sheet>
          )}
        </>
      )}
    </div>
  )
}

const InboxPage = () => (useSession().user.mailbox === "none" ? <ConnectFirst /> : <Inbox />)

export default InboxPage
