import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { seriesApi, type SeriesDetail } from '../seriesApi'
import type { useAction } from '../useApi'
import { useEdits } from '../useEdits'
import { useDiscardUnsavedInput, useUnsavedInput } from '../useUnsavedInput'

type Props = {
  series: SeriesDetail
  /** Runs an action and loads the page again; the page shows its error and that of `saveAction`. */
  act: (action: () => Promise<void>) => Promise<unknown>
  saveAction: ReturnType<typeof useAction>
  onSaved: (series: SeriesDetail) => void
}

/** Description and deletion of a series. */
export default function SeriesSettings({ series, act, saveAction, onSaved }: Props) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { values, dirty, edit, discard, stored } = useEdits({ description: series.description })
  const discardAll = useDiscardUnsavedInput()

  async function storeDescription() {
    onSaved(await seriesApi.update(series.slug, values))
    stored(values)
  }

  useUnsavedInput({ dirty, busy: saveAction.busy, onSave: () => saveAction.attempt(storeDescription), onDiscard: discard })

  async function removeSeries(series: string) {
    // Which volumes are here may have changed since the page was loaded
    const { title, missing_volumes } = await seriesApi.get(series)
    // The others are here but cannot be opened: the answer to the deletion says what to do
    const missing = missing_volumes.filter((v) => !v.files_here)
    const question = [t('series.confirmDelete', { title })]
    const volumes = missing.map((v) => v.slug).join(', ')
    if (missing.length) question.push(t('series.confirmDeleteMissing', { count: missing.length, volumes }))
    if (!confirm(question.join('\n\n'))) return
    await seriesApi.remove(series)
    discardAll() // of the series that is gone
    navigate('/')
  }

  return (
    <section className="card stack">
      <h2>{t('series.settingsHeading')}</h2>
      <p className="muted">{t('series.settingsIntro')}</p>
      <label>
        {t('series.description')}
        <textarea rows={3} value={values.description} onChange={(e) => edit({ description: e.target.value })} />
      </label>
      <div className="row">
        <button disabled={saveAction.busy} onClick={() => void saveAction.run(storeDescription)}>
          {t('common.save')}
        </button>
        <button
          className="danger"
          onClick={() => void act(() => removeSeries(series.slug))}
        >
          {t('series.delete')}
        </button>
      </div>
    </section>
  )
}
