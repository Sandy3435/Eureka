import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedOpportunities, peekPublishedOpportunities } from '../lib/store'
import { evaluateMatch, profileNeedsOnboarding } from '../lib/matching'
import { shortDeadline } from '../lib/format'
import { trackEvent } from '../lib/analytics'
import { rememberDiscoveryUrl } from '../lib/navigation'
import {
  getSavedOpportunityIds,
  SAVED_EVENT,
  saveOpportunityForUser,
  unsaveOpportunityForUser,
} from '../lib/platformStore'
import type { Opportunity } from '../data/mockData'
import { EligibilityBadge, ReasonChips } from '../components/ui'

type FilterId = 'all' | 'foryou' | 'closing' | 'saved'

const filters: { id: FilterId; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'foryou', label: 'For you' },
  { id: 'closing', label: 'Closing soon' },
  { id: 'saved', label: 'Saved' },
]

function searchableText(opp: Opportunity): string {
  const e = opp.eligibility ?? {}
  return [
    opp.title,
    opp.summary,
    opp.category ?? '',
    opp.award,
    opp.tags.join(' '),
    (e.countries ?? []).join(' '),
    (e.nationalities ?? []).join(' '),
    (e.educationLevels ?? []).join(' '),
    (e.majors ?? []).join(' '),
    (e.interests ?? []).join(' '),
  ]
    .join(' ')
    .toLowerCase()
}

const FILTER_IDS: FilterId[] = ['all', 'foryou', 'closing', 'saved']
/** Render cards in chunks so large result sets do not mount hundreds at once. */
const PAGE_SIZE = 40

