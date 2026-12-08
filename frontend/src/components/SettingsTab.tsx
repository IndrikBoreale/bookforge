import { Settings } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { type BookLanguage, type Project } from '../api'
import { projectsApi } from '../projectsApi'
import { useAction } from '../useApi'
import GenreFieldset from './GenreFieldset'
import { useGenreSettings } from '../useGenreSettings'
import { ErrorMessage } from './ErrorMessage'
import type { ProjectTab } from '../projectTab'
import BackupCard from './BackupCard'
import ContextBudgetCard from './ContextBudgetCard'

export default function SettingsTab({
  project,
  onSaved,
}: {
  project: Project
  onSaved: (p: Project) => void
}) {
  const { t } = useTranslation()
  const [title, setTitle] = useState(project.title)
  const [language, setLanguage] = useState<BookLanguage>(project.language)
  const [description, setDescription] = useState(project.description)
  const [target, setTarget] = useState(project.style.sentence_length_target)
  const [max, setMax] = useState(project.style.sentence_length_max)
  const [chapterWords, setChapterWords] = useState(project.style.chapter_words)
  const [rules, setRules] = useState(project.naming_rules.join('\n'))
  const [dictionary, setDictionary] = useState(project.dictionary.join('\n'))
  const genreSettings = useGenreSettings(project, language)
  const { run, error: saveError } = useAction()
  const error = [saveError, genreSettings.error]
  const [saved, setSaved] = useState(false)

  async function save(e: FormEvent) {
    e.preventDefault()
    setSaved(false)
    const updated = await run(() =>
      projectsApi.updateProject(project.slug, {
        title,
        language,
        ...genreSettings.payload(),
        description,
        style: { sentence_length_target: target, sentence_length_max: max, chapter_words: chapterWords },
        naming_rules: rules
          .split('\n')
          .map((r) => r.trim())
          .filter(Boolean),
        dictionary: dictionary
          .split(/[\n,]/)
          .map((w) => w.trim())
          .filter(Boolean),
      }),
    )
    if (!updated) return
    onSaved(updated)
    setSaved(true)
  }

  return (
    <section className="card">
      <form className="stack" onSubmit={save}>
        <label>
          {t('projects.title')}
          <input value={title} onChange={(e) => setTitle(e.target.value)} required />
        </label>
        <label>
          {t('projects.bookLanguage')}
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as BookLanguage)}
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
            onChange={(e) => setDescription(e.target.value)}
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
              onChange={(e) => setTarget(Number(e.target.value))}
            />
          </label>
          <label>
            {t('settings.sentenceMax')}
            <input
              type="number"
              min={5}
              max={150}
              value={max}
              onChange={(e) => setMax(Number(e.target.value))}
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
              onChange={(e) => setChapterWords(Number(e.target.value))}
            />
          </label>
        </div>
        <label>
          {t('settings.namingRules')}
          <textarea
            rows={4}
            placeholder={t('settings.namingRulesPlaceholder')}
            value={rules}
            onChange={(e) => setRules(e.target.value)}
          />
        </label>
        <GenreFieldset project={project} settings={genreSettings} />
        <label>
          {t('settings.dictionary')}
          <textarea
            rows={4}
            placeholder={t('settings.dictionaryPlaceholder')}
            value={dictionary}
            onChange={(e) => setDictionary(e.target.value)}
          />
        </label>
        <div className="row">
          <button type="submit">{t('common.save')}</button>
          {saved && <span className="good">{t('common.saved')}</span>}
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
  order: 90,
  group: 'meta',
  icon: Settings,
  render: ({ project, setProject }) => (
    <>
      <SettingsTab project={project} onSaved={setProject} />
      {!project.translation_of && <ContextBudgetCard project={project} onSaved={setProject} />}
      <BackupCard project={project} />
    </>
  ),
}
