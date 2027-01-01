/*
 * Eureka platform data stores.
 *
 * Reads come from the localStorage cache so page code stays synchronous.
 * `hydratePlatformStore` refreshes that cache from Supabase when a user signs
 * in, and every mutation writes through to Supabase in the background.
 * localStorage remains the fallback when Supabase is not configured or a
 * table has not been migrated yet.
 */

import {
  liveSessions as seedSessions,
  upcomingSprints as seedSprints,
  initialPosts as seedPosts,
} from '../data/mockData'
import type {
  LiveSession,
  Sprint,
  Post,
  PostReply,
} from '../data/mockData'
import type { UserRole } from './auth'
import { isSupabaseConfigured, supabase } from './supabase'

type Row = Record<string, unknown>

function read<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}
function write(key: string, value: unknown): void {
  localStorage.setItem(key, JSON.stringify(value))
}
function newId(prefix: string): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return `${prefix}_${crypto.randomUUID()}`
  }
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

// ---------- write-through helpers ----------
const warned = new Set<string>()
function warnOnce(label: string, message: string): void {
  const key = `${label}:${message}`
  if (warned.has(key)) return
  warned.add(key)
  console.warn(`[platform:${label}] ${message}`)
}

type SyncResult = { error: { message: string } | null }
function sync(label: string, run: () => PromiseLike<SyncResult>): void {
  if (!isSupabaseConfigured) return
  Promise.resolve(run())
    .then((res) => {
      if (res?.error) warnOnce(label, res.error.message)
    })
    .catch((err: unknown) => warnOnce(label, String(err)))
}

/*
 * Upsert that can retry without its jsonb `data` column. Keeps the app working
 * on databases that have not been re-migrated with the latest v1_schema.sql.
 */
function syncUpsert(label: string, table: string, row: Row, fallback?: Row): void {
  if (!isSupabaseConfigured) return
  Promise.resolve(supabase.from(table).upsert(row))
    .then(({ error }) => {
      if (!error) return
      if (!fallback || !/column|schema cache|does not exist/i.test(error.message)) {
        warnOnce(label, error.message)
        return
      }
      Promise.resolve(supabase.from(table).upsert(fallback))
        .then(({ error: retryError }) => {
          if (retryError) warnOnce(label, retryError.message)
          else warnOnce(label, 'run supabase/v1_schema.sql to store full objects')
        })
        .catch((err: unknown) => warnOnce(label, String(err)))
    })
    .catch((err: unknown) => warnOnce(label, String(err)))
}

// Records hidden locally (e.g. deleting a seeded item that has no server row).
const HIDDEN_KEY = 'eureka_platform_hidden'
function hiddenIds(): Record<string, string[]> {
  return read<Record<string, string[]>>(HIDDEN_KEY, {})
}
function hide(kind: string, id: string): void {
  const map = hiddenIds()
  const list = map[kind] ?? []
  if (!list.includes(id)) map[kind] = [...list, id]
  write(HIDDEN_KEY, map)
}
function isHidden(kind: string, id: string): boolean {
  return (hiddenIds()[kind] ?? []).includes(id)
}

function withoutData(row: Row): Row {
  const { data: _data, ...rest } = row
  return rest
}

// ---------- row mappers ----------
function mapSession(r: Row): LiveSession {
  const d = (r.data ?? {}) as LiveSession
  return {
    ...d,
    id: r.id as string,
    title: (r.title as string) ?? d.title ?? '',
    host: (r.host as string) ?? d.host ?? '',
    description: (r.description as string) ?? d.description ?? '',
    date: (r.date as string) ?? d.date,
    time: (r.time as string) ?? d.time,
    meetingLink: (r.meeting_link as string) ?? d.meetingLink,
    relatedOpportunityId: (r.opportunity_id as string) ?? d.relatedOpportunityId,
    audience: ((r.audience as LiveSession['audience']) ?? d.audience) || 'all',
    published: (r.published as boolean) ?? d.published ?? true,
  }
}

function sessionRow(s: LiveSession): Row {
  return {
    id: s.id,
    title: s.title,
    description: s.description ?? '',
    host: s.host,
    date: s.date ?? '',
    time: s.time ?? '',
    meeting_link: s.meetingLink ?? '',
    opportunity_id: s.relatedOpportunityId ?? '',
    audience: s.audience ?? 'all',
    published: s.published ?? true,
    data: s,
  }
}

function mapSprint(r: Row): Sprint & { enrolledUsers: string[] } {
  const d = (r.data ?? {}) as Sprint
  return {
    ...d,
    id: r.id as string,
    title: (r.title as string) ?? d.title ?? '',
    description: (r.description as string) ?? d.description ?? '',
    capacity: (r.capacity as number) ?? d.capacity,
    published: (r.published as boolean) ?? d.published ?? true,
    objectives: (r.objectives as string[]) ?? d.objectives ?? [],
    milestones: d.milestones ?? [],
    mentorIds: (r.mentor_ids as string[]) ?? d.mentorIds ?? [],
    mentorNames: (r.mentor_names as string[]) ?? d.mentorNames ?? [],
    liveSessionIds: (r.live_session_ids as string[]) ?? d.liveSessionIds ?? [],
    opportunityIds: (r.opportunity_ids as string[]) ?? d.opportunityIds ?? [],
    imageUrl: d.imageUrl ?? '',
    masterClasses: d.masterClasses ?? [],
    enrolledUsers: [],
  }
}

