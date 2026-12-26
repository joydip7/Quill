"use client"
import { type MouseEvent, type ReactNode, useEffect, useRef, useState } from "react"

type SheetProps = {
  label: string
  onClose: () => void
  children: (close: () => void) => ReactNode
}

/** Slides over the page: from the right on a computer, from the bottom on a phone. */
const Sheet = ({ label, onClose, children }: SheetProps) => {
  const dialog = useRef<HTMLDialogElement | null>(null)
  const [shown, setShown] = useState(false)

  useEffect(() => {
    dialog.current?.showModal()
    const frame = requestAnimationFrame(() => setShown(true))
    return () => cancelAnimationFrame(frame)
  }, [])

  const close = () => {
    setShown(false)
    setTimeout(onClose, 300) // after it has slid away
  }

  return (
    <dialog
      ref={dialog}
      data-shown={shown}
      aria-label={label}
      onCancel={(event) => {
        event.preventDefault()
        close()
      }}
      onClick={(event: MouseEvent) => {
        if (event.target === dialog.current) close()
      }}
      className="sheet paper mx-0 mt-auto mb-0 h-[92dvh] max-h-none w-full max-w-none overflow-hidden rounded-t-3xl md:my-0 md:ml-auto md:h-dvh md:max-w-2xl md:rounded-none md:rounded-l-3xl"
    >
      {children(close)}
    </dialog>
  )
}

export default Sheet
