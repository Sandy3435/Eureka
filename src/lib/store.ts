/*
 * Content store for opportunities, courses, and services.
 *
 * Supabase is the source of truth when configured. Seed content is merged in
 * so a fresh project still has something to show; records deleted through the
 * admin dashboard are remembered locally and never reappear.
 */

import { isSupabaseConfigured, supabase } from './supabase'
import {
  courses as seedCourses,
  opportunities as seedOpportunities,
  services as seedServices,
} from '../data/mockData'
import type { Course, Opportunity, Service } from '../data/mockData'
import { daysUntil, isExpired } from './format'

const OPPS_KEY = 'eureka_opps'
const COURSES_KEY = 'eureka_courses'
const SERVICES_KEY = 'eureka_services'
const INFO_SESSIONS_KEY = 'eureka_info_sessions'
const HIDDEN_KEY = 'eureka_hidden_content'
const ID_MAP_KEY = 'eureka_id_map'

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

function deleteIdFor(kind: string, id: string): string {
  if (UUID_RE.test(id)) return id
  return readIdMap()[`${kind}:${id}`] ?? ''
}

/*
 * Seed content has readable ids (e.g. "questbridge"). Postgres needs UUIDs, so
 * the first edit of a seed item claims a stable UUID which is reused on every
 * later save. The merge step uses the same map to avoid re-adding the seed.
 */
function readIdMap(): Record<string, string> {
  try {
    return JSON.parse(localStorage.getItem(ID_MAP_KEY) ?? '{}')
  } catch {
    return {}
  }
}
function writeIdMap(map: Record<string, string>): void {
  localStorage.setItem(ID_MAP_KEY, JSON.stringify(map))
}
function dbIdFor(kind: string, id: string): string {
  if (UUID_RE.test(id)) return id
  const map = readIdMap()
  const key = `${kind}:${id}`
  if (!map[key]) {
    map[key] =
      typeof crypto !== 'undefined' && 'randomUUID' in crypto
        ? crypto.randomUUID()
        : `${Date.now()}-${Math.random().toString(36).slice(2)}`
    writeIdMap(map)
  }
  return map[key]
}

/* Read-only lookup that never claims a new id (used on read paths). */
function resolveDbId(kind: string, id: string): string | undefined {
  if (UUID_RE.test(id)) return id
  return readIdMap()[`${kind}:${id}`]
}

function readLocal<T>(key: string, seed: T[]): T[] {
  try {
    const raw = localStorage.getItem(key)
    const parsed = raw ? (JSON.parse(raw) as T[]) : []
    return parsed.length ? parsed : [...seed]
  } catch {
    return [...seed]
  }
}
function writeLocal<T>(key: string, value: T[]): void {
  localStorage.setItem(key, JSON.stringify(value))
}

function hiddenIds(): Record<string, string[]> {
  try {
    return JSON.parse(localStorage.getItem(HIDDEN_KEY) ?? '{}')
  } catch {
    return {}
  }
}
function hide(kind: string, id: string): void {
  const map = hiddenIds()
  map[kind] = [...(map[kind] ?? []), id]
  localStorage.setItem(HIDDEN_KEY, JSON.stringify(map))
}
function isHidden(kind: string, id: string): boolean {
  return (hiddenIds()[kind] ?? []).includes(id)
}
function mergeSeeds<T extends { id: string }>(kind: string, rows: T[], seeds: T[]): T[] {
  const ids = new Set(rows.map((r) => r.id))
  const map = readIdMap()
  return [
    ...rows,
    ...seeds.filter(
      (s) =>
        !ids.has(s.id) &&
        !isHidden(kind, s.id) &&
        !(map[`${kind}:${s.id}`] && ids.has(map[`${kind}:${s.id}`])),
    ),
  ]
}

type Row = Record<string, unknown>

