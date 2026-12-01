import { request, json, p, download, type Model } from './api'

// Backup and restore (M14).
// Types come from the generated OpenAPI schema (see api.ts).

export type BackupManifest = Model<'Manifest'>
export type BackupReason = BackupManifest['reason']
export type BackupStats = Model<'ManifestStats'>
export type ArchiveInfo = Model<'ArchiveInfo'>
export type Notice = Model<'Notice'>
export type RestoreResult = Model<'RestoreResult'>
export type BackupSettings = Model<'BackupSettingsOut'>
export type BackupInfo = Model<'BackupInfo'>

export const backupApi = {
  backupSettings: () => request<BackupSettings>('/api/backup/settings'),
  saveBackupSettings: (data: Omit<BackupSettings, 'resolved_folder'>) =>
    request<BackupSettings>('/api/backup/settings', json('PUT', data)),
  inspectArchive: (file: File) => {
    const form = new FormData()
    form.append('file', file)
    return request<ArchiveInfo>('/api/backup/inspect', { method: 'POST', body: form })
  },
  importArchive: (file: File, slug: string, replace: boolean) => {
    const form = new FormData()
    form.append('file', file)
    form.append('slug', slug)
    form.append('replace', String(replace))
    return request<RestoreResult>('/api/backup/import', { method: 'POST', body: form })
  },
  listBackups: (slug: string) => request<BackupInfo[]>(`${p(slug)}/backups`),
  createBackup: (slug: string) => request<BackupInfo>(`${p(slug)}/backups`, { method: 'POST' }),
  restoreBackup: (slug: string, name: string, mode: 'replace' | 'copy') =>
    request<RestoreResult>(`${p(slug)}/backups/${encodeURIComponent(name)}/restore`, json('POST', { mode })),
  exportProject: (slug: string) => download(`${p(slug)}/backup/export`, `${slug}.bookforge.zip`),
}
