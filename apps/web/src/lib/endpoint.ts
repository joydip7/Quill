/** Deciding when someone has finished speaking, and hasn't only paused to think or to spell. */

const SHORT_ANSWER =
  /^(?:yes|yeah|no|nope|ok|okay|stop|done|later|skip|delete|undo|next|send it)\W*$/i
const MORE_COMES =
  /\b(?:to|and|or|at|in|on|the|a|an|is|of|for|with|about|saying|say|dot|rate|my|so|but|because|from|by|um|uh|be|name|underscore|dash)\W*$/i
const ENDS_SPELLING =
  /(?:\b[a-z]\b[\s,.]*){2,}(?:(?:\d+|zero|one|two|three|four|five|six|seven|eight|nine)\W*)*$/i

/** How many milliseconds to wait for more words after a pause. */
export function waitFor(heard: string, dictating: boolean): number {
  if (SHORT_ANSWER.test(heard)) return 0
  if (MORE_COMES.test(heard) || ENDS_SPELLING.test(heard)) return 2200
  return dictating ? 900 : 0
}
