import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { seriesApi, type SeriesDetail } from '../seriesApi'
import { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useDiscardUnsavedInput, useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import Collapsible from './ui/Collapsible'

/** Description and deletion of a series, closed at first. */
export default function SeriesSettings({ series, onSaved }: { series: SeriesDetail; onSaved: (s: SeriesDetail) => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { values, dirty, edit, discard, stored } = useEdits({ description: series.description })
  const { run, attempt, busy, error } = useAction()
  const discardAll = useDiscardUnsavedInput()

  async function store() {
    onSaved(await seriesApi.update(series.slug, values))
    stored(values)
  }

  useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: discard })

  async function removeSeries() {
    // Which volumes are here may have changed since the page was loaded
    const { title, missing_volumes } = await seriesApi.get(series.slug)
    // The others are here but cannot be opened: the answer to the deletion says what to do
    const missing = missing_volumes.filter((v) => !v.files_here)
    const question = [t('series.confirmDelete', { title })]
    const volumes = missing.map((v) => v.slug).join(', ')
    if (missing.length) question.push(t('series.confirmDeleteMissing', { count: missing.length, volumes }))
    if (!confirm(question.join('\n\n'))) return
    await seriesApi.remove(series.slug)
    discardAll() // of the series that is gone
    navigate('/')
  }

  return (
    <Collapsible id="series-settings" title={t('series.settingsHeading')} unsaved={dirty} reasons={[!!error]}>
      <p className="muted">{t('series.settingsIntro')}</p>
      <label>
        {t('series.description')}
        <textarea rows={3} value={values.description} onChange={(e) => edit({ description: e.target.value })} />
      </label>
      <ErrorMessage error={error} />
      <div className="row">
        <button className="secondary" disabled={busy} onClick={() => void run(store)}>
          {t('common.save')}
        </button>
        <button className="danger" disabled={busy} onClick={() => void run(removeSeries)}>
          {t('series.delete')}
        </button>
      </div>
    </Collapsible>
  )
}
