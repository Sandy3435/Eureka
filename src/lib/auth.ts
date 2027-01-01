/*
 * Authentication layer backed by Supabase Auth.
 * Falls back to a mock (localStorage) implementation when Supabase is not
 * configured, so the app still runs for demos.
 */

import { isSupabaseConfigured, supabase } from './supabase'
import type { User } from '@supabase/supabase-js'

export type UserRole = 'student' | 'mentor' | 'admin'

export interface AuthUser {
  id: string
  email: string
  name: string
  role: UserRole
  createdAt: string
}

export interface AcademicInstitution {
  id: string
  name: string
  type: 'high_school' | 'college'
  country: string
  startYear: string
  endYear: string
  gpa: string
  gpaScale: string
  status: string
}

export interface Activity {
  id: string
  title: string
  organization: string
  role: string
  description: string
  hoursPerWeek: string
  weeksPerYear: string
  gradeLevels: string
}

export interface Profile {
  userId: string
  firstName: string
  lastName: string
  bio: string
  gpa: number | null
  intendedMajor: string
  graduationYear: number | null
  interests: string[]
  location: string
  avatarUrl: string | null
  /* V1.0 profile fields */
  schools: AcademicInstitution[]
  activities: Activity[]
  countryOfOrigin: string
  countryOfResidence: string
  nationality: string
  educationLevel: string
  /* Eligibility & personalisation fields (optional) */
  birthYear: number | null
  gender: string
}

// ---------- Mock fallback (used when Supabase is not configured) ----------
const USERS_KEY = 'eureka_users'
const SESSION_KEY = 'eureka_session'
const PROFILES_KEY = 'eureka_profiles'
const PROFILE_EXT_KEY = 'eureka_profile_extras'

/*
 * Dev-only mock codes. They are empty in a production build, and production
 * role changes always go through the `redeem_access_code` RPC against hashed
 * codes in the private database table.
 */
const DEMO_ADMIN_CODE = import.meta.env.DEV ? 'EUREKA-ADMIN-2026' : ''
const DEMO_MENTOR_CODE = import.meta.env.DEV ? 'EUREKA-MENTOR-2026' : ''

type ProfileExtras = Pick<
  Profile,
  | 'schools'
  | 'activities'
  | 'countryOfOrigin'
  | 'countryOfResidence'
  | 'nationality'
  | 'educationLevel'
  | 'birthYear'
  | 'gender'
>

export function emptyProfile(userId: string, firstName = '', lastName = ''): Profile {
  return {
    userId,
    firstName,
    lastName,
    bio: '',
    gpa: null,
    intendedMajor: '',
    graduationYear: null,
    interests: [],
    location: '',
    avatarUrl: null,
    schools: [],
    activities: [],
    countryOfOrigin: '',
    countryOfResidence: '',
    nationality: '',
    educationLevel: '',
    birthYear: null,
    gender: '',
  }
}

function readJson<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}
function writeJson(key: string, value: unknown): void {
  localStorage.setItem(key, JSON.stringify(value))
}
function uid(): string {
  return 'u_' + Math.random().toString(36).slice(2, 10) + Date.now().toString(36)
}

// ---------- Public API ----------

const USERS_CACHE_TTL = 30_000
let usersCache: { data: AuthUser[]; at: number } | null = null
let usersInflight: Promise<AuthUser[]> | null = null

function invalidateUsersCache(): void {
  usersCache = null
}

export async function listUsers(): Promise<AuthUser[]> {
  if (isSupabaseConfigured) {
    if (usersCache && Date.now() - usersCache.at < USERS_CACHE_TTL) return usersCache.data
    if (usersInflight) return usersInflight
    usersInflight = (async () => {
      try {
        // Only the columns the admin list needs — never profile bios/activities.
        const { data, error } = await supabase
          .from('profiles')
          .select('id,email,name,role,created_at')
        if (error || !data) return usersCache?.data ?? []
        const rows = data.map((r: Record<string, unknown>) => ({
          id: r.id as string,
          email: (r.email as string) ?? '',
          name: (r.name as string) ?? '',
          role: (r.role as UserRole) ?? 'student',
          createdAt: (r.created_at as string) ?? '',
        }))
        usersCache = { data: rows, at: Date.now() }
        return rows
      } finally {
        usersInflight = null
      }
    })()
    return usersInflight
  }
  return readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, []).map((u) => {
    const { _password, ...rest } = u
    return rest as AuthUser
  })
}

