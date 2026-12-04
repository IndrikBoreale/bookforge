// Collects the error codes the backend can send to the UI, for scripts/check-i18n.mjs.
// Found are:
// - every code-shaped string literal among the positional arguments of a raise helper
//   (`AppError`, `not_found`, `conflict`, `bad_request`, `require_original`, `.acquire`,
//   `.guard`), including both branches of a conditional; keyword arguments such as
//   `path="project.db"` are skipped;
// - `"error": "x.y"` and `"code": "x"` dict literals (a dict with `"type": "status"` is a
//   progress text, looked up as `progress.<code>`);
// - codes listed in a `# i18n-codes: a.b c.d` comment, for codes built from variables or
//   f-strings.
// Each result is { code, file, section } with section `errors` or `progress`.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const CALL = /(?:\b(?:AppError|not_found|conflict|bad_request|require_original)|\.(?:acquire|guard))\(/g
const CODE = /^[a-z][a-z0-9_]*(?:\.[a-z0-9_]+)*$/
const DICT_CODE = /["'](code|error)["']\s*:\s*["']([a-z][\w.]*)["']/g
const MARKER = /#\s*i18n-codes:\s*(.+)$/gm
const STRING = /(?<![\w"'])([rRbBuUfF]{0,2})(["'])((?:\\.|(?!\2)[^\\\n])*)\2/g

// Returns the text between the parenthesis at `open` and its partner, or null if unbalanced.
function callBody(text, open) {
  let depth = 0
  for (let i = open; i < text.length && i < open + 4000; i++) {
    const ch = text[i]
    if (ch === '"' || ch === "'") {
      const end = text.indexOf(ch, i + 1)
      if (end < 0) return null
      i = end
    } else if (ch === '#') {
      i = text.indexOf('\n', i)
      if (i < 0) return null
    } else if (ch === '(' || ch === '[' || ch === '{') depth++
    else if (ch === ')' || ch === ']' || ch === '}') {
      depth--
      if (depth === 0) return text.slice(open + 1, i)
    }
  }
  return null
}

// Splits a call body into its top-level arguments.
function splitArgs(body) {
  const args = []
  let depth = 0
  let start = 0
  for (let i = 0; i < body.length; i++) {
    const ch = body[i]
    if (ch === '"' || ch === "'") {
      const end = body.indexOf(ch, i + 1)
      if (end < 0) break
      i = end
    } else if ('([{'.includes(ch)) depth++
    else if (')]}'.includes(ch)) depth--
    else if (ch === ',' && depth === 0) {
      args.push(body.slice(start, i))
      start = i + 1
    }
  }
  args.push(body.slice(start))
  return args.map((arg) => arg.trim()).filter(Boolean)
}

// Code-shaped literals at the top level of an argument (`"a.b" if x else "a.c"`), not the ones
// nested in a call or subscript such as `outcome.get("error")`.
function literals(arg) {
  const found = []
  let top = arg
  for (let prev = ''; prev !== top; ) [prev, top] = [top, top.replace(/\([^()]*\)|\[[^[\]]*\]|\{[^{}]*\}/g, '()')]
  for (const [, prefix, , value] of top.matchAll(STRING)) {
    if (!/[fF]/.test(prefix) && CODE.test(value)) found.push(value)
  }
  return found
}

export function backendCodes(root) {
  const result = []
  for (const file of readdirSync(root, { recursive: true })) {
    if (!file.endsWith('.py')) continue
    const text = readFileSync(join(root, file), 'utf8')
    const add = (code, section = 'errors') => result.push({ code, file, section })
    for (const match of text.matchAll(CALL)) {
      const body = callBody(text, match.index + match[0].length - 1)
      if (body === null) continue
      for (const arg of splitArgs(body)) {
        if (/^\*{0,2}\w+\s*=(?!=)/.test(arg)) continue
        for (const code of literals(arg)) add(code)
      }
    }
    for (const match of text.matchAll(DICT_CODE)) {
      const [, key, code] = match
      if (key === 'error' && !code.includes('.')) continue
      const open = text.lastIndexOf('{', match.index)
      const status = key === 'code' && /["']type["']\s*:\s*["']status["']/.test(text.slice(open, match.index))
      add(code, status ? 'progress' : 'errors')
    }
    for (const [, list] of text.matchAll(MARKER)) {
      for (const code of list.trim().split(/\s+/)) add(code)
    }
  }
  return result
}
