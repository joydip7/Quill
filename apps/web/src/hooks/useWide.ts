import { useSyncExternalStore } from "react"

const query = () => window.matchMedia?.("(min-width: 1024px)")

const subscribe = (onChange: () => void) => {
  const wide = query()
  wide?.addEventListener("change", onChange)
  return () => wide?.removeEventListener("change", onChange)
}

/** True when there is room for the list and an open email side by side. */
export const useWide = () =>
  useSyncExternalStore(
    subscribe,
    () => query()?.matches ?? false,
    () => false
  )
