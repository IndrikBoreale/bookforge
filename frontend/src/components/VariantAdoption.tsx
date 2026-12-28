import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { useAction, useApiData } from '../useApi'
import { useFormat } from '../useFormat'
import { variantsApi, type AdoptedVariant } from '../variantsApi'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'
import VariantAdoptionNotes from './VariantAdoptionNotes'
import Intro from './ui/Intro'

type Props = { variant: string; onAdopted: (result: AdoptedVariant) => void }

/** What adopting a variant would replace in the original, with the button that does it. */
export default function VariantAdoption({ variant, onAdopted }: Props) {
  const { t } = useTranslation()
  const fmt = useFormat()
  const { data, error, loading, reload } = useApiData(() => variantsApi.adoption(variant), [variant])
  const { run, busy, error: failed } = useAction()
  if (!data) {
    return (
      <section className="card">
        {error ? <ErrorMessage error={error} /> : <Skeleton />}
        {error != null && (
          <div className="row">
            <button type="button" className="small secondary" disabled={loading} onClick={() => void reload()}>
              {t('variants.adopt.check')}
            </button>
          </div>
        )}
      </section>
    )
  }

  const title = t('variants.adopt.heading', { variant: data.title, original: data.original_title })
  const { replaced, shared_changed: shared, branch_from: start } = data

  async function adopt() {
    const result = await run(() => variantsApi.adopt(variant))
    if (result) onAdopted(result)
  }

  return (
    <section className="card stack variant-notice" aria-label={title}>
      <h3>{title}</h3>
      <Intro textKey="variants.adopt.intro" params={{ start }} />
      <p>
        {t('variants.adopt.brings', { chapters: data.chapters, approved: data.approved, words: fmt.number(data.words) })}
      </p>
      {replaced.length === 0 ? (
        <p>{t('variants.adopt.none', { start })}</p>
      ) : (
        <div>
          <p>{t('variants.adopt.replaced', { words: fmt.number(replaced.reduce((sum, c) => sum + c.words, 0)) })}</p>
          <ul>
            {replaced.map((c) => (
              <li key={c.number}>
                {t('chapters.label', { number: c.number })}
                {c.title && `: ${c.title}`} · {t('variants.adopt.chapterWords', { count: c.words })}{' '}
                {c.changed && <span className="badge">{t('variants.adopt.changedSince')}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
      {shared.length > 0 && (
        <p>{t('variants.adopt.shared', { count: shared.length, numbers: shared.join(', '), title: data.title })}</p>
      )}
      <VariantAdoptionNotes adoption={data} />
      <p>{t('variants.adopt.backup')}</p>
      <div className="row">
        <button type="button" disabled={busy} onClick={() => void adopt()}>
          {busy ? t('variants.adopt.working') : t('variants.adopt.confirm')}
        </button>
        {!busy && <Link to={{ search: '' }}>{t('common.cancel')}</Link>}
      </div>
      <ErrorMessage error={failed} />
    </section>
  )
}
