import { Settings } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { type BookLanguage, type Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import GenreFieldset from './GenreFieldset'
import { useEdits } from '../useEdits'
import { toList, useGenreSettings } from '../useGenreSettings'
import { useUnsavedInput } from '../useUnsavedInput'
import { ErrorMessage } from './ErrorMessage'
import type { ProjectTab } from '../projectTab'
import BackupCard from './BackupCard'
import ContextBudgetCard from './ContextBudgetCard'
import { SeriesSettingsCard } from './SeriesPanels'

const toFields = (project: Project) => ({
  title: project.title,
  language: project.language,
  description: project.description,
  target: project.style.sentence_length_target,
  max: project.style.sentence_length_max,
  chapterWords: project.style.chapter_words,
  rules: project.naming_rules.join('\n'),
  dictionary: project.dictionary.join('\n'),
})

const toPayload = ({ title, language, description, target, max, chapterWords, rules, dictionary }: ReturnType<typeof toFields>) => ({
  title,
  language,
  description,
  style: { sentence_length_target: target, sentence_length_max: max, chapter_words: chapterWords },
  naming_rules: toList(rules),
  dictionary: toList(dictionary, /[\n,]/),
})

export default function SettingsTab({
  project,
  onSaved,
}: {
  project: Project
  onSaved: (p: Project) => void
}) {
  const { t } = useTranslation()
  const form = useEdits(toFields(project), toPayload)
  const { edit } = form
  const { title, language, description, target, max, chapterWords, rules, dictionary } = form.values
  const genreSettings = useGenreSettings(project, language)
  const formRef = useRef<HTMLFormElement>(null)
  const { run, attempt, busy, error: saveError } = useAction()
  const error = [saveError, genreSettings.error]
  const [saved, setSaved] = useState(false)

  async function store() {
    setSaved(false)
    onSaved(await projectsApi.updateProject(project.slug, { ...toPayload(form.values), ...genreSettings.payload() }))
    form.stored(form.values)
    genreSettings.form.stored(genreSettings.form.values)
    setSaved(true)
  }

  const dirty = form.dirty || genreSettings.form.dirty
  useUnsavedInput({
    dirty,
    busy,
    onSave: () => attempt(store),
    onDiscard: () => {
      form.discard()
      genreSettings.form.discard()
    },
    form: formRef,
  })

  function save(e: FormEvent) {
    e.preventDefault()
    void run(store)
  }

  return (
    <section className="card">
      <form ref={formRef} className="stack" onSubmit={save}>
        <label>
          {t('projects.title')}
          <input value={title} onChange={(e) => edit({ title: e.target.value })} required />
        </label>
        <label>
          {t('projects.bookLanguage')}
          <select
            value={language}
            onChange={(e) => edit({ language: e.target.value as BookLanguage })}
            disabled={!!project.series}
            title={project.series ? t('errors.series.shared_setting') : undefined}
          >
            <option value="de">{t('bookLanguage.de')}</option>
            <option value="en">{t('bookLanguage.en')}</option>
          </select>
        </label>
        <label>
          {t('settings.description')}
          <textarea
            rows={3}
            value={description}
            onChange={(e) => edit({ description: e.target.value })}
          />
        </label>
        <div className="row">
          <label>
            {t('settings.sentenceTarget')}
            <input
              type="number"
              min={3}
              max={80}
              value={target}
              onChange={(e) => edit({ target: Number(e.target.value) })}
            />
          </label>
          <label>
            {t('settings.sentenceMax')}
            <input
              type="number"
              min={5}
              max={150}
              value={max}
              onChange={(e) => edit({ max: Number(e.target.value) })}
            />
          </label>
          <label>
            {t('settings.chapterWords')}
            <input
              type="number"
              min={300}
              max={20000}
              step={100}
              value={chapterWords}
              onChange={(e) => edit({ chapterWords: Number(e.target.value) })}
            />
          </label>
        </div>
        <label>
          {t('settings.namingRules')}
          <textarea
            rows={4}
            placeholder={t('settings.namingRulesPlaceholder')}
            value={rules}
            onChange={(e) => edit({ rules: e.target.value })}
          />
        </label>
        <GenreFieldset project={project} settings={genreSettings} failed={!!saveError} />
        <label>
          {t('settings.dictionary')}
          <textarea
            rows={4}
            placeholder={t('settings.dictionaryPlaceholder')}
            value={dictionary}
            onChange={(e) => edit({ dictionary: e.target.value })}
          />
        </label>
        <div className="row">
          <button type="submit">{t('common.save')}</button>
          {saved && !dirty && <span className="good">{t('common.saved')}</span>}
        </div>
        <ErrorMessage error={error} />
      </form>
    </section>
  )
}

export const tab: ProjectTab = {
  path: 'settings',
  labelKey: 'tabs.settings',
  descKey: 'tabDesc.settings',
  order: 110,
  area: null,
  icon: Settings,
  render: ({ project, setProject }) => (
    <>
      <SeriesSettingsCard project={project} onChanged={setProject} />
      <SettingsTab project={project} onSaved={setProject} />
      {!project.translation_of && <ContextBudgetCard project={project} onSaved={setProject} />}
      <BackupCard project={project} />
    </>
  ),
}