async function upsertRow(
  table: string,
  full: Row,
  core: Row,
): Promise<{ ok: boolean; error?: string; degraded?: boolean }> {
  const first = await supabase.from(table).upsert(full)
  if (!first.error) return { ok: true }
  if (/column|schema cache|does not exist/i.test(first.error.message)) {
    const retry = await supabase.from(table).upsert(core)
    if (retry.error) {
      console.error(`${table} upsert:`, retry.error.message)
      return { ok: false, error: retry.error.message }
    }
    console.warn(`${table}: extended columns missing — run supabase/v1_schema.sql`)
    return { ok: true, degraded: true }
  }
  console.error(`${table} upsert:`, first.error.message)
  return { ok: false, error: first.error.message }
}

function writeLocalRow<T extends { id: string }>(key: string, row: T): void {
  const list = readLocal<T>(key, [])
  const idx = list.findIndex((r) => r.id === row.id)
  if (idx >= 0) list[idx] = row
  else list.unshift(row)
  writeLocal(key, list)
}

// ---------- Opportunities ----------
function mapOpportunity(r: Record<string, unknown>): Opportunity {
  return {
    id: r.id as string,
    title: (r.title as string) ?? '',
    match: (r.match as number) ?? 80,
    tags: (r.tags as string[]) ?? [],
    award: (r.award as string) ?? '',
    awardIcon: (r.award_icon as string) ?? 'workspace_premium',
    summary: (r.summary as string) ?? '',
    deadline: (r.deadline as string) ?? '',
    deadlineDate: (r.deadline_date as string) ?? undefined,
    daysLeft: (r.days_left as number) ?? 30,
    fullRide: (r.full_ride as boolean) ?? false,
    flyIn: (r.fly_in as boolean) ?? false,
    noEssay: (r.no_essay as boolean) ?? false,
    category: (r.category as string) ?? 'Scholarship',
    organizer: (r.organizer as string) ?? '',
    requiredDocuments: (r.required_documents as string[]) ?? [],
    instructions: (r.instructions as string) ?? '',
    applicationLink: (r.application_link as string) ?? '',
    published: (r.published as boolean) ?? true,
    deadlineStatus: (r.deadline_status as string) ?? undefined,
    verifiedAt: (r.verified_at as string) ?? undefined,
    lastCheckedAt: (r.last_checked_at as string) ?? undefined,
    sourceName: (r.source_name as string) ?? undefined,
    sourceUrl: (r.source_url as string) ?? undefined,
    featured: Boolean(r.featured),
    createdAt: (r.created_at as string) ?? undefined,
    evidence: (r.evidence as Opportunity['evidence']) ?? undefined,
    eligibility: (r.eligibility as Opportunity['eligibility']) ?? {},
  }
}

/** Keep the displayed countdown accurate even when the stored value is stale. */
function normalizeOpportunity(opp: Opportunity): Opportunity {
  const computed = daysUntil(opp.deadlineDate)
  return computed === null ? opp : { ...opp, daysLeft: Math.max(computed, 0) }
}

export async function getOpportunities(): Promise<Opportunity[]> {
  if (isSupabaseConfigured) {
    const { data, error } = await supabase
      .from('opportunities')
      .select('*')
      .order('created_at', { ascending: false })
    if (error || !data) {
      // Offline/DB error: use the last known server copy, never demo seeds.
      return readLocal(OPPS_KEY, []).map(normalizeOpportunity)
    }
    // Supabase is the source of truth. Demo seed rows must never be mixed into
    // production content (they carry fictional deadlines and old programmes),
    // and stale browser copies must never override a newer server row. Cache the
    // server result only as an offline fallback for the next load.
    const rows = data
      .map((r) => mapOpportunity(r as Record<string, unknown>))
      .map(normalizeOpportunity)
    writeLocal(OPPS_KEY, rows)
    return rows
  }
  return mergeSeeds('opps', readLocal(OPPS_KEY, []), seedOpportunities).map(
    normalizeOpportunity,
  )
}

export async function getPublishedOpportunities(): Promise<Opportunity[]> {
  // Hide rows that are flagged published but whose deadline has passed. The
  // scraper also unpublishes these twice a day; this covers the gap.
  return (await getOpportunities()).filter(
    (o) => o.published !== false && !isExpired(o.deadlineDate),
  )
}

