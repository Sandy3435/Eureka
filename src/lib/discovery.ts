/**
 * Pure, framework-free discovery logic for the public Opportunities page.
 *
 * Runtime constraint: this module must have NO runtime imports so Node 24 can
 * import the .ts file directly in tests via type stripping. The only import is
 * the erased `import type` below.
 */
import type { Opportunity } from '../data/mockData'

export type CategoryId =
  | 'Scholarship'
  | 'Fellowship'
  | 'Grant'
  | 'Internship'
  | 'Award'
  | 'Competition'
  | 'Conference'
  | 'Workshop'
  | 'Exchange'
  | 'Volunteer'

export type FundingId = 'fully' | 'partial' | 'none'
export type AudienceId =
  | 'high-school'
  | 'undergraduate'
  | 'graduate'
  | 'early-career'
  | 'youth'
  | 'women'
export type DeadlineId = 'week' | 'month' | 'three-months' | 'six-months'
export type SortId =
  | 'default'
  | 'newest'
  | 'oldest'
  | 'closing-soonest'
  | 'closing-latest'
export type CollectionId = 'featured' | 'closing' | 'recent' | 'all'

export type DiscoveryOption<T extends string = string> = {
  id: T
  label: string
  /** Plain-language definition used to guide search and category selection. */
  description?: string
  /** Older ids/labels kept readable so bookmarked filtered URLs still work. */
  aliases?: string[]
}

export type DiscoveryFilters = {
  q: string
  categories: CategoryId[]
  funding: FundingId[]
  audiences: AudienceId[]
  deadlines: DeadlineId[]
  sort: SortId
  collection: CollectionId | null
  page: number
}

export const PAGE_SIZE = 20
export const MAX_ALL_OPPORTUNITIES = 200
export const MAX_FEATURED_OPPORTUNITIES = 10
export const MAX_CLOSING_SOON_OPPORTUNITIES = 40
export const MAX_RECENTLY_ADDED_OPPORTUNITIES = 40
export const DISCOVERY_PREVIEW_COUNT = 4
export const CLOSING_SOON_DAYS = 10
export const DEADLINE_CRITICAL_DAYS = 5

export const CATEGORY_OPTIONS: DiscoveryOption<CategoryId>[] = [
  {
    id: 'Scholarship',
    label: 'Scholarships',
    description:
      'Financial aid awarded to students to cover tuition, living expenses, or academic costs for a degree or study program. Could be full or partial.',
  },
  {
    id: 'Fellowship',
    label: 'Fellowships',
    description:
      'A merit-based, multi-month cohort program offering professional development, mentorship, research support, or a living stipend.',
  },
  {
    id: 'Grant',
    label: 'Grants',
    description:
      'Non-repayable seed funding awarded to individuals, startups, or community initiatives to execute a specific project or research proposal.',
  },
  {
    id: 'Internship',
    label: 'Internships',
    description:
      'A temporary, structured work placement with an organization designed to give students or graduates practical job experience.',
  },
  {
    id: 'Award',
    label: 'Award',
    aliases: ['Awards'],
    description:
      'Formal recognition, honors, or prize money given to individuals or groups for past achievements, leadership, or community impact.',
  },
  {
    id: 'Competition',
    label: 'Competitions',
    description:
      'A merit-based contest—such as a hackathon, pitch challenge, or essay prize—where participants submit work or compete against others to win.',
  },
  {
    id: 'Conference',
    label: 'Conferences',
    description:
      'A large-scale, multi-day summit, forum, or symposium featuring keynote speakers, panels, and networking across a broad industry or theme.',
  },
  {
    id: 'Workshop',
    label: 'Workshops',
    description:
      'A short, hands-on learning session, bootcamp, or skill-building course focused on teaching practical tools or leadership skills.',
  },
  {
    id: 'Exchange',
    label: 'Exchanges',
    description:
      'A structured cross-cultural immersion program—in-person or virtual—designed to connect participants from different countries for mutual learning.',
  },
  {
    id: 'Volunteer',
    label: 'Volunteer',
    description:
      "An unpaid service, advocacy, or campus representation role where participants contribute their time and network to support an organization's mission.",
  },
]

export const QUICK_CATEGORY_IDS: CategoryId[] = [
  'Scholarship',
  'Fellowship',
  'Internship',
  'Grant',
  'Award',
  'Conference',
  'Workshop',
  'Volunteer',
]

export const FUNDING_OPTIONS: DiscoveryOption<FundingId>[] = [
  { id: 'fully', label: 'Fully funded' },
  { id: 'partial', label: 'Partially funded' },
  { id: 'none', label: 'Unfunded' },
]

export const AUDIENCE_OPTIONS: DiscoveryOption<AudienceId>[] = [
  { id: 'high-school', label: 'High school students' },
  { id: 'undergraduate', label: 'Undergraduate students' },
  { id: 'graduate', label: 'Graduate students' },
  { id: 'early-career', label: 'Early-career professionals' },
  { id: 'youth', label: 'Youth (35 & under)' },
  { id: 'women', label: 'Women & girls' },
]