function sprintRow(s: Sprint): Row {
  return {
    id: s.id,
    title: s.title,
    description: s.description,
    capacity: s.capacity ?? 0,
    published: s.published ?? true,
    objectives: s.objectives ?? [],
    milestones: s.milestones ?? [],
    mentor_ids: s.mentorIds ?? [],
    mentor_names: s.mentorNames ?? [],
    live_session_ids: s.liveSessionIds ?? [],
    opportunity_ids: s.opportunityIds ?? [],
    duration: s.durationDays ? String(s.durationDays) : '',
    dates: [s.startDate, s.endDate].filter(Boolean).join(' – '),
    spots: s.spots ?? '',
    data: s,
  }
}

function mapPost(r: Row): Post {
  const d = (r.data ?? {}) as Post
  return {
    ...d,
    id: r.id as string,
    title: (r.title as string) ?? d.title ?? '',
    body: (r.body as string) ?? d.body ?? '',
    excerpt: (r.excerpt as string) ?? d.excerpt ?? '',
    tags: (r.tags as string[]) ?? d.tags ?? [d.tag].filter(Boolean),
    author: (r.author_name as string) ?? d.author ?? '',
    authorId: (r.author_id as string) ?? d.authorId,
    authorRole: ((r.author_role as Post['authorRole']) ?? d.authorRole) || 'student',
    badge: (r.badge as string) ?? d.badge,
    votes: (r.votes as number) ?? d.votes ?? 0,
    replies: (r.replies as number) ?? d.replies ?? 0,
    pinned: (r.pinned as boolean) ?? d.pinned ?? false,
  }
}

function postRow(p: Post): Row {
  return {
    id: p.id,
    title: p.title,
    body: p.body ?? '',
    excerpt: p.excerpt ?? '',
    tags: p.tags ?? [p.tag].filter(Boolean),
    author_id: p.authorId ?? null,
    author_name: p.author,
    author_role: p.authorRole ?? 'student',
    badge: p.badge ?? null,
    votes: p.votes,
    replies: p.replies,
    pinned: Boolean(p.pinned),
    data: p,
  }
}

function mapReply(r: Row): PostReply {
  return {
    id: r.id as string,
    postId: r.post_id as string,
    authorId: (r.author_id as string) ?? '',
    authorName: (r.author_name as string) ?? '',
    authorRole: (r.author_role as UserRole) ?? 'student',
    body: (r.body as string) ?? '',
    createdAt: (r.created_at as string) ?? '',
    votes: (r.votes as number) ?? 0,
  }
}

function replyRow(r: PostReply): Row {
  return {
    id: r.id,
    post_id: r.postId,
    author_id: r.authorId || null,
    author_name: r.authorName,
    author_role: r.authorRole,
    body: r.body,
    votes: r.votes,
    created_at: r.createdAt,
  }
}

// ---------- hydration ----------
const HYDRATION_MIN_INTERVAL = 30_000
const SESSION_COLUMNS = 'id,title,host,description,date,time,meeting_link,opportunity_id,audience,published,data'
const SPRINT_COLUMNS =
  'id,title,description,duration,dates,spots,capacity,objectives,milestones,mentor_ids,mentor_names,live_session_ids,opportunity_ids,published,data'
const POST_COLUMNS =
  'id,title,body,excerpt,tags,author_id,author_name,author_role,badge,votes,replies,pinned,created_at,data'
const REPLY_COLUMNS = 'id,post_id,author_id,author_name,author_role,body,votes,created_at'
const BOOKING_COLUMNS =
  'id,service_id,service_title,student_id,student_name,mentor_id,mentor_name,date,time,notes,status,created_at'
const NOTIFICATION_COLUMNS = 'id,user_id,type,title,body,link,read,created_at'

export const PLATFORM_HYDRATED_EVENT = 'eureka:platform-hydrated'
let hydratedFor: string | null = null
let hydratedAt = 0
let inflight: Promise<void> | null = null

function rows(
  res: { data: unknown[] | null; error: { message: string } | null },
  label: string,
): Row[] {
  if (res.error) {
    warnOnce(label, res.error.message)
    return []
  }
  return (res.data ?? []) as Row[]
}

