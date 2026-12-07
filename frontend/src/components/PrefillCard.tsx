import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { prefillApi, type PrefillField } from '../prefillApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import '../styles/prefill.css'
import InfoTip from './ui/InfoTip'

const LABELS: Record<PrefillField, string> = {
  author: 'book.author',
  subtitle: 'book.subtitle',
  copyright_year: 'book.year',
  imprint: 'book.imprint',
  acknowledgements: 'book.acknowledgements',
  about_author: 'book.aboutAuthor',
  description: 'prefill.description',
}

function current(project: Project, field: PrefillField): string {
  const value = field === 'description' ? project.description : project.book[field]
  return value == null ? '' : String(value)
}

/** Book info found after an import or script upload, for the author to accept. */
export default function PrefillCard({ project, onAccepted }: { project: Project; onAccepted: (p: Project) => void }) {
  const { t } = useTranslation()
  const slug = project.slug
  const { data, setData, reload } = useApiData(() => prefillApi.get(slug), [slug])
  const { run, busy, error } = useAction()
  const fields = Object.entries(data?.fields ?? {}) as [PrefillField, string | number][]
  if (!data || fields.length === 0) return null

  async function accept(chosen: PrefillField[]) {
    const updated = await run(() => prefillApi.accept(slug, chosen))
    if (!updated) return
    onAccepted(updated)
    await reload()
  }

  async function dismiss() {
    const done = await run(async () => {
      await prefillApi.dismiss(slug)
      return true
    })
    if (done) setData(null)
  }

  return (
    <section className="card stack prefill">
      <div className="row spread">
        <h3>
          {t('prefill.title')} <InfoTip text={t('prefill.tip')} />
        </h3>
        <div className="row">
          <button className="small" disabled={busy} onClick={() => void accept(fields.map(([f]) => f))}>
            {t('prefill.acceptAll')}
          </button>
          <button className="small secondary" disabled={busy} onClick={() => void dismiss()}>
            {t('prefill.dismiss')}
          </button>
        </div>
      </div>
      <p className="muted">{t(`prefill.intro.${data.source}`)}</p>
      <ul className="prefill-list">
        {fields.map(([field, value]) => {
          const before = current(project, field)
          return (
            <li key={field}>
              <div className="row spread">
                <strong>{t(LABELS[field])}</strong>
                <button className="small secondary" disabled={busy} onClick={() => void accept([field])}>
                  {t('prefill.accept')}
                </button>
              </div>
              <p className="prefill-value">{String(value)}</p>
              {before && <p className="hint">{t('prefill.current', { value: before })}</p>}
            </li>
          )
        })}
      </ul>
      <ErrorMessage error={error} />
    </section>
  )
}
