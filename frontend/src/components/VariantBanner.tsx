import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import type { Project } from '../api'
import { useApiData } from '../useApi'
import { variantsApi } from '../variantsApi'

/** Shown above the tabs of a plot variant: its original and the chapters it shares with it. */
export default function VariantBanner({ project }: { project: Project }) {
  const { t } = useTranslation()
  const original = project.variant_of
  // Until the title is loaded (or if that fails) the link shows the original's slug.
  const { data } = useApiData(() => (original ? variantsApi.overview(project.slug) : Promise.resolve(null)), [original, project.slug])
  if (!original) return null

  const start = project.branch_from ?? 1
  const versions = `/projects/${encodeURIComponent(project.slug)}/variants`
  return (
    <p className="hint">
      {t('variants.banner')}{' '}
      {data?.original_title === null ? (
        t('variants.originalMissing', { slug: original })
      ) : (
        <Link to={`/projects/${encodeURIComponent(original)}`}>{data?.original_title ?? original}</Link>
      )}
      . {start > 1 ? t('variants.shared', { count: start - 1, last: start - 1, start }) : t('variants.sharedNone')}{' '}
      <Link to={versions}>{t('variants.all')}</Link>
      {data?.original_title && (
        <>
          {' · '}
          <Link to={`${versions}?${new URLSearchParams({ compare: project.slug })}`}>{t('variants.compare.with')}</Link>
        </>
      )}
    </p>
  )
}