export async function getCurrentUser(): Promise<AuthUser | null> {
  if (isSupabaseConfigured) {
    // getSession() reads the persisted session locally; auth.getUser() adds a
    // network round trip on every page bootstrap.
    const { data } = await supabase.auth.getSession()
    const sessionUser = data.session?.user
    if (!sessionUser) return null
    const base = toAuthUser(sessionUser)
    const { data: prof } = await supabase
      .from('profiles')
      .select('role, name')
      .eq('id', sessionUser.id)
      .maybeSingle()
    if (prof) {
      base.role = (prof.role as UserRole) ?? base.role
      if (prof.name) base.name = prof.name
    }
    return base
  }
  // mock
  const id = localStorage.getItem(SESSION_KEY)
  if (!id) return null
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  const found = users.find((u) => u.id === id)
  if (!found) return null
  const { _password, ...rest } = found as AuthUser & { _password?: string }
  return rest as AuthUser
}

export async function getSessionUserId(): Promise<string | null> {
  if (isSupabaseConfigured) {
    const { data } = await supabase.auth.getSession()
    return data.session?.user?.id ?? null
  }
  return localStorage.getItem(SESSION_KEY)
}

function toAuthUser(u: User): AuthUser {
  return {
    id: u.id,
    email: u.email ?? '',
    name: (u.user_metadata?.name as string) ?? u.email?.split('@')[0] ?? 'User',
    // Role always comes from profiles.role (loaded by getCurrentUser), never
    // from user-controlled signup metadata.
    role: 'student',
    createdAt: u.created_at,
  }
}

function mapProfileRow(data: Record<string, unknown>, userId: string): Profile {
  const id = (data.id as string) ?? userId
  const ext = readJson<Record<string, ProfileExtras>>(PROFILE_EXT_KEY, {})[id]
  return {
    userId: id,
    firstName: (data.first_name as string) ?? '',
    lastName: (data.last_name as string) ?? '',
    bio: (data.bio as string) ?? '',
    gpa: (data.gpa as number | null) ?? null,
    intendedMajor: (data.intended_major as string) ?? '',
    graduationYear: (data.graduation_year as number | null) ?? null,
    interests: (data.interests as string[]) ?? [],
    location: (data.location as string) ?? '',
    avatarUrl: (data.avatar_url as string | null) ?? null,
    schools: (data.schools as Profile['schools']) ?? ext?.schools ?? [],
    activities: (data.activities as Profile['activities']) ?? ext?.activities ?? [],
    countryOfOrigin: (data.country_of_origin as string) ?? ext?.countryOfOrigin ?? '',
    countryOfResidence: (data.country_of_residence as string) ?? ext?.countryOfResidence ?? '',
    nationality: (data.nationality as string) ?? ext?.nationality ?? '',
    // No silent "High school" assumption: empty means the student has not told us yet.
    educationLevel: (data.education_level as string) ?? ext?.educationLevel ?? '',
    birthYear: (data.birth_year as number | null) ?? ext?.birthYear ?? null,
    gender: (data.gender as string) ?? ext?.gender ?? '',
  }
}

export async function getProfile(userId: string): Promise<Profile | null> {
  if (isSupabaseConfigured) {
    const { data, error } = await supabase
      .from('profiles')
      .select('*')
      .eq('id', userId)
      .single()
    if (error || !data) return null
    return mapProfileRow(data as Record<string, unknown>, userId)
  }
  const profiles = readJson<Profile[]>(PROFILES_KEY, [])
  return profiles.find((p) => p.userId === userId) ?? null
}

export interface CurrentUserWithProfile {
  user: AuthUser
  profile: Profile | null
}

/**
 * Resolve the auth user and their profile in one round trip (auth.getUser +
 * one profiles select) instead of fetching the profile row twice per refresh.
 */
