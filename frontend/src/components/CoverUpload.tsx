import type { ReactNode } from 'react'

/** The file picker for a cover, named by `children`. */
export default function CoverUpload({ busy, onFile, className = 'upload', children }: { busy: boolean; onFile: (file: File) => void; className?: string; children: ReactNode }) {
  return (
    <label className={className}>
      {children}
      <input
        type="file"
        accept="image/jpeg,image/png"
        disabled={busy}
        onChange={(e) => {
          const file = e.target.files?.[0]
          if (file) onFile(file)
          e.target.value = ''
        }}
      />
    </label>
  )
}