export async function saveOpportunity(
  opp: Opportunity,
  options?: { requireFeatured?: boolean },
): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const { data: u } = await supabase.auth.getUser()
    const dbId = dbIdFor('opps', opp.id)
    const createdBy = u.user?.id ?? null
    const core = {
      id: dbId,
      title: opp.title,
      match: opp.match,
      tags: opp.tags,
      award: opp.award,
      award_icon: opp.awardIcon,
      summary: opp.summary,
      deadline: opp.deadline,
      days_left: Math.max(0, daysUntil(opp.deadlineDate) ?? opp.daysLeft),
      full_ride: opp.fullRide ?? false,
      fly_in: opp.flyIn ?? false,
      no_essay: opp.noEssay ?? false,
      eligibility: opp.eligibility ?? {},
      created_by: createdBy,
    }
    const featured = opp.featured ?? false
    const res = await upsertRow(
      'opportunities',
      {
        ...core,
        category: opp.category ?? 'Scholarship',
        required_documents: opp.requiredDocuments ?? [],
        instructions: opp.instructions ?? '',
        application_link: opp.applicationLink ?? '',
        published: opp.published ?? true,
        // Featured status lives in the 20261229 migration; it is extended-only so
        // older schemas fall back to `core` and report `degraded`.
        featured,
        // Keep the machine-readable deadline in sync with admin edits. It lives
        // in the extended schema, so it is not part of the fallback `core` row.
        deadline_date: opp.deadlineDate || null,
      },
      core,
    )
    if (!res.ok) return res
    if (options?.requireFeatured && res.degraded) {
      return {
        ok: false,
        error:
          'Featured status is unavailable until the featured-opportunities migration is applied. Run supabase/migrations/20261229000000_featured_opportunities.sql in Supabase, then try again.',
      }
    }
    writeLocalRow(OPPS_KEY, { ...opp, id: dbId, featured })
    return { ok: true }
  }
  const list = readLocal(OPPS_KEY, seedOpportunities)
  const idx = list.findIndex((o) => o.id === opp.id)
  const featured = opp.featured ?? false
  if (idx >= 0) {
    list[idx] = {
      ...opp,
      featured,
      createdAt: opp.createdAt ?? list[idx].createdAt,
    }
  } else {
    list.unshift({
      ...opp,
      featured,
      createdAt: opp.createdAt ?? new Date().toISOString(),
    })
  }
  writeLocal(OPPS_KEY, list)
  return { ok: true }
}

export async function setOpportunityFeatured(
  opp: Opportunity,
  featured: boolean,
): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    return saveOpportunity({ ...opp, featured }, { requireFeatured: true })
  }
  return saveOpportunity({ ...opp, featured })
}

export async function deleteOpportunity(id: string): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const dbId = deleteIdFor('opps', id)
    if (dbId) {
      const { error } = await supabase.from('opportunities').delete().eq('id', dbId)
      if (error) return { ok: false, error: error.message }
    }
  }
  hide('opps', id)
  const dbId = deleteIdFor('opps', id)
  writeLocal(
    OPPS_KEY,
    readLocal(OPPS_KEY, seedOpportunities).filter((o) => o.id !== id && o.id !== dbId),
  )
  return { ok: true }
}

// ---------- Courses ----------
function mapCourse(r: Record<string, unknown>): Course {
  return {
    id: r.id as string,
    title: (r.title as string) ?? '',
    description: (r.description as string) ?? '',
    category: (r.category as Course['category']) ?? 'foundations',
    modules: (r.modules as number) ?? 4,
    price: r.price != null ? String(r.price) : undefined,
    free: (r.free as boolean) ?? true,
    topics: (r.topics as string[]) ?? [],
    stats: (r.stats as Course['stats']) ?? [],
    cta: (r.cta as string) ?? 'View Syllabus',
    ctaIcon: (r.cta_icon as string) ?? 'arrow_forward',
    gradient:
      (r.gradient as string) ?? 'from-primary-container via-primary to-secondary-fixed',
    icon: (r.icon as string) ?? 'auto_stories',
    published: (r.published as boolean) ?? true,
    lessons: (r.lessons as Course['lessons']) ?? [],
    resources: (r.resources as Course['resources']) ?? [],
  }
}

