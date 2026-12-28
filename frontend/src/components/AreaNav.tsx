import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink } from 'react-router-dom'
import type { Project } from '../api'
import { projectAreas, type ProjectTab } from '../projectTab'

type Props = {
  project: Project
  tabs: ProjectTab[]
  /** The tab whose page, or a page below it, is open */
  open?: ProjectTab
  /** What the open page is about, or which chapter it shows */
  desc?: ReactNode
}

/** The areas of a book with Settings at the right end; below, quieter, the pages of the open area. */
export default function AreaNav({ project, tabs, open, desc }: Props) {
  const { t } = useTranslation()
  const base = `/projects/${encodeURIComponent(project.slug)}`
  const areas = projectAreas(tabs, project)
  const pages = areas.find(({ area }) => area === open?.area)?.pages ?? []
  const settings = tabs.find((tab) => tab.path === 'settings')

  return (
    <>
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
      {(pages.length > 1 || desc) && (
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
          {desc && <p className="tab-desc">{desc}</p>}
        </div>
      )}
    </>
  )
}
