import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import type { Entity } from '../bibleApi'
import { searchApi, type RenameResult } from '../searchApi'
import { useAction } from '../useApi'
import { ErrorMessage } from './ErrorMessage'
import Intro from './ui/Intro'

/** Renames a Story Bible entry in the entry, every chapter text and the book data. */
export default function RenameEntityForm({
  slug,
  entity,
  onDone,
  onCancel,
}: {
  slug: string
  entity: Entity
  onDone: (result: RenameResult) => void
  onCancel: () => void
}) {
  const { t } = useTranslation()
  const action = useAction()
  const [name, setName] = useState(entity.name)
  const [keepAlias, setKeepAlias] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!confirm(t('search.rename.confirm', { from: entity.name, to: name.trim() }))) return
    const result = await action.run(() =>
      searchApi.rename(slug, entity.id, { new_name: name, keep_alias: keepAlias }),
    )
    if (result) onDone(result)
  }

  return (
    <form className="stack" onSubmit={(e) => void submit(e)}>
      <Intro textKey="search.rename.hint" small />
      <div className="inline-form">
        <input
          aria-label={t('search.rename.newName')}
          maxLength={120}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button type="submit" disabled={action.busy || !name.trim() || name.trim() === entity.name}>
          {action.busy ? t('search.rename.busy') : t('search.rename.submit')}
        </button>
        <button type="button" className="secondary" onClick={onCancel}>
          {t('common.cancel')}
        </button>
      </div>
      <label className="inline">
        <input type="checkbox" checked={keepAlias} onChange={(e) => setKeepAlias(e.target.checked)} />
        {t('search.rename.keepAlias')}
      </label>
      <ErrorMessage error={action.error} />
    </form>
  )
}
