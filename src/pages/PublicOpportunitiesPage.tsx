import { useEffect, useMemo, useRef, useState } from 'react'
import type { RefObject } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import AuthPromptModal from '../components/AuthPromptModal'
import Logo from '../components/Logo'
import OpportunityCard from '../components/OpportunityCard'
import PublicHeader from '../components/PublicHeader'
import type { Opportunity } from '../data/mockData'
import {
  AUDIENCE_OPTIONS,
  CATEGORY_OPTIONS,
  COLLECTION_LABELS,
  DEADLINE_OPTIONS,
  FUNDING_OPTIONS,
  MAX_ALL_OPPORTUNITIES,
  QUICK_CATEGORY_IDS,
  SORT_OPTIONS,
  allOpportunities,
  buildDiscoveryParams,
  countOpenOpportunities,
  getCollectionResults,
  getPageItems,
  hasActiveCriteria,
  paginate,
  parseDiscoveryParams,
  splitCollections,
} from '../lib/discovery'
import type {
  AudienceId,
  CategoryId,
  CollectionId,
  DeadlineId,
  DiscoveryFilters,
  FundingId,
  SortId,
} from '../lib/discovery'
import { getPublishedOpportunities } from '../lib/store'
import { trackEvent } from '../lib/analytics'
import { rememberDiscoveryUrl } from '../lib/navigation'
import { clearPendingSave, queuePendingSave } from '../lib/pendingAction'

const SEARCH_SUGGESTIONS = [
  'Fully funded scholarships',
  'International fellowships',
  'Global internships',
  'Youth grants',
  'Conferences and exchanges',
]

type FacetKey = 'categories' | 'funding' | 'audiences' | 'deadlines'

/* -------------------------------------------------------------------------- */
/* Helpers                                                                    */
/* -------------------------------------------------------------------------- */

function useRotatingPlaceholder(active: boolean): string {
  const [index, setIndex] = useState(0)

  useEffect(() => {
    if (!active) return
    const reduce =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (reduce) return
    const timer = window.setInterval(() => {
      setIndex((current) => (current + 1) % SEARCH_SUGGESTIONS.length)
    }, 2800)
    return () => window.clearInterval(timer)
  }, [active])

  return SEARCH_SUGGESTIONS[index]
}

function toggleInList<T extends string>(list: T[], value: T): T[] {
  return list.includes(value) ? list.filter((item) => item !== value) : [...list, value]
}

function labelFor<T extends string>(
  options: { id: T; label: string }[],
  id: T,
  fallback: string = id,
): string {
  return options.find((option) => option.id === id)?.label ?? fallback
}

/* -------------------------------------------------------------------------- */
/* Small pieces                                                               */
/* -------------------------------------------------------------------------- */

function CountBadge({ count }: { count: number }) {
  return (
    <span className="inline-flex min-w-[24px] items-center justify-center rounded-full bg-primary-fixed px-2 py-0.5 text-[11px] font-semibold leading-4 tabular-nums text-primary-container">
      {count}
    </span>
  )
}

function CheckOption({
  checked,
  onChange,
  label,
}: {
  checked: boolean
  onChange: () => void
  label: string
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2.5 rounded-md py-1 text-[13px] leading-5 text-on-surface transition-colors hover:text-primary-container">
      <input
        type="checkbox"
        checked={checked}
        onChange={onChange}
        className="h-4 w-4 shrink-0 cursor-pointer rounded border-outline-variant accent-primary-container"
      />
      <span>{label}</span>
    </label>
  )
}

function FilterChip({ label, onRemove }: { label: string; onRemove: () => void }) {
  return (
    <button
      type="button"
      onClick={onRemove}
      aria-label={`Remove filter ${label}`}
      className="inline-flex h-8 items-center gap-1 rounded-md border border-line bg-surface-container-lowest pl-2.5 pr-1.5 text-[12px] font-medium text-on-surface transition-colors hover:border-outline-variant hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
    >
      {label}
      <span
        className="material-symbols-outlined text-[15px] text-on-surface-variant"
        aria-hidden="true"
      >
        close
      </span>
    </button>
  )
}

function SectionHeading({
  title,
  count,
  onShowAll,
}: {
  title: string
  count: number
  onShowAll: () => void
}) {
  return (
    <div className="mb-5 flex items-end justify-between gap-3">
      <div className="flex min-w-0 items-center gap-2">
        <h2 className="text-balance text-[20px] font-bold leading-[26px] tracking-[-0.02em] text-on-surface">
          {title}
        </h2>
        <CountBadge count={count} />
      </div>
      <button
        type="button"
        onClick={onShowAll}
        className="inline-flex h-8 shrink-0 items-center rounded-md border border-line bg-surface-container-lowest px-3 text-[12px] font-semibold text-on-surface transition-colors hover:border-outline-variant hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
      >
        Show all
      </button>
    </div>
  )
}

