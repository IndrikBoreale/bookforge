/** Loading placeholder: `lines` text lines or, with `height`, one block. */
export default function Skeleton({ lines = 3, height }: { lines?: number; height?: number }) {
  if (height) return <div className="skeleton" style={{ height }} aria-hidden />
  return (
    <div className="stack skeleton-lines" aria-hidden>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} className="skeleton" />
      ))}
    </div>
  )
}
