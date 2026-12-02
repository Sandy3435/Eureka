import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedOpportunities } from '../lib/store'
import { matchScore } from '../lib/matching'
import {
  getSavedOpportunityIds,
  saveOpportunityForUser,
  unsaveOpportunityForUser,
} from '../lib/platformStore'
import type { Opportunity } from '../data/mockData'

type FilterId = 'all' | 'high-match' | 'full-ride' | 'fly-in' | 'no-essay' | 'deadlines' | 'saved'
type SortId = 'match' | 'deadline' | 'name'

const filters: { id: FilterId; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'saved', label: 'Saved' },
  { id: 'high-match', label: 'High match' },
  { id: 'full-ride', label: 'Fully funded' },
  { id: 'fly-in', label: 'Fly-in' },
  { id: 'no-essay', label: 'No essay' },
  { id: 'deadlines', label: 'Closing soon' },
]

const sorts: { id: SortId; label: string }[] = [
  { id: 'match', label: 'Best match' },
  { id: 'deadline', label: 'Deadline' },
  { id: 'name', label: 'A–Z' },
]

const COUNTRIES = [
  'United States', 'United Kingdom', 'Canada', 'Australia', 'Nigeria', 'Kenya',
  'Ghana', 'South Africa', 'India', 'Pakistan', 'Bangladesh', 'China', 'Japan',
  'Germany', 'France', 'Netherlands', 'Brazil', 'Mexico', 'Philippines',
  'Indonesia', 'Malaysia', 'Egypt', 'Turkey', 'United Arab Emirates',
]

function matchesCountry(opp: Opportunity, country: string): boolean {
  const e = opp.eligibility
  if (!e) return true
  const countries = e.countries ?? []
  const nationalities = e.nationalities ?? []
  if (
    countries.includes('Global') ||
    nationalities.includes('Global') ||
    (countries.length === 0 && nationalities.length === 0)
  ) {
    return true
  }
  return countries.includes(country) || nationalities.includes(country)
}