export async function getCurrentUserWithProfile(): Promise<CurrentUserWithProfile | null> {
  if (isSupabaseConfigured) {
    // Local session read first: signed-out visitors make zero auth network calls
    // and signed-in users skip the extra /auth/v1/user round trip.
    const { data } = await supabase.auth.getSession()
    const sessionUser = data.session?.user
    if (!sessionUser) return null
    const user = toAuthUser(sessionUser)
    const { data: prof } = await supabase
      .from('profiles')
      .select('*')
      .eq('id', sessionUser.id)
      .maybeSingle()
    if (!prof) return { user, profile: null }
    const row = prof as Record<string, unknown>
    user.role = (row.role as UserRole) ?? user.role
    if (typeof row.name === 'string' && row.name) user.name = row.name
    return { user, profile: mapProfileRow(row, sessionUser.id) }
  }
  const user = await getCurrentUser()
  if (!user) return null
  return { user, profile: await getProfile(user.id) }
}

export async function saveProfile(
  profile: Profile,
): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const extras: ProfileExtras = {
      schools: profile.schools ?? [],
      activities: profile.activities ?? [],
      countryOfOrigin: profile.countryOfOrigin ?? '',
      countryOfResidence: profile.countryOfResidence ?? '',
      nationality: profile.nationality ?? '',
      educationLevel: profile.educationLevel ?? '',
      birthYear: profile.birthYear ?? null,
      gender: profile.gender ?? '',
    }
    const extMap = readJson<Record<string, ProfileExtras>>(PROFILE_EXT_KEY, {})
    extMap[profile.userId] = extras
    writeJson(PROFILE_EXT_KEY, extMap)

    // `email` is intentionally not updated: the hardening migration revokes
    // column-level UPDATE on it (it belongs to auth.users, not the browser).
    const core = {
      name: `${profile.firstName} ${profile.lastName}`.trim(),
      first_name: profile.firstName,
      last_name: profile.lastName,
      bio: profile.bio,
      gpa: profile.gpa,
      intended_major: profile.intendedMajor,
      graduation_year: profile.graduationYear,
      interests: profile.interests,
      location: profile.location,
      avatar_url: profile.avatarUrl,
      updated_at: new Date().toISOString(),
    }
    /*
     * The profile row is created by the signup trigger, and some deployments do
     * not grant INSERT on profiles. Updating first mirrors what the UI actually
     * does (edit an existing profile) and avoids the 42501 insert RLS error.
     */
    const full = {
      ...core,
      schools: extras.schools,
      activities: extras.activities,
      country_of_origin: extras.countryOfOrigin,
      country_of_residence: extras.countryOfResidence,
      nationality: extras.nationality,
      education_level: extras.educationLevel,
      birth_year: extras.birthYear,
      gender: extras.gender,
    }

    const updateRow = async (row: Record<string, unknown>) => {
      const { data, error } = await supabase
        .from('profiles')
        .update(row)
        .eq('id', profile.userId)
        .select('id')
      return { updated: (data?.length ?? 0) > 0, error }
    }

    let result = await updateRow(full)
    if (result.error && /column|schema cache|does not exist/i.test(result.error.message)) {
      result = await updateRow(core)
      if (!result.error) console.warn('profiles: extended columns missing — run supabase/v1_schema.sql')
    }
    if (result.error) {
      console.error('saveProfile error:', result.error.message, result.error.code)
      return { ok: false, error: result.error.message }
    }
    if (result.updated) return { ok: true }

    // No row yet (e.g. a profile was deleted): fall back to an insert.
    const { data: authUser } = await supabase.auth.getUser()
    const insertBase = {
      id: profile.userId,
      email: authUser.user?.email ?? null,
    }
    let insertResult = await supabase.from('profiles').insert({
      ...full,
      ...insertBase,
    })
    if (
      insertResult.error &&
      /column|schema cache|does not exist/i.test(insertResult.error.message)
    ) {
      insertResult = await supabase.from('profiles').insert({
        ...core,
        ...insertBase,
      })
      if (!insertResult.error) {
        console.warn('profiles: extended columns missing — run supabase/v1_schema.sql')
      }
    }
    if (insertResult.error) {
      console.error('saveProfile insert error:', insertResult.error.message, insertResult.error.code)
      return { ok: false, error: insertResult.error.message }
    }
    return { ok: true }
  }
  const profiles = readJson<Profile[]>(PROFILES_KEY, [])
  const idx = profiles.findIndex((p) => p.userId === profile.userId)
  if (idx >= 0) profiles[idx] = profile
  else profiles.push(profile)
  writeJson(PROFILES_KEY, profiles)
  return { ok: true }
}