export async function getCourses(): Promise<Course[]> {
  if (isSupabaseConfigured) {
    const { data, error } = await supabase
      .from('courses')
      .select('*')
      .order('created_at', { ascending: false })
    // Supabase is the source of truth: never mix demo seeds into production
    // content. Admin-created/published courses are the only real catalogue.
    if (error || !data) return readLocal(COURSES_KEY, [])
    const rows = data.map((r) => mapCourse(r as Record<string, unknown>))
    writeLocal(COURSES_KEY, rows)
    return rows
  }
  return mergeSeeds('courses', readLocal(COURSES_KEY, []), seedCourses)
}

export async function getPublishedCourses(): Promise<Course[]> {
  return (await getCourses()).filter((c) => c.published !== false)
}

export async function saveCourse(course: Course): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const { data: u } = await supabase.auth.getUser()
    const dbId = dbIdFor('courses', course.id)
    const core = {
      id: dbId,
      title: course.title,
      description: course.description,
      category: course.category,
      modules: course.modules,
      price: course.price ? Number(String(course.price).replace(/[^0-9.]/g, '')) : null,
      free: course.free ?? true,
      topics: course.topics,
      stats: course.stats,
      cta: course.cta,
      cta_icon: course.ctaIcon,
      gradient: course.gradient,
      icon: course.icon,
      created_by: u.user?.id ?? null,
    }
    const res = await upsertRow(
      'courses',
      {
        ...core,
        published: course.published ?? true,
        lessons: course.lessons ?? [],
        resources: course.resources ?? [],
      },
      core,
    )
    if (!res.ok) return res
    writeLocalRow(COURSES_KEY, { ...course, id: dbId })
    return { ok: true }
  }
  const list = readLocal(COURSES_KEY, seedCourses)
  const idx = list.findIndex((c) => c.id === course.id)
  if (idx >= 0) list[idx] = course
  else list.unshift(course)
  writeLocal(COURSES_KEY, list)
  return { ok: true }
}

export async function deleteCourse(id: string): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const dbId = deleteIdFor('courses', id)
    if (dbId) {
      const { error } = await supabase.from('courses').delete().eq('id', dbId)
      if (error) return { ok: false, error: error.message }
    }
  }
  hide('courses', id)
  const dbId = deleteIdFor('courses', id)
  writeLocal(
    COURSES_KEY,
    readLocal(COURSES_KEY, seedCourses).filter((c) => c.id !== id && c.id !== dbId),
  )
  return { ok: true }
}

// ---------- Services ----------
function mapService(r: Record<string, unknown>): Service {
  return {
    id: r.id as string,
    title: (r.title as string) ?? '',
    description: (r.description as string) ?? '',
    category: (r.category as Service['category']) ?? 'writing',
    price: (r.price as string) ?? '',
    priceUnit: (r.price_unit as string) ?? '',
    badge: (r.badge as string) ?? undefined,
    badgeIcon: (r.badge_icon as string) ?? undefined,
    badgeTone: (r.badge_tone as Service['badgeTone']) ?? 'neutral',
    features: (r.features as Service['features']) ?? [],
    cta: (r.cta as string) ?? 'Book now',
    ctaTone: (r.cta_tone as Service['ctaTone']) ?? 'primary',
    mentorId: (r.mentor_id as string) ?? undefined,
    mentorName: (r.mentor_name as string) ?? undefined,
    published: (r.published as boolean) ?? true,
  }
}

export async function getServices(): Promise<Service[]> {
  if (isSupabaseConfigured) {
    const { data, error } = await supabase
      .from('services')
      .select('*')
      .order('created_at', { ascending: false })
    if (error || !data) return readLocal(SERVICES_KEY, [])
    const rows = data.map((r) => mapService(r as Record<string, unknown>))
    writeLocal(SERVICES_KEY, rows)
    return rows
  }
  return mergeSeeds('services', readLocal(SERVICES_KEY, []), seedServices)
}

