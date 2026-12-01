/** Selects a passage in the chapter editor and scrolls it into the visible area. */
export function selectInEditor(el: HTMLTextAreaElement | null, offset: number, length: number, textLength: number) {
  if (!el) return
  el.focus()
  el.setSelectionRange(offset, offset + length)
  el.scrollTop = Math.max(0, (offset / Math.max(1, textLength)) * el.scrollHeight - el.clientHeight / 3)
}
