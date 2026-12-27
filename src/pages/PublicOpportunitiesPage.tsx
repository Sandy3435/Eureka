import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import PublicHeader from '../components/PublicHeader'
import { getPublishedOpportunities } from '../lib/store'
import type { Opportunity } from '../data/mockData'
import { shortDeadline } from '../lib/format'
import { trackEvent } from '../lib/analytics'

function searchable(opp: Opportunity): string {
  const e = opp.eligibility ?? {}
  return [
    opp.title,
    opp.summary,
    opp.category ?? '',
    opp.organizer ?? '',
    opp.award,
    opp.tags.join(' '),
    ...(e.countries ?? []),
    ...(e.nationalities ?? []),
    ...(e.educationLevels ?? []),
    ...(e.majors ?? []),
    ...(e.interests ?? []),
  ]
    .join(' ')
    .toLowerCase()
}

function publicLevels(opp: Opportunity): string {
  return (opp.eligibility?.educationLevels ?? []).join(' · ')
}

function publicCountries(opp: Opportunity): string {
  const e = opp.eligibility ?? {}
  return (e.countries?.length ? e.countries : e.nationalities ?? []).join(' · ')
}

export default function PublicOpportunitiesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const query = searchParams.get('q') ?? ''
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [category, setCategory] = useState('All')
  const [fundedOnly, setFundedOnly] = useState(false)

  useEffect(() => {
    document.title = 'Discover opportunities — Eureka'
    getPublishedOpportunities()
      .then((rows) => {
        setOpps(rows)
        trackEvent('discover_open', {
          entityType: 'page',
          entityId: 'public-opportunities',
          source: 'public_web',
          metadata: { count: rows.length },
        })
      })
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    const q = query.trim()
    if (q.length < 2) return
    const timer = window.setTimeout(() => {
      trackEvent('opportunity_search', {
        entityType: 'search',
        entityId: q.slice(0, 80).toLowerCase(),
        source: 'public_web',
        metadata: { category, funded_only: fundedOnly },
      })
    }, 900)
    return () => window.clearTimeout(timer)
  }, [query, category, fundedOnly])

  const updateQuery = (value: string) => {
    setSearchParams(value.trim() ? { q: value } : {}, { replace: true })
  }

  const categories = useMemo(() => {
    const set = new Set<string>()
    for (const o of opps) {
      if (o.category) set.add(o.category)
    }
    return ['All', ...Array.from(set).sort()]
  }, [opps])

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return opps
      .filter((o) => category === 'All' || o.category === category)
      .filter((o) => !fundedOnly || Boolean(o.fullRide))
      .filter((o) => !q || searchable(o).includes(q))
      .sort((a, b) => {
        const aDays = a.daysLeft > 0 ? a.daysLeft : Number.MAX_SAFE_INTEGER
        const bDays = b.daysLeft > 0 ? b.daysLeft : Number.MAX_SAFE_INTEGER
        return aDays - bDays
      })
  }, [opps, query, category, fundedOnly])

  return (
    <div className="min-h-dvh bg-white text-on-surface">
      <PublicHeader />
      <main className="mx-auto w-full max-w-[1120px] px-4 pb-20 pt-10 md:px-8 md:pt-14">
        <div className="max-w-[720px]">
          <p className="text-[12px] font-semibold uppercase tracking-[0.14em] text-primary-container">
            Public opportunity catalogue
          </p>
          <h1 className="mt-3 text-[34px] font-bold leading-[1.12] tracking-[-0.035em] text-on-surface sm:text-[42px]">
            Find funding and programmes built for African students.
          </h1>
          <p className="mt-4 max-w-[60ch] text-[14px] leading-7 text-on-surface-variant">
            Browse verified, currently open scholarships, fellowships, grants, conferences and
            competitions. Create a free account to check your eligibility, save opportunities and
            apply with guidance.
          </p>
        </div>

        <div className="mt-8 flex flex-col gap-3">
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
              aria-label="Search opportunities"
              className="h-11 w-full rounded-md border border-line bg-white pl-10 pr-4 text-[13px] text-on-surface placeholder:text-on-surface-variant/60 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
            />
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {categories.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setCategory(c)}
                className={`rounded-md px-2.5 py-1.5 text-[12px] font-semibold transition-colors ${
                  category === c
                    ? 'bg-primary-fixed text-on-primary-fixed-variant'
                    : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
                }`}
              >
                {c}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setFundedOnly((v) => !v)}
              aria-pressed={fundedOnly}
              className={`ml-auto rounded-md px-2.5 py-1.5 text-[12px] font-semibold transition-colors ${
                fundedOnly
                  ? 'bg-secondary-container text-on-secondary-container'
                  : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
              }`}
            >
              Fully funded only
            </button>
          </div>
        </div>

        <div className="mt-8 flex flex-wrap items-center justify-between gap-2 border-b border-line pb-3">
          <p className="text-[12px] text-on-surface-variant">
            <span className="font-semibold text-on-surface tabular-nums">{visible.length}</span>{' '}
            {visible.length === 1 ? 'open opportunity' : 'open opportunities'}
          </p>
          <p className="text-[11px] text-on-surface-variant">
            Deadlines are checked against the official page.{' '}
            <Link to="/signup" className="font-semibold text-primary-container hover:text-primary">
              Join free to check eligibility
            </Link>
          </p>
        </div>

        {loading ? (
          <div className="flex h-40 items-center justify-center">
            <span className="material-symbols-outlined animate-spin text-[28px] text-primary-container" aria-label="Loading">
              progress_activity
            </span>
          </div>
        ) : visible.length === 0 ? (
          <div className="mt-8 rounded-lg border border-line bg-surface-container-lowest p-8 text-center">
            <p className="text-[15px] font-semibold text-on-surface">No open opportunities match these filters</p>
            <p className="mx-auto mt-1 max-w-[48ch] text-[13px] leading-6 text-on-surface-variant">
              Try a broader search or clear the filters. New opportunities are checked automatically.
            </p>
            <button
              type="button"
              onClick={() => {
                setCategory('All')
                setFundedOnly(false)
                updateQuery('')
              }}
              className="mt-3 text-[12px] font-semibold text-primary-container hover:text-primary"
            >
              Reset filters
            </button>
          </div>
        ) : (
          <div className="mt-6 grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            {visible.map((opp) => {
              const levels = publicLevels(opp)
              const countries = publicCountries(opp)
              return (
                <article
                  key={opp.id}
                  className="group flex flex-col rounded-lg border border-line bg-white p-5 transition-colors hover:border-outline-variant"
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="rounded-full bg-surface-container-low px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-on-surface-variant">
                      {opp.category ?? 'Opportunity'}
                    </span>
                    {opp.fullRide && (
                      <span className="rounded-full bg-secondary-container px-2 py-0.5 text-[10px] font-semibold text-on-secondary-container">
                        Fully funded
                      </span>
                    )}
                    {opp.verifiedAt && (
                      <span className="inline-flex items-center gap-0.5 rounded-full bg-primary-fixed px-2 py-0.5 text-[10px] font-semibold text-on-primary-fixed-variant">
                        <span className="material-symbols-outlined text-[11px]" aria-hidden="true">verified</span>
                        Verified
                      </span>
                    )}
                  </div>
                  <Link to={`/opportunities/${opp.id}`} className="mt-3 block">
                    <h2 className="text-[17px] font-bold leading-6 tracking-[-0.02em] text-on-surface group-hover:text-primary">
                      {opp.title}
                    </h2>
                  </Link>
                  {(opp.organizer || countries) && (
                    <p className="mt-1 text-[11px] text-on-surface-variant">
                      {[opp.organizer, countries].filter(Boolean).join(' · ')}
                    </p>
                  )}
                  <p className="mt-3 line-clamp-3 text-[12px] leading-5 text-on-surface-variant">
                    {opp.summary}
                  </p>
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {levels && (
                      <span className="rounded-md border border-line px-1.5 py-0.5 text-[10px] text-on-surface-variant">
                        {levels}
                      </span>
                    )}
                  </div>
                  <div className="mt-auto flex items-end justify-between gap-3 border-t border-line pt-4">
                    <div>
                      <p className="text-[10px] uppercase tracking-wide text-on-surface-variant">Deadline</p>
                      <p className="mt-0.5 text-[12px] font-semibold text-on-surface">
                        {shortDeadline(opp.deadline) || 'Check official page'}
                        {opp.daysLeft > 0 && shortDeadline(opp.deadline) !== 'Rolling' && (
                          <span className="ml-1 font-normal text-on-surface-variant">· {opp.daysLeft}d left</span>
                        )}
                      </p>
                    </div>
                    <Link
                      to={`/opportunities/${opp.id}`}
                      onClick={() =>
                        trackEvent('opportunity_open', {
                          entityType: 'opportunity',
                          entityId: opp.id,
                          source: 'public_web',
                        })
                      }
                      className="flex items-center gap-1 text-[12px] font-semibold text-primary-container hover:text-primary"
                    >
                      View
                      <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
                    </Link>
                  </div>
                </article>
              )
            })}
          </div>
        )}

        <section className="mt-14 flex flex-col items-start justify-between gap-4 rounded-lg bg-[#1b2a6b] p-7 text-white sm:flex-row sm:items-center sm:p-9">
          <div>
            <h2 className="text-[22px] font-bold tracking-[-0.02em]">Know before you apply.</h2>
            <p className="mt-1.5 max-w-[58ch] text-[13px] leading-6 text-white/75">
              Create a free account to check eligibility against your profile, save opportunities,
              get deadline reminders and build an application plan.
            </p>
          </div>
          <Link
            to="/signup"
            onClick={() =>
              trackEvent('signup_cta_click', { entityType: 'page', entityId: 'public_footer', source: 'public_web' })
            }
            className="flex h-10 shrink-0 items-center gap-1.5 rounded-md bg-white px-4 text-[13px] font-semibold text-[#1b2a6b] transition-colors hover:bg-[#eef2ff]"
          >
            Create free account
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
          </Link>
        </section>
      </main>
    </div>
  )
}
