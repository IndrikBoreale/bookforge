import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import {
  api,
  GENRES,
  type Anglicisms,
  type BookLanguage,
  type Genre,
  type GenreInfo,
  type Project,
} from '../api'
import { ErrorMessage } from './ErrorMessage'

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
  const gs = project.genre_settings
  const [genre, setGenre] = useState<Genre | ''>(project.genre ?? '')
  const [subgenre, setSubgenre] = useState(gs.subgenre ?? '')
  const [anglicisms, setAnglicisms] = useState<Anglicisms>(gs.anglicisms)
  const [infoDump, setInfoDump] = useState(gs.info_dump_words)
  const [disabled, setDisabled] = useState<string[]>(gs.disabled)
  const [custom, setCustom] = useState(gs.custom.join('\n'))
  const [info, setInfo] = useState<GenreInfo | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (!genre) return
    api.getGenre(genre, language).then(setInfo).catch(setError)
  }, [genre, language])

  function changeGenre(next: Genre) {
    setGenre(next)
    if (next !== project.genre) {
      // Subgenre und abgewählte Richtlinien gehören zum bisherigen Genre
      setSubgenre('')
      setDisabled([])
    }
  }

  function toggleGuideline(id: string, on: boolean) {
    setDisabled((d) => (on ? d.filter((x) => x !== id) : [...d, id]))
  }

  const fill = (text: string) => text.replaceAll('{info_dump_words}', String(infoDump))

  async function save(e: FormEvent) {
    e.preventDefault()
    setError(null)
    setSaved(false)
    try {
      const updated = await api.updateProject(project.slug, {
        title,
        language,
        ...(genre
          ? {
              genre,
              genre_settings: {
                subgenre: subgenre || null,
                anglicisms,
                info_dump_words: infoDump,
                disabled,
                custom: custom
                  .split('\n')
                  .map((r) => r.trim())
                  .filter(Boolean),
              },
            }
          : {}),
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
      })
      onSaved(updated)
      setSaved(true)
    } catch (err) {
      setError(err)
    }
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
          <select value={language} onChange={(e) => setLanguage(e.target.value as BookLanguage)}>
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
        <fieldset className="stack genre-settings">
          <legend>{t('settings.genreHeading')}</legend>
          <p className="muted">{t('settings.genreIntro')}</p>
          {!project.genre && <p className="hint">{t('settings.genreMissing')}</p>}
          <div className="row">
            <label>
              {t('settings.genreHeading')}
              <select value={genre} onChange={(e) => changeGenre(e.target.value as Genre)} required>
                <option value="" disabled>
                  {t('genre.choose')}
                </option>
                {GENRES.map((g) => (
                  <option key={g} value={g}>
                    {t(`genre.${g}`)}
                  </option>
                ))}
              </select>
            </label>
            {info && (
              <label>
                {t('settings.subgenre')}
                <select value={subgenre} onChange={(e) => setSubgenre(e.target.value)}>
                  <option value="">{t('settings.subgenreNone')}</option>
                  {info.subgenres.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <label>
              {t('settings.anglicisms')}
              <select value={anglicisms} onChange={(e) => setAnglicisms(e.target.value as Anglicisms)}>
                {(['low', 'medium', 'high'] as const).map((a) => (
                  <option key={a} value={a}>
                    {t(`settings.anglicismsLevel.${a}`)}
                  </option>
                ))}
              </select>
            </label>
            <label title={t('settings.infoDumpHint')}>
              {t('settings.infoDump')}
              <input
                type="number"
                min={40}
                max={400}
                step={10}
                value={infoDump}
                onChange={(e) => setInfoDump(Number(e.target.value))}
              />
            </label>
          </div>
          {project.genre && genre !== project.genre && <p className="hint">{t('settings.genreChange')}</p>}
          {info && genre && (
            <>
              {subgenre && <p className="muted">{info.subgenres.find((s) => s.id === subgenre)?.tone}</p>}
              <h4>{t('settings.guidelines')}</h4>
              <p className="muted">{t('settings.guidelinesIntro')}</p>
              {info.guidelines.map((g) => (
                <label key={g.id} className="check">
                  <input
                    type="checkbox"
                    checked={!disabled.includes(g.id)}
                    onChange={(e) => toggleGuideline(g.id, e.target.checked)}
                  />
                  {fill(g.text)}
                </label>
              ))}
              <label>
                {t('settings.custom')}
                <textarea
                  rows={3}
                  placeholder={t('settings.customPlaceholder')}
                  value={custom}
                  onChange={(e) => setCustom(e.target.value)}
                />
              </label>
              <details>
                <summary>{t('settings.reviewCriteria')}</summary>
                <ul>
                  {info.review_criteria.map((c) => (
                    <li key={c.id}>{fill(c.text)}</li>
                  ))}
                </ul>
              </details>
              <details>
                <summary>{t('settings.bibleHints')}</summary>
                <ul>
                  {info.bible_hints.map((h) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              </details>
              <details>
                <summary>{t('settings.languageNotes')}</summary>
                <ul>
                  {[...info.language_notes, info.anglicisms[anglicisms]].map((n) => (
                    <li key={n}>{n}</li>
                  ))}
                </ul>
              </details>
            </>
          )}
        </fieldset>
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
