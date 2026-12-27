import { createClient } from '@supabase/supabase-js'

const url = import.meta.env.VITE_SUPABASE_URL?.trim() as string | undefined
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim() as string | undefined

export const isSupabaseConfigured = Boolean(url && anonKey)

/** Exposed for lightweight REST calls such as keepalive analytics beacons. */
export const supabaseUrl = (url || '').trim()
export const supabaseAnonKey = (anonKey || '').trim()

/*
 * Production builds must talk to Supabase. The old fallback silently started a
 * localStorage demo, so a missing Vercel env var looked like "No account found
 * with that email" for every real user. Allow an explicit demo flag if needed.
 */
const allowMockMode = import.meta.env.VITE_ALLOW_MOCK_MODE === 'true'
export const isProductionMisconfigured =
  import.meta.env.PROD && !isSupabaseConfigured && !allowMockMode

if (!isSupabaseConfigured) {
  const message =
    '[Eureka] Supabase is NOT configured. Set VITE_SUPABASE_URL and ' +
    'VITE_SUPABASE_ANON_KEY (in .env locally, or in your host like Vercel). ' +
    (isProductionMisconfigured
      ? 'Production build blocked until it is configured.'
      : 'Running in offline/mock mode.')
  if (isProductionMisconfigured) console.error(message)
  else console.warn(message)
}

export const supabase = createClient(
  // `||` rather than `??`: an env var that exists but is empty (a common
  // Vercel misconfiguration) must fall back instead of crashing createClient.
  url || 'https://placeholder.supabase.co',
  anonKey || 'placeholder-anon-key',
  {
    auth: {
      persistSession: true,
      autoRefreshToken: true,
      detectSessionInUrl: true,
    },
  },
)
