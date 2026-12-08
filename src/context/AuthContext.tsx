import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import {
  getCurrentUser,
  getProfile,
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

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [profile, setProfile] = useState<Profile | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    const u = await getCurrentUser()
    setUser(u)
    if (u) {
      let p = await getProfile(u.id)
      if (!p) {
        const defaultProfile: Profile = {
          userId: u.id,
          firstName: u.name.split(' ')[0] ?? '',
          lastName: u.name.split(' ').slice(1).join(' '),
          bio: '',
          gpa: null,
          sat: null,
          act: null,
          intendedMajor: '',
          graduationYear: null,
          firstGen: false,
          lowIncome: false,
          urm: false,
          interests: [],
          targetSchools: [],
          location: '',
          avatarUrl: null,
          schools: [],
          activities: [],
          countryOfOrigin: '',
          countryOfResidence: '',
          nationality: '',
          educationLevel: 'High school',
        }
        await authSaveProfile(defaultProfile)
        p = defaultProfile
      }
      setProfile(p)
      // Pull sprints, community, bookings, RSVPs and progress into the cache.
      await hydratePlatformStore(u.id)
    } else {
      setProfile(null)
    }
  }, [])

  useEffect(() => {
    refresh().finally(() => setLoading(false))

    const { data: sub } = supabase.auth.onAuthStateChange(() => {
      refresh()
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