export const DEADLINE_OPTIONS: DiscoveryOption<DeadlineId>[] = [
  { id: 'week', label: 'Within 1 week' },
  { id: 'month', label: 'Within 1 month' },
  { id: 'three-months', label: 'Within 3 months' },
  { id: 'six-months', label: 'Within 6 months' },
]

export const SORT_OPTIONS: DiscoveryOption<SortId>[] = [
  { id: 'default', label: 'Default order' },
  { id: 'newest', label: 'Newest' },
  { id: 'oldest', label: 'Oldest' },
  { id: 'closing-soonest', label: 'Closing soonest' },
  { id: 'closing-latest', label: 'Closing latest' },
]

export const COLLECTION_LABELS: Record<CollectionId, string> = {
  featured: 'Featured opportunities',
  closing: 'Closing soon',
  recent: 'Recently added',
  all: 'All opportunities',
}

const DAY_MS = 24 * 60 * 60 * 1000

const DEADLINE_WINDOWS: Record<DeadlineId, number> = {
  week: 7,
  month: 30,
  'three-months': 90,
  'six-months': 180,
}

/**
 * Local view of Opportunity that includes fields another module is extending.
 * All access to the extended fields goes through this shape so this module
 * type-checks before/after those fields land on the shared interface.
 */
type EvidenceEntry = { quote?: string; verified?: boolean } | string | undefined

type DiscoveryOpportunity = {
  id?: string
  title?: string
  summary?: string
  award?: string
  tags?: string[]
  category?: string
  organizer?: string
  sourceName?: string
  sourceUrl?: string
  applicationLink?: string
  deadline?: string
  deadlineDate?: string | null
  fullRide?: boolean
  published?: boolean
  deadlineStatus?: string
  createdAt?: string
  featured?: boolean
  eligibility?: {
    countries?: string[]
    nationalities?: string[]
    educationLevels?: string[]
    gender?: string
    ageMin?: number | null
    ageMax?: number | null
    majors?: string[]
    interests?: string[]
    notes?: string[]
  }
  evidence?: Record<string, EvidenceEntry>
}

function view(opp: Opportunity): DiscoveryOpportunity {
  return opp as unknown as DiscoveryOpportunity
}

function views(opps: Opportunity[]): DiscoveryOpportunity[] {
  return opps as unknown as DiscoveryOpportunity[]
}

function original(list: DiscoveryOpportunity[]): Opportunity[] {
  return list as unknown as Opportunity[]
}

function str(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function nonEmptyStrings(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
}

function parseIsoDay(value: string | null | undefined): number | null {
  if (typeof value !== 'string') return null
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value.trim())
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const utc = Date.UTC(year, month - 1, day)
  if (Number.isNaN(utc)) return null
  const check = new Date(utc)
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    return null
  }
  return utc
}

/** UTC calendar-day difference matching Eureka's `daysUntil` in format.ts. */
export function daysLeft(isoDate: string | null | undefined, now: Date = new Date()): number | null {
  const due = parseIsoDay(isoDate)
  if (due === null) return null
  const today = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  return Math.ceil((due - today) / DAY_MS)
}

export function isExpired(
  isoDate: string | null | undefined,
  now: Date = new Date(),
): boolean {
  const days = daysLeft(isoDate, now)
  return days !== null && days < 0
}

export function getOpenOpportunities(opps: Opportunity[], now: Date = new Date()): Opportunity[] {
  return original(
    views(opps).filter((opp) => opp.published !== false && !isExpired(opp.deadlineDate, now)),
  )
}

/* -------------------------------------------------------------------------- */
/* Funding tier                                                               */
/* -------------------------------------------------------------------------- */

/** Explicit "no funding at all" language. Always `none` unless `fullRide` is true. */
const ALWAYS_UNFUNDED =
  /\b(?:self[\s-]?funded|unfunded|non[\s-]?funded|no[\s-]?funding|no[\s-]?stipend|unpaid|not[\s-]?funded|without[\s-]?funding|zero[\s-]?funding|no[\s-]?financial[\s-]?(?:support|aid|assistance))\b/i

/**
 * Remove negated support clauses (e.g. "does not cover travel", "no accommodation")
 * so they cannot trigger the positive funding regex. "No fee" / "no application fee"
 * is a positive signal and is protected from negation stripping.
 */
const NEGATED_CLAUSE =
  /\b(?:no|not|never|without|does\s+not|doesn't|do\s+not|don't|will\s+not|won't|cannot|can't|is\s+not|isn't|are\s+not|aren't)\s+(?!(?:(?:application|registration|participation|program|programme|tuition)\s+)?fees?\b)[^,.;!?\n]*/gi

/**
 * Positive funding/support signals. Deliberately excludes bare "fellowship",
 * bare "grant", and bare "free" (they are categories/states, not funding).
 */
/** Explicit full-funding language (award, title, tags or verified funding quote). */
const EXPLICIT_FULLY_FUNDED =
  /\b(?:fully[\s-]?funded|full[\s-]?funding|full[\s-]?ride|full\s+financial\s+(?:support|coverage|funding)|fully[\s-]?covered|all\s+(?:expenses|costs)(?:\s+are)?\s+covered)\b/i