export async function getPublishedServices(): Promise<Service[]> {
  return (await getServices()).filter((s) => s.published !== false)
}

export async function saveService(service: Service): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const { data: u } = await supabase.auth.getUser()
    const dbId = dbIdFor('services', service.id)
    const core = {
      id: dbId,
      title: service.title,
      description: service.description,
      category: service.category,
      price: service.price,
      price_unit: service.priceUnit,
      badge: service.badge,
      badge_icon: service.badgeIcon,
      badge_tone: service.badgeTone,
      features: service.features ?? [],
      cta: service.cta,
      cta_tone: service.ctaTone,
      created_by: u.user?.id ?? null,
    }
    const res = await upsertRow(
      'services',
      {
        ...core,
        mentor_id: service.mentorId ?? null,
        mentor_name: service.mentorName ?? null,
        published: service.published ?? true,
      },
      core,
    )
    if (!res.ok) return res
    writeLocalRow(SERVICES_KEY, { ...service, id: dbId })
    return { ok: true }
  }
  const list = readLocal(SERVICES_KEY, seedServices)
  const idx = list.findIndex((s) => s.id === service.id)
  if (idx >= 0) list[idx] = service
  else list.unshift(service)
  writeLocal(SERVICES_KEY, list)
  return { ok: true }
}

export async function deleteService(id: string): Promise<{ ok: boolean; error?: string }> {
  if (isSupabaseConfigured) {
    const dbId = deleteIdFor('services', id)
    if (dbId) {
      const { error } = await supabase.from('services').delete().eq('id', dbId)
      if (error) return { ok: false, error: error.message }
    }
  }
  hide('services', id)
  const dbId = deleteIdFor('services', id)
  writeLocal(
    SERVICES_KEY,
    readLocal(SERVICES_KEY, seedServices).filter((s) => s.id !== id && s.id !== dbId),
  )
  return { ok: true }
}

// ---------- Linked info sessions ----------
/*
 * Info sessions are attached to an opportunity. They have no published flag of
 * their own — visibility is inherited from the parent opportunity (enforced in
 * SQL via the "info_sessions read published" policy). `sessionDate` is an ISO
 * date string (YYYY-MM-DD).
 */
export interface OpportunityInfoSession {
  id: string
  opportunityId: string
  title: string
  sessionDate: string
  sessionTime: string
  registrationLink: string
}

function mapInfoSession(r: Row): OpportunityInfoSession {
  return {
    id: r.id as string,
    opportunityId: (r.opportunity_id as string) ?? '',
    title: (r.title as string) ?? '',
    sessionDate: (r.session_date as string) ?? '',
    sessionTime: (r.session_time as string) ?? '',
    registrationLink: (r.registration_link as string) ?? '',
  }
}

function infoSessionRow(s: OpportunityInfoSession, dbId: string): Row {
  return {
    id: s.id,
    opportunity_id: dbId,
    title: s.title,
    session_date: s.sessionDate,
    session_time: s.sessionTime,
    registration_link: s.registrationLink,
  }
}

export async function getOpportunityInfoSessions(
  opportunityId: string,
): Promise<OpportunityInfoSession[]> {
  const dbId = resolveDbId('opps', opportunityId)
  let server: OpportunityInfoSession[] = []
  if (isSupabaseConfigured && dbId) {
    const { data, error } = await supabase
      .from('info_sessions')
      .select('*')
      .eq('opportunity_id', dbId)
      .order('session_date', { ascending: true })
    if (!error && data) {
      server = (data as Record<string, unknown>[]).map((r) => ({
        ...mapInfoSession(r),
        opportunityId,
      }))
    }
  }
  if (isSupabaseConfigured && dbId) {
    // Server is authoritative for database-backed opportunities.
    return server.sort((a, b) => a.sessionDate.localeCompare(b.sessionDate))
  }
  const local = readLocal<OpportunityInfoSession>(INFO_SESSIONS_KEY, []).filter(
    (s) => s.opportunityId === opportunityId,
  )
  const byId = new Map(local.map((s) => [s.id, s]))
  const serverIds = new Set(server.map((s) => s.id))
  const merged = [
    ...server.map((s) => (byId.has(s.id) ? { ...byId.get(s.id), ...s } : s)),
    ...local.filter((s) => !serverIds.has(s.id)),
  ]
  return merged.sort((a, b) => a.sessionDate.localeCompare(b.sessionDate))
}

