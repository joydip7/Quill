/** Three dots while Quill works out an answer. */
const Thinking = () => (
  <p className="flex items-center gap-1.5 py-2">
    <span className="sr-only">Quill is thinking</span>
    {[0, 1, 2].map((dot) => (
      <span
        key={dot}
        aria-hidden
        className="size-2 animate-blink rounded-full bg-glow"
        style={{ animationDelay: `${dot * 160}ms` }}
      />
    ))}
  </p>
)

export default Thinking