export async function hydratePlatformStore(userId: string, force = false): Promise<void> {
  if (!isSupabaseConfigured) return
  const sameUser = hydratedFor === userId
  const age = Date.now() - hydratedAt
  // Normal hydration happens once per signed-in user; explicit refreshes
  // (focus/interval/visibility) are rate-limited so bursts of auth/focus events
  // do not re-download all twelve tables back-to-back.
  if (!force && sameUser) return
  if (force && sameUser && age < HYDRATION_MIN_INTERVAL) return
  if (inflight) return inflight

  inflight = (async () => {
    try {
      const [sessions, sprints, enroll, enrollCounts, posts, replies, rsvps, tracks, bookings, notifs, saved, progress] =
        await Promise.all([
          supabase.from('live_sessions').select(SESSION_COLUMNS),
          supabase.from('sprints').select(SPRINT_COLUMNS),
          supabase.from('sprint_enrollments').select('sprint_id,user_id,status'),
          supabase.rpc('sprint_enrollment_counts'),
          supabase
            .from('posts')
            .select(POST_COLUMNS)
            .order('created_at', { ascending: false }),
          supabase
            .from('post_replies')
            .select(REPLY_COLUMNS)
            .order('created_at', { ascending: true }),
          supabase.from('session_rsvps').select('user_id,session_id'),
          supabase.from('mentor_tracks').select('user_id,tracks'),
          supabase
            .from('service_bookings')
            .select(BOOKING_COLUMNS)
            .order('created_at', { ascending: false }),
          supabase
            .from('notifications')
            .select(NOTIFICATION_COLUMNS)
            .order('created_at', { ascending: false }),
          supabase.from('saved_opportunities').select('user_id,opportunity_id'),
          supabase.from('lesson_progress').select('user_id,lesson_id'),
        ])

      const sessionRows = rows(sessions, 'live_sessions')
      const sprintRows = rows(sprints, 'sprints')
      const enrollRows = rows(enroll, 'sprint_enrollments')
      const countRows = rows(enrollCounts, 'sprint_enrollment_counts')
      const postRows = rows(posts, 'posts')
      const replyRows = rows(replies, 'post_replies')
      const rsvpRows = rows(rsvps, 'session_rsvps')
      const trackRows = rows(tracks, 'mentor_tracks')
      const bookingRows = rows(bookings, 'service_bookings')
      const notifRows = rows(notifs, 'notifications')
      const savedRows = rows(saved, 'saved_opportunities')
      const progressRows = rows(progress, 'lesson_progress')

      if (!sessions.error) {
        const mapped = sessionRows
          .map(mapSession)
          .filter((s) => !isHidden('sessions', s.id))
        // Server is authoritative whenever Supabase is configured. Mixing in a
        // previous local/demo session produces ghost rows.
        write(SESSIONS_KEY, mapped)
      }

      if (!sprints.error) {
        const mapped = sprintRows
          .map(mapSprint)
          .filter((s) => !isHidden('sprints', s.id))
        write(SPRINTS_KEY, mapped)
      }

      if (!enroll.error) {
        // Rebuild from the server. A student now only receives their own rows
        // (counts come from the RPC above); mentors/admins receive the rows they
        // are allowed to see. This also drops stale ids from the pre-migration
        // "read all" policy.
        // Only accepted members are "in" a sprint; applications stay pending
        // until an admin accepts them.
        const map: Record<string, string[]> = {}
        for (const r of enrollRows) {
          if (((r.status as string) ?? 'accepted') !== 'accepted') continue
          const sid = r.sprint_id as string
          const uid = r.user_id as string
          map[sid] = [...new Set([...(map[sid] ?? []), uid])]
        }
        write(ENROLLED_KEY, map)
      }

      if (!enrollCounts.error) {
        const counts: Record<string, number> = {}
        for (const r of countRows) {
          counts[r.sprint_id as string] = Number(r.enrolled ?? 0)
        }
        write(ENROLLED_COUNTS_KEY, counts)
      }

      if (!posts.error) {
        const mapped = postRows.filter((p) => !isHidden('posts', p.id as string)).map(mapPost)
        write(POSTS_KEY, mapped)
      }

      if (!replies.error) {
        write(REPLIES_KEY, replyRows.map(mapReply))
      }

      if (!rsvps.error) {
        const map = read<Record<string, string[]>>(RSVP_KEY, {})
        const mine = rsvpRows
          .filter((r) => r.user_id === userId)
          .map((r) => r.session_id as string)
        map[userId] = [...new Set(mine)]
        write(RSVP_KEY, map)
      }

      if (!tracks.error) {
        const map = read<Record<string, string[]>>(TRACKS_KEY, {})
        for (const r of trackRows) map[r.user_id as string] = (r.tracks as string[]) ?? []
        write(TRACKS_KEY, map)
      }

      if (!bookings.error) {
        write(BOOKINGS_KEY, bookingRows.map(mapBooking))
      }

      if (!notifs.error) {
        write(
          NOTIFS_KEY,
          notifRows
            .map(mapNotification)
            .sort((a, b) => b.createdAt.localeCompare(a.createdAt)),
        )
        notifyNotificationChange()
      }

      if (!saved.error) {
        const map = read<Record<string, string[]>>(SAVED_KEY, {})
        const mine = savedRows
          .filter((r) => r.user_id === userId)
          .map((r) => r.opportunity_id as string)
        map[userId] = [...new Set(mine)]
        write(SAVED_KEY, map)
      }

      if (!progress.error) {
        const map = read<Record<string, string[]>>(PROGRESS_KEY, {})
        const mine = progressRows
          .filter((r) => r.user_id === userId)
          .map((r) => r.lesson_id as string)
        map[userId] = [...new Set(mine)]
        write(PROGRESS_KEY, map)
      }

      hydratedFor = userId
      hydratedAt = Date.now()
      if (!sameUser && typeof window !== 'undefined') {
        window.dispatchEvent(
          new CustomEvent(PLATFORM_HYDRATED_EVENT, { detail: { userId } }),
        )
      }
    } catch (err) {
      warnOnce('hydrate', String(err))
    } finally {
      inflight = null
    }
  })()

  return inflight
}