/** "not full-ride", "no full funding" must never be promoted to fully funded. */
const NOT_FULLY_FUNDED =
  /\b(?:not|no|non)[\s-]*(?:a\s+)?(?:fully[\s-]?funded|full[\s-]?ride|full[\s-]?funding)\b/i

const POSITIVE_FUNDING = new RegExp(
  [
    /[$€£¥₹₦₱₩₪₫฿₺₴₽₡₲₵₸₭₮₵]/,
    /\b(?:usd|eur|gbp|cad|aud|nzd|chf|jpy|cny|rmb|hkd|twd|krw|sgd|myr|idr|thb|vnd|inr|pkr|bdt|lkr|npr|ngn|zar|kes|ghs|egp|dzd|tzs|ugx|rwf|zmw|mur|php|brl|mxn|ars|clp|sek|nok|dkk|pln|czk|huf|aed|sar|qar|kwd|ils)\b/,
    /\b(?:stipends?|scholarships?|tuition|funded|funding|prizes?|salary|paid|remuneration|allowances?|airfare|flights?|accommodation|housing|meals?|waivers?|cash|bursar(?:y|ies)|compensation|coverage|covered|sponsor(?:s|ed|ing|ship)?|award\s+of|grant\s+of)\b/,
    /\b(?:travel\s+(?:grants?|costs?|support|expenses?|covered|funding|allowance|stipend)|travel\s+and\s+accommodation)\b/,
    /\b(?:no\s+(?:(?:application|registration|participation|program|programme|tuition)\s+)?fees?|fee[-\s]?free|free\s+(?:of\s+charge|participation|registration|tuition|training))\b/,
    /\bcover(?:s|ed|age)?\s+(?:the\s+)?(?:full\s+|all\s+|most\s+|part(?:ial)?\s+)?(?:costs?|expenses?|fees?|tuition|travel|accommodation|housing|flights?|airfare|meals?|stipend|living)\b/,
    /\b(?:fully|partially|part)\s+covered\b/,
  ]
    .map((pattern) => pattern.source)
    .join('|'),
  'i',
)

function fundingText(opp: DiscoveryOpportunity): string {
  const parts: string[] = [str(opp.award), str(opp.title), str(opp.category)]
  for (const tag of nonEmptyStrings(opp.tags)) parts.push(tag)
  const evidence = opp.evidence?.funding
  if (typeof evidence === 'string') {
    parts.push(evidence)
  } else if (evidence && typeof evidence === 'object' && typeof evidence.quote === 'string') {
    parts.push(evidence.quote)
  }
  return parts.join(' ')
}

/**
 * Funding tier:
 * - `fullRide === true` => `fully`
 * - explicit "fully funded / full funding / full ride / full financial support"
 *   wording (not negated) => `fully`
 * - otherwise `partial` when award/tags/category/title/evidence contain a
 *   monetary or support signal, else `none`.
 * - explicit no-funding/unpaid language forces `none` unless `fullRide` is true.
 */
export function fundingTier(opp: Opportunity): FundingId {
  const entry = view(opp)
  if (entry.fullRide === true) return 'fully'
  const text = fundingText(entry)
  if (!text.trim()) return 'none'
  if (ALWAYS_UNFUNDED.test(text)) return 'none'
  const unnegated = text.replace(NEGATED_CLAUSE, ' ')
  if (EXPLICIT_FULLY_FUNDED.test(unnegated) && !NOT_FULLY_FUNDED.test(text)) {
    return 'fully'
  }
  return POSITIVE_FUNDING.test(unnegated) ? 'partial' : 'none'
}

/* -------------------------------------------------------------------------- */
/* Categories                                                                 */
/* -------------------------------------------------------------------------- */

const CATEGORY_BY_KEY: Record<string, CategoryId> = {
  scholarship: 'Scholarship',
  scholarships: 'Scholarship',
  fellowship: 'Fellowship',
  fellowships: 'Fellowship',
  internship: 'Internship',
  internships: 'Internship',
  grant: 'Grant',
  grants: 'Grant',
  award: 'Award',
  awards: 'Award',
  prize: 'Award',
  prizes: 'Award',
  conference: 'Conference',
  conferences: 'Conference',
  competition: 'Competition',
  competitions: 'Competition',
  workshop: 'Workshop',
  workshops: 'Workshop',
  bootcamp: 'Workshop',
  volunteer: 'Volunteer',
  volunteers: 'Volunteer',
  volunteering: 'Volunteer',
  exchange: 'Exchange',
  exchanges: 'Exchange',
}

const EXCHANGE_WORD = /\bexchanges?\b/i
const AWARD_WORD = /\b(?:awards?|prizes?)\b/i

function mentionsExchange(opp: DiscoveryOpportunity): boolean {
  const text = `${str(opp.title)} ${nonEmptyStrings(opp.tags).join(' ')}`
  return EXCHANGE_WORD.test(text)
}

