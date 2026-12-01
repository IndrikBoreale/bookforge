import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import {
  api,
  GENRES,
  type BookLanguage,
  type Genre,
  type Health,
  type Project,
  type StyleTemplate,
} from '../api'
import { ErrorMessage } from '../components/ErrorMessage'
import ImportCard from '../components/ImportCard'
import SeriesCard from '../components/SeriesCard'
import SyncCard from '../components/SyncCard'

export default function Dashboard() {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const [health, setHealth] = useState<Health | null>(null)
  const [offline, setOffline] = useState(false)
  const [projects, setProjects] = useState<Project[]>([])
  const [title, setTitle] = useState('')
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre | ''>('')
  const [extraGenres, setExtraGenres] = useState<Genre[]>([])
  const [templates, setTemplates] = useState<StyleTemplate[]>([])
  const [templateId, setTemplateId] = useState('')
  const [error, setError] = useState<unknown>(null)

  const loadTemplates = () => api.listTemplates().then(setTemplates).catch(setError)

  useEffect(() => {
    api.health().then(setHealth).catch(() => setOffline(true))
    api.listProjects().then(setProjects).catch(setError)
    loadTemplates()
  }, [])

  const available = templates.filter((tpl) => tpl.language === language)
  const chosen = available.find((tpl) => tpl.id === templateId)

  async function create(e: FormEvent) {
    e.preventDefault()
    if (!genre) return
    setError(null)
    try {
      const project = await api.createProject({
        title: title.trim(),
        language,
        genre,
        extra_genres: extraGenres.filter((g) => g !== genre),
        template_id: chosen?.id,
      })
      navigate(`/projects/${project.slug}`)
    } catch (err) {
      setError(err)
    }
  }

  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' })

  return (
    <main>
      <section className="card">
        <h2>{t('projects.heading')}</h2>
        {projects.length === 0 ? (
          <p className="muted">{t('projects.empty')}</p>
        ) : (
          <ul className="project-list">
            {projects.map((p) => (
              <li key={p.slug}>
                <Link to={`/projects/${p.slug}`}>{p.title}</Link>
                <span className="muted">
                  {p.genre
                    ? [p.genre, ...(p.extra_genres ?? [])].map((g) => t(`genre.${g}`)).join(' + ')
                    : t('genre.none')} · {t(`bookLanguage.${p.language}`)} ·{' '}
                  {dateFmt.format(new Date(p.updated_at))}
                </span>
              </li>
            ))}
          </ul>
        )}
        {projects.some((p) => !p.genre) && <p className="hint">{t('projects.legacyHint')}</p>}

        <form className="inline-form" onSubmit={create}>
          <input
            aria-label={t('projects.title')}
            placeholder={t('projects.titlePlaceholder')}
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            required
          />
          <select
            aria-label={t('projects.bookLanguage')}
            value={language}
            onChange={(e) => setLanguage(e.target.value as BookLanguage)}
          >
            <option value="de">{t('bookLanguage.de')}</option>
            <option value="en">{t('bookLanguage.en')}</option>
          </select>
          <select
            aria-label={t('projects.genre')}
            value={genre}
            onChange={(e) => setGenre(e.target.value as Genre)}
            required
          >
            <option value="" disabled>
              {t('genre.choose')}
            </option>
            {GENRES.map((g) => (
              <option key={g} value={g}>
                {t(`genre.${g}`)}
              </option>
            ))}
          </select>
          {genre &&
            GENRES.filter((g) => g !== genre).map((g) => (
              <label key={g} className="check" title={t('genre.mixHint')}>
                <input
                  type="checkbox"
                  checked={extraGenres.includes(g)}
                  onChange={(e) =>
                    setExtraGenres((xs) => (e.target.checked ? [...xs, g] : xs.filter((x) => x !== g)))
                  }
                />
                {t('genre.mixIn', { genre: t(`genre.${g}`) })}
              </label>
            ))}
          {available.length > 0 && (
            <select
              aria-label={t('templates.choose')}
              value={chosen?.id ?? ''}
              onChange={(e) => setTemplateId(e.target.value)}
            >
              <option value="">{t('templates.none')}</option>
              {available.map((tpl) => (
                <option key={tpl.id} value={tpl.id}>
                  {tpl.name}
                </option>
              ))}
            </select>
          )}
          <button type="submit" disabled={!title.trim() || !genre}>
            {t('projects.create')}
          </button>
        </form>
        {chosen && chosen.missing.length > 0 && (
          <p className="muted">{t('templates.missing', { titles: chosen.missing.join(', ') })}</p>
        )}
        <ErrorMessage error={error} />
      </section>

      <SeriesCard projects={projects} />

      <ImportCard onImported={() => void api.listProjects().then(setProjects).catch(setError)} />

      <SyncCard onSynced={() => void loadTemplates()} />

      <section className="card">
        <h2>{t('status.heading')}</h2>
        <dl>
          <dt>{t('status.backend')}</dt>
          <dd className={offline ? 'bad' : 'good'}>
            {offline
              ? t('status.offline')
              : health
                ? `${t('status.online')} (v${health.version})`
                : '…'}
          </dd>
          {health && (
            <>
              <dt>{t('status.apiKey')}</dt>
              <dd className={health.api_key_configured ? 'good' : 'bad'}>
                {health.api_key_configured ? t('status.configured') : t('status.missing')}
              </dd>
              <dt>{t('status.languagetool')}</dt>
              <dd className={health.languagetool === 'ok' ? 'good' : 'bad'}>
                {health.languagetool === 'ok' ? t('status.ltOk') : t('status.ltMissing')}
              </dd>
              <dt>{t('status.styleModel')}</dt>
              <dd className={health.style_model === 'ok' ? 'good' : 'muted'}>
                {GENRES.map((g) =>
                  t('status.styleModelPerGenre', {
                    genre: t(`genre.${g}`),
                    state: health.style_models?.[g] === 'ok' ? t('status.ltOk') : t('status.styleModelOff'),
                  }),
                ).join(' · ')}
              </dd>
              <dt>{t('status.dataDir')}</dt>
              <dd>
                <code>{health.data_dir}</code>
              </dd>
            </>
          )}
        </dl>
      </section>
    </main>
  )
}
