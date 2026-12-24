import { Minimize2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'

type Props = {
  words: number
  target: number
  /** Why the text cannot be edited right now; the editor is described by it */
  note: string | false
  noteId: string
  canSave: boolean
  onSave: () => void
  onExit: () => void
}

/** M28: the only chrome of focus mode: a quiet progress to the word target, save and exit. */
export default function FocusBar({ words, target, note, noteId, canSave, onSave, onExit }: Props) {
  const { t } = useTranslation()
  const share = Math.min(1, words / Math.max(1, target))
  return (
    <div className="focus-bar row spread">
      <div className="row focus-progress">
        <span className="meter" role="progressbar" aria-valuenow={words} aria-valuemax={target}>
          <span style={{ width: `${share * 100}%` }} />
        </span>
        <span className="muted">{t('chapter.wordsOfTarget', { n: words, target })}</span>
        <span id={noteId} role="status">{note}</span>
      </div>
      <div className="row">
        <button className="small secondary" disabled={!canSave} onClick={onSave}>
          {t('chapter.saveText')}
        </button>
        <button className="small secondary" onClick={onExit} aria-keyshortcuts="Escape">
          <Minimize2 size={14} aria-hidden />
          <span>{t('editorInsight.focus.exit')}</span>
          <kbd className="muted">Esc</kbd>
        </button>
      </div>
    </div>
  )
}
