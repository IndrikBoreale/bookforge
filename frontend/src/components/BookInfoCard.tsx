import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import type { BookInfoForm } from '../useBookInfoForm'
import { ErrorMessage } from './ErrorMessage'

/** Details of the book for its title page and matter: author, year, subtitle, imprint and so on. */
export default function BookInfoCard({ info }: { info: BookInfoForm }) {
  const { t } = useTranslation()
  const { form, field, saveInfo, busy, error, saved } = info
  const [currentYear] = useState(() => new Date().getFullYear())

  return (
    <section className="card">
      <h3>{t('book.info')}</h3>
      <form ref={form} className="stack" onSubmit={saveInfo}>
        <div className="row">
          <label className="grow">
            {t('book.author')}
            <input {...field('author')} required />
          </label>
          <label>
            {t('book.year')}
            <input type="number" min={1900} max={2200} placeholder={String(currentYear)} {...field('copyright_year')} />
          </label>
        </div>
        <label>
          {t('book.subtitle')}
          <input {...field('subtitle')} />
        </label>
        <label>
          {t('book.imprint')}
          <textarea rows={4} placeholder={t('book.imprintPlaceholder')} {...field('imprint')} />
        </label>
        <label>
          {t('book.acknowledgements')}
          <textarea rows={3} {...field('acknowledgements')} />
        </label>
        <label>
          {t('book.aboutAuthor')}
          <textarea rows={3} {...field('about_author')} />
        </label>
        <div className="row">
          <button type="submit" disabled={busy}>
            {t('common.save')}
          </button>
          {saved && <span className="good">{t('common.saved')}</span>}
        </div>
        <ErrorMessage error={error} />
      </form>
    </section>
  )
}