/** Re-pull server state (used on focus and periodically so cross-user updates appear). */
export async function refreshPlatformStore(userId: string): Promise<void> {
  return hydratePlatformStore(userId, true)
}

/** Called on logout so the next sign-in refreshes from the server again. */
export function resetPlatformHydration(): void {
  hydratedFor = null
  hydratedAt = 0
  inflight = null
}

// ---------- Info / live sessions ----------
const SESSIONS_KEY = 'eureka_sessions'

export function getInfoSessions(): LiveSession[] {
  try {
    const parsed = read<LiveSession[]>(SESSIONS_KEY, [])
    if (isSupabaseConfigured) {
      // Supabase is the source of truth in production: never mix in demo rows.
      return parsed
        .filter((s) => !isHidden('sessions', s.id))
        .map((s) => ({ ...s, published: s.published ?? true }))
    }
    const ids = new Set(parsed.map((s) => s.id))
    const merged = [...parsed]
    for (const s of seedSessions) if (!ids.has(s.id)) merged.push(s)
    return merged
      .filter((s) => !isHidden('sessions', s.id))
      .map((s) => ({ ...s, published: s.published ?? true }))
  } catch {
    if (isSupabaseConfigured) return []
    return seedSessions
      .filter((s) => !isHidden('sessions', s.id))
      .map((s) => ({ ...s, published: true }))
  }
}
export function getPublishedSessions(): LiveSession[] {
  return getInfoSessions().filter((s) => s.published !== false)
}
export function saveInfoSession(s: LiveSession): void {
  const list = getInfoSessions()
  const idx = list.findIndex((x) => x.id === s.id)
  if (idx >= 0) list[idx] = s
  else list.unshift(s)
  write(SESSIONS_KEY, list)
  const row = sessionRow(s)
  syncUpsert('save session', 'live_sessions', row, withoutData(row))
}
export function deleteInfoSession(id: string): void {
  write(
    SESSIONS_KEY,
    getInfoSessions().filter((s) => s.id !== id),
  )
  hide('sessions', id)
  sync('delete session', () => supabase.from('live_sessions').delete().eq('id', id))
}

const RSVP_KEY = 'eureka_session_rsvps'
export function getSessionRsvps(userId: string): string[] {
  return read<Record<string, string[]>>(RSVP_KEY, {})[userId] ?? []
}
export function toggleSessionRsvp(userId: string, sessionId: string): boolean {
  const map = read<Record<string, string[]>>(RSVP_KEY, {})
  const list = map[userId] ?? []
  const next = list.includes(sessionId)
    ? list.filter((id) => id !== sessionId)
    : [...list, sessionId]
  map[userId] = next
  write(RSVP_KEY, map)

  if (next.includes(sessionId)) {
    sync('rsvp insert', () =>
      supabase
        .from('session_rsvps')
        .upsert({ user_id: userId, session_id: sessionId }, { onConflict: 'user_id,session_id' }),
    )
  } else {
    sync('rsvp delete', () =>
      supabase
        .from('session_rsvps')
        .delete()
        .eq('user_id', userId)
        .eq('session_id', sessionId),
    )
  }
  return next.includes(sessionId)
}

// ---------- Sprints ----------
const SPRINTS_KEY = 'eureka_sprints'
const ENROLLED_KEY = 'eureka_enrolled'
const ENROLLED_COUNTS_KEY = 'eureka_enrolled_counts'

function capacityFromSpots(spots?: string): number {
  const match = spots?.match(/(\d+)\s*(spots|students|remaining)/i)
  return match ? Number(match[1]) : 50
}

export type SprintWithEnrollment = Sprint & {
  enrolledUsers: string[]
  /** Authoritative aggregate count (does not leak the other students' ids). */
  enrolledCount: number
}

function enrolledCountFor(sprintId: string, fallback: number): number {
  const counts = read<Record<string, number>>(ENROLLED_COUNTS_KEY, {})
  return counts[sprintId] ?? fallback
}

