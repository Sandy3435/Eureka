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
import type { Course, Opportunity, OpportunityDetailBridge, OpportunityKeyDate, Service } from '../data/mockData'
import { daysUntil, isExpired } from './format'
import { formatValueLedTitle } from './valueTitle'

const OPPS_KEY = 'eureka_opps'
const OPPS_SNAPSHOT_AT_KEY = 'eureka_opps_cached_at'
const PERSISTED_PUBLISHED_TTL = 120_000
const COURSES_KEY = 'eureka_courses'
const SERVICES_KEY = 'eureka_services'
const INFO_SESSIONS_KEY = 'eureka_info_sessions'
const HIDDEN_KEY = 'eureka_hidden_content'
const ID_MAP_KEY = 'eureka_id_map'

const UUID_RE =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i

/*
 * Shared in-memory query cache.
 *
 * Directory pages (home, public catalogue, landing, profile, sprints, detail
 * "similar" lists) all ask for the same published list; without a cache every
 * navigation re-downloads the whole table. Entries are fresh for a short TTL
 * and concurrent callers share one in-flight request. Mutations invalidate the
 * affected prefixes so the next read sees the change.
 */
const QUERY_TTL = {
  published: 60_000,
  admin: 30_000,
  catalog: 60_000,
  detail: 60_000,
  infoSessions: 60_000,
  sourcing: 30_000,
} as const

interface CacheEntry<T> {
  data: T
  at: number
}
const queryCache = new Map<string, CacheEntry<unknown>>()
const inflightQueries = new Map<string, Promise<unknown>>()

function invalidateQuery(prefix: string): void {
  for (const key of Array.from(queryCache.keys())) {
    if (key.startsWith(prefix)) queryCache.delete(key)
  }
}

async function cachedQuery<T>(
  key: string,
  ttl: number,
  fetcher: () => Promise<T>,
): Promise<T> {
  const entry = queryCache.get(key) as CacheEntry<T> | undefined
  if (entry && Date.now() - entry.at < ttl) return entry.data
  const pending = inflightQueries.get(key) as Promise<T> | undefined
  if (pending) return pending
  const promise = (async () => {
    try {
      const data = await fetcher()
      queryCache.set(key, { data, at: Date.now() })
      return data
    } catch (error) {
      // Serve the last good value while offline if we have one.
      if (entry) return entry.data
      throw error
    } finally {
      inflightQueries.delete(key)
    }
  })()
  inflightQueries.set(key, promise)
  return promise
}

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
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch (err) {
    console.warn(`localStorage write skipped for ${key}:`, err instanceof Error ? err.message : err)
  }
}

/* ---------- deferred, trimmed snapshot writes (offline fallback) ---------- */

const SNAPSHOT_MAX_DATA_URL = 2048
const pendingSnapshotWrites = new Map<string, { cancel: () => void }>()

function isHeavyDataUrl(value: unknown): boolean {
  return typeof value === 'string' && /^data:/i.test(value) && value.length > SNAPSHOT_MAX_DATA_URL
}

/**
 * The offline snapshot only needs what the directory/cards can render. Strip
 * scraper evidence and inline base64 images so the localStorage write stays
 * small and never blocks the main thread.
 */
function snapshotOpportunity(opp: Opportunity): Opportunity {
  const copy: Opportunity = { ...opp }
  delete copy.evidence
  if (isHeavyDataUrl(copy.imageUrl)) {
    copy.imageUrl = ''
    copy.imageOriginalUrl = ''
    copy.imageVariants = undefined
  } else {
    if (isHeavyDataUrl(copy.imageOriginalUrl)) copy.imageOriginalUrl = ''
    if (copy.imageVariants) {
      const variants = Object.fromEntries(
        Object.entries(copy.imageVariants).filter(([, value]) => !isHeavyDataUrl(value)),
      )
      copy.imageVariants = Object.keys(variants).length ? variants : undefined
    }
  }
  if (isHeavyDataUrl(copy.organizerLogoUrl)) copy.organizerLogoUrl = ''
  return copy
}

interface IdleScheduler {
  requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number
  cancelIdleCallback?: (id: number) => void
}

