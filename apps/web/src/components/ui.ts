const BASE =
  "inline-flex min-h-11 items-center justify-center gap-2 rounded-full px-5 text-center font-semibold cursor-pointer select-none transition duration-200 active:scale-[0.96] disabled:opacity-45 disabled:cursor-default disabled:active:scale-100"

export const PRIMARY = `${BASE} bg-ink text-ground hover:bg-glow`
export const SECONDARY = `${BASE} bg-ink/10 text-ink hover:bg-ink/18`
export const DANGER = `${BASE} bg-rose/15 text-rose hover:bg-rose/25`
export const QUIET = `${BASE} px-3 text-mute hover:text-ink`
export const ICON =
  "grid size-11 shrink-0 place-items-center rounded-full cursor-pointer text-mute transition duration-200 hover:bg-ink/10 hover:text-ink active:scale-90 disabled:opacity-45"

export const SPRING = { type: "spring", stiffness: 380, damping: 34 } as const