function mentionsAward(opp: DiscoveryOpportunity): boolean {
  const tags = nonEmptyStrings(opp.tags).map((tag) => tag.trim().toLowerCase())
  if (tags.some((tag) => tag === 'awards' || tag === 'award' || tag === 'prize' || tag === 'prizes')) {
    return true
  }
  return AWARD_WORD.test(str(opp.title))
}

export function effectiveCategory(opp: Opportunity): CategoryId | null {
  const entry = view(opp)
  const raw = str(entry.category).trim().toLowerCase()
  const normalized = raw ? CATEGORY_BY_KEY[raw] : undefined
  if (normalized) return normalized
  return mentionsExchange(entry) ? 'Exchange' : null
}

/**
 * Category match. The Exchange filter also matches non-Exchange categories
 * whose title/tags mention "exchange" (e.g. a Fellowship with an exchange term).
 */
export function matchesCategory(opp: Opportunity, id: CategoryId): boolean {
  const entry = view(opp)
  const effective = effectiveCategory(opp)
  if (id === 'Exchange') {
    return effective === 'Exchange' || mentionsExchange(entry)
  }
  if (id === 'Award') {
    return effective === 'Award' || mentionsAward(entry)
  }
  return effective === id
}

/* -------------------------------------------------------------------------- */
/* Audience                                                                   */
/* -------------------------------------------------------------------------- */

