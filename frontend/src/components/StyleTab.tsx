import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api, type LibraryItem, type StyleOverview, type StyleSource } from '../api'
import { ErrorMessage } from './ErrorMessage'
import MetricsView from './MetricsView'

const toLines = (words: string[]) => words.join('\n')
const fromLines = (text: string) =>
  text
    .split(/[\n,]/)
    .map((w) => w.trim())
    .filter(Boolean)

export default function StyleTab({ slug }: { slug: string }) {
  const { t, i18n } = useTranslation()
  const [library, setLibrary] = useState<LibraryItem[]>([])
  const [data, setData] = useState<StyleOverview | null>(null)
  const [sources, setSources] = useState<StyleSource[]>([])
  const [preferred, setPreferred] = useState('')
  const [forbidden, setForbidden] = useState('')
  const [guideline, setGuideline] = useState('')
  const [generating, setGenerating] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const [guidelineError, setGuidelineError] = useState<unknown>(null)
  const [templateName, setTemplateName] = useState('')
  const [templateSaved, setTemplateSaved] = useState('')
  const [templateError, setTemplateError] = useState<unknown>(null)

  const apply = useCallback((overview: StyleOverview) => {
    setData(overview)
    setSources(overview.profile.sources)
    setPreferred(toLines(overview.profile.preferred_words))
    setForbidden(toLines(overview.profile.forbidden_words))
    setGuideline(overview.profile.guideline)
  }, [])

  useEffect(() => {
    api.listLibrary().then(setLibrary).catch(setError)
    api.getStyle(slug).then(apply).catch(setError)
  }, [slug, apply])

  if (!data) return <ErrorMessage error={error} />

  const selected = new Map(sources.map((s) => [s.item_id, s]))

  function toggleSource(item: LibraryItem) {
    setSources((current) =>
      selected.has(item.id)
        ? current.filter((s) => s.item_id !== item.id)
        : [...current, { item_id: item.id, weight: null }],
    )
  }

  function setWeight(itemId: number, value: string) {
    setSources((current) =>
      current.map((s) => (s.item_id === itemId ? { ...s, weight: value === '' ? null : Number(value) } : s)),
    )
  }

  async function run(action: () => Promise<StyleOverview>, markSaved = false) {
    setError(null)
    setSaved(false)
    try {
      apply(await action())
      if (markSaved) setSaved(true)
    } catch (err) {
      setError(err)
    }
  }

  const profile = () => ({
    ...data.profile,
    sources,
    preferred_words: fromLines(preferred),
    forbidden_words: fromLines(forbidden),
    guideline,
  })

  async function generate() {
    setGenerating(true)
    setGuidelineError(null)
    try {
      // Ungespeicherte Quellen und Wortlisten zuerst sichern, dann generieren.
      await api.saveStyle(slug, profile())
      apply(await api.generateGuideline(slug))
    } catch (err) {
      setGuidelineError(err)
    } finally {
      setGenerating(false)
    }
  }

  async function saveTemplate() {
    setTemplateError(null)
    setTemplateSaved('')
    try {
      // Die Vorlage entsteht aus dem gespeicherten Profil, also zuerst speichern.
      apply(await api.saveStyle(slug, profile()))
      const template = await api.saveTemplate(slug, templateName.trim())
      setTemplateSaved(template.name)
    } catch (err) {
      setTemplateError(err)
    }
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' })

  return (
    <div className="stack">
      <section className="card">
        <h3>{t('style.sources')}</h3>
        <p className="muted">{t('style.sourcesIntro')}</p>
        {library.length === 0 ? (
          <p className="muted">{t('style.noLibrary')}</p>
        ) : (
          <ul className="source-list">
            {library.map((item) => {
              const source = selected.get(item.id)
              return (
                <li key={item.id}>
                  <label className="check">
                    <input type="checkbox" checked={!!source} onChange={() => toggleSource(item)} />
                    <span>
                      {item.title}{' '}
                      <span className="badge">{t(`libraryKind.${item.kind}`)}</span>
                    </span>
                  </label>
                  {source && (
                    <label className="inline">
                      {t('style.weight')}
                      <input
                        type="number"
                        min={0}
                        max={10}
                        step={0.5}
                        placeholder={String(item.weight)}
                        value={source.weight ?? ''}
                        onChange={(e) => setWeight(item.id, e.target.value)}
                      />
                    </label>
                  )}
                </li>
              )
            })}
          </ul>
        )}
      </section>

      <section className="card">
        <h3>{t('style.metrics')}</h3>
        {data.aggregated ? (
          <>
            <MetricsView metrics={data.aggregated} />
            <div className="row suggestion">
              <span>
                {t('style.suggestion', {
                  target: data.aggregated.suggested_sentence_target,
                  max: data.aggregated.suggested_sentence_max,
                  currentTarget: data.targets.sentence_length_target,
                  currentMax: data.targets.sentence_length_max,
                })}
              </span>
              <button
                className="small"
                onClick={() => void run(() => api.applyStyleSuggestion(slug))}
              >
                {t('style.applySuggestion')}
              </button>
            </div>
          </>
        ) : (
          <p className="muted">{t('style.noMetrics')}</p>
        )}
      </section>

      <section className="card stack">
        <h3>{t('style.words')}</h3>
        <div className="two-col">
          <label>
            {t('style.preferred')}
            <textarea
              rows={5}
              placeholder={t('style.wordsPlaceholder')}
              value={preferred}
              onChange={(e) => setPreferred(e.target.value)}
            />
          </label>
          <label>
            {t('style.forbidden')}
            <textarea
              rows={5}
              placeholder={t('style.wordsPlaceholder')}
              value={forbidden}
              onChange={(e) => setForbidden(e.target.value)}
            />
          </label>
        </div>
      </section>

      <section className="card stack">
        <h3>{t('style.guideline')}</h3>
        <p className="muted">
          {data.profile.guideline_generated_at
            ? t('style.generatedAt', {
                date: dateFmt.format(new Date(data.profile.guideline_generated_at)),
              })
            : t('style.guidelineIntro')}
        </p>
        <textarea
          rows={14}
          value={guideline}
          onChange={(e) => setGuideline(e.target.value)}
          aria-label={t('style.guideline')}
        />
        <div className="row">
          <button
            className="secondary"
            disabled={generating || sources.length === 0}
            onClick={() => void generate()}
          >
            {generating ? t('style.generating') : t('style.generate')}
          </button>
        </div>
        <ErrorMessage error={guidelineError} />
      </section>

      <section className="card stack">
        <h3>{t('templates.heading')}</h3>
        <p className="muted">{t('templates.intro')}</p>
        <div className="row">
          <input
            aria-label={t('templates.name')}
            placeholder={t('templates.name')}
            value={templateName}
            onChange={(e) => setTemplateName(e.target.value)}
          />
          <button
            className="secondary"
            disabled={!templateName.trim()}
            onClick={() => void saveTemplate()}
          >
            {t('templates.save')}
          </button>
          {templateSaved && (
            <span className="good">{t('templates.saved', { name: templateSaved })}</span>
          )}
        </div>
        <ErrorMessage error={templateError} />
      </section>

      <div className="row sticky-save">
        <button onClick={() => void run(() => api.saveStyle(slug, profile()), true)}>
          {t('common.save')}
        </button>
        {saved && <span className="good">{t('common.saved')}</span>}
        <ErrorMessage error={error} />
      </div>
    </div>
  )
}
