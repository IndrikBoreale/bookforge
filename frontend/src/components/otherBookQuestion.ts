import type { TFunction } from 'i18next'

/** The question before a project is replaced with the backup of another book. Both may have the
 * same title, so it also says when each was created. */
export const otherBookQuestion = (
  t: TFunction,
  when: (value: string) => string,
  current: { title: string; created_at: string },
  backup: { title: string; created_at: string; book_created_at?: string | null },
) =>
  t('backup.confirmRestoreOther', {
    date: when(backup.created_at),
    other: backup.title,
    otherCreated: backup.book_created_at ? when(backup.book_created_at) : '?',
    title: current.title,
    titleCreated: when(current.created_at),
  })
