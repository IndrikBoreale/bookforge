import { Settings } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { GENRES, type BookLanguage, type Genre, type Project } from '../api'
import { projectsApi, type Anglicisms, type GenreInfo } from '../projectsApi'
import { useAction, useApiData } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import type { ProjectTab } from '../projectTab'
import BackupCard from './BackupCard'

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
  const [extraGenres, setExtraGenres] = useState<Genre[]>(project.extra_genres ?? [])
  const [extraSubgenres, setExtraSubgenres] = useState<Record<string, string>>(gs.extra_subgenres ?? {})
  const infoData = useApiData(
    () => (genre ? projectsApi.getGenre(genre, language) : Promise.resolve(null)),
    [genre, language],
  )
  const info = infoData.data
  const extraData = useApiData(
    () =>
      Promise.all(extraGenres.map((g) => projectsApi.getGenre(g, language))).then(
        (infos): Partial<Record<Genre, GenreInfo>> => Object.fromEntries(infos.map((i) => [i.genre, i])),
      ),
    [extraGenres, language],
  )
  const extraInfos = extraData.data ?? {}
  const { run, error: saveError } = useAction()
  const error = saveError ?? infoData.error ?? extraData.error
  const [saved, setSaved] = useState(false)

  function changeGenre(next: Genre) {
    setGenre(next)
    // The main genre cannot also be mixed in
    if (extraGenres.includes(next)) toggleExtra(next, false)
    if (next !== project.genre) {
      // Subgenre and deselected guidelines belong to the previous main genre
      setSubgenre('')
      setDisabled((d) => d.filter((x) => x.includes(':') && !x.startsWith(`${next}:`)))
    }
  }

  function toggleExtra(g: Genre, on: boolean) {
    setExtraGenres((xs) => (on ? [...xs.filter((x) => x !== g), g] : xs.filter((x) => x !== g)))
    if (!on) {
      // Subgenre and deselected guidelines of a removed genre are dropped
      setExtraSubgenres((subs) => Object.fromEntries(Object.entries(subs).filter(([k]) => k !== g)))
      setDisabled((d) => d.filter((x) => !x.startsWith(`${g}:`)))
    }
  }

  function toggleGuideline(id: string, on: boolean) {
    setDisabled((d) => (on ? d.filter((x) => x !== id) : [...d, id]))
  }

  const fill = (text: string) => text.replaceAll('{info_dump_words}', String(infoDump))

  // Main genre first, then the mixed-in genres. IDs already shown for an earlier genre are
  // skipped, as in the backend. Deselected guidelines of mixed-in genres are "<genre>:<id>".
  const activeExtras = extraGenres.filter((g) => g !== genre)
  const genreInfos: GenreInfo[] = info
    ? [info, ...activeExtras.flatMap((g) => (extraInfos[g] ? [extraInfos[g]] : []))]
    : []
  const keyOf = (g: Genre, id: string) => (g === genre ? id : `${g}:${id}`)
  function merged(pick: (i: GenreInfo) => { id: string; text: string }[]) {
    const seen = new Set<string>()
    return genreInfos.flatMap((i) =>
      pick(i)
        .filter((item) => {
          if (seen.has(item.id)) return false
          seen.add(item.id)
          return true
        })
        .map((item) => ({ ...item, genre: i.genre, key: keyOf(i.genre, item.id) })),
    )
  }
  const unique = (items: string[]) => [...new Set(items)]
  const guidelines = merged((i) => i.guidelines)

  async function save(e: FormEvent) {
    e.preventDefault()
    setSaved(false)
    const updated = await run(() =>
      projectsApi.updateProject(project.slug, {
        title,
        language,
        ...(genre
          ? {
              genre,
              extra_genres: activeExtras,
              genre_settings: {
                subgenre: subgenre || null,
                extra_subgenres: Object.fromEntries(
                  Object.entries(extraSubgenres).filter(([g, sub]) => sub && activeExtras.includes(g as Genre)),
                ),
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
          {genre && (
            <>
              <h4>{t('settings.mixHeading')}</h4>
              <p className="muted">{t('settings.mixIntro')}</p>
              <div className="row">
                {GENRES.filter((g) => g !== genre).map((g) => (
                  <label key={g} className="check">
                    <input
                      type="checkbox"
                      checked={activeExtras.includes(g)}
                      onChange={(e) => toggleExtra(g, e.target.checked)}
                    />
                    {t('genre.mixIn', { genre: t(`genre.${g}`) })}
                  </label>
                ))}
                {activeExtras.map((g) => {
                  const extra = extraInfos[g]
                  if (!extra) return null
                  return (
                    <label key={g}>
                      {t('settings.extraSubgenre', { genre: t(`genre.${g}`) })}
                      <select
                        value={extraSubgenres[g] ?? ''}
                        onChange={(e) => setExtraSubgenres((subs) => ({ ...subs, [g]: e.target.value }))}
                      >
                        <option value="">{t('settings.subgenreNone')}</option>
                        {extra.subgenres.map((sub) => (
                          <option key={sub.id} value={sub.id}>
                            {sub.label}
                          </option>
                        ))}
                      </select>
                    </label>
                  )
                })}
              </div>
            </>
          )}
          {info && genre && (
            <>
              {subgenre && <p className="muted">{info.subgenres.find((s) => s.id === subgenre)?.tone}</p>}
              {activeExtras.map((g) => {
                const tone = extraInfos[g]?.subgenres.find((sub) => sub.id === extraSubgenres[g])?.tone
                return tone ? (
                  <p key={g} className="muted">
                    {tone}
                  </p>
                ) : null
              })}
              <h4>{t('settings.guidelines')}</h4>
              <p className="muted">{t('settings.guidelinesIntro')}</p>
              {guidelines.map((g, i) => (
                <div key={g.key}>
                  {activeExtras.length > 0 && g.genre !== guidelines[i - 1]?.genre && (
                    <h5>{t(`genre.${g.genre}`)}</h5>
                  )}
                  <label className="check">
                    <input
                      type="checkbox"
                      checked={!disabled.includes(g.key)}
                      onChange={(e) => toggleGuideline(g.key, e.target.checked)}
                    />
                    {fill(g.text)}
                  </label>
                </div>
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
                  {merged((i) => i.review_criteria).map((c) => (
                    <li key={c.key}>{fill(c.text)}</li>
                  ))}
                </ul>
              </details>
              <details>
                <summary>{t('settings.bibleHints')}</summary>
                <ul>
                  {unique(genreInfos.flatMap((i) => i.bible_hints)).map((h) => (
                    <li key={h}>{h}</li>
                  ))}
                </ul>
              </details>
              <details>
                <summary>{t('settings.languageNotes')}</summary>
                <ul>
                  {unique([...genreInfos.flatMap((i) => i.language_notes), info.anglicisms[anglicisms]]).map((n) => (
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

export const tab: ProjectTab = {
  path: 'settings',
  labelKey: 'tabs.settings',
  order: 90,
  group: 'meta',
  icon: Settings,
  render: ({ project, setProject }) => (
    <>
      <SettingsTab project={project} onSaved={setProject} />
      <BackupCard project={project} />
    </>
  ),
}