function scheduleSnapshotWrite(rows: Opportunity[]): void {
  if (typeof window === 'undefined') return
  const key = OPPS_KEY
  pendingSnapshotWrites.get(key)?.cancel()
  const payload = rows.map(snapshotOpportunity)
  let done = false
  const flush = () => {
    if (done) return
    done = true
    pendingSnapshotWrites.delete(key)
    try {
      localStorage.setItem(key, JSON.stringify(payload))
      localStorage.setItem(OPPS_SNAPSHOT_AT_KEY, String(Date.now()))
    } catch (err) {
      console.warn('eureka_opps snapshot skipped:', err instanceof Error ? err.message : err)
    }
  }
  const idle = window as unknown as IdleScheduler
  if (typeof idle.requestIdleCallback === 'function' && typeof idle.cancelIdleCallback === 'function') {
    const id = idle.requestIdleCallback(flush, { timeout: 2500 })
    pendingSnapshotWrites.set(key, { cancel: () => idle.cancelIdleCallback?.(id) })
  } else {
    const id = window.setTimeout(flush, 600)
    pendingSnapshotWrites.set(key, { cancel: () => window.clearTimeout(id) })
  }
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

/*
 * Explicit list projection. It contains every field cards, filters, matching
 * and detail header/summary rendering need, while leaving out the heavy
 * columns that make a `select('*')` ~3.2 MB: `evidence` (scraper quotes + JSON
 * bridge, ~1.2 MB), `instructions`, `required_documents` and audit noise.
 * The detail page fetches the full row by id via `getOpportunityById`.
 */
const OPPORTUNITY_LIST_COLUMNS = [
  'id',
  'title',
  'match',
  'tags',
  'award',
  'award_icon',
  'summary',
  'deadline',
  'deadline_date',
  'days_left',
  'full_ride',
  'fly_in',
  'no_essay',
  'category',
  'organizer',
  'published',
  'deadline_status',
  'verified_at',
  'last_checked_at',
  'source_name',
  'source_url',
  'featured',
  'created_at',
  // Only the light eligibility fields used by list cards, filters and matching.
  // The full eligibility blob (long notes/experience requirements) belongs to
  // single-row detail fetches, not the directory list.
  'eligibility_countries:eligibility->countries',
  'eligibility_nationalities:eligibility->nationalities',
  'eligibility_levels:eligibility->educationLevels',
  'eligibility_gender:eligibility->gender',
  'eligibility_age_min:eligibility->ageMin',
  'eligibility_age_max:eligibility->ageMax',
  'eligibility_majors:eligibility->majors',
  'eligibility_interests:eligibility->interests',
  'eligibility_accessibility:eligibility->accessibility',
  'image_url',
  'image_alt',
  'image_source',
  'image_status',
  'image_width',
  'image_height',
  'organizer_logo_url',
  'logo_source',
  'application_link',
].join(',')

// Admin also needs `about` for the truncated-description audit filter. Keep it
// out of the public card projection.
const ADMIN_OPPORTUNITY_COLUMNS = `${OPPORTUNITY_LIST_COLUMNS},about,status,draft_reason`

// Range pagination chunk size for loading the full published catalogue safely
// past Supabase PostgREST's default 1,000-row response cap.
const PUBLISHED_CHUNK_SIZE = 500
const PUBLISHED_MAX_ROWS = 5000
const PUBLISHED_PAGE_SIZE = 20
let statusColumnAvailable: boolean | null = null

function todayIsoUtc(): string {
  return new Date().toISOString().slice(0, 10)
}

function isMissingStatusColumnError(message: string): boolean {
  const low = message.toLowerCase()
  return (
    low.includes('status') &&
    (low.includes('schema cache') || low.includes('does not exist') || low.includes('column'))
  )
}

/*
 * Strict public-catalogue query: only published, non-expired rows. Rolling
 * opportunities have a null deadline_date but verified rolling status, so they
 * stay eligible; every fixed/missing deadline row must have deadline >= today.
 * If the optional `status` column migration is not applied yet, fall back to
 * the equivalently-filtered legacy `published` boolean.
 */
async function queryPublishedRows(
  columns: string,
  options: { order?: { column: string; ascending?: boolean; nullsFirst?: boolean }; limit?: number; range?: [number, number] } = {},
) {
  const today = todayIsoUtc()
  const apply = (withStatus: boolean) => {
    let query = supabase
      .from('opportunities')
      .select(columns)
      .eq('published', true)
      .or(`deadline_date.gte.${today},and(deadline_date.is.null,deadline_status.eq.rolling)`)
    if (withStatus) query = query.eq('status', 'published')
    if (options.order) {
      query = query.order(options.order.column, {
        ascending: options.order.ascending ?? false,
        nullsFirst: options.order.nullsFirst ?? false,
      })
    }
    if (options.range) query = query.range(options.range[0], options.range[1])
    else if (options.limit) query = query.limit(options.limit)
    return query
  }

  let res = await apply(statusColumnAvailable !== false)
  if (res.error && statusColumnAvailable === null && isMissingStatusColumnError(res.error.message || '')) {
    statusColumnAvailable = false
    res = await apply(false)
  } else if (!res.error && statusColumnAvailable !== false) {
    statusColumnAvailable = true
  }
  return res
}

const DETAIL_CACHE_PREFIX = 'eureka_opp_detail:'
const DETAIL_CACHE_TTL = 5 * 60_000
interface PersistedDetail {
  at: number
  data: Opportunity
}
function readPersistedDetail(id: string): Opportunity | null {
  try {
    const raw = sessionStorage.getItem(DETAIL_CACHE_PREFIX + id)
    if (!raw) return null
    const parsed = JSON.parse(raw) as PersistedDetail
    if (!parsed?.data || Date.now() - Number(parsed.at || 0) > DETAIL_CACHE_TTL) return null
    return parsed.data
  } catch {
    return null
  }
}
function writePersistedDetail(id: string, opp: Opportunity): void {
  try {
    const payload = JSON.stringify({ at: Date.now(), data: opp } satisfies PersistedDetail)
    if (payload.length <= 250_000) sessionStorage.setItem(DETAIL_CACHE_PREFIX + id, payload)
  } catch {
    // Storage full/blocked: in-memory cache still serves instant back navigation.
  }
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
    : []
}

/** Keep key-date entries intact, including the `approximate` flag. */
function mapOpportunityKeyDates(value: unknown): OpportunityKeyDate[] {
  if (!Array.isArray(value)) return []
  const out: OpportunityKeyDate[] = []
  for (const raw of value) {
    if (!raw || typeof raw !== 'object') continue
    const item = raw as Record<string, unknown>
    const label =
      typeof item.label === 'string'
        ? item.label
        : typeof item.title === 'string'
          ? item.title
          : ''
    const date = typeof item.date === 'string' ? item.date : ''
    const isoDate =
      typeof item.isoDate === 'string'
        ? item.isoDate
        : typeof item.iso_date === 'string'
          ? item.iso_date
          : undefined
    if (!label.trim() || (!date.trim() && !isoDate)) continue
    const approximate = item.approximate === true || item.approximate === 'true'
    out.push({
      label,
      date,
      ...(isoDate ? { isoDate } : {}),
      ...(approximate ? { approximate: true } : {}),
    })
  }
  return out
}

function listStrings(value: unknown): string[] | undefined {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === 'string')
    : undefined
}

