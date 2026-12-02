/** Short deadline label for preview tiles. Detail pages keep the full text. */
export function shortDeadline(value?: string): string {
  if (!value) return ''
  if (/rolling/i.test(value)) return 'Rolling'
  return value.length > 28 ? `${value.slice(0, 27).trimEnd()}…` : value
}
