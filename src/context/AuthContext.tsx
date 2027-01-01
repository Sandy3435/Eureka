import { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import {
  emptyProfile,
  getCurrentUserWithProfile,
  logout as authLogout,
  login as authLogin,
  signup as authSignup,
  redeemCode as authRedeemCode,
  requestPasswordReset as authRequestPasswordReset,
  updatePassword as authUpdatePassword,
  saveProfile as authSaveProfile,
  updateUserName,
} from '../lib/auth'
import type { AuthUser, Profile, SignupResult, UserRole } from '../lib/auth'
import { hydratePlatformStore, resetPlatformHydration } from '../lib/platformStore'
import { supabase } from '../lib/supabase'

interface AuthContextValue {
  user: AuthUser | null
  profile: Profile | null
  loading: boolean
  login: (email: string, password: string) => Promise<{ ok: boolean; error?: string }>
  signup: (input: {
    name: string
    email: string
    password: string
    adminCode?: string
  }) => Promise<SignupResult | { ok: false; error: string }>
  redeemCode: (
    code: string,
  ) => Promise<{ ok: true; role: UserRole } | { ok: false; error: string }>
  requestPasswordReset: (email: string) => Promise<{ ok: boolean; error?: string }>
  updatePassword: (password: string) => Promise<{ ok: boolean; error?: string }>
  logout: () => Promise<void>
  refreshProfile: () => Promise<void>
  updateProfile: (profile: Profile) => Promise<{ ok: boolean; error?: string }>
  updateName: (name: string) => void
}

const AuthContext = createContext<AuthContextValue | null>(null)

function hasStoredAuthSession(): boolean {
  if (typeof window === 'undefined') return false
  try {
    if (localStorage.getItem('eureka_session')) return true
    return Object.keys(localStorage).some(
      (key) => key.startsWith('sb-') && key.includes('-auth-token'),
    )
  } catch {
    return false
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  // Signed-out visitors render the public site immediately; only a persisted
  // session needs to wait for the single profile lookup.
  const [loading, setLoading] = useState(() => hasStoredAuthSession())
  const refreshPromiseRef = useRef<Promise<void> | null>(null)
  const lastUserIdRef = useRef<string | null>(null)
  const lastRefreshAtRef = useRef(0)
  const hasRefreshedRef = useRef(false)

  const refresh = useCallback(async () => {
    // Coalesce concurrent refreshes (mount + auth event + explicit login call).
    if (refreshPromiseRef.current) return refreshPromiseRef.current
    const run = (async () => {
      try {
        // One round trip for auth user + profile instead of two profile selects.
        const current = await getCurrentUserWithProfile()
        if (!current) {
          setUser(null)
          setProfile(null)
          lastUserIdRef.current = null
          return
        }
        const { user: u, profile: existing } = current
        setUser(u)
        let p = existing
        if (!p) {
          const defaultProfile: Profile = emptyProfile(
            u.id,
            u.name.split(' ')[0] ?? '',
            u.name.split(' ').slice(1).join(' '),
          )
          await authSaveProfile(defaultProfile)
          p = defaultProfile
        }
        setProfile(p)
        lastUserIdRef.current = u.id
        // Pull sprints, community, bookings, RSVPs and progress into the cache
        // without blocking first render; AppShell remounts the active route once
        // the initial hydration finishes.
        void hydratePlatformStore(u.id).catch(() => undefined)
      } finally {
        hasRefreshedRef.current = true
        lastRefreshAtRef.current = Date.now()
      }
    })()
    refreshPromiseRef.current = run
    try {
      await run
    } finally {
      if (refreshPromiseRef.current === run) refreshPromiseRef.current = null
    }
  }, [])

  useEffect(() => {
    refresh().finally(() => setLoading(false))

    const { data: sub } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === 'SIGNED_OUT') {
        lastUserIdRef.current = null
        hasRefreshedRef.current = false
        resetPlatformHydration()
        setUser(null)
        setProfile(null)
        return
      }
      // Token refresh does not change user/profile; password recovery is
      // handled by the reset page. Ignore other housekeeping events.
      if (event !== 'INITIAL_SESSION' && event !== 'SIGNED_IN' && event !== 'USER_UPDATED') {
        return
      }
      // INITIAL_SESSION always duplicates the mount refresh (getUser awaits
      // Supabase's session initialisation), so skip it once the mount refresh
      // has started/finished.
      if (event === 'INITIAL_SESSION' && (hasRefreshedRef.current || refreshPromiseRef.current)) {
        return
      }
      const nextId = session?.user?.id ?? null
      // SIGNED_IN fires right after login()/signup() already called refresh();
      // skip same-user events that arrive within the coalescing window.
      if (
        hasRefreshedRef.current &&
        nextId === lastUserIdRef.current &&
        Date.now() - lastRefreshAtRef.current < 1500
      ) {
        return
      }
      void refresh()
    })
    return () => {
      sub.subscription.unsubscribe()
    }
  }, [refresh])

  const login = useCallback(
    async (email: string, password: string) => {
      const res = await authLogin(email, password)
      if (res.ok) {
        for (let i = 0; i < 10; i++) {
          const { data } = await supabase.auth.getSession()
          if (data.session) break
          await new Promise((r) => setTimeout(r, 100))
        }
        await refresh()
        return { ok: true }
      }
      return { ok: false, error: res.error }
    },
    [refresh],
  )

  const signup = useCallback(
    async (input: { name: string; email: string; password: string; adminCode?: string }) => {
      const res = await authSignup(input)
      if (res.ok) {
        // Wait for session persistence unless email confirmation is required.
        if (!res.needsConfirmation) {
          for (let i = 0; i < 10; i++) {
            const { data } = await supabase.auth.getSession()
            if (data.session) break
            await new Promise((r) => setTimeout(r, 100))
          }
        }
        await refresh()
        return res
      }
      return res
    },
    [refresh],
  )

  const requestPasswordReset = useCallback(
    (email: string) => authRequestPasswordReset(email),
    [],
  )

  const updatePassword = useCallback(
    async (password: string) => {
      const res = await authUpdatePassword(password)
      if (res.ok) await refresh()
      return res
    },
    [refresh],
  )

  const logout = useCallback(async () => {
    await authLogout()
    resetPlatformHydration()
    lastUserIdRef.current = null
    hasRefreshedRef.current = false
    setUser(null)
    setProfile(null)
  }, [])

  const redeemCode = useCallback(
    async (code: string) => {
      const res = await authRedeemCode(code)
      if (res.ok) await refresh()
      return res
    },
    [refresh],
  )

  const updateProfile = useCallback(async (p: Profile) => {
    const res = await authSaveProfile(p)
    if (res.ok) setProfile(p)
    return res
  }, [])

  const updateName = useCallback(
    (name: string) => {
      if (user) {
        updateUserName(user.id, name).then(() => refresh())
      }
    },
    [user, refresh],
  )

  const value: AuthContextValue = {
    user,
    profile,
    loading,
    login,
    signup,
    redeemCode,
    requestPasswordReset,
    updatePassword,
    logout,
    refreshProfile: refresh,
    updateProfile,
    updateName,
  }

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