export default function OpportunitiesPage() {
  const { user, profile } = useAuth()
  const [filter, setFilter] = useState<FilterId>('all')
  const [sort, setSort] = useState<SortId>('match')
  const [query, setQuery] = useState('')
  const [sortOpen, setSortOpen] = useState(false)
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [savedIds, setSavedIds] = useState<string[]>([])
  const [detectedCountry, setDetectedCountry] = useState<string | null>(null)
  const [countryFilter, setCountryFilter] = useState<string>('auto')

  useEffect(() => {
    getPublishedOpportunities().then(setOpps)
  }, [])
  useEffect(() => {
    if (user) setSavedIds(getSavedOpportunityIds(user.id))
  }, [user])
  useEffect(() => {
    const cached = sessionStorage.getItem('eureka_visitor_country')
    if (cached) {
      setDetectedCountry(cached)
      return
    }
    fetch('https://ipapi.co/json/')
      .then((r) => r.json())
      .then((data) => {
        const c = data?.country_name
        if (c) {
          sessionStorage.setItem('eureka_visitor_country', c)
          setDetectedCountry(c)
        }
      })
      .catch(() => {})
  }, [])

  const activeCountry =
    countryFilter === 'auto'
      ? detectedCountry
      : countryFilter === 'all'
        ? null
        : countryFilter

  const scored = useMemo(
    () => opps.map((opp) => ({ opp, score: matchScore(profile, opp.eligibility, opp.fullRide) })),
    [opps, profile],
  )

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    const list = scored.filter(({ opp, score }) => {
      const matchesFilter =
        filter === 'all' ||
        (filter === 'saved' && savedIds.includes(opp.id)) ||
        (filter === 'high-match' && score >= 85) ||
        (filter === 'full-ride' && Boolean(opp.fullRide)) ||
        (filter === 'fly-in' && Boolean(opp.flyIn)) ||
        (filter === 'no-essay' && Boolean(opp.noEssay)) ||
        (filter === 'deadlines' && opp.daysLeft <= 21)
      const matchesQuery =
        !q ||
        opp.title.toLowerCase().includes(q) ||
        opp.summary.toLowerCase().includes(q) ||
        opp.tags.some((t) => t.toLowerCase().includes(q))
      return matchesFilter && matchesQuery
    })
    let sorted: typeof list
    switch (sort) {
      case 'match':
        sorted = [...list].sort((a, b) => b.score - a.score)
        break
      case 'deadline':
        sorted = [...list].sort((a, b) => a.opp.daysLeft - b.opp.daysLeft)
        break
      default:
        sorted = [...list].sort((a, b) => a.opp.title.localeCompare(b.opp.title))
    }
    if (activeCountry) {
      sorted = sorted.sort(
        (a, b) =>
          (matchesCountry(a.opp, activeCountry) ? 0 : 1) -
          (matchesCountry(b.opp, activeCountry) ? 0 : 1),
      )
    }
    return sorted
  }, [filter, sort, query, scored, savedIds, activeCountry])

  const toggleBookmark = (id: string) => {
    if (!user) return
    if (savedIds.includes(id)) {
      unsaveOpportunityForUser(user.id, id)
      setSavedIds((prev) => prev.filter((x) => x !== id))
    } else {
      saveOpportunityForUser(user.id, id)
      setSavedIds((prev) => [...prev, id])
    }
  }

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-6 pb-10">
      <header className="pt-2">
        <h1 className="text-[24px] font-semibold tracking-[-0.02em] text-on-surface">Opportunities</h1>
        <p className="mt-1 max-w-[60ch] text-[13px] leading-6 text-on-surface-variant">
          Scholarships, fellowships and programmes open to students like you.
        </p>
      </header>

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
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search by programme, country or subject"
          className="h-10 w-full rounded-md border border-line bg-surface-container-lowest pl-10 pr-4 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/60 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
        />
      </div>

      {/* Filters */}
      <div className="no-scrollbar -mx-1 flex items-center gap-1 overflow-x-auto px-1">
        {filters.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setFilter(f.id)}
            className={`shrink-0 rounded-md px-2.5 py-1.5 text-[12px] font-medium transition-colors ${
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
      <div className="flex flex-wrap items-center justify-between gap-3 border-y border-line py-2.5">
        <p className="text-[12px] text-on-surface-variant">
          <span className="font-medium text-on-surface tabular-nums">{visible.length}</span> opportunities
          {activeCountry ? ` · eligible in ${activeCountry}` : ''}
        </p>
        <div className="flex items-center gap-2">
          <label className="flex items-center gap-1.5">
            <span className="sr-only">Country</span>
            <span className="material-symbols-outlined text-[15px] text-on-surface-variant/70" aria-hidden="true">
              location_on
            </span>
            <select
              value={countryFilter}
              onChange={(e) => setCountryFilter(e.target.value)}
              className="h-8 rounded-md border border-line bg-surface-container-lowest px-2 text-[12px] text-on-surface focus:border-primary-container focus:outline-none"
            >
              <option value="auto">{detectedCountry ? `Auto (${detectedCountry})` : 'Auto'}</option>
              <option value="all">All countries</option>
              {COUNTRIES.map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </label>

          <div className="relative">
            <button
              type="button"
              onClick={() => setSortOpen((v) => !v)}
              className="flex h-8 items-center gap-1 rounded-md px-2 text-[12px] font-medium text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
            >
              {sorts.find((s) => s.id === sort)?.label}
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">expand_more</span>
            </button>
            {sortOpen && (
              <div className="absolute right-0 top-9 z-20 flex w-36 flex-col rounded-md border border-line bg-surface-container-lowest p-1 shadow-md">
                {sorts.map((s) => (
                  <button
                    key={s.id}
                    type="button"
                    onClick={() => { setSort(s.id); setSortOpen(false) }}
                    className={`rounded px-2.5 py-1.5 text-left text-[12px] transition-colors ${
                      sort === s.id
                        ? 'bg-primary-fixed font-medium text-on-primary-fixed-variant'
                        : 'text-on-surface-variant hover:bg-surface-container-low'
                    }`}
                  >
                    {s.label}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Results */}
      {visible.length === 0 ? (
        <div className="border border-line bg-surface-container-lowest px-5 py-10 text-center">
          <p className="text-[14px] font-medium text-on-surface">No opportunities match these filters</p>
          <p className="mx-auto mt-1 max-w-[46ch] text-[13px] leading-6 text-on-surface-variant">
            Clear the search or choose a different filter. Your saved opportunities stay in your tracker.
          </p>
          <button
            type="button"
            onClick={() => { setFilter('all'); setQuery('') }}
            className="mt-3 text-[12px] font-medium text-primary-container hover:text-primary"
          >
            Reset filters
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {visible.map(({ opp, score }) => {
            const saved = savedIds.includes(opp.id)
            const eligibleHere = activeCountry ? matchesCountry(opp, activeCountry) : false
            const meta = opp.eligibility?.educationLevels?.join(' / ') ?? ''
            return (
              <article
                key={opp.id}
                className="group flex flex-col border border-line bg-surface-container-lowest p-5 transition-colors hover:border-outline-variant"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1 text-[11px]">
                    <span className="font-medium text-primary-container tabular-nums">{score}% match</span>
                    {eligibleHere && (
                      <span className="flex items-center gap-1 text-secondary">
                        <span className="h-1.5 w-1.5 rounded-full bg-secondary" aria-hidden="true" />
                        Eligible in {activeCountry}
                      </span>
                    )}
                    {opp.fullRide && (
                      <span className="flex items-center gap-1 text-secondary">
                        <span className="h-1.5 w-1.5 rounded-full bg-secondary" aria-hidden="true" />
                        Fully funded
                      </span>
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

                <Link to={`/opportunities/${opp.id}`} className="mt-2 block">
                  <h2 className="text-[17px] font-semibold leading-6 tracking-[-0.01em] text-on-surface text-balance">
                    {opp.title}
                  </h2>
                </Link>
                {meta && <p className="mt-1 text-[11px] text-on-surface-variant">{meta}</p>}

                <p className="mt-3 line-clamp-2 text-[12px] leading-5 text-on-surface">
                  <span className="text-on-surface-variant">Award: </span>
                  {opp.award}
                </p>

                <div className="mt-auto flex items-end justify-between gap-3 pt-4">
                  <div>
                    <p className="text-[11px] text-on-surface-variant">Deadline</p>
                    <p className={`mt-0.5 text-[12px] font-medium ${opp.daysLeft <= 21 ? 'text-tertiary' : 'text-on-surface'}`}>
                      {opp.deadline}
                      {opp.daysLeft > 0 && (
                        <span className="ml-1 font-normal text-on-surface-variant">· {opp.daysLeft} days left</span>
                      )}
                    </p>
                  </div>
                  <Link
                    to={`/opportunities/${opp.id}`}
                    className="flex items-center gap-1 text-[12px] font-medium text-primary-container transition-colors hover:text-primary"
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
      )}

      <p className="text-center text-[12px] text-on-surface-variant">
        Want better matches?{' '}
        <Link to="/profile" className="font-medium text-primary-container hover:text-primary">
          Add your study level and countries
        </Link>
        .
      </p>
    </div>
  )
}
