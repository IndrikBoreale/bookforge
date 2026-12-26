/** Words of a text as the editor counts them: letters, joined by hyphens or apostrophes. */
export function countWords(text: string): number {
  return (text.match(/[\p{L}]+(?:[-'’][\p{L}]+)*/gu) ?? []).length
}
