import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { GENRES, type BookLanguage, type Genre } from '../api'
import { styleModelApi } from '../styleModelApi'
import { ErrorMessage } from '../components/ErrorMessage'
import RetrainCard from '../components/RetrainCard'
import RetrainHint from '../components/RetrainHint'
import StyleVersionsCard from '../components/StyleVersionsCard'
import { useAction, useApiData } from '../useApi'

const POLL_MS = 30_000

export default function StyleModelPage() {
  const { t, i18n } = useTranslation()
  const [language, setLanguage] = useState<BookLanguage>('de')
  const [genre, setGenre] = useState<Genre>('fantasy')
  const { data, error: loadError, reload } = useApiData(() => styleModelApi.styleModelStatus(language, genre), [language, genre])
  const { run: act, busy, error: actionError } = useAction()
  const { run: poll, error: pollError } = useAction()
  const error = actionError ?? pollError ?? loadError

  // A finished retraining may have activated a new version: reload status and version list.
  const [versionsKey, setVersionsKey] = useState(0)
  const onRetrained = useCallback(() => {
    setVersionsKey((k) => k + 1)
    void reload()
  }, [reload])

  const running = data?.job?.status === 'in_progress'
  useEffect(() => {
    if (!running) return
    const timer = setInterval(
      () =>
        void poll(async () => {
          await styleModelApi.pollNeutralize(language, genre)
          await reload()
        }),
      POLL_MS,
    )
    return () => clearInterval(timer)
  }, [running, language, genre, reload, poll])

  async function run(action: () => Promise<unknown>) {
    await act(async () => {
      await action()
      await reload()
    })
  }

  const num = new Intl.NumberFormat(i18n.language)
  const money = new Intl.NumberFormat(i18n.language, { style: 'currency', currency: 'USD' })
  const dateFmt = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'short', timeStyle: 'short' })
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
            <select value={genre} onChange={(e) => setGenre(e.target.value as Genre)}>
              {GENRES.map((g) => (
                <option key={g} value={g}>
                  {t(`genre.${g}`)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="muted">{t('styleModel.genreIntro')}</p>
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
                {t('styleModel.words', { total: num.format(data.total_words), own: num.format(data.own_words), chapters: num.format(data.chapter_words) })}
              </span>
            </div>
            <p className="muted">{t('styleModel.thresholds')}</p>
            {data.sources.length > 0 && (
              <ul className="source-list">
                {data.sources.map((s) => (
                  <li key={s.item_id}>
                    {s.title} <span className="muted">· {num.format(s.words)}</span>
                    {s.from_chapters && <span className="badge">{t('library.fromChapters')}</span>}
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="card stack">
            <h3>2. {t('styleModel.data')}</h3>
            <p className="muted">
              {t('styleModel.dataIntro', { passages: data.new_passages, cost: money.format(data.estimated_cost_usd) })}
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
                {t('styleModel.exported', { train: data.export.train, val: data.export.val, date: dateFmt.format(new Date(data.export.created_at)) })}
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
