import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

type Limits = Project['length']
type Key = keyof Limits

// Pairs of (min, max) fields with their input bounds
const GROUPS: { name: 'book' | 'chapter' | 'count'; keys: [Key, Key]; min: number; max: number; step: number }[] = [
  { name: 'book', keys: ['book_words_min', 'book_words_max'], min: 1000, max: 2_000_000, step: 1000 },
  { name: 'chapter', keys: ['chapter_words_min', 'chapter_words_max'], min: 100, max: 50_000, step: 100 },
  { name: 'count', keys: ['chapters_min', 'chapters_max'], min: 1, max: 200, step: 1 },
]

/** Optional length limits (e.g. a publisher's minimum). Empty fields: Claude decides. */
export default function LengthLimitsCard({ project, onSaved }: { project: Project; onSaved: (p: Project) => void }) {
  const { t } = useTranslation()
  const { values: limits, dirty, edit, discard, stored } = useEdits<Limits>(project.length)
  const form = useRef<HTMLFormElement>(null)
  const [saved, setSaved] = useState(false)
  const { run, attempt, busy, error } = useAction()

  function change(key: Key, value: string) {
    edit({ [key]: value === '' ? null : Number(value) })
    setSaved(false)
  }

  async function store() {
    onSaved(await projectsApi.updateProject(project.slug, { length: limits }))
    stored(limits)
    setSaved(true)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard, form })

  function save(e: FormEvent) {
    e.preventDefault()
    void run(store)
  }

  const set = Object.values(project.length).filter((limit) => limit != null).length
  return (
    <Collapsible
      id="length-limits"
      title={t('lengthLimits.heading')}
      state={set > 0 ? t('lengthLimits.state', { count: set }) : t('lengthLimits.stateNone')}
      tip={t('lengthLimits.tip', { words: project.style.chapter_words })}
      unsaved={dirty}
      defaultOpen={set === 0}
      reasons={[!!error]}
    >
      <p className="muted">{t('lengthLimits.intro')}</p>
      <form ref={form} className="stack" onSubmit={save}>
        {GROUPS.map((g) => (
          <div className="row" key={g.name}>
            {g.keys.map((key, i) => (
              <label key={key}>
                {t(`lengthLimits.${g.name}`)} ({t(i === 0 ? 'lengthLimits.min' : 'lengthLimits.max')})
                <input
                  type="number"
                  min={g.min}
                  max={g.max}
                  step={g.step}
                  placeholder={t('lengthLimits.none')}
                  value={limits[key] ?? ''}
                  onChange={(e) => change(key, e.target.value)}
                />
              </label>
            ))}
          </div>
        ))}
        <div className="row">
          <button type="submit" disabled={busy}>
            {t('common.save')}
          </button>
          {saved && !dirty && <span className="good">{t('common.saved')}</span>}
        </div>
        <ErrorMessage error={error} />
      </form>
    </Collapsible>
  )
}
