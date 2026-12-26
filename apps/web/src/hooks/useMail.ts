import { useNotice } from "@/components/NoticeProvider"
import { changeEmail, type EmailChanges, errorText } from "@/lib/api"
import type { Email } from "@/types/mail"

/** Changes an email, refreshes the page, and offers to undo. A failure is thrown. */
export function useMail(refresh: () => Promise<void> | void) {
  const notice = useNotice()

  return async function change(email: Email, changes: EmailChanges): Promise<Email> {
    const next = await changeEmail(email.id, changes)
    await refresh()
    const undo = (back: EmailChanges) => () =>
      void change(email, back).catch((problem) => notice(errorText(problem)))
    if (changes.done) notice("Done", undo({ done: false }))
    if (changes.trashed) notice("Moved to trash", undo({ trashed: false }))
    return next
  }
}
