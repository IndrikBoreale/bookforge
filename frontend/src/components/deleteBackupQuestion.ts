import type { TFunction } from 'i18next'
import { isSafetyBackup, type BackupInfo } from '../backupApi'

/** The question before a backup is deleted for good: which one it is, that a safety backup may be
 * the only way back, and whose it is if it belongs to another book. Both books may have the same
 * title, so it also says when each was created. */
export const deleteBackupQuestion = (
  t: TFunction,
  when: (value: string) => string,
  current: { title: string; created_at: string },
  backup: BackupInfo,
) => {
  const question = t(isSafetyBackup(backup) ? 'backup.confirmDeleteSafety' : 'backup.confirmDelete', {
    date: when(backup.created_at),
    reason: t(`backup.reason.${backup.reason}`),
  })
  if (!backup.other_book) return question
  const whose = t('backup.confirmDeleteOther', {
    other: backup.title,
    otherCreated: backup.book_created_at ? when(backup.book_created_at) : '?',
    title: current.title,
    titleCreated: when(current.created_at),
  })
  return `${question}\n\n${whose}`
}
