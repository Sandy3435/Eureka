/** Navigation helpers for preserving directory context and post-auth return paths. */

export const LAST_DISCOVERY_KEY = 'eureka_last_discovery_url'

/** Accept only same-origin relative paths (blocks open redirects like //evil.com). */
export function safeNextPath(raw: string | null | undefined, fallback = '/'): string {
  if (!raw) return fallback
  const value = raw.trim()
  if (!value.startsWith('/') || value.startsWith('//') || value.startsWith('/\\')) return fallback
  if (/[\r\n\t]/.test(value)) return fallback
  return value
}

/** Where to go once an auth action succeeds. Signup runs onboarding first. */
export function postAuthPath(mode: 'login' | 'signup', nextRaw?: string | null): string {
  const next = safeNextPath(nextRaw, '')
  if (mode === 'signup') {
    return next ? `/onboarding?next=${encodeURIComponent(next)}` : '/onboarding'
  }
  return next || '/'
}

/** Append `next` (and optional extra params) to an auth path. */
export function withNext(path: '/login' | '/signup', next?: string | null): string {
  const clean = safeNextPath(next, '')
  if (!clean) return path
  const params = new URLSearchParams({ next: clean })
  return `${path}?${params.toString()}`
}

export function rememberDiscoveryUrl(url: string): void {
  const clean = safeNextPath(url, '')
  if (!clean || !clean.startsWith('/opportunities')) return
  try {
    window.sessionStorage.setItem(LAST_DISCOVERY_KEY, clean)
  } catch {
    // sessionStorage can be unavailable in privacy modes; the URL state still works.
  }
}

export function lastDiscoveryUrl(): string | null {
  try {
    const raw = window.sessionStorage.getItem(LAST_DISCOVERY_KEY)
    return raw ? safeNextPath(raw, '') || null : null
  } catch {
    return null
  }
}

/** Resolve the "Back" destination from history state, then last directory URL. */
export function backDestination(state: unknown): string {
  const from =
    state && typeof state === 'object' && 'from' in state
      ? (state as { from?: unknown }).from
      : undefined
  if (typeof from === 'string') {
    const clean = safeNextPath(from, '')
    if (clean.startsWith('/opportunities')) return clean
  }
  return lastDiscoveryUrl() ?? '/opportunities'
}

/** Build a location.state payload that carries the current directory URL. */
export function fromState(pathname: string, search: string): { from: string } {
  const from = safeNextPath(`${pathname}${search}`, '/opportunities')
  return { from }
}
