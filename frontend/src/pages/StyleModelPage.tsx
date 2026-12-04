import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { STYLE_FAMILIES, type BookLanguage, type StyleFamily } from '../api'
import { styleModelApi } from '../styleModelApi'
import { projectsApi } from '../projectsApi'
import InfoTip from '../components/ui/InfoTip'
import { ErrorMessage } from '../components/ErrorMessage'
import RetrainCard from '../components/RetrainCard'
import RetrainHint from '../components/RetrainHint'
import StyleVersionsCard from '../components/StyleVersionsCard'
import { useAction, useApiData, usePolling } from '../useApi'
import { useFormat } from '../useFormat'
import type { Page } from '../page'
import { Sparkles } from 'lucide-react'

const POLL_MS = 30_000

export const page: Page = { path: '/style-model', labelKey: 'nav.styleModel', icon: Sparkles, navOrder: 40 }

export default function StyleModelPage() {
  const { t } = useTranslation()
  const fmt = useFormat()
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<StyleFamily>('fantasy')
  const { data, error: loadError, reload } = useApiData(() => styleModelApi.styleModelStatus(language, genre), [language, genre])
  const { run, busy, error: actionError } = useAction({ reload })
  // Which genres use the selected family's model and which have no local style model
  const genres = useApiData(() => projectsApi.listGenres(language), [language]).data ?? []
  const names = (family: StyleFamily | null) =>
    genres.filter((g) => g.style_family === family).map((g) => t(`genre.${g.id}`)).join(', ')
  const familyTip = (
    <>
      {t('styleModel.familyUsedBy', { family: t(`genre.${genre}`), genres: names(genre) })}
      <br />
      {t('styleModel.familyNone', { genres: names(null) })}
    </>
  )

  // A finished retraining may have activated a new version: reload status and version list.
  const [versionsKey, setVersionsKey] = useState(0)
  const onRetrained = useCallback(() => {
    setVersionsKey((k) => k + 1)
    void reload()
  }, [reload])

  const running = data?.job?.status === 'in_progress'
  const pollError = usePolling(running, async () => {
    await styleModelApi.pollNeutralize(language, genre)
    await reload()
  }, POLL_MS)
  const error = [actionError, pollError, loadError]

  const key = `${language}-${genre}`
  const port = data?.server_url.match(/:(\d+)/)?.[1] ?? (genre === 'scifi' ? '8021' : '8020')
  const commands = [
    'cd /mnt/f/GitHub/bookforge/finetune',
    `uv run python train.py --language ${language} --genre ${genre} --data ../data/finetune/${key} --out ../data/models/style-${key}`,
    `uv run python serve.py --model ../data/models/style-${key} --port ${port}`,
  ]

  return (
    <main className="stack">
      <h2 className="project-title">{t('styleModel.heading')}</h2>
      <section className="card stack">
        <p className="muted">{t('styleModel.intro')}</p>
        <div className="row">
          <label>
            {t('learning.language')}
            <select value={language} onChange={(e) => setLanguage(e.target.value as BookLanguage)}>
              <option value="de">{t('bookLanguage.de')}</option>
              <option value="en">{t('bookLanguage.en')}</option>
            </select>
          </label>
          <label>
            {t('styleModel.genre')}
            <select value={genre} onChange={(e) => setGenre(e.target.value as StyleFamily)}>
              {STYLE_FAMILIES.map((g) => (
                <option key={g} value={g}>
                  {t(`genre.${g}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="muted tip-row">
          {t('styleModel.genreIntro')}
          <InfoTip text={familyTip} label={t('styleModel.familyTipLabel')} />
        </p>
        <RetrainHint key={`${language}-${genre}-${versionsKey}`} language={language} genre={genre} />
        <ErrorMessage error={error} />
      </section>

      {data && (
        <>
          <section className="card stack">
            <h3>1. {t('styleModel.material')}</h3>
            <div className={`traffic traffic-${data.readiness}`}>
              <span className="light" />
              <strong>{t(`styleModel.readiness.${data.readiness}`)}</strong>
              <span className="muted">
                {t('styleModel.words', { total: fmt.number(data.total_words), own: fmt.number(data.own_words), chapters: fmt.number(data.chapter_words) })}
              </span>
            </div>
            <p className="muted">{t('styleModel.thresholds')}</p>
            {data.sources.length > 0 && (
              <ul className="source-list">
                {data.sources.map((s) => (
                  <li key={s.item_id}>
                    {s.title} <span className="muted">· {fmt.number(s.words)}</span>
                    {s.from_chapters && <span className="badge">{t('library.fromChapters')}</span>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card stack">
            <h3>2. {t('styleModel.data')}</h3>
            <p className="muted">
              {t('styleModel.dataIntro', { passages: data.new_passages, cost: fmt.money(data.estimated_cost_usd) })}
            </p>
            <div className="row">
              <button className="secondary" disabled={busy || running || data.new_passages === 0} onClick={() => void run(() => styleModelApi.startNeutralize(language, genre))}>
                {t('styleModel.neutralize')}
              </button>
              {running && (
                <button className="secondary" disabled={busy} onClick={() => void run(() => styleModelApi.pollNeutralize(language, genre))}>
                  {t('translation.refresh')}
                </button>
              )}
              <button disabled={busy || data.correction_pairs + data.neutral_pairs === 0} onClick={() => void run(() => styleModelApi.exportStyleData(language, genre))}>
                {t('styleModel.export')}
              </button>
            </div>
            {data.job && (
              <p>
                {data.job.status === 'in_progress'
                  ? t('styleModel.jobRunning', { n: data.job.passages })
                  : t('styleModel.jobDone', { done: data.job.done, failed: data.job.failed })}
              </p>
            )}
            <p className="muted">{t('styleModel.pairs', { corrections: data.correction_pairs, neutral: data.neutral_pairs })}</p>
            {data.export && (
              <p className="good">
                {t('styleModel.exported', { train: data.export.train, val: data.export.val, date: fmt.date(data.export.created_at) })}
              </p>
            )}
          </section>

          <section className="card stack">
            <h3>3. {t('styleModel.training')}</h3>
            <p className="muted">{t('styleModel.trainingIntro')}</p>
            <pre className="preview commands">{commands.join('\n')}</pre>
            <p className="muted">{t('styleModel.server', { url: data.server_url })}</p>
            <p className="muted">{t('styleModel.guide')}</p>
          </section>

          <section className="card stack">
            <h3>4. {t('styleModel.status')}</h3>
            {data.model?.loaded === false ? (
              <p className="muted">{t(data.model.training ? 'retrain.serverTraining' : 'retrain.serverUnloaded')}</p>
            ) : data.model ? (
              <p className="good">
                {t('styleModel.running', {
                  base: data.model.base_model,
                  examples: data.model.train_examples ?? '?',
                  lang: data.model.language,
                  genre: data.model.genre ? t(`genre.${data.model.genre}`) : '?',
                })}
              </p>
            ) : (
              <p className="muted">{t('styleModel.notRunning')}</p>
            )}
          </section>

          <RetrainCard language={language} genre={genre} onFinished={onRetrained} />
          <StyleVersionsCard key={versionsKey} language={language} genre={genre} onChanged={() => void reload()} />
        </>
      )}
    </main>
  )
}
