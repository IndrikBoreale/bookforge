import { useTranslation } from 'react-i18next'
import type { Project } from '../api'
import { bookApi } from '../bookApi'
import { projectsApi, type BookInfo } from '../projectsApi'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'

type PrintSettings = BookInfo['print']
const TRIMS = ['5x8', '5.06x7.81', '5.25x8', '5.5x8.5', '6x9'] as const satisfies readonly PrintSettings['trim'][]
const PAPERS = ['cream', 'white'] as const satisfies readonly PrintSettings['paper'][]
const FONT_SIZES = [10, 10.5, 11, 11.5, 12]

type Props = { project: Project; onSaved: (p: Project) => void; ready: boolean }

/** Paperback PDF for KDP Print: settings, the explicit export and the last result. */
export default function PrintCard({ project, onSaved, ready }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const slug = project.slug
  const settings = project.book.print
  const info = useApiData(() => bookApi.printInfo(slug), [slug])
  const save = useAction()
  const build = useAction()
  const last = info.data

  async function change(update: Partial<PrintSettings>) {
    const updated = await save.run(() =>
      projectsApi.updateProject(slug, { book: { ...project.book, print: { ...settings, ...update } } }),
    )
    if (updated) onSaved(updated)
  }

  async function exportPdf() {
    const done = await build.run(async () => {
      const { blob, filename } = await bookApi.exportBook(slug, 'pdf')
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      a.click()
      URL.revokeObjectURL(url)
      return true
    })
    if (done) await info.reload()
  }

  return (
    <section className="card stack">
      <h3>
        {t('print.title')} <InfoTip text={t('print.tip')} />
      </h3>
      <p className="muted">{t('print.intro')}</p>
      <div className="row">
        <label>
          {t('print.trim')}
          <select
            value={settings.trim}
            disabled={save.busy}
            onChange={(e) => void change({ trim: e.target.value as PrintSettings['trim'] })}
          >
            {TRIMS.map((trim) => (
              <option key={trim} value={trim}>
                {t(`print.trims.${trim.replace(/\./g, '_')}`)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('print.fontSize')}
          <select
            value={settings.font_size}
            disabled={save.busy}
            onChange={(e) => void change({ font_size: Number(e.target.value) })}
          >
            {FONT_SIZES.map((size) => (
              <option key={size} value={size}>
                {t('print.points', { size: fmt.number(size) })}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t('print.paper')}
          <select
            value={settings.paper}
            disabled={save.busy}
            onChange={(e) => void change({ paper: e.target.value as PrintSettings['paper'] })}
          >
            {PAPERS.map((paper) => (
              <option key={paper} value={paper}>
                {t(`print.papers.${paper}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <div className="row">
        <button disabled={build.busy || !ready} onClick={() => void exportPdf()}>
          {build.busy ? t('print.building') : t('print.export')}
        </button>
      </div>
      {last && (
        <div className="stack">
          <p>
            {t('print.result', {
              pages: last.pages,
              spineIn: fmt.number(last.spine_in),
              spineMm: fmt.number(last.spine_mm),
              inside: fmt.number(last.inside_in),
            })}{' '}
            <span className="muted">{t('print.builtAt', { date: fmt.date(last.built_at, 'medium') })}</span>
          </p>
          {last.warnings.map((code) => (
            <p key={code} className="hint">
              {t(`print.warning.${code}`)}
            </p>
          ))}
        </div>
      )}
      <ErrorMessage error={[build.error, save.error, info.error]} />
    </section>
  )
}
