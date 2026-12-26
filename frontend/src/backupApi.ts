import { request, json, p, del, download, upload, type Model, post } from './api'

// Backup and restore (M14).
// Types come from the generated OpenAPI schema (see api.ts).

export type BackupManifest = Model<'Manifest'>
export type ArchiveInfo = Model<'ArchiveInfo'>
export type Notice = Model<'Notice'>
export type RestoreResult = Model<'RestoreResult'>
export type BackupSettings = Model<'BackupSettingsOut'>
export type BackupInfo = Model<'BackupInfo'>
export type BackupStatus = Model<'BackupStatus'>

/** Made before a version of a book was replaced or deleted, so perhaps the only copy of it. */
export const isSafetyBackup = ({ reason }: BackupInfo) => reason.startsWith('pre-')

export const backupApi = {
  backupSettings: () => request<BackupSettings>('/api/backup/settings'),
  saveBackupSettings: (data: Omit<BackupSettings, 'resolved_folder'>) =>
    request<BackupSettings>('/api/backup/settings', json('PUT', data)),
  inspectArchive: (file: File) => upload<ArchiveInfo>('/api/backup/inspect', { file }),
  /** `otherBook` confirms that the project may be replaced with another book. */
  importArchive: (file: File, slug: string, replace: boolean, otherBook: boolean) =>
    upload<RestoreResult>('/api/backup/import', {
      file,
      slug,
      replace: String(replace),
      other_book: String(otherBook),
    }),
  /** Answers at once: the backup folder is not looked at. */
  status: (slug: string) => request<BackupStatus>(`${p(slug)}/backup-status`),
  listBackups: (slug: string) => request<BackupInfo[]>(`${p(slug)}/backups`),
  createBackup: (slug: string) => post<BackupInfo>(`${p(slug)}/backups`),
  /** For good: there is no way back. */
  deleteBackup: (slug: string, name: string) => del(`${p(slug)}/backups/${encodeURIComponent(name)}`),
  /** `otherBook` as above. */
  restoreBackup: (slug: string, name: string, mode: 'replace' | 'copy', otherBook: boolean) =>
    request<RestoreResult>(
      `${p(slug)}/backups/${encodeURIComponent(name)}/restore`,
      json('POST', { mode, other_book: otherBook }),
    ),
  exportProject: (slug: string) => download(`${p(slug)}/backup/export`, `${slug}.bookforge.zip`),
}
