import { useTranslation } from 'react-i18next'
import { useAction } from '../useApi'
import { variantsApi, type VariantInfo, type VariantOverview } from '../variantsApi'
import { ErrorMessage } from './ErrorMessage'
import InfoTip from './ui/InfoTip'

type Props = { variant: VariantInfo; onUpdated: (data: VariantOverview) => void }

/** The shared chapters the original changed since the variant took them over, with the click that copies them. */
export default function VariantUpdate({ variant, onUpdated }: Props) {
  const { t } = useTranslation()
  const { run, busy, error } = useAction()
  const { title, changed } = variant
  const numbers = (state: string) => changed.filter((c) => c.state === state).map((c) => c.number)
  const open = numbers('open')
  const deleted = numbers('deleted')

  async function update() {
    const data = await run(() => variantsApi.update(variant.slug))
    if (data) onUpdated(data)
  }

  return (
    <section className="hint warn" aria-label={t('variants.update.heading', { title })}>
      <p>
        {t('variants.update.changed', { title, count: changed.length, numbers: changed.map((c) => c.number).join(', ') })}{' '}
        <InfoTip text={t('variants.update.tip')} />
      </p>
      {open.length > 0 && <p>{t('variants.update.open', { count: open.length, numbers: open.join(', ') })}</p>}
      {deleted.length > 0 && <p>{t('variants.update.deleted', { count: deleted.length, numbers: deleted.join(', ') })}</p>}
      <button type="button" className="small" disabled={busy || open.length + deleted.length > 0} onClick={() => void update()}>
        {busy ? t('common.working') : t('variants.update.run')}
      </button>
      <ErrorMessage error={error} />
    </section>
  )
}