export function getSprints(): SprintWithEnrollment[] {
  const base = read<Sprint[]>(SPRINTS_KEY, [])
  let rows = base
  if (!isSupabaseConfigured) {
    const ids = new Set(base.map((s) => s.id))
    rows = [...base]
    for (const s of seedSprints) if (!ids.has(s.id)) rows.push(s)
  }
  const enrolledMap = read<Record<string, string[]>>(ENROLLED_KEY, {})
  return rows
    .filter((s) => !isHidden('sprints', s.id))
    .map((s) => {
      const enrolledUsers = enrolledMap[s.id] ?? []
      return {
        ...s,
        published: s.published ?? true,
        capacity: s.capacity ?? capacityFromSpots(s.spots),
        objectives: s.objectives ?? [],
        milestones: s.milestones ?? [],
        mentorIds: s.mentorIds ?? [],
        mentorNames: s.mentorNames ?? [],
        liveSessionIds: s.liveSessionIds ?? [],
        opportunityIds: s.opportunityIds ?? [],
        enrolledUsers,
        enrolledCount: enrolledCountFor(s.id, enrolledUsers.length),
      }
    })
}
export function getPublishedSprints(): SprintWithEnrollment[] {
  return getSprints().filter((s) => s.published !== false)
}
export async function saveSprint(s: Sprint): Promise<{ ok: boolean; error?: string }> {
  const list = getSprints().map(({ enrolledUsers: _e, enrolledCount: _c, ...rest }) => rest)
  const idx = list.findIndex((x) => x.id === s.id)
  if (idx >= 0) list[idx] = s
  else list.unshift(s)
  write(SPRINTS_KEY, list)
  if (!isSupabaseConfigured) return { ok: true }

  const row = sprintRow(s)
  const first = await supabase.from('sprints').upsert(row)
  if (!first.error) return { ok: true }
  if (/column|schema cache|does not exist/i.test(first.error.message)) {
    // Older deployment without the data / opportunity_ids columns.
    const fallback: Row = withoutData(row)
    delete fallback.opportunity_ids
    const retry = await supabase.from('sprints').upsert(fallback)
    if (!retry.error) return { ok: true }
    return { ok: false, error: retry.error.message }
  }
  return { ok: false, error: first.error.message }
}
export async function deleteSprint(id: string): Promise<{ ok: boolean; error?: string }> {
  const list = getSprints()
    .filter((s) => s.id !== id)
    .map(({ enrolledUsers: _e, enrolledCount: _c, ...rest }) => rest)
  write(SPRINTS_KEY, list)
  hide('sprints', id)

  const map = read<Record<string, string[]>>(ENROLLED_KEY, {})
  delete map[id]
  write(ENROLLED_KEY, map)
  const counts = read<Record<string, number>>(ENROLLED_COUNTS_KEY, {})
  delete counts[id]
  write(ENROLLED_COUNTS_KEY, counts)

  if (!isSupabaseConfigured) return { ok: true }
  const { error } = await supabase.from('sprints').delete().eq('id', id)
  return error ? { ok: false, error: error.message } : { ok: true }
}

function bumpEnrolledCount(sprintId: string, delta: number): void {
  const counts = read<Record<string, number>>(ENROLLED_COUNTS_KEY, {})
  const current = counts[sprintId]
  if (typeof current === 'number') {
    counts[sprintId] = Math.max(0, current + delta)
    write(ENROLLED_COUNTS_KEY, counts)
  }
}

export async function joinSprint(
  userId: string,
  sprintId: string,
): Promise<{ ok: boolean; error?: string }> {
  const sprint = getSprints().find((s) => s.id === sprintId)
  if (!sprint) return { ok: false, error: 'Sprint not found.' }
  if (sprint.published === false) return { ok: false, error: 'This sprint is not open.' }
  const map = read<Record<string, string[]>>(ENROLLED_KEY, {})
  const list = map[sprintId] ?? []
  if (list.includes(userId)) return { ok: true }
  if (sprint.capacity && sprint.enrolledCount >= sprint.capacity) {
    return { ok: false, error: 'This sprint is full.' }
  }

  if (isSupabaseConfigured) {
    const { error } = await supabase
      .from('sprint_enrollments')
      .upsert({ user_id: userId, sprint_id: sprintId }, { onConflict: 'user_id,sprint_id' })
    if (error) return { ok: false, error: error.message }
  }

  map[sprintId] = [...list, userId]
  write(ENROLLED_KEY, map)
  bumpEnrolledCount(sprintId, 1)
  return { ok: true }
}

export async function leaveSprint(userId: string, sprintId: string): Promise<void> {
  const map = read<Record<string, string[]>>(ENROLLED_KEY, {})
  const wasEnrolled = (map[sprintId] ?? []).includes(userId)
  if (map[sprintId]) map[sprintId] = map[sprintId].filter((u) => u !== userId)
  write(ENROLLED_KEY, map)
  if (wasEnrolled) bumpEnrolledCount(sprintId, -1)
  if (isSupabaseConfigured) {
    await supabase
      .from('sprint_enrollments')
      .delete()
      .eq('user_id', userId)
      .eq('sprint_id', sprintId)
  }
}
export function getUserSprints(userId: string): SprintWithEnrollment[] {
  return getSprints().filter((s) => s.enrolledUsers.includes(userId))
}

// ---------- Community ----------
const POSTS_KEY = 'eureka_posts'
const REPLIES_KEY = 'eureka_replies'

