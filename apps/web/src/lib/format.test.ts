import { expect, test } from "vitest"
import { formatWhen, senderName } from "./format"

const now = new Date(2026, 11, 26, 9, 0)
const at = (day: number, hour: number, minute = 0) =>
  new Date(2026, 11, day, hour, minute).toISOString()

test.each([
  [at(26, 18), "Today, 6:00 PM"],
  [at(27, 23, 59), "Tomorrow"],
  [at(25, 8, 5), "Yesterday, 8:05 AM"],
  [at(31, 16), "Thu 31 Dec, 4:00 PM"],
])("dates read naturally: %s", (iso, text) => {
  expect(formatWhen(iso, now)).toBe(text)
})

test("the sender's name comes without the address", () => {
  expect(senderName('"Meera Nair" <meera@site.example>')).toBe("Meera Nair")
  expect(senderName("<meera@site.example>")).toBe("meera@site.example")
})
