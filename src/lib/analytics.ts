/*
 * Lightweight, privacy-conscious product analytics.
 *
 * Events append to Supabase `analytics_events` (see
 * supabase/migrations/20261227000000_automation_analytics.sql). Only an opaque
 * random anonymous id, the event name, optional content id, source surface and
 * small metadata are stored. No free-text profile data is sent.
 *
 * Normal events go through the Supabase client (which attaches the signed-in
 * session so `auth.uid()` fills user_id). Outbound click events use a keepalive
 * fetch so the request survives navigation to the official application page.
 */

import { isSupabaseConfigured, supabase, supabaseAnonKey, supabaseUrl } from './supabase'

const ANON_ID_KEY = 'eureka_anon_id'

export type AnalyticsEventName =
  | 'page_view'
  | 'opportunity_view'
  | 'opportunity_search'
  | 'opportunity_filter'
  | 'opportunity_save'
  | 'opportunity_unsave'
  | 'opportunity_apply_click'
  | 'opportunity_share'
  | 'opportunity_open'
  | 'discover_open'
  | 'signup_cta_click'
  | 'login_cta_click'
  | 'mentorship_cta_click'
  | 'public_opportunity_apply_prompt'

export interface TrackOptions {
  entityType?: 'opportunity' | 'sprint' | 'course' | 'service' | 'session' | 'page' | 'search' | string
  entityId?: string
  source?: string
  metadata?: Record<string, string | number | boolean | null | undefined>
  /** Use a keepalive request (for clicks that immediately navigate away). */
  immediate?: boolean
}

function anonId(): string {
  try {
    const existing = localStorage.getItem(ANON_ID_KEY)
    if (existing) return existing
    const created =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : `anon_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`
    localStorage.setItem(ANON_ID_KEY, created)
    return created
  } catch {
    return ''
  }
}

function sanitizeMetadata(meta: TrackOptions['metadata']): Record<string, string | number | boolean | null> {
  const out: Record<string, string | number | boolean | null> = {}
  for (const [key, value] of Object.entries(meta ?? {})) {
    if (value === undefined) continue
    out[key.slice(0, 32)] =
      typeof value === 'string' ? value.slice(0, 200) : value
  }
  return out
}

export function trackEvent(eventName: AnalyticsEventName, options: TrackOptions = {}): void {
  if (!isSupabaseConfigured) return
  const payload = {
    event_name: eventName.slice(0, 64),
    anon_id: anonId().slice(0, 64),
    entity_type: (options.entityType ?? '').slice(0, 40),
    entity_id: String(options.entityId ?? '').slice(0, 128),
    source: (options.source ?? 'app').slice(0, 64),
    metadata: sanitizeMetadata(options.metadata),
  }
  try {
    if (options.immediate) {
      void fetch(`${supabaseUrl}/rest/v1/analytics_events`, {
        method: 'POST',
        keepalive: true,
        headers: {
          apikey: supabaseAnonKey,
          Authorization: `Bearer ${supabaseAnonKey}`,
          'Content-Type': 'application/json',
          Prefer: 'return=minimal',
        },
        body: JSON.stringify(payload),
      }).catch(() => undefined)
      return
    }
    void supabase.from('analytics_events').insert(payload).then(({ error }) => {
      // Analytics must never disturb the user experience; log once in dev only.
      if (error && import.meta.env.DEV) console.debug('[analytics]', eventName, error.message)
    })
  } catch {
    // Never let analytics throw into render/click handlers.
  }
}

export function trackPageView(page: string, source = 'app'): void {
  trackEvent('page_view', { entityType: 'page', entityId: page, source })
}
