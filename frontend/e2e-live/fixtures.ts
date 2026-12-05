// Shared helpers of the opt-in live suite (real Claude, real cost; docs/setup.md, "Live Claude
// tests"). Reuses the offline suite's i18n lookup and API helper (../e2e/fixtures.ts).
// - Every test is skipped unless BOOKFORGE_LIVE_CLAUDE=1; then the backend must report a key.
// - Cost cap: BOOKFORGE_LIVE_BUDGET_USD (default 3). Each test project gets it as its budget, so
//   the backend blocks further Claude calls once it is used up, and the budget confirmation is
//   declined. A test is skipped when the whole run has already spent the cap. One call may cross
//   the cap before the block applies.
// - Assertions are structural (names found, word share, scene breaks, language), never wording.
import { test as base, expect } from '@playwright/test'
import { Api, t, tPattern } from '../e2e/fixtures.ts'

export const LIVE = process.env.BOOKFORGE_LIVE_CLAUDE === '1'
export const CAP_USD = Number(process.env.BOOKFORGE_LIVE_BUDGET_USD ?? '3')

/** The live API helper: projects with the run's budget, plus hand-written chapters. */
export class LiveApi extends Api {
  /** A new German fantasy project with `script`, capped at the run's budget; returns its slug. */
  async liveProject(title: string, script: string): Promise<string> {
    const slug = await this.newProject(title, script)
    await this.call('PUT', `/projects/${slug}/costs/budget`, { limit_usd: CAP_USD })
    return slug
  }

  /** Total spend of this run (the data folder is fresh, so all of it is this run's). */
  async spent(): Promise<number> {
    const costs = await this.call<{ total: { cost_usd: number } }>('GET', '/costs')
    return costs.total.cost_usd
  }

  /** Outline entries and planned chapters without Claude. */
  async plan(slug: string, entries: { title: string; goal: string; events: string }[], words = 600) {
    const outline = entries.map((entry) => ({ ...entry, pov: 'Mara', target_words: words }))
    await this.call('PUT', `/projects/${slug}/outline`, {
      entries: outline,
      target_chapters: outline.length,
    })
    await this.call('POST', `/projects/${slug}/chapters/planning`)
  }

  /** Stores `text` as the chapter's content (no Claude), then checks and accepts it. */
  async writeAndApprove(slug: string, number: number, text: string): Promise<void> {
    await this.call('PUT', `/projects/${slug}/chapters/${number}/content`, { content: text })
    await this.approveChapter(slug, number)
  }

  async content(slug: string, number: number): Promise<string> {
    const chapter = await this.call<{ content: string }>(
      'GET',
      `/projects/${slug}/chapters/${number}`,
    )
    return chapter.content
  }
}

export function words(text: string): number {
  return text.split(/\s+/).filter(Boolean).length
}

/** How many of `stopwords` occur as whole words in `text`, case-insensitive. */
export function countWords(text: string, stopwords: string[]): number {
  const pattern = new RegExp(`\\b(?:${stopwords.join('|')})\\b`, 'gi')
  return text.match(pattern)?.length ?? 0
}

export const GERMAN = ['und', 'der', 'die', 'das', 'nicht', 'sie', 'ein', 'eine', 'mit', 'war']
export const ENGLISH = ['and', 'the', 'not', 'she', 'with', 'was', 'her', 'had', 'his', 'of']

export const test = base.extend<{ api: LiveApi; budgetGuard: void }>({
  page: async ({ page }, provide) => {
    // Accept cost confirmations, but never pay past the run's budget.
    const overBudget = tPattern('costs.budgetConfirm')
    page.on('dialog', (dialog) =>
      void (overBudget.test(dialog.message()) ? dialog.dismiss() : dialog.accept()),
    )
    await provide(page)
  },
  api: async ({ request }, provide) => {
    await provide(new LiveApi(request))
  },
  budgetGuard: [
    async ({ api }, provide, testInfo) => {
      testInfo.skip(!LIVE, 'Live Claude suite: set BOOKFORGE_LIVE_CLAUDE=1 to run it (costs money).')
      const health = await api.call<{ api_key_configured: boolean }>('GET', '/health')
      expect(health.api_key_configured, 'ANTHROPIC_API_KEY is not set').toBeTruthy()
      const before = await api.spent()
      testInfo.skip(before >= CAP_USD, `Budget of $${CAP_USD} used up ($${before.toFixed(2)})`)
      await provide()
      const after = await api.spent()
      console.log(`[live] ${testInfo.title}: $${(after - before).toFixed(2)}, run $${after.toFixed(2)} of $${CAP_USD}`)
    },
    { auto: true },
  ],
})

export { expect, t, tPattern }
