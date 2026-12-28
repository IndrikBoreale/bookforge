import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink } from 'react-router-dom'
import type { projectAreas, ProjectTab } from '../projectTab'

type NavProps = {
  /** Address of the project */
  base: string
  areas: ReturnType<typeof projectAreas>
  /** The tab whose page, or a page below it, is open */
  open?: ProjectTab
  settings?: ProjectTab
}

/** The areas of a book, with Settings at the right end. */
export function AreaNav({ base, areas, open, settings }: NavProps) {
  const { t } = useTranslation()
  return (
    <nav className="tabs areas" aria-label={t('areas.label')}>
      {areas.map(({ area, pages: [first] }) => {
        const active = area === open?.area
        return (
          <Link key={area} to={`${base}/${first.path}`} className={active ? 'active' : undefined} aria-current={active || undefined}>
            {t(`areas.${area}`)}
          </Link>
        )
      })}
      {settings && (
        <NavLink to={`${base}/${settings.path}`} className="area-settings">
          <settings.icon size={15} aria-hidden />
          {t(settings.labelKey)}
        </NavLink>
      )}
    </nav>
  )
}

/** The pages of the open area, if it has several, and `children`; nothing without both. */
export function AreaPages({ base, pages, children }: { base: string; pages: ProjectTab[]; children: ReactNode }) {
  const { t } = useTranslation()
  if (pages.length < 2 && !children) return null
  return (
    <div className="area-row">
      {pages.length > 1 && (
        <nav className="tabs area-pages" aria-label={t('areas.pages')}>
          {pages.map(({ path, labelKey }) => (
            <NavLink key={path} to={`${base}/${path}`}>
              {t(labelKey)}
            </NavLink>
          ))}
        </nav>
      )}
      {children}
    </div>
  )
}
