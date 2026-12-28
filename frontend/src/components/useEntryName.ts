import { useTranslation } from 'react-i18next'

/** What an entry of the rail says beside its name: how much waits there, and that input in it is not saved. */
export type EntryNotes = { count: number; unsaved: boolean }

/** The accessible name of an entry with its notes. */
export function useEntryName() {
  const { t } = useTranslation()
  return (title: string, { count, unsaved }: EntryNotes) => {
    const notes = [count > 0 && t('workspace.rail.badge', { count }), unsaved && t('workspace.rail.unsaved')].filter(Boolean)
    return notes.length > 0 ? `${title} (${notes.join(', ')})` : title
  }
}
