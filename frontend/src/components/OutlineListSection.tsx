import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import Collapsible from './ui/Collapsible'

type Props = {
  kind: 'threads' | 'setups'
  /** Null while they load */
  items: { proposed: boolean }[] | null
  error: unknown
  /** Takes no input for now */
  locked: boolean
  children: ReactNode
}

/** The plot threads or the setups: closed once there are any, unless a proposal waits for the author. */
export default function OutlineListSection({ kind, items, error, locked, children }: Props) {
  const { t } = useTranslation()
  const proposed = items?.filter((item) => item.proposed).length ?? 0
  const state = [
    items && (items.length > 0 ? t('outline.stateCount', { count: items.length }) : t('outline.stateNone')),
    proposed > 0 && t('outline.stateProposed', { count: proposed }),
  ]
  return (
    <Collapsible
      id={`outline-${kind}`}
      title={t(`outline.${kind}`)}
      state={state.filter(Boolean).join(', ')}
      tip={t(`outline.${kind}Tip`)}
      reasons={[items?.length === 0, proposed, !!error]}
    >
      <p className="muted">{t(`outline.${kind}Intro`)}</p>
      <div inert={locked}>{children}</div>
    </Collapsible>
  )
}