export function getPosts(): Post[] {
  try {
    const parsed = read<Post[]>(POSTS_KEY, [])
    const merged = [...parsed]
    if (!isSupabaseConfigured) {
      const ids = new Set(parsed.map((p) => p.id))
      for (const p of seedPosts) if (!ids.has(p.id)) merged.push(p)
    }
    return merged
      .filter((p) => !isHidden('posts', p.id))
      .map((p) => ({
        ...p,
        tags: p.tags ?? [p.tag],
        body: p.body ?? p.excerpt,
        authorRole: p.authorRole ?? (p.badge?.toLowerCase().includes('mentor') ? 'mentor' : 'student'),
      }))
  } catch {
    return isSupabaseConfigured ? [] : seedPosts
  }
}
export function getPost(id: string): Post | null {
  return getPosts().find((p) => p.id === id) ?? null
}
export function savePost(post: Post): void {
  const list = getPosts()
  const idx = list.findIndex((p) => p.id === post.id)
  if (idx >= 0) list[idx] = post
  else list.unshift(post)
  write(POSTS_KEY, list)
  const row = postRow(post)
  syncUpsert('save post', 'posts', row, withoutData(row))
}
function setPostReplyCount(postId: string, count: number): void {
  const post = getPost(postId)
  if (!post) return
  const list = read<Post[]>(POSTS_KEY, []).filter((p) => p.id !== postId)
  list.unshift({ ...post, replies: count })
  write(POSTS_KEY, list)
  sync('post reply count', () => supabase.from('posts').update({ replies: count }).eq('id', postId))
}
export function deletePost(id: string): void {
  write(
    POSTS_KEY,
    getPosts().filter((p) => p.id !== id),
  )
  write(
    REPLIES_KEY,
    read<PostReply[]>(REPLIES_KEY, []).filter((r) => r.postId !== id),
  )
  hide('posts', id)
  sync('delete post', () => supabase.from('posts').delete().eq('id', id))
}

export function getReplies(postId: string): PostReply[] {
  return read<PostReply[]>(REPLIES_KEY, [])
    .filter((r) => r.postId === postId)
    .sort((a, b) => a.createdAt.localeCompare(b.createdAt))
}
export function addReply(input: {
  postId: string
  authorId: string
  authorName: string
  authorRole: UserRole
  body: string
}): PostReply {
  const reply: PostReply = {
    id: newId('reply'),
    postId: input.postId,
    authorId: input.authorId,
    authorName: input.authorName,
    authorRole: input.authorRole,
    body: input.body,
    createdAt: new Date().toISOString(),
    votes: 1,
  }
  write(REPLIES_KEY, [reply, ...read<PostReply[]>(REPLIES_KEY, [])])
  sync('add reply', () => supabase.from('post_replies').upsert(replyRow(reply)))

  const post = getPost(input.postId)
  if (post) {
    setPostReplyCount(input.postId, getReplies(input.postId).length)
    // Server-side triggers create cross-user notifications so a browser cannot
    // spam arbitrary users. Local demo mode keeps the old behaviour.
    if (!isSupabaseConfigured && post.authorId && post.authorId !== input.authorId) {
      addNotification({
        userId: post.authorId,
        type: 'community',
        title: 'New reply to your question',
        body: `${input.authorName} replied to “${post.title}”`,
        link: '/notifications',
      })
    }
  }
  return reply
}
export function deleteReply(id: string, postId: string): void {
  write(
    REPLIES_KEY,
    read<PostReply[]>(REPLIES_KEY, []).filter((r) => r.id !== id),
  )
  setPostReplyCount(postId, getReplies(postId).length)
  sync('delete reply', () => supabase.from('post_replies').delete().eq('id', id))
}

// ---------- Saved opportunities ----------
const SAVED_KEY = 'eureka_saved_opps'

function readSavedMap(): Record<string, string[]> {
  return read<Record<string, string[]>>(SAVED_KEY, {})
}
export const SAVED_EVENT = 'eureka:saved-change'

function notifySaved(userId: string, oppId: string, saved: boolean): void {
  if (typeof window === 'undefined') return
  window.dispatchEvent(new CustomEvent(SAVED_EVENT, { detail: { userId, oppId, saved } }))
}

export function getSavedOpportunityIds(userId: string): string[] {
  return readSavedMap()[userId] ?? []
}
export function saveOpportunityForUser(userId: string, oppId: string): void {
  const map = readSavedMap()
  const list = map[userId] ?? []
  if (!list.includes(oppId)) map[userId] = [...list, oppId]
  write(SAVED_KEY, map)
  notifySaved(userId, oppId, true)
  sync('save opportunity', () =>
    supabase
      .from('saved_opportunities')
      .upsert({ user_id: userId, opportunity_id: oppId }, { onConflict: 'user_id,opportunity_id' }),
  )
}
export function unsaveOpportunityForUser(userId: string, oppId: string): void {
  const map = readSavedMap()
  map[userId] = (map[userId] ?? []).filter((id) => id !== oppId)
  write(SAVED_KEY, map)
  notifySaved(userId, oppId, false)
  sync('unsave opportunity', () =>
    supabase
      .from('saved_opportunities')
      .delete()
      .eq('user_id', userId)
      .eq('opportunity_id', oppId),
  )
}

