import type { BookLanguage } from '../api'

/** M29: one scene of a chapter's scene plan, as the scene board edits it. */
export type Scene = {
  title: string
  pov: string
  place: string
  time: string
  characters: string[]
  summary: string
}

type Field = 'pov' | 'place' | 'time' | 'characters'

// Labels inside the scene plan are book content in the book's language and must match
// backend/app/prompts/<lang>/generation.yaml (section `scenes`), which writes the same form.
const LABELS: Record<BookLanguage, Record<Field, string>> = {
  de: { pov: 'POV', place: 'Ort', time: 'Zeit', characters: 'Figuren' },
  en: { pov: 'POV', place: 'Place', time: 'Time', characters: 'Characters' },
}
const FIELDS: Field[] = ['pov', 'place', 'time', 'characters']
const BY_LABEL = new Map<string, Field>(
  Object.values(LABELS).flatMap((labels) => FIELDS.map((f) => [labels[f].toLowerCase(), f] as [string, Field])),
)
const HEAD = /^\d+\.\s+\*\*(.+?)\*\*$/

export const emptyScene = (): Scene => ({ title: '', pov: '', place: '', time: '', characters: [], summary: '' })

/** The field line `POV: Mara | Ort: Hafen`, or null if the line is something else. */
function parseMeta(line: string): Partial<Scene> | null {
  const meta: Partial<Scene> = {}
  for (const part of line.split(' | ')) {
    const at = part.indexOf(':')
    const field = at > 0 ? BY_LABEL.get(part.slice(0, at).trim().toLowerCase()) : undefined
    if (!field) return null
    const value = part.slice(at + 1).trim()
    if (field === 'characters') meta.characters = value.split(',').map((c) => c.trim()).filter(Boolean)
    else meta[field] = value
  }
  return meta
}

/**
 * Scenes of a scene plan in the canonical form (see backend `generation/scenes.py`):
 * `1. **Title**`, an optional field line, then the summary, scenes separated by a blank line.
 * Null when the text has another form (written by hand or before M29); empty text is no scene.
 */
export function parseScenes(beats: string): Scene[] | null {
  const text = beats.replace(/\r\n/g, '\n').trim()
  if (!text) return []
  const scenes: Scene[] = []
  for (const block of text.split(/\n[ \t]*\n/)) {
    const [head, ...rest] = block.split('\n').map((l) => l.trim())
    const match = HEAD.exec(head)
    if (!match) return null
    const lines = rest.filter(Boolean)
    const meta = lines.length ? parseMeta(lines[0]) : null
    scenes.push({ ...emptyScene(), title: match[1].trim(), ...meta, summary: (meta ? lines.slice(1) : lines).join('\n') })
  }
  return scenes
}

const oneLine = (text: string) => text.replace(/\|/g, '/').replace(/\*\*/g, '').split(/\s+/).filter(Boolean).join(' ')

/** Writes scenes in the canonical form, exactly as the backend does. */
export function renderScenes(scenes: Scene[], language: BookLanguage): string {
  const labels = LABELS[language] ?? LABELS.de
  return scenes
    .map((scene, i) => {
      const values: [Field, string][] = [
        ['pov', scene.pov],
        ['place', scene.place],
        ['time', scene.time],
        ['characters', scene.characters.map(oneLine).filter(Boolean).join(', ')],
      ]
      const meta = values
        .filter(([, v]) => v.trim())
        .map(([f, v]) => `${labels[f]}: ${oneLine(v)}`)
        .join(' | ')
      const summary = scene.summary
        .split('\n')
        .map((l) => l.trim())
        .filter(Boolean)
        .map((l) => `   ${l}`)
      return [`${i + 1}. **${oneLine(scene.title) || '…'}**`, ...(meta ? [`   ${meta}`] : []), ...summary].join('\n')
    })
    .join('\n\n')
}
