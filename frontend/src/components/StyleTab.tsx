import { Palette } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { libraryApi, type LibraryItem } from '../libraryApi'
import { styleApi, type StyleOverview, type StyleSource } from '../styleApi'
import { syncApi } from '../syncApi'
import { ErrorMessage } from './ErrorMessage'
import MetricsView from './MetricsView'
import { useAction, useApiData } from '../useApi'
import type { ProjectTab } from '../projectTab'
import { useFormat } from '../useFormat'

const toLines = (words: string[]) => words.join('\n')
const fromLines = (text: string) =>
  text
    .split(/[\n,]/)
    .map((w) => w.trim())
    .filter(Boolean)

type Fields = { sources: StyleSource[]; preferred: string; forbidden: string; guideline: string }
const toFields = ({ profile }: StyleOverview): Fields => ({
  sources: profile.sources,
  preferred: toLines(profile.preferred_words),
  forbidden: toLines(profile.forbidden_words),
  guideline: profile.guideline,
})

export default function StyleTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const libraryData = useApiData(() => libraryApi.listLibrary(), [])
  const library = libraryData.data ?? []
  // Unsaved edits; null shows the saved profile.
  const [edited, setEdited] = useState<Fields | null>(null)
  const [saved, setSaved] = useState(false)
  const { run: runSave, error: saveError } = useAction()
  const { run: runGenerate, busy: generating, error: guidelineError } = useAction()
  const [templateName, setTemplateName] = useState('')
  const [templateSaved, setTemplateSaved] = useState('')
  const { run: runTemplate, error: templateError } = useAction()

  const styleData = useApiData(() => styleApi.getStyle(slug), [slug])
  const data = styleData.data
  const error = [saveError, libraryData.error, styleData.error]

  function apply(overview: StyleOverview) {
    styleData.setData(overview)
    setEdited(null)
  }

  if (!data) return <ErrorMessage error={error} />

  const { sources, preferred, forbidden, guideline } = edited ?? toFields(data)
  const edit = (patch: Partial<Fields>) => setEdited({ sources, preferred, forbidden, guideline, ...patch })

  const selected = new Map(sources.map((s) => [s.item_id, s]))

  function toggleSource(item: LibraryItem) {
    edit({
      sources: selected.has(item.id)
        ? sources.filter((s) => s.item_id !== item.id)
        : [...sources, { item_id: item.id, weight: null }],
    })
  }

  function setWeight(itemId: number, value: string) {
    edit({ sources: sources.map((s) => (s.item_id === itemId ? { ...s, weight: value === '' ? null : Number(value) } : s)) })
  }

  async function run(action: () => Promise<StyleOverview>, markSaved = false) {
    setSaved(false)
    const overview = await runSave(action)
    if (!overview) return
    apply(overview)
    if (markSaved) setSaved(true)
  }

  const profile = () => ({
    ...data.profile,
    sources,
    preferred_words: fromLines(preferred),
    forbidden_words: fromLines(forbidden),
    guideline,
  })

  async function generate() {
    await runGenerate(async () => {
      // Save unsaved sources and word lists first, then generate.
      await styleApi.saveStyle(slug, profile())
      apply(await styleApi.generateGuideline(slug))
    })
  }

  async function saveTemplate() {
    setTemplateSaved('')
    await runTemplate(async () => {
      // The template is created from the saved profile, so save first.
      apply(await styleApi.saveStyle(slug, profile()))
      const template = await syncApi.saveTemplate(slug, templateName.trim())
      setTemplateSaved(template.name)
    })
  }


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
                onClick={() => void run(() => styleApi.applyStyleSuggestion(slug))}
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
              onChange={(e) => edit({ preferred: e.target.value })}
            />
          </label>
          <label>
            {t('style.forbidden')}
            <textarea
              rows={5}
              placeholder={t('style.wordsPlaceholder')}
              value={forbidden}
              onChange={(e) => edit({ forbidden: e.target.value })}
            />
          </label>
        </div>
      </section>

      <section className="card stack">
        <h3>{t('style.guideline')}</h3>
        <p className="muted">
          {data.profile.guideline_generated_at
            ? t('style.generatedAt', {
                date: fmt.date(data.profile.guideline_generated_at, 'medium'),
              })
            : t('style.guidelineIntro')}
        </p>
        <textarea
          rows={14}
          value={guideline}
          onChange={(e) => edit({ guideline: e.target.value })}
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
        <button onClick={() => void run(() => styleApi.saveStyle(slug, profile()), true)}>
          {t('common.save')}
        </button>
        {saved && <span className="good">{t('common.saved')}</span>}
        <ErrorMessage error={error} />
      </div>
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'style',
  labelKey: 'tabs.style',
  descKey: 'tabDesc.style',
  order: 60,
  group: 'review',
  icon: Palette,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <StyleTab slug={slug} />,
}