// ---------- Lesson progress ----------
const PROGRESS_KEY = 'eureka_lesson_progress'
export function getCompletedLessons(userId: string): string[] {
  return read<Record<string, string[]>>(PROGRESS_KEY, {})[userId] ?? []
}
export function toggleLessonComplete(userId: string, lessonId: string): string[] {
  const map = read<Record<string, string[]>>(PROGRESS_KEY, {})
  const list = map[userId] ?? []
  const nowDone = !list.includes(lessonId)
  map[userId] = nowDone ? [...list, lessonId] : list.filter((id) => id !== lessonId)
  write(PROGRESS_KEY, map)

  if (nowDone) {
    sync('lesson complete', () =>
      supabase
        .from('lesson_progress')
        .upsert({ user_id: userId, lesson_id: lessonId }, { onConflict: 'user_id,lesson_id' }),
    )
  } else {
    sync('lesson reset', () =>
      supabase
        .from('lesson_progress')
        .delete()
        .eq('user_id', userId)
        .eq('lesson_id', lessonId),
    )
  }
  return map[userId]
}

// ---------- Notifications ----------
export interface AppNotification {
  id: string
  userId: string
  type: 'opportunity' | 'sprint' | 'community' | 'system' | 'deadline' | 'booking'
  title: string
  body: string
  link?: string
  read: boolean
  createdAt: string
}

function mapNotification(r: Row): AppNotification {
  return {
    id: r.id as string,
    userId: r.user_id as string,
    type: (r.type as AppNotification['type']) ?? 'system',
    title: (r.title as string) ?? '',
    body: (r.body as string) ?? '',
    link: (r.link as string) ?? undefined,
    read: (r.read as boolean) ?? false,
    createdAt: (r.created_at as string) ?? '',
  }
}

function notificationRow(n: AppNotification): Row {
  return {
    id: n.id,
    user_id: n.userId,
    type: n.type,
    title: n.title,
    body: n.body,
    link: n.link ?? null,
    read: n.read,
    created_at: n.createdAt,
  }
}

const NOTIFS_KEY = 'eureka_notifs'
export const NOTIFICATIONS_EVENT = 'eureka:notifications-changed'

function notifyNotificationChange(): void {
  if (typeof window !== 'undefined') {
    window.dispatchEvent(new CustomEvent(NOTIFICATIONS_EVENT))
  }
}

export function getNotifications(userId: string): AppNotification[] {
  return read<AppNotification[]>(NOTIFS_KEY, [])
    .filter((n) => n.userId === userId)
    .sort((a, b) => b.createdAt.localeCompare(a.createdAt))
}
export function addNotification(n: Omit<AppNotification, 'id' | 'createdAt' | 'read'>): void {
  const all = read<AppNotification[]>(NOTIFS_KEY, [])
  const notification: AppNotification = {
    ...n,
    id: newId('notif'),
    read: false,
    createdAt: new Date().toISOString(),
  }
  all.unshift(notification)
  write(NOTIFS_KEY, all)
  notifyNotificationChange()
  sync('add notification', () => supabase.from('notifications').upsert(notificationRow(notification)))
}
export function markNotificationRead(id: string): void {
  const all = read<AppNotification[]>(NOTIFS_KEY, [])
  const idx = all.findIndex((n) => n.id === id)
  if (idx >= 0) all[idx].read = true
  write(NOTIFS_KEY, all)
  notifyNotificationChange()
  sync('read notification', () => supabase.from('notifications').update({ read: true }).eq('id', id))
}
export function markAllNotificationsRead(userId: string): void {
  const all = read<AppNotification[]>(NOTIFS_KEY, [])
  for (const n of all) if (n.userId === userId) n.read = true
  write(NOTIFS_KEY, all)
  notifyNotificationChange()
  sync('read all notifications', () =>
    supabase.from('notifications').update({ read: true }).eq('user_id', userId),
  )
}
export function getUnreadCount(userId: string): number {
  // Community notifications are not surfaced after the Community section was
  // removed; do not let them create a permanent unread dot.
  return getNotifications(userId).filter((n) => !n.read && n.type !== 'community').length
}

// ---------- Mentor specialisations ----------
const TRACKS_KEY = 'eureka_mentor_tracks'
export function getMentorTracks(userId: string): string[] {
  return read<Record<string, string[]>>(TRACKS_KEY, {})[userId] ?? []
}
export function setMentorTracks(userId: string, tracks: string[]): void {
  const map = read<Record<string, string[]>>(TRACKS_KEY, {})
  map[userId] = tracks
  write(TRACKS_KEY, map)
  sync('save tracks', () =>
    supabase
      .from('mentor_tracks')
      .upsert({ user_id: userId, tracks }, { onConflict: 'user_id' }),
  )
}
export function getAllMentorTracks(): Record<string, string[]> {
  return read<Record<string, string[]>>(TRACKS_KEY, {})
}

// ---------- Service bookings ----------
export type BookingStatus = 'requested' | 'confirmed' | 'completed' | 'cancelled'