export async function saveOpportunityInfoSession(
  session: OpportunityInfoSession,
): Promise<void> {
  const dbId = dbIdFor('opps', session.opportunityId)
  if (isSupabaseConfigured) {
    const { error } = await supabase
      .from('info_sessions')
      .upsert(infoSessionRow(session, dbId))
    if (error) console.error('saveOpportunityInfoSession:', error.message)
  }
  const list = readLocal<OpportunityInfoSession>(INFO_SESSIONS_KEY, [])
  const idx = list.findIndex((s) => s.id === session.id)
  if (idx >= 0) list[idx] = session
  else list.push(session)
  writeLocal(INFO_SESSIONS_KEY, list)
}

export async function deleteOpportunityInfoSession(id: string): Promise<void> {
  if (isSupabaseConfigured) {
    await supabase.from('info_sessions').delete().eq('id', id)
  }
  writeLocal(
    INFO_SESSIONS_KEY,
    readLocal<OpportunityInfoSession>(INFO_SESSIONS_KEY, []).filter((s) => s.id !== id),
  )
}

// ---------- Sourcing list (admin-fed URLs the scraper vets and watches) ----------
export type SourcingStatus = 'pending' | 'open' | 'closed' | 'rejected' | 'error'

export interface SourcingItem {
  id: string
  url: string
  title: string
  status: SourcingStatus
  notes: string
  lastChecked?: string
  createdAt: string
}

function mapSourcing(r: Row): SourcingItem {
  return {
    id: r.id as string,
    url: (r.url as string) ?? '',
    title: (r.title as string) ?? '',
    status: (r.status as SourcingStatus) ?? 'pending',
    notes: (r.notes as string) ?? '',
    lastChecked: (r.last_checked as string) ?? undefined,
    createdAt: (r.created_at as string) ?? '',
  }
}

export async function getSourcingItems(): Promise<SourcingItem[]> {
  if (!isSupabaseConfigured) return []
  const { data, error } = await supabase
    .from('sourcing')
    .select('*')
    .order('created_at', { ascending: false })
  if (error) {
    console.error('sourcing read:', error.message)
    return []
  }
  return (data ?? []).map((r) => mapSourcing(r as Row))
}

export async function addSourcingUrls(urls: string[]): Promise<number> {
  const clean = [...new Set(urls.map((u) => u.trim()).filter((u) => u.startsWith('http')))]
  if (!clean.length) return 0
  if (!isSupabaseConfigured) return 0
  const { error } = await supabase.from('sourcing').insert(
    clean.map((url) => ({ url, status: 'pending' })),
  )
  if (error) console.error('sourcing insert:', error.message)
  return clean.length
}

export async function deleteSourcingItem(id: string): Promise<void> {
  if (!isSupabaseConfigured) return
  const { error } = await supabase.from('sourcing').delete().eq('id', id)
  if (error) console.error('sourcing delete:', error.message)
}

export function resetStore(): void {
  localStorage.removeItem(OPPS_KEY)
  localStorage.removeItem(COURSES_KEY)
  localStorage.removeItem(SERVICES_KEY)
  localStorage.removeItem(INFO_SESSIONS_KEY)
  localStorage.removeItem(HIDDEN_KEY)
  localStorage.removeItem(ID_MAP_KEY)
}
export function newContentId(prefix: string): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) {
    return crypto.randomUUID()
  }
  return `${prefix}_${Date.now()}`
}