function normalizeToken(value: string): string {
  return value
    .toLowerCase()
    .replace(/[.'’]/g, '')
    .replace(/[-_/]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
}

export function matchesAudience(opp: Opportunity, id: AudienceId): boolean {
  const entry = view(opp)
  const eligibility = entry.eligibility
  if (!eligibility) return false

  if (id === 'women') {
    return normalizeToken(str(eligibility.gender)) === 'female'
  }

  if (id === 'youth') {
    const { ageMin, ageMax } = eligibility
    if (typeof ageMax === 'number' && Number.isFinite(ageMax) && ageMax >= 12 && ageMax <= 35) {
      return true
    }
    return (
      typeof ageMin === 'number' &&
      typeof ageMax === 'number' &&
      Number.isFinite(ageMin) &&
      Number.isFinite(ageMax) &&
      ageMax <= 35 &&
      ageMax >= 12
    )
  }

  const levels = nonEmptyStrings(eligibility.educationLevels).map(normalizeToken)
  if (levels.length === 0) return false
  if (levels.includes('all levels')) return true

  if (id === 'high-school') {
    return levels.some(
      (level) => level === 'high school' || level === 'highschool' || level.startsWith('high school '),
    )
  }
  if (id === 'undergraduate') {
    return levels.some(
      (level) =>
        level === 'undergraduate' ||
        level === 'undergrad' ||
        level === 'bachelors' ||
        level === 'bachelor' ||
        level.startsWith('undergraduate '),
    )
  }
  if (id === 'graduate') {
    return levels.some(
      (level) =>
        level === 'masters' ||
        level === 'master' ||
        level === 'phd' ||
        level === 'doctorate' ||
        level === 'doctoral' ||
        level === 'graduate' ||
        level.startsWith('master ') ||
        level.startsWith('doctoral '),
    )
  }
  if (id === 'early-career') {
    return levels.some((level) => level === 'early career' || level.startsWith('early career '))
  }
  return false
}

/* -------------------------------------------------------------------------- */
/* Search text                                                                */
/* -------------------------------------------------------------------------- */

const EVIDENCE_KEYS = ['deadline', 'eligibility', 'funding', 'application', 'open_status']

function evidenceQuote(entry: EvidenceEntry): string {
  if (typeof entry === 'string') return entry
  if (entry && typeof entry === 'object' && typeof entry.quote === 'string') return entry.quote
  return ''
}

export function searchText(opp: Opportunity): string {
  const entry = view(opp)
  const parts: string[] = [
    str(entry.title),
    str(entry.summary),
    str(entry.category),
    str(entry.organizer),
    str(entry.sourceName),
    str(entry.award),
  ]
  for (const tag of nonEmptyStrings(entry.tags)) parts.push(tag)

  const eligibility = entry.eligibility
  if (eligibility) {
    for (const value of nonEmptyStrings(eligibility.countries)) parts.push(value)
    for (const value of nonEmptyStrings(eligibility.nationalities)) parts.push(value)
    for (const value of nonEmptyStrings(eligibility.educationLevels)) parts.push(value)
    for (const value of nonEmptyStrings(eligibility.majors)) parts.push(value)
    for (const value of nonEmptyStrings(eligibility.interests)) parts.push(value)
    for (const value of nonEmptyStrings(eligibility.notes)) parts.push(value)
  }

  const evidence = entry.evidence
  if (evidence && typeof evidence === 'object') {
    for (const key of EVIDENCE_KEYS) {
      const quote = evidenceQuote(evidence[key])
      if (quote.trim()) parts.push(quote)
    }
  }

  return parts.join(' ').toLowerCase()
}

/* -------------------------------------------------------------------------- */
/* URL params                                                                 */
/* -------------------------------------------------------------------------- */

function optionId<T extends string>(raw: string, options: DiscoveryOption<T>[]): T | null {
  const key = raw.trim().toLowerCase()
  if (!key) return null
  const found = options.find(
    (option) =>
      option.id.toLowerCase() === key ||
      option.label.toLowerCase() === key ||
      option.aliases?.some((alias) => alias.toLowerCase() === key),
  )
  return found ? found.id : null
}

function parseOptionList<T extends string>(
  params: URLSearchParams,
  key: string,
  options: DiscoveryOption<T>[],
): T[] {
  const result: T[] = []
  for (const raw of params.getAll(key)) {
    for (const part of raw.split(',')) {
      const id = optionId(part, options)
      if (id && !result.includes(id)) result.push(id)
    }
  }
  return result
}

export function parseDiscoveryParams(params: URLSearchParams): DiscoveryFilters {
  const q = (params.get('q') ?? '').trim()

  const categories = parseOptionList(params, 'category', CATEGORY_OPTIONS)
  const funding = parseOptionList(params, 'funding', FUNDING_OPTIONS)
  const audiences = parseOptionList(params, 'audience', AUDIENCE_OPTIONS)
  const deadlines = parseOptionList(params, 'deadline', DEADLINE_OPTIONS)

  const sort = optionId(params.get('sort') ?? '', SORT_OPTIONS) ?? 'default'
  const collection = optionId(
    params.get('collection') ?? '',
    Object.keys(COLLECTION_LABELS).map((id) => ({ id: id as CollectionId, label: id })),
  )

  const rawPage = (params.get('page') ?? '').trim()
  let page = 1
  if (/^\d+$/.test(rawPage)) {
    const parsed = Number(rawPage)
    if (Number.isSafeInteger(parsed) && parsed >= 1) page = parsed
  }

  return { q, categories, funding, audiences, deadlines, sort, collection, page }
}

export function buildDiscoveryParams(filters: DiscoveryFilters): URLSearchParams {
  const params = new URLSearchParams()

  const q = (filters.q ?? '').trim()
  if (q) params.set('q', q)

  const categories = Array.from(new Set(filters.categories ?? []))
  if (categories.length > 0) params.set('category', categories.join(','))

  const funding = Array.from(new Set(filters.funding ?? []))
  if (funding.length > 0) params.set('funding', funding.join(','))

  const audiences = Array.from(new Set(filters.audiences ?? []))
  if (audiences.length > 0) params.set('audience', audiences.join(','))

  const deadlines = Array.from(new Set(filters.deadlines ?? []))
  if (deadlines.length > 0) params.set('deadline', deadlines.join(','))

  if (filters.sort && filters.sort !== 'default') params.set('sort', filters.sort)
  if (filters.collection) params.set('collection', filters.collection)

  const page = Math.floor(Number(filters.page) || 1)
  if (page > 1) params.set('page', String(page))

  return params
}

export function hasActiveCriteria(filters: DiscoveryFilters): boolean {
  const q = (filters.q ?? '').trim()
  return (
    q.length > 0 ||
    (filters.categories?.length ?? 0) > 0 ||
    (filters.funding?.length ?? 0) > 0 ||
    (filters.audiences?.length ?? 0) > 0 ||
    (filters.deadlines?.length ?? 0) > 0
  )
}

/* -------------------------------------------------------------------------- */
/* Filtering                                                                  */
/* -------------------------------------------------------------------------- */

export function filterOpportunities(
  opps: Opportunity[],
  filters: DiscoveryFilters,
  now: Date = new Date(),
): Opportunity[] {
  const open = getOpenOpportunities(opps, now)
  const tokens = (filters.q ?? '')
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean)
  const categories = filters.categories ?? []
  const funding = filters.funding ?? []
  const audiences = filters.audiences ?? []
  const deadlines = filters.deadlines ?? []

  if (
    tokens.length === 0 &&
    categories.length === 0 &&
    funding.length === 0 &&
    audiences.length === 0 &&
    deadlines.length === 0
  ) {
    return open
  }

  return open.filter((opp) => {
    const entry = view(opp)

    if (tokens.length > 0) {
      const haystack = searchText(opp)
      for (const token of tokens) {
        if (!haystack.includes(token)) return false
      }
    }

    if (categories.length > 0 && !categories.some((id) => matchesCategory(opp, id))) {
      return false
    }

    if (funding.length > 0 && !funding.some((id) => fundingTier(opp) === id)) {
      return false
    }

    if (audiences.length > 0 && !audiences.some((id) => matchesAudience(opp, id))) {
      return false
    }

    if (deadlines.length > 0) {
      const days = daysLeft(entry.deadlineDate, now)
      if (days === null || days < 0) return false
      if (!deadlines.some((id) => days <= DEADLINE_WINDOWS[id])) return false
    }

    return true
  })
}

/* -------------------------------------------------------------------------- */
/* Sorting                                                                    */
/* -------------------------------------------------------------------------- */

type IndexedOpp = { opp: DiscoveryOpportunity; index: number }

function compareStrings(a: string, b: string): number {
  if (a < b) return -1
  if (a > b) return 1
  return 0
}

function compareIdentity(a: DiscoveryOpportunity, b: DiscoveryOpportunity): number {
  const idCmp = compareStrings(str(a.id), str(b.id))
  if (idCmp !== 0) return idCmp
  return compareStrings(str(a.title), str(b.title))
}

function createdAtMs(opp: DiscoveryOpportunity): number | null {
  const raw = str(opp.createdAt).trim()
  if (!raw) return null
  const parsed = Date.parse(raw)
  return Number.isNaN(parsed) ? null : parsed
}

function sortNewestIndexed(indexed: IndexedOpp[]): IndexedOpp[] {
  return [...indexed].sort((a, b) => {
    const at = createdAtMs(a.opp)
    const bt = createdAtMs(b.opp)
    if (at !== null && bt !== null) {
      if (at !== bt) return bt - at
      const idCmp = compareIdentity(a.opp, b.opp)
      if (idCmp !== 0) return idCmp
      return a.index - b.index
    }
    if (at !== null) return -1
    if (bt !== null) return 1
    // No dates at all: preserve input order.
    return a.index - b.index
  })
}

function sortOldestIndexed(indexed: IndexedOpp[]): IndexedOpp[] {
  return [...indexed].sort((a, b) => {
    const at = createdAtMs(a.opp)
    const bt = createdAtMs(b.opp)
    if (at !== null && bt !== null) {
      if (at !== bt) return at - bt
      const idCmp = compareIdentity(a.opp, b.opp)
      if (idCmp !== 0) return idCmp
      return a.index - b.index
    }
    if (at !== null) return -1
    if (bt !== null) return 1
    // No dates at all: reverse input order.
    return b.index - a.index
  })
}

function compareCreatedDesc(a: DiscoveryOpportunity, b: DiscoveryOpportunity): number {
  const at = createdAtMs(a)
  const bt = createdAtMs(b)
  if (at !== null && bt !== null) {
    if (at !== bt) return bt - at
  } else if (at !== null) {
    return -1
  } else if (bt !== null) {
    return 1
  }
  return compareIdentity(a, b)
}

function sortClosingIndexed(indexed: IndexedOpp[], direction: 'soonest' | 'latest'): IndexedOpp[] {
  return [...indexed].sort((a, b) => {
    const ad = parseIsoDay(a.opp.deadlineDate)
    const bd = parseIsoDay(b.opp.deadlineDate)
    if (ad !== null && bd !== null) {
      if (ad !== bd) return direction === 'soonest' ? ad - bd : bd - ad
    } else if (ad !== null) {
      return -1
    } else if (bd !== null) {
      return 1
    }
    const createdCmp = compareCreatedDesc(a.opp, b.opp)
    if (createdCmp !== 0) return createdCmp
    return a.index - b.index
  })
}

function sortDefault(opps: DiscoveryOpportunity[]): DiscoveryOpportunity[] {
  const indexed: IndexedOpp[] = opps.map((opp, index) => ({ opp, index }))
  const newest = sortNewestIndexed(indexed)
  const oldest = sortOldestIndexed(indexed)
  const taken = new Set<number>()
  const result: DiscoveryOpportunity[] = []
  for (let i = 0; i < indexed.length && result.length < indexed.length; i += 1) {
    const newestItem = newest[i]
    if (newestItem && !taken.has(newestItem.index)) {
      taken.add(newestItem.index)
      result.push(newestItem.opp)
    }
    const oldestItem = oldest[i]
    if (oldestItem && !taken.has(oldestItem.index)) {
      taken.add(oldestItem.index)
      result.push(oldestItem.opp)
    }
  }
  return result
}

export function sortOpportunities(opps: Opportunity[], sort: SortId): Opportunity[] {
  const list = views(opps)
  if (sort === 'newest') {
    const indexed = list.map((opp, index) => ({ opp, index }))
    return original(sortNewestIndexed(indexed).map((item) => item.opp))
  }
  if (sort === 'oldest') {
    const indexed = list.map((opp, index) => ({ opp, index }))
    return original(sortOldestIndexed(indexed).map((item) => item.opp))
  }
  if (sort === 'closing-soonest') {
    const indexed = list.map((opp, index) => ({ opp, index }))
    return original(sortClosingIndexed(indexed, 'soonest').map((item) => item.opp))
  }
  if (sort === 'closing-latest') {
    const indexed = list.map((opp, index) => ({ opp, index }))
    return original(sortClosingIndexed(indexed, 'latest').map((item) => item.opp))
  }
  return original(sortDefault(list))
}

/* -------------------------------------------------------------------------- */
/* Collections                                                                */
/* -------------------------------------------------------------------------- */

export function isClosingSoon(opp: Opportunity, now: Date = new Date()): boolean {
  const entry = view(opp)
  if (entry.published === false) return false
  const days = daysLeft(entry.deadlineDate, now)
  return days !== null && days >= 0 && days <= CLOSING_SOON_DAYS
}

export function splitCollections(
  opps: Opportunity[],
  now: Date = new Date(),
): { featured: Opportunity[]; closingSoon: Opportunity[]; recentlyAdded: Opportunity[] } {
  const open = getOpenOpportunities(opps, now)
  const featured = sortOpportunities(
    open.filter((opp) => view(opp).featured === true),
    'closing-soonest',
  ).slice(0, MAX_FEATURED_OPPORTUNITIES)
  const closingSoon = sortOpportunities(
    open.filter((opp) => isClosingSoon(opp, now)),
    'closing-soonest',
  ).slice(0, MAX_CLOSING_SOON_OPPORTUNITIES)
  const recentlyAdded = sortOpportunities(open, 'newest').slice(0, MAX_RECENTLY_ADDED_OPPORTUNITIES)
  return { featured, closingSoon, recentlyAdded }
}

export function allOpportunities(
  opps: Opportunity[],
  filters: Pick<DiscoveryFilters, 'sort'> | { sort?: SortId } = {},
  now: Date = new Date(),
): Opportunity[] {
  const open = getOpenOpportunities(opps, now)
  const sorted = sortOpportunities(open, filters.sort ?? 'default')
  return sorted.slice(0, MAX_ALL_OPPORTUNITIES)
}

/** True total of open, published opportunities (before the 200-row display cap). */
export function countOpenOpportunities(opps: Opportunity[], now: Date = new Date()): number {
  return getOpenOpportunities(opps, now).length
}

export function getCollectionResults(
  opps: Opportunity[],
  filters: DiscoveryFilters,
  now: Date = new Date(),
): Opportunity[] {
  const filtered = filterOpportunities(opps, filters, now)
  const sort = filters.sort ?? 'default'
  const collection = filters.collection ?? null

  if (collection === null) {
    return sortOpportunities(filtered, sort)
  }

  if (collection === 'all') {
    return sortOpportunities(filtered, sort).slice(0, MAX_ALL_OPPORTUNITIES)
  }

  if (collection === 'featured') {
    const items = filtered.filter((opp) => view(opp).featured === true)
    const order: SortId = sort === 'default' ? 'closing-soonest' : sort
    return sortOpportunities(items, order).slice(0, MAX_FEATURED_OPPORTUNITIES)
  }

  if (collection === 'closing') {
    const items = filtered.filter((opp) => isClosingSoon(opp, now))
    const order: SortId = sort === 'default' ? 'closing-soonest' : sort
    return sortOpportunities(items, order).slice(0, MAX_CLOSING_SOON_OPPORTUNITIES)
  }

  // collection === 'recent'
  const order: SortId = sort === 'default' ? 'newest' : sort
  return sortOpportunities(filtered, order).slice(0, MAX_RECENTLY_ADDED_OPPORTUNITIES)
}

/* -------------------------------------------------------------------------- */
/* Pagination                                                                 */
/* -------------------------------------------------------------------------- */

export function paginate<T>(
  items: T[],
  page: number,
  pageSize: number = PAGE_SIZE,
): { items: T[]; page: number; totalPages: number; total: number } {
  const size = Number.isFinite(pageSize) && pageSize >= 1 ? Math.floor(pageSize) : PAGE_SIZE
  const total = items.length
  const totalPages = Math.max(1, Math.ceil(total / size))
  const requested = Number.isFinite(page) ? Math.floor(page) : 1
  const clamped = Math.min(totalPages, Math.max(1, requested))
  const start = (clamped - 1) * size
  return {
    items: items.slice(start, start + size),
    page: clamped,
    totalPages,
    total,
  }
}

export function getPageItems(page: number, totalPages: number): (number | 'ellipsis')[] {
  const total = Math.max(1, Number.isFinite(totalPages) ? Math.floor(totalPages) : 1)
  if (total <= 7) {
    return Array.from({ length: total }, (_, index) => index + 1)
  }
  const requested = Number.isFinite(page) ? Math.floor(page) : 1
  const current = Math.min(total, Math.max(1, requested))
  const included = new Set<number>([1, total, current])
  if (current - 1 >= 1) included.add(current - 1)
  if (current + 1 <= total) included.add(current + 1)

  const pages = Array.from(included).sort((a, b) => a - b)
  const result: (number | 'ellipsis')[] = []
  for (let i = 0; i < pages.length; i += 1) {
    const value = pages[i]
    if (i > 0) {
      const previous = pages[i - 1]
      if (value - previous > 1) result.push('ellipsis')
    }
    result.push(value)
  }
  return result
}

/* -------------------------------------------------------------------------- */
/* Display helpers                                                            */
/* -------------------------------------------------------------------------- */

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function shortDeadline(value?: string): string {
  if (!value) return ''
  if (/rolling/i.test(value)) return 'Rolling'
  return value.length > 28 ? `${value.slice(0, 27).trimEnd()}…` : value
}

function formatDayMonth(isoDate: string | null | undefined): string | null {
  const utc = parseIsoDay(isoDate)
  if (utc === null) return null
  const date = new Date(utc)
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]}`
}

export function deadlineLabel(
  opp: Opportunity,
  now: Date = new Date(),
): { text: string; urgent: boolean; critical: boolean } {
  const entry = view(opp)
  const days = daysLeft(entry.deadlineDate, now)

  if (days === null) {
    const rawDeadline = str(entry.deadline).trim()
    if (/\b(?:rolling|ongoing)\b/i.test(rawDeadline)) {
      return { text: 'Rolling deadline', urgent: false, critical: false }
    }
    return { text: rawDeadline || 'Check official page', urgent: false, critical: false }
  }

  if (days < 0) return { text: 'Closed', urgent: false, critical: false }
  if (days === 0) return { text: 'Closes today', urgent: true, critical: true }
  if (days <= 30) {
    return {
      text: `Closes in ${days} ${days === 1 ? 'day' : 'days'}`,
      urgent: days <= CLOSING_SOON_DAYS,
      critical: days <= DEADLINE_CRITICAL_DAYS,
    }
  }

  const formatted = formatDayMonth(entry.deadlineDate)
  if (formatted) return { text: `Closes on ${formatted}`, urgent: false, critical: false }
  return {
    text: shortDeadline(str(entry.deadline).trim()) || 'Check official page',
    urgent: false,
    critical: false,
  }
}

export function locationLabel(opp: Opportunity): string {
  const eligibility = view(opp).eligibility
  if (!eligibility) return 'Multiple locations'
  const countries = nonEmptyStrings(eligibility.countries).map((value) => value.trim())
  if (countries.length > 0) return countries.join(' · ')
  const nationalities = nonEmptyStrings(eligibility.nationalities).map((value) => value.trim())
  if (nationalities.length > 0) return nationalities.join(' · ')
  return 'Multiple locations'
}

const GENERIC_PROVIDER_RE =
  /^(?:(?:the\s+)?official\s+(?:provider|organizer|organiser|organization|organisation|host|source|website|sponsor|body|entity|institution)|(?:provider|organizer|organiser|organization|organisation|host|sponsor|source)|unknown(?:\s+(?:provider|organizer|organiser|organization))?|not\s+(?:stated|specified|provided|available|listed|known)|n\/a|none|tba|tbd|various|other|unlisted|not\s+applicable)$/i

const PROVIDER_LISTING_HOSTS = [
  'opportunitydesk.org', 'opportunitiesforafricans.com', 'afterschoolafrica.com',
  'scholars4dev.com', 'globalsouthopportunities.com', 'opportunitiescorners.com',
  'scholarshiproar.com', 'greatyop.com', 'oyaop.com', 'scholarshipunion.com',
  'yournextopportunity.org', 'worldopportunitieshub.com', 'worldopportunitieshub.org',
  'studentcompetitions.com', 'scholarsbee.com', 'scholarshipdesk.com',
  'opportunityportal.com', 'opportunitiesforyouth.org', 'mindshipglobal.com',
  'scholarships.co.zw',
]

const PROVIDER_GENERIC_HOSTS = [
  'forms.cloud.microsoft', 'forms.office.com', 'docs.google.com', 'forms.gle',
  'google.com', 'sites.google.com', 'linkedin.com', 'facebook.com',
  'instagram.com', 'twitter.com', 'x.com', 'youtube.com', 'bit.ly', 'tinyurl.com',
]

function providerHostOf(value?: string | null): string {
  const raw = str(value).trim()
  if (!raw) return ''
  try {
    const url = new URL(raw.includes('://') ? raw : `https://${raw}`)
    return url.hostname.toLowerCase().replace(/^www\./, '')
  } catch {
    return ''
  }
}

