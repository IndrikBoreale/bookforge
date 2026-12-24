import type { Reporter, TestCase, TestResult, TestStep } from '@playwright/test/reporter'
// Temporary: where do slow tests wait in CI?
export default class StepTimes implements Reporter {
  onTestEnd(test: TestCase, result: TestResult) {
    if (result.duration < 4000) return
    const lines = [`## ${result.duration} w${result.parallelIndex} ${test.title}`]
    const walk = (s: TestStep, depth: number) => {
      if (s.duration > 500) lines.push(`#${String(s.duration).padStart(6)} ${' '.repeat(depth)}${s.title.slice(0, 90)} :${s.location?.line ?? ''}`)
      s.steps.forEach((x) => walk(x, depth + 1))
    }
    result.steps.forEach((s) => walk(s, 0))
    console.log(lines.join('\n'))
  }
}
