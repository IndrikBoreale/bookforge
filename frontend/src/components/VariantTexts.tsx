import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { chaptersApi, type DiffSegment } from '../chaptersApi'
import { useApiData } from '../useApi'
import type { ComparedChapter, VariantComparison } from '../variantsApi'
import { DiffText } from './DiffView'
import { ErrorMessage } from './ErrorMessage'
import Skeleton from './ui/Skeleton'

type Props = { data: VariantComparison; chapter: ComparedChapter }

function Texts({ data, chapter }: Props) {
  const { t } = useTranslation()
  const { number, original, variant } = chapter
  const [marked, setMarked] = useState(false)
  const texts = useApiData(() => {
    const load = async (slug: string, words = 0) => (words > 0 ? (await chaptersApi.getChapter(slug, number)).content : '')
    return Promise.all([load(data.original, original?.words), load(data.variant, variant?.words)])
  }, [data, number])
  const [from, to] = texts.data ?? ['', '']
  const diff = useApiData(
    () => (marked ? chaptersApi.diffChapter(data.variant, number, { from_text: from, to_text: to }) : Promise.resolve(null)),
    [marked, from, to],
  )
  if (!texts.data) return texts.error ? <ErrorMessage error={texts.error} /> : <Skeleton />

  const segments = marked ? diff.data?.segments : undefined
  const side = (text: string, hidden: DiffSegment['op']): DiffSegment[] =>
    segments?.filter((s) => s.op !== hidden) ?? [{ op: 'equal', text }]
  return (
    <>
      {from && to && (
        <label className="check">
          <input type="checkbox" checked={marked} onChange={(e) => setMarked(e.target.checked)} />
          {t('variants.compare.mark')}
        </label>
      )}
      {segments?.every((s) => s.op === 'equal') && <p className="muted">{t('diff.noChanges')}</p>}
      <div className="variant-sides">
        {[
          { name: data.original_title, text: from, hidden: 'insert' as const },
          { name: data.variant_title, text: to, hidden: 'delete' as const },
        ].map(({ name, text, hidden }) => (
          <section key={hidden}>
            <h5>{name}</h5>
            {text ? <DiffText segments={side(text, hidden)} mode="inline" /> : <p className="muted">{t('variants.compare.noText')}</p>}
          </section>
        ))}
      </div>
      <ErrorMessage error={diff.error} />
    </>
  )
}

/** The texts of one chapter in both versions, loaded when the author asks for them. */
export default function VariantTexts(props: Props) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  return (
    <>
      <button type="button" className="small secondary" aria-expanded={open} onClick={() => setOpen(!open)}>
        {t(open ? 'variants.compare.hideTexts' : 'variants.compare.showTexts')}
      </button>
      {open && <Texts {...props} />}
    </>
  )
}
