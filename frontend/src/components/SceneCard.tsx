import { ArrowLeft, ArrowRight, Check, Clock, Eye, GripVertical, MapPin, Pencil, Trash2, Users } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import type { Scene } from './sceneFormat'

type Props = {
  scene: Scene
  index: number
  count: number
  editable: boolean
  /** Claude writes a new plan: the scene stays readable but cannot change. */
  frozen: boolean
  editing: boolean
  onEdit: (editing: boolean) => void
  onChange: (scene: Scene) => void
  onMove: (to: number) => void
  onRemove: () => void
}

/** M29: one scene of the scene board: read view, or a small form while it is edited. */
export default function SceneCard({ scene, index, count, editable, frozen, editing, onEdit, onChange, onMove, onRemove }: Props) {
  const { t } = useTranslation()
  if (editing) return <SceneForm scene={scene} index={index} count={count} frozen={frozen} onEdit={onEdit} onChange={onChange} onMove={onMove} onRemove={onRemove} />

  const meta = [
    { icon: Eye, label: t('storyOverview.scene.pov'), value: scene.pov },
    { icon: MapPin, label: t('storyOverview.scene.place'), value: scene.place },
    { icon: Clock, label: t('storyOverview.scene.time'), value: scene.time },
  ].filter((m) => m.value)
  return (
    <div className="scene-view stack">
      <div className="scene-head">
        {editable && <GripVertical size={14} className="scene-grip" aria-hidden />}
        <span className="scene-number">{index + 1}</span>
        <strong className="scene-title">{scene.title}</strong>
        {editable && (
          <button type="button" className="small secondary icon-only" disabled={frozen} onClick={() => onEdit(true)} aria-label={t('storyOverview.board.edit', { n: index + 1 })} title={t('storyOverview.board.edit', { n: index + 1 })}>
            <Pencil size={13} aria-hidden />
          </button>
        )}
      </div>
      {meta.length > 0 && (
        <div className="scene-meta">
          {meta.map(({ icon: Icon, label, value }) => (
            <span key={label} title={label}>
              <Icon size={12} aria-label={label} /> {value}
            </span>
          ))}
        </div>
      )}
      {scene.characters.length > 0 && (
        <div className="scene-meta" title={t('storyOverview.scene.characters')}>
          <span>
            <Users size={12} aria-label={t('storyOverview.scene.characters')} /> {scene.characters.join(', ')}
          </span>
        </div>
      )}
      {scene.summary && <p className="scene-summary">{scene.summary}</p>}
    </div>
  )
}

type FormProps = Pick<Props, 'scene' | 'index' | 'count' | 'frozen' | 'onEdit' | 'onChange' | 'onMove' | 'onRemove'>

/** The edit form keeps what is typed (the plan text normalises spaces and commas). */
function SceneForm({ scene, index, count, frozen, onEdit, onChange, onMove, onRemove }: FormProps) {
  const { t } = useTranslation()
  const [draft, setDraft] = useState(scene)
  const [cast, setCast] = useState(scene.characters.join(', '))
  const set = (patch: Partial<Scene>) => {
    const next = { ...draft, ...patch }
    setDraft(next)
    onChange(next)
  }
  const field = (key: 'pov' | 'place' | 'time') => (
    <input aria-label={t(`storyOverview.scene.${key}`)} placeholder={t(`storyOverview.scene.${key}`)} value={draft[key]} readOnly={frozen} onChange={(e) => set({ [key]: e.target.value })} />
  )
  const tool = (label: string, icon: ReactNode, onClick: () => void, disabled = false) => (
    <button type="button" className="small secondary icon-only" disabled={disabled || frozen} onClick={onClick} aria-label={label} title={label}>
      {icon}
    </button>
  )

  return (
    <div className="scene-form stack">
      <input
        aria-label={t('storyOverview.scene.title')}
        placeholder={t('storyOverview.scene.title')}
        value={draft.title}
        readOnly={frozen}
        autoFocus
        onFocus={(e) => e.currentTarget.select()}
        onChange={(e) => set({ title: e.target.value })}
      />
      <div className="scene-fields">
        {field('pov')}
        {field('place')}
        {field('time')}
        <input
          aria-label={t('storyOverview.scene.characters')}
          placeholder={t('storyOverview.scene.charactersHint')}
          value={cast}
          readOnly={frozen}
          onChange={(e) => {
            setCast(e.target.value)
            set({ characters: e.target.value.split(',').map((c) => c.trim()).filter(Boolean) })
          }}
        />
      </div>
      <textarea
        rows={4}
        aria-label={t('storyOverview.scene.summary')}
        placeholder={t('storyOverview.scene.summary')}
        value={draft.summary}
        readOnly={frozen}
        onChange={(e) => set({ summary: e.target.value })}
      />
      <div className="row spread">
        <div className="row">
          {tool(t('storyOverview.board.earlier'), <ArrowLeft size={14} aria-hidden />, () => onMove(index - 1), index === 0)}
          {tool(t('storyOverview.board.later'), <ArrowRight size={14} aria-hidden />, () => onMove(index + 1), index === count - 1)}
          {tool(t('storyOverview.board.remove'), <Trash2 size={14} aria-hidden />, onRemove)}
        </div>
        <button type="button" className="small" onClick={() => onEdit(false)}>
          <Check size={14} aria-hidden /> {t('storyOverview.board.done')}
        </button>
      </div>
    </div>
  )
}