function Pagination({
  page,
  totalPages,
  onChange,
}: {
  page: number
  totalPages: number
  onChange: (page: number) => void
}) {
  if (totalPages <= 1) return null
  const items = getPageItems(page, totalPages)
  const baseButton =
    'inline-flex h-10 min-w-10 items-center justify-center rounded-md border px-3 text-[12px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container disabled:cursor-not-allowed disabled:opacity-40'
  return (
    <nav aria-label="Pagination" className="mt-8 flex flex-wrap items-center justify-center gap-1.5">
      <button
        type="button"
        onClick={() => onChange(page - 1)}
        disabled={page <= 1}
        aria-label="Previous page"
        className={`${baseButton} gap-1 border-line bg-surface-container-lowest text-on-surface hover:border-outline-variant hover:bg-surface-container-low hover:text-primary-container`}
      >
        <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
          chevron_left
        </span>
        Previous
      </button>
      {items.map((item, index) =>
        item === 'ellipsis' ? (
          <span
            key={`ellipsis-${index}`}
            aria-hidden="true"
            className="inline-flex h-10 w-7 items-center justify-center text-[13px] text-on-surface-variant"
          >
            …
          </span>
        ) : (
          <button
            key={item}
            type="button"
            onClick={() => onChange(item)}
            aria-label={`Page ${item}`}
            aria-current={item === page ? 'page' : undefined}
            className={`${baseButton} min-w-10 px-0 ${
              item === page
                ? 'border-primary-container bg-primary-container text-white'
                : 'border-line bg-surface-container-lowest text-on-surface hover:border-outline-variant hover:bg-primary-fixed hover:text-primary-container'
            }`}
          >
            {item}
          </button>
        ),
      )}
      <button
        type="button"
        onClick={() => onChange(page + 1)}
        disabled={page >= totalPages}
        aria-label="Next page"
        className={`${baseButton} gap-1 border-line bg-surface-container-lowest text-on-surface hover:border-outline-variant hover:bg-surface-container-low hover:text-primary-container`}
      >
        Next
        <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
          chevron_right
        </span>
      </button>
    </nav>
  )
}

function LockedTilesOverlay() {
  return (
    <div className="locked-tiles-overlay">
      <Link
        to="/login"
        className="pointer-events-auto relative inline-flex max-w-full items-center gap-2.5 rounded-2xl border border-line bg-white/95 px-4 py-2.5 text-left text-[13px] font-medium leading-5 text-on-surface shadow-[0_14px_34px_-18px_rgba(23,37,84,0.4)] backdrop-blur-sm transition-colors hover:border-outline-variant hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
      >
        <span
          className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-primary-container"
          aria-hidden="true"
        >
          <span className="material-symbols-outlined text-[16px]">lock</span>
        </span>
        <span className="min-w-0">
          <span className="font-semibold text-primary-container">Sign in</span> to unlock all
          opportunities and mentorship.
        </span>
      </Link>
    </div>
  )
}

function EmptyState({ onClear }: { onClear: () => void }) {
  return (
    <div className="rounded-lg border border-line bg-surface-container-lowest px-6 py-12 text-center">
      <span
        className="material-symbols-outlined text-[36px] text-primary-container/60"
        aria-hidden="true"
      >
        search_off
      </span>
      <h3 className="mt-3 text-[20px] font-bold leading-[26px] tracking-[-0.02em] text-on-surface">
        No opportunities match your search
      </h3>
      <p className="mx-auto mt-1.5 max-w-[48ch] text-[13px] leading-6 text-on-surface-variant">
        Try a different keyword, broaden a filter, or clear everything to see all open
        opportunities.
      </p>
      <button
        type="button"
        onClick={onClear}
        className="mt-5 inline-flex h-10 items-center rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
      >
        Clear all filters
      </button>
    </div>
  )
}

function LoadingSections() {
  return (
    <div className="flex flex-col gap-10 sm:gap-12" aria-busy="true" aria-label="Loading opportunities">
      {[0, 1].map((section) => (
        <div key={section}>
          <div className="mb-5 flex items-center gap-2">
            <div className="h-6 w-40 animate-pulse rounded-md bg-surface-container-high motion-reduce:animate-none" />
            <div className="h-5 w-7 animate-pulse rounded-full bg-surface-container-high motion-reduce:animate-none" />
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4">
            {[0, 1, 2, 3].map((card) => (
              <div
                key={card}
                className="overflow-hidden rounded-2xl border border-line bg-surface-container-lowest"
              >
                <div className="aspect-square animate-pulse bg-surface-container-low motion-reduce:animate-none" />
                <div className="space-y-2.5 p-5 pt-10">
                  <div className="h-3 w-1/4 animate-pulse rounded bg-surface-container-high motion-reduce:animate-none" />
                  <div className="h-4 w-11/12 animate-pulse rounded bg-surface-container-high motion-reduce:animate-none" />
                  <div className="h-4 w-4/5 animate-pulse rounded bg-surface-container-high motion-reduce:animate-none" />
                  <div className="h-3 w-1/2 animate-pulse rounded bg-surface-container-high motion-reduce:animate-none" />
                </div>
              </div>
            ))}
          </div>
        </div>
      ))}
    </div>
  )
}