function listEligibility(r: Record<string, unknown>): Opportunity['eligibility'] {
  if (r.eligibility && typeof r.eligibility === 'object' && !Array.isArray(r.eligibility)) {
    return r.eligibility as Opportunity['eligibility']
  }
  const out: NonNullable<Opportunity['eligibility']> = {}
  const countries = listStrings(r.eligibility_countries)
  if (countries) out.countries = countries
  const nationalities = listStrings(r.eligibility_nationalities)
  if (nationalities) out.nationalities = nationalities
  const educationLevels = listStrings(r.eligibility_levels)
  if (educationLevels) out.educationLevels = educationLevels
  if (typeof r.eligibility_gender === 'string') out.gender = r.eligibility_gender
  if (typeof r.eligibility_age_min === 'number') out.ageMin = r.eligibility_age_min
  if (typeof r.eligibility_age_max === 'number') out.ageMax = r.eligibility_age_max
  const majors = listStrings(r.eligibility_majors)
  if (majors) out.majors = majors
  const interests = listStrings(r.eligibility_interests)
  if (interests) out.interests = interests
  if (typeof r.eligibility_accessibility === 'string') {
    out.accessibility = r.eligibility_accessibility
  }
  return out
}

function mapOpportunity(r: Record<string, unknown>): Opportunity {
  const evidence = (r.evidence as Opportunity['evidence']) ?? undefined
  const bridge =
    evidence && typeof evidence === 'object' && evidence.detail && typeof evidence.detail === 'object'
      ? (evidence.detail as OpportunityDetailBridge)
      : undefined

  // New columns are authoritative when the detail migration has been applied;
  // the evidence.detail bridge keeps live data readable before that migration.
  const text = (column: unknown, legacy: unknown): string =>
    typeof column === 'string' && column.trim() ? column : typeof legacy === 'string' ? legacy : ''
  const list = (column: unknown, legacy: unknown): string[] => {
    const direct = stringList(column)
    return direct.length ? direct : stringList(legacy)
  }
  const keyDatesSource = Array.isArray(r.key_dates)
    ? mapOpportunityKeyDates(r.key_dates)
    : mapOpportunityKeyDates(bridge?.keyDates)
  const numberOrNull = (column: unknown, legacy: unknown): number | null => {
    const pick = typeof column === 'number' && Number.isFinite(column) ? column : legacy
    return typeof pick === 'number' && Number.isFinite(pick) ? pick : null
  }
  const variantsSource = r.image_variants ?? bridge?.imageVariants
  const imageVariants: Record<string, string> | undefined =
    variantsSource && typeof variantsSource === 'object' && !Array.isArray(variantsSource)
      ? Object.fromEntries(
          Object.entries(variantsSource as Record<string, unknown>).filter(
            (entry): entry is [string, string] => typeof entry[1] === 'string' && entry[1].trim().length > 0,
          ),
        )
      : undefined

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
    review:
      (r.review as Opportunity['review']) ??
      (evidence && typeof evidence === 'object' ? evidence.review : undefined),
    evidence,
    eligibility: listEligibility(r),
    about: text(r.about, bridge?.about),
    benefits: list(r.benefits, bridge?.benefits),
    activities: list(r.activities, bridge?.activities),
    keyDates: keyDatesSource as OpportunityKeyDate[],
    notes: list(r.notes, bridge?.notes),
    contactEmail: text(r.contact_email, bridge?.contactEmail),
    imageUrl: text(r.image_url, bridge?.imageUrl),
    imageAlt: text(r.image_alt, bridge?.imageAlt),
    imageSource: text(r.image_source, bridge?.imageSource),
    imageAttribution: text(r.image_attribution, bridge?.imageAttribution),
    imageStatus: text(r.image_status, bridge?.imageStatus),
    imageCheckedAt: text(r.image_checked_at, bridge?.imageCheckedAt),
    imageHash: text(r.image_hash, bridge?.imageHash),
    imageWidth: numberOrNull(r.image_width, bridge?.imageWidth),
    imageHeight: numberOrNull(r.image_height, bridge?.imageHeight),
    imageBytes: numberOrNull(r.image_bytes, bridge?.imageBytes),
    imageFormat: text(r.image_format, bridge?.imageFormat),
    imageVariants,
    imageOriginalUrl: text(r.image_original_url, bridge?.imageOriginalUrl),
    organizerLogoUrl: text(r.organizer_logo_url, bridge?.organizerLogoUrl),
    logoSource: text(r.logo_source, bridge?.logoSource),
  }
}

/** Keep the displayed countdown accurate even when the stored value is stale. */
function normalizeOpportunity(opp: Opportunity): Opportunity {
  const computed = daysUntil(opp.deadlineDate)
  return {
    ...opp,
    title: formatValueLedTitle(opp.title, opp),
    daysLeft: computed === null ? opp.daysLeft : Math.max(computed, 0),
  }
}

function readPublicSnapshot(): Opportunity[] {
  return readLocal<Opportunity>(OPPS_KEY, [])
    .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
    .map(normalizeOpportunity)
}

/**
 * All opportunities (including drafts) for the admin dashboard. Cached for a
 * short window and projected so the admin list does not download evidence blobs.
 */
