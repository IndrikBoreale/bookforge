import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ArrowDown, ArrowUp, GripVertical, X } from 'lucide-react'
import { jobsApi, type Job } from '../jobsApi'
import { useAction } from '../useApi'
import { isWaiting, useJobs } from '../useJobs'
import { ErrorMessage } from './ErrorMessage'
import JobTitle from './JobTitle'
import InfoTip from './ui/InfoTip'

/** M35: what waits for its turn. The order changes by dragging or with the arrows. */
export default function JobTrayWaiting({ onOpen }: { onOpen: () => void }) {
  const { t } = useTranslation()
  const { list, jobs, show, reload } = useJobs()
  const { run, error } = useAction()
  const [dragged, setDragged] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)
  const [moved, setMoved] = useState('')
  const waiting = jobs.filter(isWaiting)
  if (!list || !waiting.length) return null

  function move(id: number, to: number) {
    const order = waiting.filter((j) => j.queue_id !== id)
    const job = waiting.find((j) => j.queue_id === id)
    if (!list || !job || waiting[to] === job) return
    order.splice(to, 0, job)
    const placed = order.map((j, i) => ({ ...j, place: i + 1 }))
    const before = jobs.findIndex(isWaiting)
    // Shown at once; the answer corrects it if something started meanwhile
    show({ ...list, jobs: [...jobs.slice(0, before), ...placed, ...jobs.slice(before + placed.length)] })
    setMoved(t('queue.moved', { name: t(`ui.job.kind.${job.kind}`), place: to + 1 }))
    void run(async () => {
      try {
        show(await jobsApi.reorder(placed.map((j) => j.queue_id!)))
      } catch (err) {
        await reload()
        throw err
      }
    })
  }

  const drop = () => {
    setDragged(null)
    setOver(null)
  }
  const remove = (job: Job) => void run(async () => show(await jobsApi.remove(job.queue_id!)))

  return (
    <section className="job-section">
      <h4 id="queue-next">
        {t('queue.next')} <InfoTip text={t('queue.nextTip')} />
      </h4>
      <ol className="job-group" aria-labelledby="queue-next">
        {waiting.map((job, i) => {
          const id = job.queue_id!
          const name = [t(`ui.job.kind.${job.kind}`), job.project_title].filter(Boolean).join(' · ')
          return (
            <li
              key={id}
              className={`job-item waiting${dragged === id ? ' dragging' : ''}${over === id && dragged !== id ? ' drop-target' : ''}`}
              draggable={waiting.length > 1}
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = 'move'
                e.dataTransfer.setData('text/plain', String(id))
                setDragged(id)
              }}
              onDragOver={(e) => {
                if (dragged === null) return
                e.preventDefault()
                setOver(id)
              }}
              onDrop={(e) => {
                e.preventDefault()
                if (dragged !== null) move(dragged, i)
                drop()
              }}
              onDragEnd={drop}
            >
              {waiting.length > 1 && (
                <span className="job-grip" title={t('queue.drag')} aria-hidden>
                  <GripVertical size={14} />
                </span>
              )}
              <span className="num muted">{i + 1}.</span>
              <JobTitle job={job} onOpen={onOpen} />
              <span className="job-tools">
                <button type="button" className="small secondary" title={t('queue.up')} aria-label={`${t('queue.up')}: ${name}`} aria-disabled={i === 0} onClick={() => i > 0 && move(id, i - 1)}>
                  <ArrowUp size={14} aria-hidden />
                </button>
                <button type="button" className="small secondary" title={t('queue.down')} aria-label={`${t('queue.down')}: ${name}`} aria-disabled={i === waiting.length - 1} onClick={() => i < waiting.length - 1 && move(id, i + 1)}>
                  <ArrowDown size={14} aria-hidden />
                </button>
                <button type="button" className="small secondary" title={t('queue.remove')} aria-label={`${t('queue.remove')}: ${name}`} onClick={() => remove(job)}>
                  <X size={14} aria-hidden />
                </button>
              </span>
            </li>
          )
        })}
      </ol>
      <p className="sr-only" role="status">{moved}</p>
      <ErrorMessage error={error} />
    </section>
  )
}
