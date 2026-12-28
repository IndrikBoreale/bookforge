import { Palette } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { libraryApi, type LibraryItem } from '../libraryApi'
import { styleApi, type StyleOverview, type StyleSource } from '../styleApi'
import { syncApi } from '../syncApi'
import { ErrorMessage } from './ErrorMessage'
import MetricsView from './MetricsView'
import { useAction, useApiData } from '../useApi'
import { useEdits } from '../useEdits'
import { useUnsavedInput } from '../useUnsavedInput'
import type { ProjectTab } from '../projectTab'
import { useFormat } from '../useFormat'
import Intro from './ui/Intro'

const toLines = (words: string[]) => words.join('\n')
const fromLines = (text: string) =>
  text
    .split(/[\n,]/)
    .map((w) => w.trim())
    .filter(Boolean)

type Fields = { sources: StyleSource[]; preferred: string; forbidden: string; guideline: string }
const toFields = (overview: StyleOverview | null): Fields => ({
  sources: overview?.profile.sources ?? [],
  preferred: toLines(overview?.profile.preferred_words ?? []),
  forbidden: toLines(overview?.profile.forbidden_words ?? []),
  guideline: overview?.profile.guideline ?? '',
})
/** The order of the sources and empty lines mean nothing. */
const comparable = ({ sources, preferred, forbidden, guideline }: Fields) => [
  [...sources].sort((a, b) => a.item_id - b.item_id).map((s) => [s.item_id, s.weight ?? null]),
  fromLines(preferred),
  fromLines(forbidden),
  guideline,
]

export default function StyleTab({ slug }: { slug: string }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const libraryData = useApiData(() => libraryApi.listLibrary(), [])
  const library = libraryData.data ?? []
  const [saved, setSaved] = useState(false)
  const { run: runSave, attempt, busy: saving, error: saveError } = useAction()
  const { run: runGenerate, busy: generating, error: guidelineError } = useAction()
  const [templateName, setTemplateName] = useState('')
  const [templateSaved, setTemplateSaved] = useState('')
  const { run: runTemplate, busy: savingTemplate, error: templateError } = useAction()

  const styleData = useApiData(() => styleApi.getStyle(slug), [slug])
  const data = styleData.data
  const error = [saveError, libraryData.error, styleData.error]

  const { values, dirty, edit, discard, stored } = useEdits(toFields(data), comparable)
  const { sources, preferred, forbidden, guideline } = values

  async function store() {
    if (!data) return
    styleData.setData(
      await styleApi.saveStyle(slug, {
        ...data.profile,
        sources,
        preferred_words: fromLines(preferred),
        forbidden_words: fromLines(forbidden),
        guideline,
      }),
    )
    stored(values)
  }

  async function save() {
    setSaved(false)
    await store()
    setSaved(true)
  }

  useUnsavedInput({
    dirty,
    busy: saving || generating || savingTemplate,
    onSave: () => attempt(save),
    onDiscard: discard,
  })

  if (!data) return <ErrorMessage error={error} />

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

  async function applySuggestion() {
    setSaved(false)
    await runSave(async () => styleData.setData(await styleApi.applyStyleSuggestion(slug)))
  }

  async function generate() {
    await runGenerate(async () => {
      // Save unsaved sources and word lists first, then generate.
      await store()
      styleData.setData(await styleApi.generateGuideline(slug))
      discard('guideline')
    })
  }

  async function saveTemplate() {
    setTemplateSaved('')
    await runTemplate(async () => {
      // The template is created from the saved profile, so save first.
      await store()
      const template = await syncApi.saveTemplate(slug, templateName.trim())
      setTemplateSaved(template.name)
    })
  }


  return (
    <div className="stack">
      <section className="card">
        <h3>{t('style.sources')}</h3>
        <Intro textKey="style.sourcesIntro" />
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
                onClick={() => void applySuggestion()}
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
        <Intro textKey="templates.intro" />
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
        <button onClick={() => void runSave(save)}>
          {t('common.save')}
        </button>
        {saved && !dirty && <span className="good">{t('common.saved')}</span>}
        <ErrorMessage error={error} />
      </div>
    </div>
  )
}

export const tab: ProjectTab = {
  path: 'style',
  labelKey: 'tabs.style',
  descKey: 'tabDesc.style',
  order: 50,
  area: 'plan',
  icon: Palette,
  visible: (project) => !project.translation_of,
  render: ({ slug }) => <StyleTab slug={slug} />,
}
