import { useTranslation } from 'react-i18next'
import type { AdoptedVariant } from '../variantsApi'
import VariantAdoptionNotes from './VariantAdoptionNotes'

/** What adopting a variant did: its notices and where the backups are. */
export default function VariantAdopted({ result }: { result: AdoptedVariant }) {
  const { t } = useTranslation()
  // Entries that are gone or did not get where they belong, or a variant that is still there
  const attention = result.dropped.length > 0 || result.not_promoted.length > 0 || result.variant_kept
  return (
    <div className={`hint variant-notice${attention ? ' warn' : ''}`}>
      <p>
        <strong>{t('variants.adopt.done', { title: result.title, original_title: result.original_title })}</strong>
      </p>
      {result.variant_kept && <p>{t('variants.adopt.kept')}</p>}
      <VariantAdoptionNotes adoption={result} />
      {result.not_promoted.length > 0 && (
        <p>
          {t('variants.adopt.notPromoted')} {result.not_promoted.join(', ')}
        </p>
      )}
      <p>{t('variants.adopt.backups')}</p>
      <ul>
        {result.backups.map((path) => (
          <li key={path}>{path}</li>
        ))}
      </ul>
    </div>
  )
}