function DiscoveryFooter() {
  return (
    <footer className="bg-[#14161c] text-white">
      <div className="mx-auto max-w-[1200px] px-5 pb-8 pt-12 md:px-8">
        <Logo size="lg" withWordmark tone="light" />
        <p className="mt-4 max-w-[26ch] text-[18px] font-medium leading-[1.45] tracking-[-0.015em] text-white/85">
          Guided pathways to winning applications.
        </p>

        <div className="mt-10 grid grid-cols-1 gap-7 sm:grid-cols-3">
          <div className="min-w-0">
            <p className="text-[15px] font-bold text-white">Contact</p>
            <ul className="mt-3 space-y-2.5 text-[14px] font-medium leading-[1.5] text-white/80">
              <li>
                <a
                  href="mailto:eurekaglobalopps@gmail.com"
                  className="break-all transition-colors hover:text-white"
                >
                  eurekaglobalopps@gmail.com
                </a>
              </li>
            </ul>
          </div>

          <div className="min-w-0">
            <p className="text-[15px] font-bold text-white">Explore</p>
            <ul className="mt-3 space-y-2.5 text-[14px] font-medium leading-[1.5] text-white/80">
              <li>
                <Link to="/opportunities" className="transition-colors hover:text-white">
                  Opportunities
                </Link>
              </li>
              <li>
                <Link to="/#how-it-works" className="transition-colors hover:text-white">
                  How it works
                </Link>
              </li>
              <li>
                <Link to="/#faq" className="transition-colors hover:text-white">
                  FAQ
                </Link>
              </li>
            </ul>
          </div>

          <div className="min-w-0">
            <p className="text-[15px] font-bold text-white">Account</p>
            <ul className="mt-3 space-y-2.5 text-[14px] font-medium leading-[1.5] text-white/80">
              <li>
                <Link to="/login" className="transition-colors hover:text-white">
                  Sign in
                </Link>
              </li>
              <li>
                <Link to="/signup" className="transition-colors hover:text-white">
                  Join free
                </Link>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10">
          <p className="text-[12px] text-white/50">© 2026 Eureka. All rights reserved.</p>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] font-medium text-white/85">
            <a href="#privacy-policy" className="transition-colors hover:text-white">
              Privacy Policy
            </a>
            <span aria-hidden="true" className="text-white/35">
              ·
            </span>
            <a href="#terms-of-use" className="transition-colors hover:text-white">
              Terms of Use
            </a>
          </div>
        </div>
      </div>
    </footer>
  )
}

/* -------------------------------------------------------------------------- */
/* Filter panel & sort menu                                                   */
/* -------------------------------------------------------------------------- */

