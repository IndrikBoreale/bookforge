import { outlineApi, type PlotThread, type Setup, type SetupInput } from '../outlineApi'
import { useCrudList } from '../useCrudList'
import { chapterText, chapterValue } from './outlineChapters'

// The lists of plot threads and setups. Their state is held by the tab, not by the cards: it asks
// before Claude replaces a proposal that is being edited.

export type ThreadDraft = { title: string; description: string; open: string; resolve: string }

const emptyThread = (): ThreadDraft => ({ title: '', description: '', open: '', resolve: '' })

const threadPayload = (d: ThreadDraft) => ({
  title: d.title.trim(),
  description: d.description,
  planned_open_chapter: chapterValue(d.open),
  planned_resolve_chapter: chapterValue(d.resolve),
})

const threadDraft = (thread: PlotThread): ThreadDraft => ({
  title: thread.title,
  description: thread.description,
  open: chapterText(thread.planned_open_chapter),
  resolve: chapterText(thread.planned_resolve_chapter),
})

export const useThreadList = (slug: string, reload: () => Promise<unknown>) =>
  useCrudList<PlotThread, ThreadDraft, Partial<PlotThread>>({
    create: (data) => outlineApi.createThread(slug, data),
    update: (id, data) => outlineApi.updateThread(slug, id, data),
    remove: (id) => outlineApi.deleteThread(slug, id),
    emptyDraft: emptyThread,
    toDraft: threadDraft,
    toPayload: threadPayload,
    reload,
  })

export type SetupDraft = { description: string; payoff: string; planted: string; payoffChapter: string; threadId: string }

const emptySetup = (): SetupDraft => ({ description: '', payoff: '', planted: '', payoffChapter: '', threadId: '' })

const setupPayload = (d: SetupDraft) => ({
  description: d.description.trim(),
  payoff: d.payoff,
  planted_chapter: chapterValue(d.planted),
  payoff_chapter: chapterValue(d.payoffChapter),
  thread_id: d.threadId ? Number(d.threadId) : null,
})

const setupDraft = (setup: Setup): SetupDraft => ({
  description: setup.description,
  payoff: setup.payoff,
  planted: chapterText(setup.planted_chapter),
  payoffChapter: chapterText(setup.payoff_chapter),
  threadId: setup.thread_id ? String(setup.thread_id) : '',
})

export const useSetupList = (slug: string, reload: () => Promise<unknown>) =>
  useCrudList<Setup, SetupDraft, Partial<SetupInput>>({
    create: (data) => outlineApi.createSetup(slug, data),
    update: (id, data) => outlineApi.updateSetup(slug, id, data),
    remove: (id) => outlineApi.deleteSetup(slug, id),
    emptyDraft: emptySetup,
    toDraft: setupDraft,
    toPayload: setupPayload,
    reload,
  })
