import { useTranslation } from 'react-i18next'
import { useApiData } from '../useApi'
import { variantsApi, type ComparedChapter, type VariantComparison as Comparison, type VersionChapter } from '../variantsApi'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'
import VariantReports from './VariantReports'
import VariantTexts from './VariantTexts'
import '../styles/variants.css'
import Intro from './ui/Intro'

type Field = ComparedChapter['changed'][number]

/** Parts of a chapter's plan in reading order, with their labels. */
const FIELDS: [Field, string][] = [
  ['title', 'outline.title'],
  ['chapter_title', 'variants.compare.field.chapter_title'],
  ['pov', 'outline.pov'],
  ['goal', 'outline.goal'],
  ['events', 'outline.events'],
  ['notes', 'outline.notes'],
  ['target_words', 'outline.targetWords'],
  ['brief', 'variants.compare.field.brief'],
]

/** The plan of one chapter in one version; the parts that differ are marked. */
function Plan({ name, number, side, changed }: { name: string; number: number; side: VersionChapter | null; changed: Field[] }) {
  const { t } = useTranslation()
  // The chapter's own title is only worth a line where it is not the one from the outline
  const fields = FIELDS.filter(
    ([field]) =>
      changed.includes(field) || (side?.[field] && !(field === 'chapter_title' && side.chapter_title === side.title)),
  )
  return (
    <section>
      <h5>{name}</h5>
      {!side ? (
        <p className="muted">{t('variants.compare.noChapter', { number })}</p>
      ) : (
        <>
          <p className="muted small-text">
            {side.status ? t(`chapterStatus.${side.status}`) : t('variants.compare.onlyOutline')}
            {side.words > 0 && ` · ${t('chapters.words', { n: side.words })}`}
          </p>
          {fields.length === 0 && <p className="muted">{t('variants.compare.noPlan')}</p>}
          <dl>
            {fields.map(([field, label]) => (
              <div key={field} className={changed.includes(field) ? 'changed' : undefined}>
                <dt>{t(label)}</dt>
                <dd>{side[field] || '–'}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
    </section>
  )
}

function badge({ original, variant, changed }: ComparedChapter) {
  if (!variant) return 'onlyOriginal'
  if (!original) return 'onlyVariant'
  return changed.length > 0 ? 'changed' : 'same'
}

function ChapterPair({ data, chapter }: { data: Comparison; chapter: ComparedChapter }) {
  const { t } = useTranslation()
  const { number, original, variant, changed } = chapter
  const state = badge(chapter)
  const titles = [original, variant].map((side) => side?.chapter_title || side?.title).filter(Boolean)
  return (
    // Chapters with the same plan start folded, so those that differ stand out
    <details open={state !== 'same'}>
      <summary>
        <strong>{t('chapters.label', { number })}</strong> {[...new Set(titles)].join(' / ')}{' '}
        <span className={`badge${state === 'same' ? '' : ' differs'}`}>{t(`variants.compare.${state}`)}</span>
      </summary>
      <div className="variant-sides">
        <Plan name={data.original_title} number={number} side={original} changed={changed} />
        <Plan name={data.variant_title} number={number} side={variant} changed={changed} />
      </div>
      {(original?.words || variant?.words) ? <VariantTexts data={data} chapter={chapter} /> : null}
    </details>
  )
}

/** A plot variant next to its original from the branch on; texts and reports load on request. */
export default function VariantComparison({ variant }: { variant: string }) {
  const { t } = useTranslation()
  const { data, error } = useApiData(() => variantsApi.comparison(variant), [variant])
  if (!data) return error ? <ErrorMessage error={error} /> : <Skeleton />

  const both = data.chapters.filter((c) => c.original && c.variant)
  const single = data.chapters.length - both.length
  return (
    <section className="card variant-comparison" aria-labelledby="variant-comparison">
      <h3 id="variant-comparison">
        {t('variants.compare.title', { variant: data.variant_title, original: data.original_title })}
      </h3>
      <Intro textKey="variants.compare.intro" params={{ start: data.branch_from }} />
      {data.chapters.length === 0 ? (
        <p>{t('variants.compare.empty')}</p>
      ) : (
        <p>
          {t('variants.compare.differ', { changed: both.filter((c) => c.changed.length > 0).length, both: both.length })}{' '}
          {single > 0 && t('variants.compare.single', { count: single })}
        </p>
      )}
      {data.chapters.map((chapter) => (
        <ChapterPair key={chapter.number} data={data} chapter={chapter} />
      ))}
      <VariantReports data={data} />
    </section>
  )
}
