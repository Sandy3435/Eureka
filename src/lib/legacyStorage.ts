/*
 * One-time localStorage migration from the old GSP key prefix to Eureka.
 *
 * The app used to persist demo data and mock sessions under `gsp_*` keys. Those
 * keys are now `eureka_*`; copying them once keeps existing local demo accounts
 * and saved items without leaving the old brand in storage.
 */

const LEGACY_KEYS = [
  'users',
  'session',
  'profiles',
  'profile_extras',
  'opps',
  'courses',
  'services',
  'info_sessions',
  'hidden_content',
  'id_map',
  'platform_hidden',
  'sessions',
  'session_rsvps',
  'sprints',
  'enrolled',
  'posts',
  'replies',
  'saved_opps',
  'lesson_progress',
  'notifs',
  'mentor_tracks',
  'bookings',
]

export function migrateLegacyStorageKeys(): void {
  if (typeof window === 'undefined' || !window.localStorage) return
  for (const name of LEGACY_KEYS) {
    const oldKey = `gsp_${name}`
    const newKey = `eureka_${name}`
    try {
      const oldValue = window.localStorage.getItem(oldKey)
      if (oldValue === null) continue
      if (window.localStorage.getItem(newKey) === null) {
        window.localStorage.setItem(newKey, oldValue)
      }
      window.localStorage.removeItem(oldKey)
    } catch {
      // Storage can be unavailable (private mode/quota); the app still works
      // without the migration.
    }
  }
}
