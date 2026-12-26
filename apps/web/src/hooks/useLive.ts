import { useCallback, useEffect, useRef, useState } from "react"
import { errorText } from "@/lib/api"

const EVERY = 5_000

/**
 * Loads something and keeps it fresh while the page is visible.
 * `load` must be stable: wrap it in useCallback when it depends on anything.
 */
export function useLive<T>(load: () => Promise<T>) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<string | null>(null)
  const latest = useRef(0) // counts requests, so only the newest answer is used

  const refresh = useCallback(async () => {
    const turn = ++latest.current
    try {
      const next = await load()
      if (turn !== latest.current) return // a newer request is already on its way
      setData(next)
      setError(null)
    } catch (problem) {
      if (turn === latest.current) setError(errorText(problem))
    }
  }, [load])

  useEffect(() => {
    // The state changes only after the server has answered.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh()
    const requests = latest
    const timer = setInterval(() => {
      if (!document.hidden) void refresh()
    }, EVERY)
    return () => {
      clearInterval(timer)
      requests.current++ // drop an answer that arrives after leaving
    }
  }, [refresh])

  return { data, error, refresh, setError }
}
