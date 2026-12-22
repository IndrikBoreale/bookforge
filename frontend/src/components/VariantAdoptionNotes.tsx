import { useTranslation } from 'react-i18next'
import type { AdoptedVariant, AdoptionPreview } from '../variantsApi'

/** What changes besides the chapters; the same before and after adopting a variant. */
export default function VariantAdoptionNotes({ adoption }: { adoption: AdoptionPreview | AdoptedVariant }) {
  const { t } = useTranslation()
  const lists: [string, string[]][] = [
    [t('variants.adopt.dropped'), adoption.dropped],
    [t('variants.adopt.joined'), adoption.joined],
    [t('variants.adopt.series'), adoption.series_entries],
  ]
  return (
    <>
      {lists.map(
        ([label, names]) =>
          names.length > 0 && (
            <p key={label}>
              {label} {names.join(', ')}
            </p>
          ),
      )}
      {adoption.translation && <p>{t('variants.adopt.translation', { title: adoption.translation })}</p>}
    </>
  )
}