function providerHostMatches(host: string, list: string[]): boolean {
  return Boolean(host) && list.some((item) => host === item || host.endsWith(`.${item}`))
}

export function isGenericProviderName(value?: string | null): boolean {
  const text = str(value).trim()
  if (!text) return true
  if (GENERIC_PROVIDER_RE.test(text)) return true
  return /world\s*opportunit|opportunit(?:y|ies)\s+(?:hub|desk|portal|tracker|radar)|scholars?\s?bee|student\s?competitions/i.test(text)
}

export function organizerLabel(opp: Opportunity): string {
  const entry = view(opp)
  const organizer = str(entry.organizer).trim()
  if (organizer && !isGenericProviderName(organizer)) return organizer
  // Never show an aggregator/listing host as the provider/organizer.
  const appHost = providerHostOf(entry.applicationLink)
  if (
    appHost &&
    !providerHostMatches(appHost, PROVIDER_LISTING_HOSTS) &&
    !providerHostMatches(appHost, PROVIDER_GENERIC_HOSTS)
  ) {
    return appHost
  }
  const sourceName = str(entry.sourceName).trim()
  if (sourceName && !isGenericProviderName(sourceName)) {
    const sourceHost = providerHostOf(sourceName) || sourceName.toLowerCase()
    if (!providerHostMatches(sourceHost, PROVIDER_LISTING_HOSTS)) return sourceName
  }
  return 'Organizer not listed'
}

export function categoryPillLabel(opp: Opportunity): string {
  const category = effectiveCategory(opp)
  if (category) return category
  const raw = str(view(opp).category).trim()
  return raw || 'Opportunity'
}