export default function OpportunitiesPage() {
  const { user, profile } = useAuth()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  // The URL is the source of truth so the sidebar search, deep links and the
  // detail Back button all preserve the current filter.
  const query = searchParams.get('q') ?? ''
  const rawFilter = searchParams.get('filter') as FilterId | null
  const filter: FilterId = rawFilter && FILTER_IDS.includes(rawFilter) ? rawFilter : 'all'

  const updateParams = (updates: { q?: string; filter?: FilterId }) => {
    const next = new URLSearchParams(searchParams)
    if ('q' in updates) {
      const value = (updates.q ?? '').trim()
      if (value) next.set('q', value)
      else next.delete('q')
    }
    if ('filter' in updates) {
      const value = updates.filter
      if (value && value !== 'all') next.set('filter', value)
      else next.delete('filter')
    }
    setSearchParams(next, { replace: true })
  }
  const updateQuery = (value: string) => updateParams({ q: value })
  const setFilter = (value: FilterId) => updateParams({ filter: value })
  const [opps, setOpps] = useState<Opportunity[]>(() => peekPublishedOpportunities() ?? [])
  const [loading, setLoading] = useState(() => peekPublishedOpportunities() === null)
  const [savedIds, setSavedIds] = useState<string[]>([])
  const [visibleLimit, setVisibleLimit] = useState(PAGE_SIZE)

  useEffect(() => {
    rememberDiscoveryUrl(`${location.pathname}${location.search}`)
  }, [location.pathname, location.search])

  useEffect(() => {
    getPublishedOpportunities()
      .then(setOpps)
      .finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    if (!user) {
      setSavedIds([])
      return
    }
    const sync = () => setSavedIds(getSavedOpportunityIds(user.id))
    sync()
    window.addEventListener(SAVED_EVENT, sync)
    return () => window.removeEventListener(SAVED_EVENT, sync)
  }, [user])

  useEffect(() => {
    const q = query.trim()
    if (q.length < 2) return
    const timer = window.setTimeout(() => {
      trackEvent('opportunity_search', {
        entityType: 'search',
        entityId: q.slice(0, 80).toLowerCase(),
        source: 'app_catalogue',
        metadata: { filter },
      })
    }, 900)
    return () => window.clearTimeout(timer)
  }, [query, filter])

  const scored = useMemo(
    () =>
      opps.map((opp) => ({
        opp,
        result: evaluateMatch(profile, opp.eligibility, {
          fullRide: opp.fullRide,
          daysLeft: opp.daysLeft,
        }),
      })),
    [opps, profile],
  )

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return scored
      .filter(({ opp, result }) => {
        const matchesFilter =
          filter === 'all' ||
          (filter === 'saved' && savedIds.includes(opp.id)) ||
          (filter === 'foryou' && result.verdict !== 'not_eligible') ||
          (filter === 'closing' &&
            opp.daysLeft > 0 &&
            opp.daysLeft <= 21 &&
            shortDeadline(opp.deadline) !== 'Rolling')
        const matchesQuery = !q || searchableText(opp).includes(q)
        return matchesFilter && matchesQuery
      })
      .sort((a, b) => {
        if (a.result.verdict !== b.result.verdict) {
          const order = { eligible: 0, check: 1, not_eligible: 2 }
          return order[a.result.verdict] - order[b.result.verdict]
        }
        return b.result.score - a.result.score
      })
  }, [filter, query, scored, savedIds])

  useEffect(() => {
    setVisibleLimit(PAGE_SIZE)
  }, [query, filter])

  const shown = useMemo(() => visible.slice(0, visibleLimit), [visible, visibleLimit])
  const remaining = visible.length - shown.length

  const toggleBookmark = (id: string) => {
    if (!user) return
    if (savedIds.includes(id)) {
      unsaveOpportunityForUser(user.id, id)
      setSavedIds((prev) => prev.filter((x) => x !== id))
      trackEvent('opportunity_unsave', { entityType: 'opportunity', entityId: id, source: 'app_catalogue' })
    } else {
      saveOpportunityForUser(user.id, id)
      setSavedIds((prev) => [...prev, id])
      trackEvent('opportunity_save', { entityType: 'opportunity', entityId: id, source: 'app_catalogue' })
    }
  }

  const needsOnboarding = profileNeedsOnboarding(profile)

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-6 pb-10">
      <header className="pt-2">
        <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">Opportunities</h1>
        <p className="mt-1.5 max-w-[62ch] text-[13px] leading-6 text-on-surface-variant">
          Fellowships, workshops, exchanges and grants. We check each listing against the eligibility
          rules the provider states.
        </p>
      </header>

      {needsOnboarding && (
        <div className="flex flex-col gap-2 border border-tertiary/20 bg-tertiary-container/60 p-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <p className="text-[13px] font-semibold text-on-surface">Complete your profile to check eligibility</p>
            <p className="mt-0.5 text-[12px] leading-5 text-on-surface-variant">
              Add your stage, country and field so we can tell you which opportunities fit.
            </p>
          </div>
          <Link
            to="/onboarding"
            className="flex h-9 w-max shrink-0 items-center gap-1 rounded-md bg-primary-container px-3 text-[12px] font-semibold text-white hover:opacity-95"
          >
            Complete profile
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
          </Link>
        </div>
      )}

      {/* Search */}
      <div className="relative">
        <span
          className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-on-surface-variant/70"
          aria-hidden="true"
        >
          <span className="material-symbols-outlined text-[19px]">search</span>
        </span>
        <input
          type="search"
          value={query}
          onChange={(e) => updateQuery(e.target.value)}
          placeholder="Search by programme, country, level or subject"
          className="h-10 w-full rounded-md border border-line bg-surface-container-lowest pl-10 pr-4 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/60 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
        />
      </div>

      {/* Filters */}
      <div className="no-scrollbar -mx-1 flex items-center gap-1 overflow-x-auto px-1">
        {filters.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => {
              if (f.id !== filter) {
                setFilter(f.id)
                trackEvent('opportunity_filter', {
                  entityType: 'search',
                  entityId: f.id,
                  source: 'app_catalogue',
                })
              }
            }}
            className={`shrink-0 rounded-md px-2.5 py-1.5 text-[12px] font-semibold transition-colors ${
              filter === f.id
                ? 'bg-primary-fixed text-on-primary-fixed-variant'
                : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
            }`}
          >
            {f.label}
          </button>
        ))}
      </div>

      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-[12px] text-on-surface-variant">
          <span className="font-medium text-on-surface tabular-nums">{visible.length}</span>{' '}
          {visible.length === 1 ? 'opportunity' : 'opportunities'}
          {remaining > 0 && (
            <span className="text-on-surface-variant/80"> · showing {shown.length}</span>
          )}
        </p>
        <span className="text-[11px] text-on-surface-variant/80">Eligible first · then closing soon</span>
      </div>

      {/* Results */}
      {loading ? (
        <div className="flex h-32 items-center justify-center">
          <span className="material-symbols-outlined animate-spin text-[26px] text-primary-container" aria-label="Loading">
            progress_activity
          </span>
        </div>
      ) : visible.length === 0 ? (
        <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
          <p className="text-[15px] font-semibold text-on-surface">No opportunities match these filters</p>
          <p className="mx-auto mt-1 max-w-[46ch] text-[13px] leading-6 text-on-surface-variant">
            Clear the search or choose a different filter. Your saved opportunities stay in your tracker.
          </p>
          <button
            type="button"
            onClick={() => setSearchParams({}, { replace: true })}
            className="mt-3 text-[12px] font-medium text-primary-container hover:text-primary"
          >
            Reset filters
          </button>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {shown.map(({ opp, result }) => {
            const saved = savedIds.includes(opp.id)
            const meta = opp.eligibility?.educationLevels?.join(' / ') ?? ''
            return (
              <article
                key={opp.id}
                className="group flex flex-col border border-line bg-surface-container-lowest p-5 transition-colors hover:border-outline-variant"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 flex-wrap items-center gap-2">
                    <EligibilityBadge verdict={result.verdict} label={result.label} />
                    {opp.category && (
                      <span className="text-[11px] text-on-surface-variant">{opp.category}</span>
                    )}
                  </div>
                  <button
                    type="button"
                    aria-label={saved ? 'Remove bookmark' : 'Bookmark'}
                    onClick={() => toggleBookmark(opp.id)}
                    className={`-mr-1 -mt-1 flex h-8 w-8 shrink-0 items-center justify-center rounded-md transition-colors ${
                      saved
                        ? 'text-primary-container'
                        : 'text-on-surface-variant/60 hover:bg-surface-container-low hover:text-on-surface'
                    }`}
                  >
                    <span
                      className="material-symbols-outlined text-[18px]"
                      aria-hidden="true"
                      style={{ fontVariationSettings: saved ? "'FILL' 1" : "'FILL' 0" }}
                    >
                      bookmark
                    </span>
                  </button>
                </div>

                <Link
                  to={`/opportunities/${opp.id}`}
                  state={{ from: `${location.pathname}${location.search}` }}
                  onClick={() =>
                    trackEvent('opportunity_open', {
                      entityType: 'opportunity',
                      entityId: opp.id,
                      source: 'app_catalogue',
                    })
                  }
                  className="mt-2 block"
                >
                  <h2 className="text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface text-balance">
                    {opp.title}
                  </h2>
                </Link>
                {meta && <p className="mt-1 text-[11px] text-on-surface-variant">{meta}</p>}

                <p className="mt-3 line-clamp-2 text-[12px] leading-5 text-on-surface">
                  <span className="text-on-surface-variant">Award: </span>
                  {opp.award}
                </p>

                <div className="mt-2">
                  <ReasonChips reasons={result.reasons} limit={2} />
                </div>

                <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                  <div>
                    <p className="text-[11px] text-on-surface-variant">Deadline</p>
                    <p className={`mt-0.5 text-[12px] font-medium ${opp.daysLeft > 0 && opp.daysLeft <= 21 ? 'text-tertiary' : 'text-on-surface'}`}>
                      {shortDeadline(opp.deadline)}
                      {opp.daysLeft > 0 && shortDeadline(opp.deadline) !== 'Rolling' && (
                        <span className="ml-1 font-normal text-on-surface-variant">· {opp.daysLeft} days left</span>
                      )}
                    </p>
                  </div>
                  <Link
                    to={`/opportunities/${opp.id}`}
                    state={{ from: `${location.pathname}${location.search}` }}
                    className="flex items-center gap-1 text-[12px] font-semibold text-primary-container transition-colors hover:text-primary"
                  >
                    View details
                    <span className="material-symbols-outlined text-[15px] transition-transform group-hover:translate-x-0.5" aria-hidden="true">
                      arrow_forward
                    </span>
                  </Link>
                </div>
              </article>
            )
            })}
          </div>
          {remaining > 0 && (
            <div className="flex flex-col items-center gap-1.5 pt-1">
              <button
                type="button"
                onClick={() => setVisibleLimit((limit) => limit + PAGE_SIZE)}
                className="inline-flex h-10 items-center justify-center gap-1.5 rounded-md border border-line bg-surface-container-lowest px-4 text-[12px] font-semibold text-on-surface transition-colors hover:border-outline-variant hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
              >
                Show more opportunities
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  expand_more
                </span>
              </button>
              <p className="text-[11px] text-on-surface-variant">
                Showing {shown.length} of {visible.length}
              </p>
            </div>
          )}
        </>
      )}

      <p className="text-center text-[12px] text-on-surface-variant">
        Eligibility is based on provider-stated criteria. Always confirm dates, fees and rules on the official page.
      </p>
    </div>
  )
}
