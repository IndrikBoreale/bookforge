import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { BookPlus, FolderOpen } from 'lucide-react'
import type { Project } from '../api'
import { ErrorMessage } from '../components/ErrorMessage'
import HomeBooks from '../components/HomeBooks'
import HomeLastBook from '../components/HomeLastBook'
import { NewEntry, NewMenu, type NewKind } from '../components/HomeNew'
import HomeTotals from '../components/HomeTotals'
import ImportCard from '../components/ImportCard'
import NewBookForm from '../components/NewBookForm'
import NewSeriesForm from '../components/NewSeriesForm'
import SeriesCard from '../components/SeriesCard'
import EmptyState from '../components/ui/EmptyState'
import Skeleton from '../components/ui/Skeleton'
import { useErrorText } from '../components/useErrorText'
import { useCostUpdates } from '../costUpdates'
import type { Page } from '../page'
import { projectsApi } from '../projectsApi'
import '../styles/home.css'
import { keyMissing, useSystemStatus } from '../systemStatus'
import { useApiData } from '../useApi'
import { useBookStats } from '../useBookStats'
import { useFormat } from '../useFormat'

export const page: Page = { path: '/', labelKey: 'nav.projects', descKey: 'navDesc.projects', icon: FolderOpen, navOrder: 10 }

const NONE: Project[] = []

/** Home page: the last book with its next step, all others as covers, "New" and, closed, the totals. */
export default function Dashboard() {
  const { t } = useTranslation()
  const fmt = useFormat()
  const errorText = useErrorText()
  const status = useSystemStatus()
  const { data, error, loading, reload } = useApiData(() => projectsApi.listProjects(), [])
  // A job may have finished a chapter, an import may have added a book
  useCostUpdates(reload)
  const projects = data ?? NONE
  const numbers = useBookStats(data)
  const unreadable = status.health?.unreadable_projects ?? []
  // Known only once the status is there: a damaged book is a book, too
  const empty = data?.length === 0 && (!!status.health || status.offline) && unreadable.length === 0
  // The open forms, the latest first. Without a book the one for the first book is there at once.
  const [chosen, setChosen] = useState<NewKind[] | null>(null)
  const [asked, setAsked] = useState(0)
  const headRef = useRef<HTMLElement>(null)
  const open = chosen ?? (empty ? ['book'] : [])

  const { last } = numbers
  const noGenre = projects.filter((p) => !p.genre)
  const stateOf = (p: Project) => {
    if (numbers.isFailed(p)) return t('ui.statsFailed')
    if (p.finished) return t('series.finished')
    const own = numbers.of(p)
    if (!own) return ' '
    return own.chapters.length ? t('ui.chaptersApproved', { done: own.approved, total: own.chapters.length }) : t('home.state.noChapters')
  }
  const lastWords = last && numbers.of(last)?.words

  return (
    <main className="home">
      <header className="home-head" ref={headRef}>
        <h1>{t('home.heading')}</h1>
        <NewMenu
          filled={data?.length === 0 && open.length === 0}
          onChoose={(kind) => {
            setChosen([kind, ...open.filter((k) => k !== kind)])
            setAsked((n) => n + 1)
          }}
        />
      </header>
      {keyMissing(status) && (
        <p className="hint warn" role="status">
          {t('home.keyMissing')} <Link to="/settings">{t('home.toSettings')}</Link>
        </p>
      )}
      {unreadable.length > 0 && <p className="hint warn">{t('home.unreadable', { folders: unreadable.join(', '), count: unreadable.length })}</p>}
      <ErrorMessage error={error} />

      {open.map((kind, i) => (
        <NewEntry
          key={kind}
          kind={kind}
          asked={i === 0 ? asked : 0}
          // What is typed stays, whatever is loaded meanwhile
          onInput={() => setChosen((now) => now ?? open)}
          onClose={() => {
            setChosen(open.filter((k) => k !== kind))
            setAsked(0)
            headRef.current?.querySelector('button')?.focus()
          }}
        >
          {(onBusy) => (
            <>
              {kind === 'book' && <NewBookForm quiet={i > 0} onCreated={reload} onBusy={onBusy} />}
              {kind === 'series' && <NewSeriesForm projects={projects} quiet={i > 0} onCreated={reload} onBusy={onBusy} />}
              {kind === 'import' && <ImportCard onImported={() => void reload()} onBusy={onBusy} />}
            </>
          )}
        </NewEntry>
      ))}

      {(data ? projects.length > 0 && !last : loading) && <Skeleton height={256} />}
      {empty && open.length === 0 && <EmptyState icon={BookPlus} title={t('ui.noProjects')} text={t('ui.noProjectsHint')} />}
      {last && (
        <HomeLastBook
          key={last.slug}
          project={last}
          state={[stateOf(last), lastWords && t('ui.words', { n: fmt.number(lastWords) })].filter(Boolean).join(' · ')}
          quiet={open.length > 0}
        />
      )}
      {numbers.failed.length > 0 && (
        <p className="error" role="alert">
          {t('ui.statsPartial', { titles: numbers.failed.map((f) => f.project.title).join(', ') })} {errorText(numbers.failed[0].error)}{' '}
          <button type="button" className="small secondary" disabled={numbers.loading} onClick={() => void numbers.reload()}>
            {t('ui.statsRetry')}
          </button>
        </p>
      )}
      {/* All of them until the last one is known: one slow book must not hide the others */}
      <HomeBooks projects={projects.filter((p) => p !== last)} stateOf={stateOf} />
      {noGenre.length > 0 && <p className="hint warn">{t('projects.legacyHint', { titles: noGenre.map((p) => p.title).join(', ') })}</p>}
      <SeriesCard />
      {projects.length > 0 && <HomeTotals projects={projects} numbers={numbers} />}
    </main>
  )
}
