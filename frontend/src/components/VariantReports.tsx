import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { betaReadersApi } from '../betaReadersApi'
import { useApiData } from '../useApi'
import type { VariantComparison } from '../variantsApi'
import BetaReportView from './BetaReportView'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'
import '../styles/betaReaders.css'
import Intro from './ui/Intro'

function Report({ slug, name }: { slug: string; name: string }) {
  const { t } = useTranslation()
  const { data, loading, error } = useApiData(() => betaReadersApi.report(slug), [slug])
  return (
    <section>
      <h5>{name}</h5>
      {loading ? (
        <Skeleton />
      ) : data ? (
        <BetaReportView report={data} />
      ) : (
        !error && <p className="muted">{t('variants.compare.noReport')}</p>
      )}
      <ErrorMessage error={error} />
    </section>
  )
}

/** The beta reader reports both versions already have, loaded when the author asks for them. */
export default function VariantReports({ data }: { data: VariantComparison }) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <div className="variant-reports">
      <h4>{t('variants.compare.reports')}</h4>
      <Intro textKey="variants.compare.reportsIntro" />
      <button type="button" className="small secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
        {t(open ? 'variants.compare.hideReports' : 'variants.compare.showReports')}
      </button>
      {open && (
        <div className="variant-sides">
          <Report slug={data.original} name={data.original_title} />
          <Report slug={data.variant} name={data.variant_title} />
        </div>
      )}
    </div>
  )
}