export async function getAllOpportunitiesForAdmin(): Promise<Opportunity[]> {
  if (!isSupabaseConfigured) {
    return mergeSeeds('opps', readLocal(OPPS_KEY, []), seedOpportunities).map(
      normalizeOpportunity,
    )
  }
  return cachedQuery('opps:admin', QUERY_TTL.admin, async () => {
    const rowsPromise = supabase
      .from('opportunities')
      .select(ADMIN_OPPORTUNITY_COLUMNS)
      .order('created_at', { ascending: false })
    const reviewPromise = (async (): Promise<Record<string, unknown>[]> => {
      try {
        const res = await supabase
          .from('opportunities')
          .select('id,review:evidence->review')
          .eq('published', false)
        return (res.data ?? []) as Record<string, unknown>[]
      } catch {
        return []
      }
    })()
    const [{ data, error }, reviewRows] = await Promise.all([rowsPromise, reviewPromise])
    if (error || !data) throw error ?? new Error('Could not load opportunities.')
    // Supabase is the source of truth. Demo seed rows must never be mixed into
    // production content, and stale browser copies must never override a newer
    // server row. Persist a trimmed snapshot as an offline fallback only.
    // Draft review metadata is fetched separately so the public catalogue list
    // projection stays small and never depends on JSON-path extraction.
    const reviewById = new Map(
      reviewRows
        .map((row) => [String(row.id), row.review as Opportunity['review']] as const)
        .filter(([, review]) => Boolean(review)),
    )
    const rows = (data as unknown as Record<string, unknown>[])
      .map((r) => {
        const mapped = mapOpportunity(r)
        const review = reviewById.get(mapped.id)
        return review ? { ...mapped, review } : mapped
      })
      .map(normalizeOpportunity)
    scheduleSnapshotWrite(rows)
    return rows
  }).catch(() => readLocal<Opportunity>(OPPS_KEY, []).map(normalizeOpportunity))
}

/** Legacy entry point kept for callers that list every opportunity. */
export async function getOpportunities(): Promise<Opportunity[]> {
  return getAllOpportunitiesForAdmin()
}

function readPersistedPublished(maxAgeMs?: number): Opportunity[] | null {
  try {
    const raw = localStorage.getItem(OPPS_KEY)
    if (!raw) return null
    if (maxAgeMs !== undefined) {
      const cachedAt = Number(localStorage.getItem(OPPS_SNAPSHOT_AT_KEY) ?? 0)
      if (!cachedAt || Date.now() - cachedAt > maxAgeMs) return null
    }
    const parsed = JSON.parse(raw) as Opportunity[]
    if (!Array.isArray(parsed) || parsed.length === 0) return null
    return parsed
      .filter((opp) => opp.published !== false && !isExpired(opp.deadlineDate))
      .map(normalizeOpportunity)
  } catch {
    return null
  }
}

export async function getPublishedOpportunities(): Promise<Opportunity[]> {
  if (!isSupabaseConfigured) {
    return mergeSeeds('opps', readLocal(OPPS_KEY, []), seedOpportunities)
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
  }
  // Persisted stale-while-revalidate cache: hard reloads inside the TTL are
  // instant and skip the slow Supabase round trip entirely.
  const persisted = readPersistedPublished(PERSISTED_PUBLISHED_TTL)
  if (persisted) {
    queryCache.set('opps:published', { data: persisted, at: Date.now() })
    return persisted
  }
  return cachedQuery('opps:published', QUERY_TTL.published, async () => {
    const allRows: Record<string, unknown>[] = []
    for (let start = 0; start < PUBLISHED_MAX_ROWS; start += PUBLISHED_CHUNK_SIZE) {
      const { data, error } = await queryPublishedRows(OPPORTUNITY_LIST_COLUMNS, {
        order: { column: 'created_at', ascending: false },
        range: [start, start + PUBLISHED_CHUNK_SIZE - 1],
      })
      if (error || !data) throw error ?? new Error('Could not load published opportunities.')
      allRows.push(...(data as unknown as Record<string, unknown>[]))
      if (data.length < PUBLISHED_CHUNK_SIZE) break
    }
    const rows = allRows
      .map((r) => mapOpportunity(r))
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
    scheduleSnapshotWrite(rows)
    return rows
  }).catch(() => readPublicSnapshot())
}

function addUtcDaysIso(days: number): string {
  const dt = new Date()
  dt.setUTCDate(dt.getUTCDate() + days)
  return dt.toISOString().slice(0, 10)
}

/**
 * Exact count of currently-open, published opportunities in Supabase (HEAD query).
 */
export async function getPublishedCatalogCount(): Promise<number> {
  if (!isSupabaseConfigured) {
    return (await getPublishedOpportunities()).length
  }
  return cachedQuery('opps:count', QUERY_TTL.published, async () => {
    const today = todayIsoUtc()
    const apply = (withStatus: boolean) => {
      let query = supabase
        .from('opportunities')
        .select('id', { count: 'exact', head: true })
        .eq('published', true)
        .or(`deadline_date.gte.${today},and(deadline_date.is.null,deadline_status.eq.rolling)`)
      if (withStatus) query = query.eq('status', 'published')
      return query
    }
    let res = await apply(statusColumnAvailable !== false)
    if (res.error && statusColumnAvailable === null && isMissingStatusColumnError(res.error.message || '')) {
      statusColumnAvailable = false
      res = await apply(false)
    }
    if (res.error) throw res.error
    return res.count ?? 0
  }).catch(() => 0)
}

/**
 * Admin-starred Featured opportunities (queried directly so older picks are
 * never hidden by pagination or list caps).
 */
