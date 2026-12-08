/** Short deadline label for preview tiles. Detail pages keep the full text. */
export function shortDeadline(value?: string): string {
  if (!value) return ''
  if (/rolling/i.test(value)) return 'Rolling'
  return value.length > 28 ? `${value.slice(0, 27).trimEnd()}…` : value
}

const DAY_MS = 24 * 60 * 60 * 1000

/** Days from today (UTC) to an ISO YYYY-MM-DD date. Negative means expired. */
export function daysUntil(isoDate?: string | null): number | null {
  if (!isoDate) return null
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(isoDate.trim())
  if (!match) return null
  const due = Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3]))
  if (Number.isNaN(due)) return null
  const now = new Date()
  const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  return Math.ceil((due - today) / DAY_MS)
}

export function isExpired(isoDate?: string | null): boolean {
  const days = daysUntil(isoDate)
  return days !== null && days < 0
}

/**
 * Only allow http(s) links from the database or admin forms. React escapes text
 * but a `javascript:` href would still execute when clicked.
 */
export function safeExternalUrl(value?: string | null): string | undefined {
  if (!value) return undefined
  const raw = value.trim()
  if (!raw) return undefined
  try {
    const url = new URL(raw)
    if (url.protocol !== 'http:' && url.protocol !== 'https:') return undefined
    return url.toString()
  } catch {
    return undefined
  }
}
