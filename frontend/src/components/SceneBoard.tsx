import { Plus } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { BookLanguage } from '../api'
import SceneCard from './SceneCard'
import { emptyScene, parseScenes, renderScenes, type Scene } from './sceneFormat'
import '../styles/storyOverview.css'

type Props = {
  beats: string
  setBeats: (beats: string) => void
  /** Only while the plan is open (status planned) */
  editable: boolean
  /** Claude writes a new plan: until it arrives this one stays readable but cannot change. */
  generating: boolean
  language: BookLanguage
  placeholder: string
}

/**
 * M29: the scene plan as cards that can be reordered by drag and drop (or the arrow buttons
 * of a card being edited) and edited in place. Every change writes the plan text in its
 * canonical form; saving stays with the chapter's save button. A plan in another form
 * (written by hand) is shown and edited as text.
 */
export default function SceneBoard({ beats, setBeats, editable, generating, language, placeholder }: Props) {
  const { t } = useTranslation()
  const noteId = useId()
  const scenes = parseScenes(beats)
  const [asText, setAsText] = useState(false)
  const [editing, setEditing] = useState<number | null>(null)
  const [dragged, setDragged] = useState<number | null>(null)
  const [over, setOver] = useState<number | null>(null)
  // The plan as the board wrote it last. Another one (generated, reloaded) closes the open card:
  // its form keeps its own input and would write that into the new plan. So does the plan's approval.
  const [known, setKnown] = useState(beats)
  if (beats !== known) {
    setKnown(beats)
    setEditing(null)
  }
  if (!editable && editing !== null) setEditing(null)
  const board = scenes !== null && !asText

  const change = (next: string) => {
    if (generating) return // e.g. a card dropped after the generation started
    setKnown(next)
    setBeats(next)
  }
  const save = (next: Scene[]) => change(renderScenes(next, language))
  const move = (from: number, to: number) => {
    if (!scenes || from === to) return
    const next = [...scenes]
    const [scene] = next.splice(from, 1)
    next.splice(to, 0, scene)
    save(next)
    if (editing === from) setEditing(to)
  }

  return (
    <div className="scene-board stack">
      <div className="row spread">
        <span className="row">
          {t('chapter.beats')}
          <span id={noteId} className="muted" role="status">{generating && t('chapter.generatingBeats')}</span>
        </span>
        <div className="chips" role="group" aria-label={t('storyOverview.board.view')}>
          <button type="button" className={`chip${board ? ' active' : ''}`} disabled={scenes === null} aria-pressed={board} onClick={() => setAsText(false)}>
            {t('storyOverview.board.cards')}
          </button>
          <button type="button" className={`chip${board ? '' : ' active'}`} aria-pressed={!board} onClick={() => setAsText(true)}>
            {t('storyOverview.board.text')}
          </button>
        </div>
      </div>
      {!board ? (
        <>
          <textarea rows={8} value={beats} disabled={!editable} readOnly={generating} aria-describedby={noteId} onChange={(e) => change(e.target.value)} placeholder={placeholder} aria-label={t('chapter.beats')} />
          {scenes === null && editable && beats.trim() && <span className="muted">{t('storyOverview.board.freeText')}</span>}
        </>
      ) : (
        <ol className="scene-cards">
          {scenes.map((scene, i) => (
            <li
              key={i}
              className={`scene-card${dragged === i ? ' dragging' : ''}${over === i && dragged !== i ? ' drop-target' : ''}`}
              draggable={editable && !generating && editing === null}
              onDragStart={(e) => {
                e.dataTransfer.effectAllowed = 'move'
                e.dataTransfer.setData('text/plain', String(i))
                setDragged(i)
              }}
              onDragOver={(e) => {
                if (dragged === null) return
                e.preventDefault()
                setOver(i)
              }}
              onDrop={(e) => {
                e.preventDefault()
                if (dragged !== null) move(dragged, i)
                setDragged(null)
                setOver(null)
              }}
              onDragEnd={() => {
                setDragged(null)
                setOver(null)
              }}
            >
              <SceneCard
                scene={scene}
                index={i}
                count={scenes.length}
                editable={editable}
                frozen={generating}
                editing={editing === i}
                onEdit={(on) => setEditing(on ? i : null)}
                onChange={(changed) => save(scenes.map((s, j) => (j === i ? changed : s)))}
                onMove={(to) => move(i, to)}
                onRemove={() => {
                  save(scenes.filter((_, j) => j !== i))
                  setEditing(null)
                }}
              />
            </li>
          ))}
          {editable && (
            <li className="scene-card scene-add">
              <button
                type="button"
                className="secondary"
                disabled={generating}
                onClick={() => {
                  save([...scenes, { ...emptyScene(), title: t('storyOverview.board.newScene') }])
                  setEditing(scenes.length)
                }}
              >
                <Plus size={15} aria-hidden /> {t('storyOverview.board.add')}
              </button>
            </li>
          )}
          {scenes.length === 0 && <li className="muted scene-empty">{editable ? placeholder : t('storyOverview.board.empty')}</li>}
        </ol>
      )}
    </div>
  )
}
