import { useState } from 'react'
import type { DraftEvent, DraftPhase, DraftUsage } from '../chaptersApi'

export type DraftProgressState = {
  phase: DraftPhase | null
  /** 0-based index of the scene being written (counted from scene breaks) */
  scene: number
  usage: DraftUsage | null
  startedAt: number | null
}

const IDLE: DraftProgressState = { phase: null, scene: 0, usage: null, startedAt: null }

/** Live state of a streamed draft for the writing view (M25): phase, current scene, final usage. */
export function useDraftProgress() {
  const [state, setState] = useState<DraftProgressState>(IDLE)
  return {
    state,
    start: () => setState({ ...IDLE, startedAt: Date.now() }),
    handle(event: DraftEvent) {
      // A page that joins later counts from the start, too
      if (event.type === 'started') setState((s) => ({ ...s, startedAt: Date.parse(event.at) }))
      else if (event.type === 'phase') setState((s) => ({ ...s, phase: event.phase }))
      else if (event.type === 'scene') setState((s) => ({ ...s, scene: event.index }))
      else if (event.type === 'usage') setState((s) => ({ ...s, usage: event }))
    },
  }
}
