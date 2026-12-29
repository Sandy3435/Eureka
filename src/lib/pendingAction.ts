/** Remember a save intent across the sign-in / registration redirect. */

const PENDING_SAVE_KEY = 'eureka_pending_save_opportunity'

export function queuePendingSave(opportunityId: string): void {
  if (!opportunityId) return
  try {
    window.sessionStorage.setItem(PENDING_SAVE_KEY, opportunityId)
  } catch {
    // Ignore storage failures; the ?save=1 fallback still works on the detail page.
  }
}

export function peekPendingSave(): string | null {
  try {
    return window.sessionStorage.getItem(PENDING_SAVE_KEY)
  } catch {
    return null
  }
}

export function clearPendingSave(): void {
  try {
    window.sessionStorage.removeItem(PENDING_SAVE_KEY)
  } catch {
    // ignore
  }
}

export function takePendingSave(): string | null {
  const value = peekPendingSave()
  clearPendingSave()
  return value
}