export type SignupResult =
  | { ok: true; user: AuthUser; needsConfirmation?: boolean; warning?: string }
  | { ok: false; error: string }

export async function signup(input: {
  name: string
  email: string
  password: string
  adminCode?: string
}): Promise<SignupResult> {
  const code = input.adminCode?.trim() ?? ''
  if (isSupabaseConfigured) {
    /*
     * Never put the requested role in user metadata: the auth signup payload is
     * user-controlled and the old trigger trusted it (privilege escalation). The
     * account is always created as a student; an access code is redeemed through
     * the server-side RPC after the session exists.
     */
    const { data, error } = await supabase.auth.signUp({
      email: input.email.trim(),
      password: input.password,
      options: { data: { name: input.name.trim() } },
    })
    if (error) return { ok: false, error: error.message }
    if (!data.user) return { ok: false, error: 'Signup failed.' }
    const user = toAuthUser(data.user)
    user.role = 'student'

    // The trigger creates the profile (including email and role). Only update
    // fields the browser may write; never include the protected `email` or
    // `role` columns, and never touch the primary key.
    const { error: profileError } = await supabase
      .from('profiles')
      .update({
        name: user.name,
        first_name: input.name.split(' ')[0] ?? '',
        last_name: input.name.split(' ').slice(1).join(' '),
      })
      .eq('id', user.id)
    if (profileError) {
      console.warn('signup profile update:', profileError.message)
    }

    let warning: string | undefined
    if (code && data.session) {
      const redeemed = await redeemCode(code)
      if (!redeemed.ok) {
        warning =
          'Account created, but that access code was not accepted. Redeem a valid code from your profile.'
      } else {
        user.role = redeemed.role ?? user.role
      }
    }
    invalidateUsersCache()
    return {
      ok: true,
      user,
      needsConfirmation: !data.session,
      warning,
    }
  }

  // mock
  const role: UserRole =
    DEMO_ADMIN_CODE && code === DEMO_ADMIN_CODE
      ? 'admin'
      : DEMO_MENTOR_CODE && code === DEMO_MENTOR_CODE
        ? 'mentor'
        : 'student'
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  if (users.some((u) => u.email.toLowerCase() === input.email.toLowerCase())) {
    return { ok: false, error: 'An account with that email already exists.' }
  }
  if (input.password.length < 6) {
    return { ok: false, error: 'Password must be at least 6 characters.' }
  }
  const user: AuthUser = {
    id: uid(),
    email: input.email.trim(),
    name: input.name.trim(),
    role,
    createdAt: new Date().toISOString(),
  }
  writeJson(USERS_KEY, [...users, { ...user, _password: input.password }])
  await saveProfile(
    emptyProfile(
      user.id,
      input.name.split(' ')[0] ?? '',
      input.name.split(' ').slice(1).join(' '),
    ),
  )
  localStorage.setItem(SESSION_KEY, user.id)
  return { ok: true, user }
}

export async function login(
  email: string,
  password: string,
): Promise<{ ok: true; user: AuthUser } | { ok: false; error: string }> {
  if (isSupabaseConfigured) {
    const { data, error } = await supabase.auth.signInWithPassword({
      email: email.trim(),
      password,
    })
    if (error) return { ok: false, error: error.message }
    if (!data.user) return { ok: false, error: 'Login failed.' }
    return { ok: true, user: toAuthUser(data.user) }
  }
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  const found = users.find((u) => u.email.toLowerCase() === email.trim().toLowerCase())
  if (!found) return { ok: false, error: 'No account found with that email.' }
  if (found._password !== password) return { ok: false, error: 'Incorrect password.' }
  localStorage.setItem(SESSION_KEY, found.id)
  const { _password, ...rest } = found
  return { ok: true, user: rest as AuthUser }
}