export async function getFeaturedOpportunities(limit = 10): Promise<Opportunity[]> {
  const count = Math.max(1, Math.min(50, Math.trunc(limit) || 10))
  if (!isSupabaseConfigured) {
    return (await getPublishedOpportunities())
      .filter((o) => o.featured === true)
      .slice(0, count)
  }
  return cachedQuery(`opps:featured:${count}`, QUERY_TTL.published, async () => {
    const today = todayIsoUtc()
    const apply = (withStatus: boolean) => {
      let query = supabase
        .from('opportunities')
        .select(OPPORTUNITY_LIST_COLUMNS)
        .eq('published', true)
        .eq('featured', true)
        .or(`deadline_date.gte.${today},and(deadline_date.is.null,deadline_status.eq.rolling)`)
        .order('deadline_date', { ascending: true, nullsFirst: false })
        .limit(count)
      if (withStatus) query = query.eq('status', 'published')
      return query
    }
    let res = await apply(statusColumnAvailable !== false)
    if (res.error && statusColumnAvailable === null && isMissingStatusColumnError(res.error.message || '')) {
      statusColumnAvailable = false
      res = await apply(false)
    }
    if (res.error || !res.data) throw res.error ?? new Error('Could not load featured opportunities.')
    return res.data
      .map((r) => mapOpportunity(r as unknown as Record<string, unknown>))
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate) && o.featured === true)
  }).catch(() => [])
}

/**
 * Published opportunities closing within `windowDays` (0–10 days inclusive),
 * queried across the full published catalogue (independent of the 200-item All cap).
 */
export async function getClosingSoonOpportunities(limit = 40, windowDays = 10): Promise<Opportunity[]> {
  const count = Math.max(1, Math.min(100, Math.trunc(limit) || 40))
  const today = todayIsoUtc()
  const cutoff = addUtcDaysIso(windowDays)
  if (!isSupabaseConfigured) {
    return (await getPublishedOpportunities())
      .filter((o) => Boolean(o.deadlineDate && o.deadlineDate >= today && o.deadlineDate <= cutoff))
      .slice(0, count)
  }
  return cachedQuery(`opps:closing:${count}:${windowDays}`, QUERY_TTL.published, async () => {
    const apply = (withStatus: boolean) => {
      let query = supabase
        .from('opportunities')
        .select(OPPORTUNITY_LIST_COLUMNS)
        .eq('published', true)
        .gte('deadline_date', today)
        .lte('deadline_date', cutoff)
        .order('deadline_date', { ascending: true })
        .order('created_at', { ascending: false })
        .limit(count)
      if (withStatus) query = query.eq('status', 'published')
      return query
    }
    let res = await apply(statusColumnAvailable !== false)
    if (res.error && statusColumnAvailable === null && isMissingStatusColumnError(res.error.message || '')) {
      statusColumnAvailable = false
      res = await apply(false)
    }
    if (res.error || !res.data) throw res.error ?? new Error('Could not load closing soon opportunities.')
    return res.data
      .map((r) => mapOpportunity(r as unknown as Record<string, unknown>))
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
  }).catch(() => [])
}

/**
 * Most recently added published, non-expired opportunities.
 */
export async function getRecentlyAddedOpportunities(limit = 40): Promise<Opportunity[]> {
  const count = Math.max(1, Math.min(100, Math.trunc(limit) || 40))
  if (!isSupabaseConfigured) {
    return (await getPublishedOpportunities()).slice(0, count)
  }
  return cachedQuery(`opps:recent:${count}`, QUERY_TTL.published, async () => {
    const { data, error } = await queryPublishedRows(OPPORTUNITY_LIST_COLUMNS, {
      order: { column: 'created_at', ascending: false },
      limit: count,
    })
    if (error || !data) throw error ?? new Error('Could not load recent opportunities.')
    return data
      .map((r) => mapOpportunity(r as unknown as Record<string, unknown>))
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
  }).catch(() => [])
}

/**
 * Explicit DB-paginated published catalogue query (LIMIT/OFFSET via range).
 * Callers that need one page at a time use this instead of fetching the whole
 * directory; results are light card projections and cached per page.
 */
export async function getPublishedOpportunitiesPage(
  page = 1,
  pageSize = PUBLISHED_PAGE_SIZE,
): Promise<{ items: Opportunity[]; page: number; pageSize: number }> {
  const safePage = Math.max(1, Math.trunc(page) || 1)
  const safeSize = Math.max(1, Math.min(100, Math.trunc(pageSize) || PUBLISHED_PAGE_SIZE))
  const start = (safePage - 1) * safeSize
  if (!isSupabaseConfigured) {
    const all = await getPublishedOpportunities()
    return { items: all.slice(start, start + safeSize), page: safePage, pageSize: safeSize }
  }
  const data = await cachedQuery(
    `opps:page:${safePage}:${safeSize}`,
    QUERY_TTL.published,
    async () => {
      const res = await queryPublishedRows(OPPORTUNITY_LIST_COLUMNS, {
        order: { column: 'created_at', ascending: false },
        range: [start, start + safeSize - 1],
      })
      if (res.error || !res.data) throw res.error ?? new Error('Could not load opportunity page.')
      return res.data
        .map((r) => mapOpportunity(r as unknown as Record<string, unknown>))
        .map(normalizeOpportunity)
        .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
    },
  )
  return { items: data, page: safePage, pageSize: safeSize }
}

/**
 * Small published preview for the marketing homepage marquee. It asks the
 * database for only the requested number of rows (ordered by nearest deadline)
 * instead of downloading the whole catalogue.
 */
