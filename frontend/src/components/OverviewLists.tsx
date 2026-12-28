import { ChevronRight } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Chapter } from '../chaptersApi'
import type { Overview, WaitingKind } from '../overviewApi'
import type { Area } from '../projectTab'
import { useFormat } from '../useFormat'

const AREAS: Area[] = ['plan', 'write', 'check', 'publish']
const PAGES: Record<WaitingKind, string> = { bible: 'bible', import_review: 'import-review', timeline: 'timeline', findings: 'book#fixes', book_info: 'book-info' }

/** The way of a book, for one that has no chapter yet. */
export function OverviewAreas({ current }: { current: Area }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="overview-way">
      <h3 id="overview-way">{t('overview.way')}</h3>
      <ol className="overview-areas">
        {AREAS.map((area) => (
          <li key={area} aria-current={area === current ? 'step' : undefined}>
            <strong>{t(`areas.${area}`)}</strong>
            {area === current && <span className="overview-here">{t('overview.here')}</span>}
            <p>{t(`overview.area.${area}`)}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}

export function OverviewChapters({ base, chapters }: { base: string; chapters: Chapter[] }) {
  const { t } = useTranslation()
  const fmt = useFormat()
  return (
    <section aria-labelledby="overview-chapters">
      <h3 id="overview-chapters">{t('tabs.chapters')}</h3>
      <ol className="overview-rows">
        {chapters.map((c) => (
          <li key={c.number}>
            <span className="overview-number" aria-hidden>
              {c.number}
            </span>
            <Link to={`${base}/chapters/${c.number}`}>{c.title || t('chapters.label', { number: c.number })}</Link>
            {c.open_issues > 0 && <span className="badge chapter-issue">{t('chapters.issuesBadge', { count: c.open_issues })}</span>}
            <span className={`badge chapter-${c.status}`}>{t(`chapterStatus.${c.status}`)}</span>
            {c.word_count > 0 && <span className="muted overview-words">{t('overview.words', { words: fmt.number(c.word_count) })}</span>}
          </li>
        ))}
      </ol>
    </section>
  )
}

export function OverviewWaiting({ base, waiting }: { base: string; waiting: Overview['waiting'] }) {
  const { t } = useTranslation()
  return (
    <section aria-labelledby="overview-waiting">
      <h3 id="overview-waiting">{t('overview.waiting.heading')}</h3>
      {waiting.length === 0 ? (
        <p className="muted">{t('overview.waiting.none')}</p>
      ) : (
        <ul className="overview-rows">
          {waiting.map(({ kind, count }) => (
            <li key={kind} className={count == null ? 'unreadable' : undefined}>
              <Link to={`${base}/${PAGES[kind]}`}>
                {count == null ? t(`overview.unreadable.${kind}`) : t(`overview.waiting.${kind}`, { count })}
              </Link>
              <ChevronRight size={15} aria-hidden />
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