export async function requestPasswordReset(
  email: string,
): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    return {
      ok: false,
      error: 'Password reset needs Supabase. Local demo accounts do not have email recovery.',
    }
  }
  const clean = email.trim()
  if (!clean) return { ok: false, error: 'Enter your email first.' }
  const { error } = await supabase.auth.resetPasswordForEmail(clean, {
    redirectTo: `${window.location.origin}/reset-password`,
  })
  if (error) return { ok: false, error: error.message }
  return { ok: true }
}

export async function updatePassword(
  password: string,
): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    return { ok: false, error: 'Password reset needs Supabase.' }
  }
  if (password.length < 6) {
    return { ok: false, error: 'Password must be at least 6 characters.' }
  }
  const { error } = await supabase.auth.updateUser({ password })
  if (error) return { ok: false, error: error.message }
  return { ok: true }
}

export async function logout(): Promise<void> {
  invalidateUsersCache()
  if (isSupabaseConfigured) {
    await supabase.auth.signOut()
    return
  }
  localStorage.removeItem(SESSION_KEY)
}

export async function redeemCode(
  code: string,
): Promise<{ ok: true; role: UserRole } | { ok: false; error: string }> {
  const clean = code.trim()
  if (!clean) return { ok: false, error: 'Enter an access code.' }

  if (isSupabaseConfigured) {
    const { data, error } = await supabase.rpc('redeem_access_code', { code: clean })
    if (error) return { ok: false, error: error.message }
    const payload = data as
      | { ok?: boolean; role?: UserRole; error?: string }
      | null
    if (!payload?.ok) {
      return { ok: false, error: payload?.error ?? 'Invalid access code.' }
    }
    return { ok: true, role: payload.role ?? 'student' }
  }

  const role: UserRole | null =
    DEMO_ADMIN_CODE && clean.toUpperCase() === DEMO_ADMIN_CODE
      ? 'admin'
      : DEMO_MENTOR_CODE && clean.toUpperCase() === DEMO_MENTOR_CODE
        ? 'mentor'
        : null
  if (!role) return { ok: false, error: 'Invalid access code.' }
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  const id = localStorage.getItem(SESSION_KEY)
  const idx = users.findIndex((u) => u.id === id)
  if (idx < 0) return { ok: false, error: 'Sign in first to redeem a code.' }
  users[idx].role = role
  writeJson(USERS_KEY, users)
  return { ok: true, role }
}

export async function updateUserRole(userId: string, role: UserRole): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    // Role changes go through a SECURITY DEFINER RPC that checks is_admin();
    // the profiles table no longer grants browser updates to the role column.
    const { data, error } = await supabase.rpc('admin_set_role', {
      target_user_id: userId,
      new_role: role,
    })
    if (!error) {
      const payload = data as { ok?: boolean; error?: string } | null
      if (payload?.ok === false) {
        return { ok: false, error: payload.error ?? 'Role update rejected.' }
      }
      invalidateUsersCache()
      return { ok: true }
    }
    // Backwards compatibility for databases that have not run the hardening
    // migration yet. Once migrated this direct update is blocked by column grants.
    const { error: directError } = await supabase
      .from('profiles')
      .update({ role })
      .eq('id', userId)
    if (directError) return { ok: false, error: directError.message }
    invalidateUsersCache()
    return { ok: true }
  }
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  const idx = users.findIndex((u) => u.id === userId)
  if (idx >= 0) {
    users[idx].role = role
    writeJson(USERS_KEY, users)
  }
  invalidateUsersCache()
  return { ok: true }
}

export async function updateUserName(userId: string, name: string): Promise<void> {
  if (isSupabaseConfigured) {
    await supabase
      .from('profiles')
      .update({ name, first_name: name.split(' ')[0] ?? '', last_name: name.split(' ').slice(1).join(' ') })
      .eq('id', userId)
    await supabase.auth.updateUser({ data: { name } })
    return
  }
  const users = readJson<(AuthUser & { _password?: string })[]>(USERS_KEY, [])
  const idx = users.findIndex((u) => u.id === userId)
  if (idx >= 0) {
    users[idx].name = name
    writeJson(USERS_KEY, users)
  }
}
