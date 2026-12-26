"use client"
import EmailView from "./EmailView"
import Sheet from "./Sheet"
import type { Email } from "@/types/mail"

type EmailSheetProps = {
  email: Email
  onChanged: (email: Email) => Promise<void> | void
  onClose: () => void
}

/** An open email over the page, where there is no room beside the list. */
const EmailSheet = ({ email, onChanged, onClose }: EmailSheetProps) => (
  <Sheet label={email.subject || "Email"} onClose={onClose}>
    {(close) => (
      <EmailView
        key={email.id}
        email={email}
        onChanged={onChanged}
        onFinished={close}
        onClose={close}
      />
    )}
  </Sheet>
)

export default EmailSheet