export async function getCataloguePreview(limit = 20): Promise<Opportunity[]> {
  const count = Math.max(1, Math.min(60, Math.trunc(limit) || 20))
  if (!isSupabaseConfigured) {
    return (await getPublishedOpportunities()).slice(0, count)
  }
  return cachedQuery(`opps:preview:${count}`, QUERY_TTL.published, async () => {
    const { data, error } = await queryPublishedRows(OPPORTUNITY_LIST_COLUMNS, {
      order: { column: 'deadline_date', ascending: true, nullsFirst: false },
      limit: count,
    })
    if (error || !data) throw error ?? new Error('Could not load catalogue preview.')
    return data
      .map((r) => mapOpportunity(r as unknown as Record<string, unknown>))
      .map(normalizeOpportunity)
      .filter((o) => o.published !== false && !isExpired(o.deadlineDate))
  }).catch(() => readPublicSnapshot().slice(0, count))
}

/** Synchronous peek at the cached published list for instant first paint. */
export function peekPublishedOpportunities(): Opportunity[] | null {
  const entry = queryCache.get('opps:published') as CacheEntry<Opportunity[]> | undefined
  if (entry?.data) return entry.data
  // Stale-while-revalidate: render the last good offline snapshot immediately
  // on repeat visits.
  return readPersistedPublished()
}

/**
 * Fetch one opportunity by id (full row, including evidence/instructions) so
 * the detail page never has to download the whole directory first. Cached per
 * id; falls back to the trimmed offline snapshot when the network fails.
 */
export async function getOpportunityById(id: string): Promise<Opportunity | null> {
  const cleanId = id.trim()
  if (!cleanId) return null
  if (!isSupabaseConfigured) {
    const found = mergeSeeds('opps', readLocal(OPPS_KEY, []), seedOpportunities).find(
      (o) => o.id === cleanId,
    )
    return found ? normalizeOpportunity(found) : null
  }

  const findLocal = (): Opportunity | null => {
    const mappedId = resolveDbId('opps', cleanId)
    const local = readLocal<Opportunity>(OPPS_KEY, []).find(
      (o) => o.id === cleanId || (mappedId !== undefined && o.id === mappedId),
    )
    return local ? normalizeOpportunity(local) : null
  }

  const persisted = readPersistedDetail(cleanId)
  if (persisted) queryCache.set(`opp:${cleanId}`, { data: persisted, at: Date.now() })

  try {
    return await cachedQuery(`opp:${cleanId}`, QUERY_TTL.detail, async () => {
      // Only send valid UUIDs to the uuid primary key (a readable seed id would
      // otherwise produce a database cast error on every detail view).
      const lookupIds = [cleanId, resolveDbId('opps', cleanId)].filter(
        (value, index, all): value is string =>
          typeof value === 'string' && UUID_RE.test(value) && all.indexOf(value) === index,
      )
      for (const lookup of lookupIds) {
        const { data, error } = await supabase
          .from('opportunities')
          .select('*')
          .eq('id', lookup)
          .maybeSingle()
        if (error) throw error
        if (data) {
          const mapped = normalizeOpportunity(mapOpportunity(data as Record<string, unknown>))
          writePersistedDetail(cleanId, mapped)
          return mapped
        }
      }
      // A missing row is authoritative when the request succeeded; the local
      // snapshot is only used by the catch below when the request failed.
      return null
    })
  } catch {
    return findLocal() ?? persisted
  }
}

/** Synchronous peek at a previously fetched detail row (instant back/forward nav). */
export function peekOpportunityById(id: string): Opportunity | null {
  const cleanId = id.trim()
  if (!cleanId) return null
  const entry = queryCache.get(`opp:${cleanId}`) as CacheEntry<Opportunity | null> | undefined
  if (entry?.data) return entry.data
  const persisted = readPersistedDetail(cleanId)
  if (persisted) {
    queryCache.set(`opp:${cleanId}`, { data: persisted, at: Date.now() })
    return persisted
  }
  return null
}

/** Prefetch a detail row on card hover/focus/touch for instant navigation. */
export function prefetchOpportunityDetail(id: string): void {
  if (!id || !UUID_RE.test(id.trim())) return
  if (peekOpportunityById(id)) return
  void getOpportunityById(id).catch(() => undefined)
}