function FilterPanel({
  filters,
  panelRef,
  onToggleFacet,
  onSort,
  onClear,
  onClose,
  resultCount,
}: {
  filters: DiscoveryFilters
  panelRef: RefObject<HTMLDivElement | null>
  onToggleFacet: (key: FacetKey, value: string) => void
  onSort: (sort: SortId) => void
  onClear: () => void
  onClose: () => void
  resultCount: number
}) {
  const hasFacetOrSort =
    filters.categories.length +
      filters.funding.length +
      filters.audiences.length +
      filters.deadlines.length >
      0 || filters.sort !== 'default'

  return (
    <div
      id="discovery-filters"
      ref={panelRef}
      className="mt-4 w-full rounded-xl border border-line bg-surface-container-lowest p-5 text-left shadow-md sm:p-6"
    >
      <div className="grid grid-cols-1 gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-4">
        <fieldset>
          <legend className="mb-2 text-[12px] font-semibold text-on-surface">Category</legend>
          <div className="flex flex-col gap-0.5">
            {CATEGORY_OPTIONS.map((option) => (
              <CheckOption
                key={option.id}
                label={option.label}
                checked={filters.categories.includes(option.id)}
                onChange={() => onToggleFacet('categories', option.id)}
              />
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 text-[12px] font-semibold text-on-surface">Funding</legend>
          <div className="flex flex-col gap-0.5">
            {FUNDING_OPTIONS.map((option) => (
              <CheckOption
                key={option.id}
                label={option.label}
                checked={filters.funding.includes(option.id)}
                onChange={() => onToggleFacet('funding', option.id)}
              />
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 text-[12px] font-semibold text-on-surface">Who it’s for</legend>
          <div className="flex flex-col gap-0.5">
            {AUDIENCE_OPTIONS.map((option) => (
              <CheckOption
                key={option.id}
                label={option.label}
                checked={filters.audiences.includes(option.id)}
                onChange={() => onToggleFacet('audiences', option.id)}
              />
            ))}
          </div>
        </fieldset>

        <fieldset>
          <legend className="mb-2 text-[12px] font-semibold text-on-surface">Deadline</legend>
          <div className="flex flex-col gap-0.5">
            {DEADLINE_OPTIONS.map((option) => (
              <CheckOption
                key={option.id}
                label={option.label}
                checked={filters.deadlines.includes(option.id)}
                onChange={() => onToggleFacet('deadlines', option.id)}
              />
            ))}
          </div>
        </fieldset>
      </div>

      <div className="mt-6 border-t border-line pt-4">
        <p className="text-[12px] font-semibold text-on-surface">Sort by</p>
        <div className="mt-2 flex flex-wrap gap-1.5">
          {SORT_OPTIONS.map((option) => {
            const active = filters.sort === option.id
            return (
              <button
                key={option.id}
                type="button"
                aria-pressed={active}
                onClick={() => onSort(option.id)}
                className={`inline-flex h-8 items-center rounded-md border px-2.5 text-[12px] font-semibold transition-colors ${
                  active
                    ? 'border-primary-container/40 bg-primary-fixed text-primary-container'
                    : 'border-line bg-surface-container-lowest text-on-surface-variant hover:border-outline-variant hover:bg-surface-container-low hover:text-on-surface'
                }`}
              >
                {option.label}
              </button>
            )
          })}
        </div>
      </div>

      <div className="mt-5 flex flex-col-reverse items-stretch justify-between gap-3 border-t border-line pt-4 sm:flex-row sm:items-center">
        <button
          type="button"
          onClick={onClear}
          disabled={!hasFacetOrSort}
          className="inline-flex h-10 items-center justify-center text-[12px] font-semibold text-on-surface-variant underline-offset-4 transition-colors hover:text-on-surface hover:underline disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:no-underline"
        >
          Clear all
        </button>
        <button
          type="button"
          onClick={onClose}
          className="inline-flex h-10 items-center justify-center rounded-md bg-primary-container px-5 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        >
          Show {resultCount} {resultCount === 1 ? 'opportunity' : 'opportunities'}
        </button>
      </div>
    </div>
  )
}

/* -------------------------------------------------------------------------- */
/* Page                                                                       */
/* -------------------------------------------------------------------------- */

export default function PublicOpportunitiesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const location = useLocation()
  const filters = useMemo(() => parseDiscoveryParams(searchParams), [searchParams])

  /* Remember the current filtered/paginated directory URL for the detail Back button. */
  useEffect(() => {
    rememberDiscoveryUrl(`${location.pathname}${location.search}`)
  }, [location.pathname, location.search])

  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [queryInput, setQueryInput] = useState(filters.q)
  const [panelOpen, setPanelOpen] = useState(false)
  const [sortOpen, setSortOpen] = useState(false)
  const [now, setNow] = useState(() => new Date())
  const [authPrompt, setAuthPrompt] = useState<{
    variant: 'save' | 'apply'
    title?: string
    id?: string
    nextPath?: string
  } | null>(null)

  const contentRef = useRef<HTMLDivElement>(null)
  const panelRef = useRef<HTMLDivElement>(null)
  const categoriesBtnRef = useRef<HTMLButtonElement>(null)
  const sortWrapRef = useRef<HTMLDivElement>(null)

  /* Keep relative deadline windows fresh while the page stays open. */
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 60_000)
    return () => window.clearInterval(timer)
  }, [])

  /* Load published opportunities once (works signed out). */
  useEffect(() => {
    document.title = 'Discover opportunities — Eureka'
    let meta = document.querySelector('meta[name="description"]') as HTMLMetaElement | null
    if (!meta) {
      meta = document.createElement('meta')
      meta.name = 'description'
      document.head.appendChild(meta)
    }
    meta.content =
      'Search verified scholarships, fellowships, internships, grants, conferences and exchanges open to students and young leaders.'

    let alive = true
    getPublishedOpportunities()
      .then((rows) => {
        if (!alive) return
        setOpps(rows)
        trackEvent('discover_open', {
          entityType: 'page',
          entityId: 'public-opportunities',
          source: 'public_web',
          metadata: { count: rows.length },
        })
      })
      .catch(() => {
        if (alive) setOpps([])
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [])

  /* Keep the input in sync with back/forward navigation and URL deep links. */
  useEffect(() => {
    setQueryInput(filters.q)
  }, [filters.q])

  /* Debounced search-to-URL sync (clears an open collection so results replace it). */
  useEffect(() => {
    const trimmed = queryInput.trim()
    if (trimmed === filters.q) return
    const timer = window.setTimeout(() => {
      setSearchParams(
        (prev) => {
          const current = parseDiscoveryParams(prev)
          return buildDiscoveryParams({
            ...current,
            q: trimmed,
            collection: null,
            page: 1,
          })
        },
        { replace: true },
      )
    }, 220)
    return () => window.clearTimeout(timer)
  }, [queryInput, filters.q, setSearchParams])

  /* Debounced search analytics. */
  useEffect(() => {
    const q = filters.q.trim()
    if (q.length < 2) return
    const timer = window.setTimeout(() => {
      trackEvent('opportunity_search', {
        entityType: 'search',
        entityId: q.slice(0, 80).toLowerCase(),
        source: 'public_web',
        metadata: {
          categories: filters.categories.join(','),
          funding: filters.funding.join(','),
          audiences: filters.audiences.join(','),
          deadlines: filters.deadlines.join(','),
        },
      })
    }, 900)
    return () => window.clearTimeout(timer)
  }, [filters.q, filters.categories, filters.funding, filters.audiences, filters.deadlines])

  /* Close popovers on outside click / Escape. */
  useEffect(() => {
    if (!panelOpen && !sortOpen) return
    const onPointerDown = (event: PointerEvent) => {
      const target = event.target as Node | null
      if (!target) return
      if (panelOpen) {
        if (
          panelRef.current?.contains(target) ||
          categoriesBtnRef.current?.contains(target)
        ) {
          // keep open
        } else {
          setPanelOpen(false)
        }
      }
      if (sortOpen && !sortWrapRef.current?.contains(target)) {
        setSortOpen(false)
      }
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setPanelOpen(false)
      setSortOpen(false)
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [panelOpen, sortOpen])

  const updateFilters = (updater: (current: DiscoveryFilters) => DiscoveryFilters) => {
    setSearchParams((prev) => buildDiscoveryParams(updater(parseDiscoveryParams(prev))))
  }

  const toggleFacet = (key: FacetKey, value: string) => {
    updateFilters((current) => {
      const list = current[key] as string[]
      const next = toggleInList(list, value)
      return { ...current, [key]: next, collection: null, page: 1 } as DiscoveryFilters
    })
  }

  const toggleQuickCategory = (category: CategoryId) => {
    updateFilters((current) => ({
      ...current,
      categories: toggleInList(current.categories, category),
      collection: null,
      page: 1,
    }))
  }

  const setSort = (sort: SortId) => {
    updateFilters((current) => ({ ...current, sort, page: 1 }))
    setSortOpen(false)
  }

  const clearFacets = () => {
    updateFilters((current) => ({
      ...current,
      categories: [],
      funding: [],
      audiences: [],
      deadlines: [],
      sort: 'default',
      page: 1,
    }))
  }

  const clearAll = () => {
    setQueryInput('')
    setSearchParams(new URLSearchParams())
  }

  const scrollToResults = () => {
    window.requestAnimationFrame(() => {
      const node = contentRef.current
      if (!node) return
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      node.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
    })
  }

  const openCollection = (collection: CollectionId) => {
    updateFilters((current) => ({ ...current, collection, page: 1 }))
    scrollToResults()
  }

  const closeCollection = () => {
    updateFilters((current) => ({ ...current, collection: null, page: 1 }))
    scrollToResults()
  }

  const goToPage = (page: number) => {
    updateFilters((current) => ({ ...current, page: Math.max(1, page) }))
    scrollToResults()
  }

  const openSavePrompt = (opp: Opportunity) => {
    queuePendingSave(opp.id)
    setAuthPrompt({
      variant: 'save',
      title: opp.title,
      id: opp.id,
      // After auth the pending save is completed and the user lands on their
      // saved list, so they never have to search for the card again.
      nextPath: '/opportunities?filter=saved',
    })
  }

  const trackOpportunityOpen = (opp: Opportunity) => {
    trackEvent('opportunity_open', {
      entityType: 'opportunity',
      entityId: opp.id,
      source: 'public_web',
      metadata: { featured: Boolean(opp.featured) },
    })
  }

  /* Derived data */
  const activeCriteria = hasActiveCriteria(filters)
  const activeFacetCount =
    filters.categories.length +
    filters.funding.length +
    filters.audiences.length +
    filters.deadlines.length

  const results = useMemo(
    () => getCollectionResults(opps, { ...filters, collection: null }, now),
    [opps, filters, now],
  )

  const collections = useMemo(() => splitCollections(opps, now), [opps, now])
  const allOpen = useMemo(
    () => allOpportunities(opps, { sort: filters.sort }, now),
    [opps, filters.sort, now],
  )
  const allOpenCount = useMemo(() => countOpenOpportunities(opps, now), [opps, now])

  const collectionResults = useMemo(
    () => (filters.collection ? getCollectionResults(opps, filters, now) : []),
    [opps, filters, now],
  )

  const placeholder = useRotatingPlaceholder(queryInput.length === 0)
  const viewMode = filters.collection ? 'collection' : activeCriteria ? 'results' : 'default'

  const chips: { key: string; label: string; onRemove: () => void }[] = [
    ...filters.categories.map((id) => ({
      key: `category-${id}`,
      label: labelFor(CATEGORY_OPTIONS, id),
      onRemove: () => toggleQuickCategory(id),
    })),
    ...filters.funding.map((id) => ({
      key: `funding-${id}`,
      label: labelFor(FUNDING_OPTIONS, id),
      onRemove: () =>
        updateFilters((current) => ({
          ...current,
          funding: toggleInList(current.funding, id as FundingId),
          collection: null,
          page: 1,
        })),
    })),
    ...filters.audiences.map((id) => ({
      key: `audience-${id}`,
      label: labelFor(AUDIENCE_OPTIONS, id),
      onRemove: () =>
        updateFilters((current) => ({
          ...current,
          audiences: toggleInList(current.audiences, id as AudienceId),
          collection: null,
          page: 1,
        })),
    })),
    ...filters.deadlines.map((id) => ({
      key: `deadline-${id}`,
      label: labelFor(DEADLINE_OPTIONS, id),
      onRemove: () =>
        updateFilters((current) => ({
          ...current,
          deadlines: toggleInList(current.deadlines, id as DeadlineId),
          collection: null,
          page: 1,
        })),
    })),
    ...(filters.sort !== 'default'
      ? [
          {
            key: 'sort',
            label: `Sort: ${labelFor(SORT_OPTIONS, filters.sort)}`,
            onRemove: () => setSort('default'),
          },
        ]
      : []),
  ]

  const showChips = chips.length > 0

  const quickCategories = QUICK_CATEGORY_IDS.map((id) => ({
    id,
    label: labelFor(CATEGORY_OPTIONS, id),
  }))
  const currentSortLabel = labelFor(SORT_OPTIONS, filters.sort)

  /* Pagination-derived slices */
  const allPageData = paginate(allOpen, filters.page)
  const resultsPageData = paginate(results, filters.page)
  const collectionPageData = paginate(collectionResults, filters.page)

  const lockAllTiles =
    allOpenCount > MAX_ALL_OPPORTUNITIES && allPageData.page === allPageData.totalPages
  const lockCollectionTiles =
    collectionPageData.total >= MAX_ALL_OPPORTUNITIES &&
    collectionPageData.page === collectionPageData.totalPages
  const collectionDisplayCount =
    filters.collection === 'all' && !hasActiveCriteria(filters)
      ? allOpenCount
      : collectionResults.length

  const renderGrid = (
    items: Opportunity[],
    columnsClass = 'lg:grid-cols-4',
    trimFourthAtMd = false,
    locked = false,
  ) => {
    const grid = (
      <div className={`grid grid-cols-1 gap-4 sm:grid-cols-2 md:grid-cols-3 ${columnsClass}`}>
        {items.map((opp, index) =>
          trimFourthAtMd && index === 3 ? (
            <div key={opp.id} className="h-full md:hidden lg:block">
              <OpportunityCard
                opp={opp}
                onSave={openSavePrompt}
                onOpen={trackOpportunityOpen}
              />
            </div>
          ) : (
            <OpportunityCard
              key={opp.id}
              opp={opp}
              onSave={openSavePrompt}
              onOpen={trackOpportunityOpen}
            />
          ),
        )}
      </div>
    )
    if (!locked) return grid
    return (
      <div className="relative">
        {grid}
        <LockedTilesOverlay />
      </div>
    )
  }

  return (
    <div className="min-h-dvh bg-surface font-sans text-on-surface antialiased">
      <PublicHeader />

      {/* Hero & search */}
      <section className="border-b border-line bg-surface-container-lowest">
        <div className="mx-auto max-w-[1120px] px-4 py-10 md:px-8 md:py-12">
          <div className="mx-auto max-w-[820px] text-center">
            <h1 className="text-balance text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface sm:text-[32px] sm:leading-10">
              Discover what’s{' '}
              <span className="inline-block bg-gradient-to-r from-[#0061EF] via-[#2F80FF] to-[#5FA8FF] bg-clip-text pb-1 text-transparent">
                possible
              </span>{' '}
              with Eureka
            </h1>
            <p className="mx-auto mt-2 max-w-[56ch] text-pretty text-[13px] leading-6 text-on-surface-variant">
              Search verified scholarships, fellowships, grants and more for students and
              young leaders.
            </p>

            {/* Search bar with rotating suggestions */}
            <div className="relative mx-auto mt-6 max-w-[680px] text-left">
              <span
                className="pointer-events-none absolute inset-y-0 left-3.5 z-10 flex items-center text-on-surface-variant"
                aria-hidden="true"
              >
                <span className="material-symbols-outlined text-[20px]">search</span>
              </span>
              <input
                type="search"
                value={queryInput}
                onChange={(event) => setQueryInput(event.target.value)}
                aria-label="Search opportunities"
                autoComplete="off"
                spellCheck={false}
                placeholder=""
                className="h-12 w-full rounded-md border border-line bg-surface-container-lowest pl-10 pr-11 text-[14px] text-on-surface outline-none transition-colors placeholder:text-transparent focus:border-primary-container focus:ring-2 focus:ring-primary-fixed [&::-webkit-search-cancel-button]:hidden"
              />
              {queryInput.length === 0 && (
                <span
                  aria-hidden="true"
                  className="pointer-events-none absolute inset-y-0 left-10 right-10 flex items-center overflow-hidden"
                >
                  <span
                    key={placeholder}
                    className="eureka-placeholder-in truncate text-[14px] text-on-surface-variant/60"
                  >
                    {placeholder}
                  </span>
                </span>
              )}
              {queryInput.length > 0 && (
                <button
                  type="button"
                  onClick={() => {
                    setQueryInput('')
                    setSearchParams(
                      (prev) => {
                        const current = parseDiscoveryParams(prev)
                        return buildDiscoveryParams({
                          ...current,
                          q: '',
                          collection: null,
                          page: 1,
                        })
                      },
                      { replace: true },
                    )
                  }}
                  aria-label="Clear search"
                  className="absolute inset-y-0 right-2 z-10 my-auto flex h-8 w-8 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
                >
                  <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                    close
                  </span>
                </button>
              )}
            </div>

            {/* Categories + quick filters + sort */}
            <div className="relative z-20 mt-4 flex flex-wrap items-center justify-center gap-1.5">
              <button
                ref={categoriesBtnRef}
                type="button"
                onClick={() => {
                  setPanelOpen((open) => !open)
                  setSortOpen(false)
                }}
                aria-expanded={panelOpen}
                aria-controls="discovery-filters"
                className={`order-1 inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-[12px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
                  panelOpen || activeFacetCount > 0
                    ? 'border-primary-container/40 bg-primary-fixed text-primary-container'
                    : 'border-line bg-surface-container-lowest text-on-surface hover:bg-surface-container-low'
                }`}
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  tune
                </span>
                Categories
                {activeFacetCount > 0 && (
                  <span className="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-primary-container px-1 text-[10px] font-semibold tabular-nums text-white">
                    {activeFacetCount}
                  </span>
                )}
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  {panelOpen ? 'expand_less' : 'expand_more'}
                </span>
              </button>

              <div className="no-scrollbar order-3 flex w-full items-center justify-start gap-1 overflow-x-auto sm:order-2 sm:w-auto sm:flex-wrap sm:justify-center sm:overflow-visible">
                {quickCategories.map((option) => {
                  const active = filters.categories.includes(option.id)
                  return (
                    <button
                      key={option.id}
                      type="button"
                      aria-pressed={active}
                      onClick={() => toggleQuickCategory(option.id)}
                      className={`inline-flex h-8 shrink-0 items-center rounded-md px-2.5 text-[12px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
                        active
                          ? 'bg-primary-fixed text-primary-container'
                          : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
                      }`}
                    >
                      {option.label}
                    </button>
                  )
                })}
              </div>

              <div ref={sortWrapRef} className="relative order-2 sm:order-3">
                <button
                  type="button"
                  onClick={() => {
                    setSortOpen((open) => !open)
                    setPanelOpen(false)
                  }}
                  aria-expanded={sortOpen}
                  aria-haspopup="menu"
                  aria-label={`Sort opportunities, currently ${currentSortLabel}`}
                  className={`inline-flex h-8 items-center gap-1.5 rounded-md border px-2.5 text-[12px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
                    sortOpen || filters.sort !== 'default'
                      ? 'border-primary-container/40 bg-primary-fixed text-primary-container'
                      : 'border-line bg-surface-container-lowest text-on-surface hover:bg-surface-container-low'
                  }`}
                >
                  <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                    swap_vert
                  </span>
                  <span className="hidden sm:inline">{currentSortLabel}</span>
                </button>
                {sortOpen && (
                  <div
                    role="menu"
                    aria-label="Sort opportunities"
                    className="absolute right-0 top-full z-40 mt-2 w-56 rounded-xl border border-line bg-surface-container-lowest p-1.5 text-left shadow-md"
                  >
                    <p className="px-2.5 pb-1.5 pt-1 text-[11px] font-medium text-on-surface-variant">
                      Sort by
                    </p>
                    {SORT_OPTIONS.map((option) => {
                      const active = filters.sort === option.id
                      return (
                        <button
                          key={option.id}
                          type="button"
                          role="menuitemradio"
                          aria-checked={active}
                          onClick={() => setSort(option.id)}
                          className={`flex h-9 w-full items-center justify-between rounded-md px-2.5 text-[12px] transition-colors ${
                            active
                              ? 'bg-primary-fixed font-semibold text-primary-container'
                              : 'text-on-surface hover:bg-surface-container-low'
                          }`}
                        >
                          {option.label}
                          {active && (
                            <span
                              className="material-symbols-outlined text-[16px]"
                              aria-hidden="true"
                            >
                              check
                            </span>
                          )}
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            </div>

            {/* Removable active filters */}
            {showChips && (
              <div className="mt-3 flex flex-wrap items-center justify-center gap-1.5">
                {chips.map((chip) => (
                  <FilterChip key={chip.key} label={chip.label} onRemove={chip.onRemove} />
                ))}
                <button
                  type="button"
                  onClick={clearAll}
                  className="inline-flex h-8 items-center px-2 text-[12px] font-semibold text-primary-container underline-offset-4 hover:underline"
                >
                  Clear all
                </button>
              </div>
            )}

            {panelOpen && (
              <FilterPanel
                filters={filters}
                panelRef={panelRef}
                onToggleFacet={toggleFacet}
                onSort={setSort}
                onClear={clearFacets}
                onClose={() => setPanelOpen(false)}
                resultCount={results.length}
              />
            )}
          </div>
        </div>
      </section>

      {/* Results area */}
      <main className="bg-surface pb-16 sm:pb-20">
        <div className="mx-auto max-w-[1120px] px-4 py-8 md:px-8 md:py-10">
          <div ref={contentRef} className="scroll-mt-24">
            {loading ? (
              <LoadingSections />
            ) : viewMode === 'results' ? (
              <section aria-label="Matching opportunities">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
                  <div>
                    <div className="flex items-center gap-2">
                      <h2 className="text-[20px] font-bold leading-[26px] tracking-[-0.02em] text-on-surface">
                        Matching opportunities
                      </h2>
                      <CountBadge count={results.length} />
                    </div>
                    <p className="mt-1.5 text-[13px] leading-5 text-on-surface-variant">
                      Showing {results.length === 0 ? 0 : (resultsPageData.page - 1) * 20 + 1}–
                      {resultsPageData.page * 20 > results.length
                        ? results.length
                        : resultsPageData.page * 20}{' '}
                      of {results.length}{' '}
                      {results.length === 1 ? 'open opportunity' : 'open opportunities'}
                      {filters.q.trim() ? ` for “${filters.q.trim()}”` : ''}
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={clearAll}
                    className="inline-flex h-8 items-center gap-1.5 self-start rounded-md border border-line bg-surface-container-lowest px-3 text-[12px] font-semibold text-on-surface transition-colors hover:border-outline-variant hover:bg-surface-container-low sm:self-auto"
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                      restart_alt
                    </span>
                    Clear all filters
                  </button>
                </div>

                <div className="mt-5">
                  {results.length === 0 ? (
                    <EmptyState onClear={clearAll} />
                  ) : (
                    <>
                      {renderGrid(resultsPageData.items)}
                      <Pagination
                        page={resultsPageData.page}
                        totalPages={resultsPageData.totalPages}
                        onChange={goToPage}
                      />
                    </>
                  )}
                </div>
              </section>
            ) : viewMode === 'collection' && filters.collection ? (
              <section aria-label={COLLECTION_LABELS[filters.collection]}>
                <button
                  type="button"
                  onClick={closeCollection}
                  className="inline-flex items-center gap-1.5 text-[12px] font-semibold text-primary-container underline-offset-4 hover:underline"
                >
                  <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                    arrow_back
                  </span>
                  Back to discover
                </button>
                <div className="mt-2 flex items-center gap-2">
                  <h2 className="text-balance text-[20px] font-bold leading-[26px] tracking-[-0.02em] text-on-surface">
                    {COLLECTION_LABELS[filters.collection]}
                  </h2>
                  <CountBadge count={collectionDisplayCount} />
                </div>
                <p className="mt-1.5 text-[13px] leading-5 text-on-surface-variant">
                  {collectionDisplayCount === 1
                    ? '1 open opportunity'
                    : `${collectionDisplayCount} open opportunities`}
                  {collectionPageData.totalPages > 1
                    ? ` · Page ${collectionPageData.page} of ${collectionPageData.totalPages}`
                    : ''}
                </p>

                <div className="mt-5">
                  {collectionResults.length === 0 ? (
                    <EmptyState onClear={clearAll} />
                  ) : (
                    <>
                      {renderGrid(
                        collectionPageData.items,
                        'lg:grid-cols-4',
                        false,
                        lockCollectionTiles,
                      )}
                      <Pagination
                        page={collectionPageData.page}
                        totalPages={collectionPageData.totalPages}
                        onChange={goToPage}
                      />
                    </>
                  )}
                </div>
              </section>
            ) : (
              <div className="flex flex-col gap-10 sm:gap-12">
                {collections.featured.length > 0 && (
                  <section aria-label="Featured opportunities">
                    <SectionHeading
                      title="Featured opportunities"
                      count={collections.featured.length}
                      onShowAll={() => openCollection('featured')}
                    />
                    {collections.featured.length >= 4 ? (
                      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        <OpportunityCard
                          opp={collections.featured[0]}
                          variant="featured-large"
                          onSave={openSavePrompt}
                          onOpen={trackOpportunityOpen}
                        />
                        <div className="flex flex-col gap-4">
                          {collections.featured.slice(1, 4).map((opp) => (
                            <OpportunityCard
                              key={opp.id}
                              opp={opp}
                              variant="featured-compact"
                              onSave={openSavePrompt}
                              onOpen={trackOpportunityOpen}
                            />
                          ))}
                        </div>
                      </div>
                    ) : (
                      renderGrid(collections.featured.slice(0, 4), 'lg:grid-cols-4', true)
                    )}
                  </section>
                )}

                {collections.closingSoon.length > 0 && (
                  <section aria-label="Closing soon">
                    <SectionHeading
                      title="Closing soon"
                      count={collections.closingSoon.length}
                      onShowAll={() => openCollection('closing')}
                    />
                    {renderGrid(collections.closingSoon.slice(0, 4), 'lg:grid-cols-4', true)}
                  </section>
                )}

                {collections.recentlyAdded.length > 0 && (
                  <section aria-label="Recently added">
                    <SectionHeading
                      title="Recently added"
                      count={collections.recentlyAdded.length}
                      onShowAll={() => openCollection('recent')}
                    />
                    {renderGrid(collections.recentlyAdded.slice(0, 4), 'lg:grid-cols-4', true)}
                  </section>
                )}

                <section aria-label="All opportunities">
                  <SectionHeading
                    title="All opportunities"
                    count={allOpenCount}
                    onShowAll={() => openCollection('all')}
                  />
                  {allOpen.length === 0 ? (
                    <div className="rounded-lg border border-line bg-surface-container-lowest px-6 py-12 text-center">
                      <h3 className="text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface">
                        The next batch is on its way
                      </h3>
                      <p className="mx-auto mt-1.5 max-w-[48ch] text-[13px] leading-6 text-on-surface-variant">
                        New opportunities are checked and added regularly. Create a free
                        account and we’ll keep your profile ready for them.
                      </p>
                      <Link
                        to="/signup"
                        className="mt-5 inline-flex h-10 items-center rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white hover:opacity-95"
                      >
                        Create free account
                      </Link>
                    </div>
                  ) : (
                    <>
                      {renderGrid(allPageData.items, 'lg:grid-cols-4', false, lockAllTiles)}
                      <Pagination
                        page={allPageData.page}
                        totalPages={allPageData.totalPages}
                        onChange={goToPage}
                      />
                    </>
                  )}
                </section>
              </div>
            )}
          </div>
        </div>
      </main>

      <DiscoveryFooter />

      <AuthPromptModal
        open={authPrompt !== null}
        onClose={() => {
          clearPendingSave()
          setAuthPrompt(null)
        }}
        variant={authPrompt?.variant ?? 'save'}
        opportunityTitle={authPrompt?.title}
        opportunityId={authPrompt?.id}
        nextPath={authPrompt?.nextPath}
      />
    </div>
  )
}