export interface Booking {
  id: string
  serviceId: string
  serviceTitle: string
  studentId: string
  studentName: string
  mentorId?: string
  mentorName?: string
  date: string
  time: string
  notes: string
  status: BookingStatus
  createdAt: string
}

function mapBooking(r: Row): Booking {
  return {
    id: r.id as string,
    serviceId: (r.service_id as string) ?? '',
    serviceTitle: (r.service_title as string) ?? '',
    studentId: (r.student_id as string) ?? '',
    studentName: (r.student_name as string) ?? '',
    mentorId: (r.mentor_id as string) ?? undefined,
    mentorName: (r.mentor_name as string) ?? undefined,
    date: (r.date as string) ?? '',
    time: (r.time as string) ?? '',
    notes: (r.notes as string) ?? '',
    status: (r.status as BookingStatus) ?? 'requested',
    createdAt: (r.created_at as string) ?? '',
  }
}

function bookingRow(b: Booking): Row {
  return {
    id: b.id,
    service_id: b.serviceId,
    service_title: b.serviceTitle,
    student_id: b.studentId,
    student_name: b.studentName,
    mentor_id: b.mentorId ?? null,
    mentor_name: b.mentorName ?? null,
    date: b.date,
    time: b.time,
    notes: b.notes,
    status: b.status,
    created_at: b.createdAt,
  }
}

function bookingPatchRow(patch: Partial<Booking>): Row {
  const row: Row = {}
  if (patch.serviceId !== undefined) row.service_id = patch.serviceId
  if (patch.serviceTitle !== undefined) row.service_title = patch.serviceTitle
  if (patch.studentId !== undefined) row.student_id = patch.studentId
  if (patch.studentName !== undefined) row.student_name = patch.studentName
  if (patch.mentorId !== undefined) row.mentor_id = patch.mentorId ?? null
  if (patch.mentorName !== undefined) row.mentor_name = patch.mentorName ?? null
  if (patch.date !== undefined) row.date = patch.date
  if (patch.time !== undefined) row.time = patch.time
  if (patch.notes !== undefined) row.notes = patch.notes
  if (patch.status !== undefined) row.status = patch.status
  return row
}

const BOOKINGS_KEY = 'eureka_bookings'

export function getBookings(): Booking[] {
  return read<Booking[]>(BOOKINGS_KEY, []).sort((a, b) =>
    a.date.localeCompare(b.date),
  )
}
export function getStudentBookings(studentId: string): Booking[] {
  return getBookings().filter((b) => b.studentId === studentId)
}
export function getMentorBookings(mentorId: string): Booking[] {
  return getBookings().filter((b) => b.mentorId === mentorId)
}
export async function createBooking(
  input: Omit<Booking, 'id' | 'createdAt' | 'status'>,
): Promise<{ ok: boolean; error?: string; booking?: Booking }> {
  if (!input.date || !input.time) {
    return { ok: false, error: 'Choose a preferred date and time.' }
  }
  const today = new Date().toISOString().slice(0, 10)
  if (input.date < today) {
    return { ok: false, error: 'Choose today or a future date.' }
  }
  const duplicate = getBookings().some(
    (b) =>
      b.studentId === input.studentId &&
      b.serviceId === input.serviceId &&
      b.date === input.date &&
      b.time === input.time &&
      b.status !== 'cancelled',
  )
  if (duplicate) {
    return { ok: false, error: 'You already requested this service for that time.' }
  }

  const booking: Booking = {
    ...input,
    id: newId('booking'),
    status: 'requested',
    createdAt: new Date().toISOString(),
  }

  if (isSupabaseConfigured) {
    const { error } = await supabase.from('service_bookings').upsert(bookingRow(booking))
    if (error) return { ok: false, error: error.message }
  }

  write(BOOKINGS_KEY, [...getBookings(), booking])

  // In Supabase mode the database trigger creates notifications for the student
  // and mentor, so the browser never writes to another user's inbox.
  if (!isSupabaseConfigured) {
    addNotification({
      userId: input.studentId,
      type: 'booking',
      title: 'Service request submitted',
      body: `${input.serviceTitle} — ${input.date} at ${input.time}`,
      link: '/services',
    })
    if (input.mentorId) {
      addNotification({
        userId: input.mentorId,
        type: 'booking',
        title: 'New service request',
        body: `${input.studentName} requested ${input.serviceTitle}`,
        link: '/mentor',
      })
    }
  }
  return { ok: true, booking }
}
export function updateBooking(id: string, patch: Partial<Booking>): void {
  write(
    BOOKINGS_KEY,
    getBookings().map((b) => (b.id === id ? { ...b, ...patch } : b)),
  )
  sync('update booking', () =>
    supabase.from('service_bookings').update(bookingPatchRow(patch)).eq('id', id),
  )
}
export function deleteBooking(id: string): void {
  write(
    BOOKINGS_KEY,
    getBookings().filter((b) => b.id !== id),
  )
  sync('delete booking', () => supabase.from('service_bookings').delete().eq('id', id))
}
