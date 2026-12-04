import type { ActivityEvent } from '../activityApi'

// Each unit with the number of seconds it spans; the largest that fits is used.
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['week', 604800],
  ['day', 86400],
  ['hour', 3600],
  ['minute', 60],
]

/** "12 min. ago" style text; below a minute "now". */
export function relative(iso: string, lang: string): string {
  const fmt = new Intl.RelativeTimeFormat(lang, { numeric: 'auto', style: 'short' })
  const seconds = (new Date(iso).getTime() - Date.now()) / 1000
  const found = UNITS.find(([, size]) => Math.abs(seconds) >= size)
  return found ? fmt.format(Math.round(seconds / found[1]), found[0]) : fmt.format(0, 'second')
}

/** i18n key of an event's text (a rewrite is a draft that was not generated). */
export function textKey(event: ActivityEvent): string {
  const rewritten = event.kind === 'chapter_drafted' && event.params.version_kind !== 'generated'
  return `activity.kind.${rewritten ? 'chapter_rewritten' : event.kind}`
}