export async function saveOpportunity(
  opp: Opportunity,
  options?: { requireFeatured?: boolean },
): Promise<{ ok: boolean; error?: string }> {
  const title = formatValueLedTitle(opp.title, opp)
  const titledOpp = { ...opp, title }
  if (isSupabaseConfigured) {
    const { data: u } = await supabase.auth.getUser()
    const dbId = dbIdFor('opps', opp.id)
    const createdBy = u.user?.id ?? null
    const detailBridge: OpportunityDetailBridge = {
      ...(opp.about ? { about: opp.about } : {}),
      ...(opp.benefits?.length ? { benefits: opp.benefits } : {}),
      ...(opp.activities?.length ? { activities: opp.activities } : {}),
      ...(opp.keyDates?.length ? { keyDates: opp.keyDates } : {}),
      ...(opp.notes?.length ? { notes: opp.notes } : {}),
      ...(opp.contactEmail ? { contactEmail: opp.contactEmail } : {}),
      ...(opp.imageUrl ? { imageUrl: opp.imageUrl } : {}),
      ...(opp.imageAlt ? { imageAlt: opp.imageAlt } : {}),
      ...(opp.imageSource ? { imageSource: opp.imageSource } : {}),
      ...(opp.imageAttribution ? { imageAttribution: opp.imageAttribution } : {}),
      ...(opp.imageStatus ? { imageStatus: opp.imageStatus } : {}),
      ...(opp.imageCheckedAt ? { imageCheckedAt: opp.imageCheckedAt } : {}),
      ...(opp.imageHash ? { imageHash: opp.imageHash } : {}),
      ...(typeof opp.imageWidth === 'number' ? { imageWidth: opp.imageWidth } : {}),
      ...(typeof opp.imageHeight === 'number' ? { imageHeight: opp.imageHeight } : {}),
      ...(typeof opp.imageBytes === 'number' ? { imageBytes: opp.imageBytes } : {}),
      ...(opp.imageFormat ? { imageFormat: opp.imageFormat } : {}),
      ...(opp.imageVariants && Object.keys(opp.imageVariants).length
        ? { imageVariants: opp.imageVariants }
        : {}),
      ...(opp.imageOriginalUrl ? { imageOriginalUrl: opp.imageOriginalUrl } : {}),
      ...(opp.organizerLogoUrl ? { organizerLogoUrl: opp.organizerLogoUrl } : {}),
      ...(opp.logoSource ? { logoSource: opp.logoSource } : {}),
    }
    const mergedEvidence = {
      ...(opp.evidence ?? {}),
      ...(Object.keys(detailBridge).length ? { detail: detailBridge } : {}),
    }
    const core = {
      id: dbId,
      title,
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
      evidence: mergedEvidence,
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
        status: (opp.published ?? true) === false ? 'draft' : 'published',
        draft_reason:
          (opp.published ?? true) === false
            ? (opp.review?.draft_reasons ?? []).join(',') || (opp.review?.explanation ?? '')
            : '',
        // Featured status lives in the 20261229 migration; it is extended-only so
        // older schemas fall back to `core` and report `degraded`.
        featured,
        // Keep the machine-readable deadline in sync with admin edits. It lives
        // in the extended schema, so it is not part of the fallback `core` row.
        deadline_date: opp.deadlineDate || null,
        // Detail redesign columns (optional until the detail-content migration runs).
        about: opp.about ?? '',
        benefits: opp.benefits ?? [],
        activities: opp.activities ?? [],
        key_dates: opp.keyDates ?? [],
        notes: opp.notes ?? [],
        contact_email: opp.contactEmail ?? '',
        image_url: opp.imageUrl ?? '',
        image_alt: opp.imageAlt ?? '',
        image_source: opp.imageSource ?? '',
        image_attribution: opp.imageAttribution ?? '',
        image_status: opp.imageStatus ?? '',
        image_checked_at: opp.imageCheckedAt ?? '',
        image_hash: opp.imageHash ?? '',
        image_width: opp.imageWidth ?? null,
        image_height: opp.imageHeight ?? null,
        image_bytes: opp.imageBytes ?? null,
        image_format: opp.imageFormat ?? '',
        image_variants: opp.imageVariants ?? {},
        image_original_url: opp.imageOriginalUrl ?? '',
        organizer_logo_url: opp.organizerLogoUrl ?? '',
        logo_source: opp.logoSource ?? '',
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
    writeLocalRow(OPPS_KEY, { ...titledOpp, id: dbId, featured })
    invalidateQuery('opps:')
    invalidateQuery('opp:')
    return { ok: true }
  }
  const list = readLocal(OPPS_KEY, seedOpportunities)
  const idx = list.findIndex((o) => o.id === opp.id)
  const featured = opp.featured ?? false
  if (idx >= 0) {
    list[idx] = {
      ...titledOpp,
      featured,
      createdAt: opp.createdAt ?? list[idx].createdAt,
    }
  } else {
    list.unshift({
      ...titledOpp,
      featured,
      createdAt: opp.createdAt ?? new Date().toISOString(),
    })
  }
  writeLocal(OPPS_KEY, list)
  invalidateQuery('opps:')
  invalidateQuery('opp:')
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
  invalidateQuery('opps:')
  invalidateQuery('opp:')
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

const COURSE_COLUMNS = [
  'id',
  'title',
  'description',
  'category',
  'modules',
  'price',
  'free',
  'topics',
  'stats',
  'cta',
  'cta_icon',
  'gradient',
  'icon',
  'published',
  'lessons',
  'resources',
  'created_at',
].join(',')

async function loadCourses(onlyPublished: boolean): Promise<Course[]> {
  if (!isSupabaseConfigured) {
    const rows = mergeSeeds('courses', readLocal(COURSES_KEY, []), seedCourses)
    return onlyPublished ? rows.filter((c) => c.published !== false) : rows
  }
  const key = onlyPublished ? 'courses:published' : 'courses:all'
  const ttl = onlyPublished ? QUERY_TTL.catalog : QUERY_TTL.admin
  return cachedQuery(key, ttl, async () => {
    // Supabase is the source of truth: never mix demo seeds into production
    // content. Admin-created/published courses are the only real catalogue.
    let query = supabase
      .from('courses')
      .select(COURSE_COLUMNS)
      .order('created_at', { ascending: false })
    if (onlyPublished) query = query.or('published.eq.true,published.is.null')
    const { data, error } = await query
    if (error || !data) throw error ?? new Error('Could not load courses.')
    const rows = data.map((r) => mapCourse(r as unknown as Record<string, unknown>))
    if (!onlyPublished) writeLocal(COURSES_KEY, rows)
    return rows
  }).catch(() => {
    const local = readLocal<Course>(COURSES_KEY, [])
    return onlyPublished ? local.filter((c) => c.published !== false) : local
  })
}

export async function getCourses(): Promise<Course[]> {
  return loadCourses(false)
}

export async function getPublishedCourses(): Promise<Course[]> {
  return loadCourses(true)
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
    invalidateQuery('courses:')
    return { ok: true }
  }
  const list = readLocal(COURSES_KEY, seedCourses)
  const idx = list.findIndex((c) => c.id === course.id)
  if (idx >= 0) list[idx] = course
  else list.unshift(course)
  writeLocal(COURSES_KEY, list)
  invalidateQuery('courses:')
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
  invalidateQuery('courses:')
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

const SERVICE_COLUMNS = [
  'id',
  'title',
  'description',
  'category',
  'price',
  'price_unit',
  'badge',
  'badge_icon',
  'badge_tone',
  'features',
  'cta',
  'cta_tone',
  'mentor_id',
  'mentor_name',
  'published',
  'created_at',
].join(',')

async function loadServices(onlyPublished: boolean): Promise<Service[]> {
  if (!isSupabaseConfigured) {
    const rows = mergeSeeds('services', readLocal(SERVICES_KEY, []), seedServices)
    return onlyPublished ? rows.filter((s) => s.published !== false) : rows
  }
  const key = onlyPublished ? 'services:published' : 'services:all'
  const ttl = onlyPublished ? QUERY_TTL.catalog : QUERY_TTL.admin
  return cachedQuery(key, ttl, async () => {
    let query = supabase
      .from('services')
      .select(SERVICE_COLUMNS)
      .order('created_at', { ascending: false })
    if (onlyPublished) query = query.or('published.eq.true,published.is.null')
    const { data, error } = await query
    if (error || !data) throw error ?? new Error('Could not load services.')
    const rows = data.map((r) => mapService(r as unknown as Record<string, unknown>))
    if (!onlyPublished) writeLocal(SERVICES_KEY, rows)
    return rows
  }).catch(() => {
    const local = readLocal<Service>(SERVICES_KEY, [])
    return onlyPublished ? local.filter((s) => s.published !== false) : local
  })
}

export async function getServices(): Promise<Service[]> {
  return loadServices(false)
}

export async function getPublishedServices(): Promise<Service[]> {
  return loadServices(true)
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
    invalidateQuery('services:')
    return { ok: true }
  }
  const list = readLocal(SERVICES_KEY, seedServices)
  const idx = list.findIndex((s) => s.id === service.id)
  if (idx >= 0) list[idx] = service
  else list.unshift(service)
  writeLocal(SERVICES_KEY, list)
  invalidateQuery('services:')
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
  invalidateQuery('services:')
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

const INFO_SESSION_COLUMNS = 'id,opportunity_id,title,session_date,session_time,registration_link'

export async function getOpportunityInfoSessions(
  opportunityId: string,
): Promise<OpportunityInfoSession[]> {
  return cachedQuery(
    `infosessions:${opportunityId}`,
    QUERY_TTL.infoSessions,
    async () => {
      const dbId = resolveDbId('opps', opportunityId)
      let server: OpportunityInfoSession[] = []
      if (isSupabaseConfigured && dbId) {
        const { data, error } = await supabase
          .from('info_sessions')
          .select(INFO_SESSION_COLUMNS)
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
    },
  )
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
  invalidateQuery('infosessions:')
}

export async function deleteOpportunityInfoSession(id: string): Promise<void> {
  if (isSupabaseConfigured) {
    await supabase.from('info_sessions').delete().eq('id', id)
  }
  writeLocal(
    INFO_SESSIONS_KEY,
    readLocal<OpportunityInfoSession>(INFO_SESSIONS_KEY, []).filter((s) => s.id !== id),
  )
  invalidateQuery('infosessions:')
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

const SOURCING_COLUMNS = 'id,url,title,status,notes,last_checked,created_at'

export async function getSourcingItems(): Promise<SourcingItem[]> {
  if (!isSupabaseConfigured) return []
  return cachedQuery('sourcing:all', QUERY_TTL.sourcing, async () => {
    const { data, error } = await supabase
      .from('sourcing')
      .select(SOURCING_COLUMNS)
      .order('created_at', { ascending: false })
    if (error) {
      console.error('sourcing read:', error.message)
      throw error
    }
    return (data ?? []).map((r) => mapSourcing(r as Row))
  }).catch(() => [])
}

export async function addSourcingUrls(urls: string[]): Promise<number> {
  const clean = [...new Set(urls.map((u) => u.trim()).filter((u) => u.startsWith('http')))]
  if (!clean.length) return 0
  if (!isSupabaseConfigured) return 0
  const { error } = await supabase.from('sourcing').insert(
    clean.map((url) => ({ url, status: 'pending' })),
  )
  if (error) console.error('sourcing insert:', error.message)
  invalidateQuery('sourcing:')
  return clean.length
}

export async function deleteSourcingItem(id: string): Promise<void> {
  if (!isSupabaseConfigured) return
  const { error } = await supabase.from('sourcing').delete().eq('id', id)
  if (error) console.error('sourcing delete:', error.message)
  invalidateQuery('sourcing:')
}

export function resetStore(): void {
  for (const pending of pendingSnapshotWrites.values()) pending.cancel()
  pendingSnapshotWrites.clear()
  queryCache.clear()
  inflightQueries.clear()
  localStorage.removeItem(OPPS_KEY)
  try {
    const detailKeys: string[] = []
    for (let i = 0; i < sessionStorage.length; i += 1) {
      const key = sessionStorage.key(i)
      if (key && key.startsWith(DETAIL_CACHE_PREFIX)) detailKeys.push(key)
    }
    detailKeys.forEach((key) => sessionStorage.removeItem(key))
  } catch {
    // ignore storage errors
  }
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
