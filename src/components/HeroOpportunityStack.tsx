import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import EurekaMark from './EurekaMark'
import type { Opportunity } from '../data/mockData'
import {
  type CategoryId,
  categoryPillLabel,
  daysLeft,
  effectiveCategory,
  getOpenOpportunities,
  locationLabel,
} from '../lib/discovery'
import { fundingLabel } from '../lib/opportunityDetail'
import {
  getCataloguePreview,
  getPublishedOpportunities,
  peekPublishedOpportunities,
} from '../lib/store'
import { withNext } from '../lib/navigation'

type HeroOpportunity = {
  id: string
  category: string
  shortTitle: string
  title: string
  value: string
  reminder: string
  sprint: string
  href: string
  ctaHref: string
}

const SPRINT_BY_CATEGORY: Record<string, string> = {
  Scholarship: 'Essay & Story Lab',
  Fellowship: 'Leadership Essay Lab',
  Competition: 'Pitch & Story Lab',
  Conference: 'Policy Paper Lab',
  Grant: 'Proposal Writing Lab',
  Internship: 'CV & Interview Lab',
  Award: 'Impact Essay Lab',
  Workshop: 'Application Strategy Lab',
  Exchange: 'Statement of Purpose Lab',
  Volunteer: 'Impact Statement Lab',
}

const ROTATE_INTERVAL_MS = 4800
const REFRESH_NOW_INTERVAL_MS = 15 * 60 * 1000
const MAX_HERO_CARDS = 3

/** Strip leading funding/value prefixes so titles stay compact inside peeking cards. */
function makeShortTitle(title: string): string {
  const cleaned = title
    .replace(/^(fully funded|partially funded|paid|unpaid)\s+/i, '')
    .replace(/^[\d,.+–-]+\s*(usd|eur|gbp|cad|aud|chf|\$|€|£)\s+/i, '')
    .replace(/^(\$|€|£)[\d,.+–-]+[km]?\s+/i, '')
    .replace(/\b20\d{2}\b/g, '')
    .replace(/\s+/g, ' ')
    .trim()
  const words = (cleaned || title).split(/\s+/).filter(Boolean)
  let out = ''
  for (const word of words) {
    const next = out ? `${out} ${word}` : word
    if (out && next.length > 15) break
    out = next
    if (words.indexOf(word) >= 1 && out.length >= 10) break
  }
  return out || words[0] || title
}

function reminderLabel(deadlineDate?: string | null, now: Date = new Date()): string {
  const remaining = daysLeft(deadlineDate, now)
  if (remaining === null) return 'Open now'
  if (remaining <= 0) return 'Closes today'
  if (remaining === 1) return '1 day left'
  return `${remaining} days left`
}

function valueSummary(opp: Opportunity): string {
  const award = (opp.award ?? '').trim()
  if (award && award.length <= 42) return award
  const funding = fundingLabel(opp)
  if (funding === 'Fully funded' || funding === 'Partially funded') return funding
  const location = locationLabel(opp)
  if (location && location !== 'Location not listed') return location
  return 'Open for applications'
}

function toHeroCard(opp: Opportunity, now: Date): HeroOpportunity {
  const catId = effectiveCategory(opp) ?? ''
  const href = `/opportunities/${opp.id}`
  return {
    id: opp.id,
    category: categoryPillLabel(opp),
    shortTitle: makeShortTitle(opp.title),
    title: opp.title,
    value: valueSummary(opp),
    reminder: reminderLabel(opp.deadlineDate, now),
    sprint: SPRINT_BY_CATEGORY[catId] ?? 'Application Writing Lab',
    href,
    ctaHref: withNext('/signup', href),
  }
}

const PREFERRED_CATEGORIES: CategoryId[] = ['Award', 'Internship', 'Fellowship']
const TARGET_DAY_HORIZONS = [0, 3, 8] as const

const DAY_PERMUTATIONS: number[][] = [
  [0, 1, 2],
  [0, 2, 1],
  [1, 0, 2],
  [1, 2, 0],
  [2, 0, 1],
  [2, 1, 0],
]

function candidateCost(opp: Opportunity, targetDays: number, now: Date): number {
  const remaining = daysLeft(opp.deadlineDate, now)
  if (remaining === null || remaining < 0) return 1000
  const dist = Math.abs(remaining - targetDays)
  const titlePenalty = opp.title.length <= 64 ? 0 : 0.4
  return dist + titlePenalty
}

function bestMatchForTarget(
  pool: Opportunity[],
  targetDays: number,
  now: Date,
  excludedIds: Set<string>,
  usedDays: Set<number>,
): Opportunity | null {
  let best: Opportunity | null = null
  let bestScore = Number.POSITIVE_INFINITY
  for (const opp of pool) {
    if (excludedIds.has(opp.id)) continue
    const remaining = daysLeft(opp.deadlineDate, now)
    const duplicateDayPenalty = remaining !== null && usedDays.has(remaining) ? 25 : 0
    const score = candidateCost(opp, targetDays, now) + duplicateDayPenalty
    if (score < bestScore) {
      bestScore = score
      best = opp
    }
  }
  return best
}

/**
 * Pick 3 live, non-expired opportunities prioritizing Award, Internship, and
 * Fellowship across varied real deadline horizons (~today, ~3 days, ~8 days).
 * When an opportunity expires, the next best live match automatically replaces it.
 */
function pickHeroOpportunities(list: Opportunity[], now: Date): HeroOpportunity[] {
  const open = getOpenOpportunities(list, now)
  if (open.length === 0) return []

  const byCategory = PREFERRED_CATEGORIES.map((category) =>
    open.filter((opp) => effectiveCategory(opp) === category),
  )

  // Try all 6 assignments of the 3 target day horizons (0, 3, 8) to the 3
  // preferred categories so whichever category is closest to closing today
  // takes the 0d slot, ~3d takes the 3d slot, and ~8d takes the 8d slot.
  let bestAssignment: Opportunity[] = []
  let bestTotalScore = Number.POSITIVE_INFINITY

  for (const perm of DAY_PERMUTATIONS) {
    const picked: Opportunity[] = []
    const usedIds = new Set<string>()
    const usedDays = new Set<number>()
    let totalScore = 0

    for (let i = 0; i < PREFERRED_CATEGORIES.length; i += 1) {
      const target = TARGET_DAY_HORIZONS[perm[i]]
      const match = bestMatchForTarget(byCategory[i], target, now, usedIds, usedDays)
      if (!match) continue
      const remaining = daysLeft(match.deadlineDate, now)
      const duplicatePenalty = remaining !== null && usedDays.has(remaining) ? 25 : 0
      totalScore += candidateCost(match, target, now) + duplicatePenalty
      picked.push(match)
      usedIds.add(match.id)
      if (remaining !== null) usedDays.add(remaining)
    }

    // Prefer assignments that fill more preferred categories, then lowest score.
    const combinedScore = totalScore - picked.length * 1000
    if (combinedScore < bestTotalScore) {
      bestTotalScore = combinedScore
      bestAssignment = picked
    }
  }

  // Fallback pass: if a preferred category currently has 0 open listings,
  // fill remaining slots with any other open opportunity closest to the
  // missing deadline horizon (avoiding duplicate day counts).
  const finalIds = new Set(bestAssignment.map((o) => o.id))
  const finalDays = new Set(
    bestAssignment
      .map((o) => daysLeft(o.deadlineDate, now))
      .filter((d): d is number => d !== null),
  )
  const missingTargets = TARGET_DAY_HORIZONS.filter((t) =>
    bestAssignment.every((o) => Math.abs((daysLeft(o.deadlineDate, now) ?? 999) - t) > 1),
  )

  for (const target of [...missingTargets, ...TARGET_DAY_HORIZONS]) {
    if (bestAssignment.length >= MAX_HERO_CARDS) break
    const match = bestMatchForTarget(open, target, now, finalIds, finalDays)
    if (!match) break
    bestAssignment.push(match)
    finalIds.add(match.id)
    const remaining = daysLeft(match.deadlineDate, now)
    if (remaining !== null) finalDays.add(remaining)
  }

  // Order the 3 cards chronologically by real deadline (today -> ~3d -> ~8d).
  finalOrderSort(bestAssignment, now)

  return bestAssignment.map((opp) => toHeroCard(opp, now))
}

function finalOrderSort(list: Opportunity[], now: Date): void {
  list.sort((a, b) => {
    const da = daysLeft(a.deadlineDate, now)
    const db = daysLeft(b.deadlineDate, now)
    if (da === null && db === null) return 0
    if (da === null) return 1
    if (db === null) return -1
    return da - db
  })
}

/**
 * Interactive fanned deck backed by live, non-expired opportunities from the
 * catalogue. Once an opportunity's deadline passes, the next live opportunity
 * automatically takes its slot.
 */
export default function HeroOpportunityStack() {
  const [rawOpps, setRawOpps] = useState<Opportunity[] | null>(() => peekPublishedOpportunities())
  const [nowTick, setNowTick] = useState(() => Date.now())
  const [activeIndex, setActiveIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  const [savedIds, setSavedIds] = useState<string[]>([])
  const [reducedMotion, setReducedMotion] = useState(false)

  useEffect(() => {
    let alive = true
    // Load preview immediately for fast paint, then widen to the full live
    // published catalogue so Award, Internship, and Fellowship horizons
    // (closing today, ~3 days, ~8 days) are always well populated.
    getCataloguePreview(60)
      .then((list) => {
        if (alive && list.length > 0) setRawOpps((prev) => prev && prev.length > list.length ? prev : list)
      })
      .catch(() => undefined)
    getPublishedOpportunities()
      .then((fullList) => {
        if (alive && fullList.length > 0) setRawOpps(fullList)
      })
      .catch(() => {
        if (alive) setRawOpps((prev) => prev ?? [])
      })
    return () => {
      alive = false
    }
  }, [])

  // Keep deadline filtering accurate if a visitor keeps the tab open past midnight.
  useEffect(() => {
    const tick = window.setInterval(() => setNowTick(Date.now()), REFRESH_NOW_INTERVAL_MS)
    return () => window.clearInterval(tick)
  }, [])

  const cards = useMemo(
    () => (rawOpps ? pickHeroOpportunities(rawOpps, new Date(nowTick)) : []),
    [rawOpps, nowTick],
  )

  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)')
    const sync = () => setReducedMotion(query.matches)
    sync()
    query.addEventListener('change', sync)
    return () => query.removeEventListener('change', sync)
  }, [])

  useEffect(() => {
    if (paused || reducedMotion || cards.length < 2) return
    const timer = window.setInterval(() => {
      setActiveIndex((current) => (current + 1) % cards.length)
    }, ROTATE_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [paused, reducedMotion, cards.length])

  const toggleSave = (id: string) => {
    setSavedIds((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    )
  }

  // Calm skeleton while initial live opportunities load (avoids flashing stale hardcoded items).
  if (cards.length === 0) {
    return (
      <div
        className="relative mx-auto w-full max-w-[350px] pt-20 sm:max-w-[460px] sm:pt-24 xl:ml-auto xl:mr-0 xl:max-w-[490px]"
        aria-busy="true"
        aria-label="Loading upcoming opportunities"
      >
        <div className="relative h-[306px] sm:h-[322px]">
          <div className="absolute left-1/2 top-0 h-[270px] w-[300px] -ml-[150px] translate-y-[26px] animate-pulse rounded-[22px] bg-[#0061EF]/90 p-5 shadow-[0_32px_68px_-22px_rgba(0,97,239,0.42)] sm:h-[284px] sm:w-[368px] sm:-ml-[184px] xl:w-[392px] xl:-ml-[196px]">
            <div className="h-3 w-20 rounded-full bg-white/25" />
            <div className="mt-4 h-6 w-4/5 rounded-md bg-white/30" />
            <div className="mt-2 h-6 w-3/5 rounded-md bg-white/20" />
            <div className="mt-3 h-4 w-2/5 rounded-full bg-white/20" />
          </div>
        </div>
      </div>
    )
  }

  const safeIndex = activeIndex % cards.length
  const active = cards[safeIndex]

  return (
    <div
      className="relative mx-auto w-full max-w-[350px] pt-20 sm:max-w-[460px] sm:pt-24 xl:ml-auto xl:mr-0 xl:max-w-[490px]"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}
    >
      {/* Subtle architectural Eureka mark anchoring the deck */}
      <EurekaMark className="pointer-events-none absolute -right-3 top-4 h-[170px] w-[170px] text-[#0061EF]/[0.055] sm:-right-8 sm:top-2 sm:h-[250px] sm:w-[250px]" />

      <div className="hero-stack-deck relative h-[306px] sm:h-[322px]">
        {cards.map((item, index) => {
          const slot = (index - safeIndex + cards.length) % cards.length
          const isActive = slot === 0
          const isSaved = savedIds.includes(item.id)

          if (!isActive) {
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveIndex(index)}
                aria-label={`Preview ${item.title}`}
                className={`hero-stack-card hero-stack-slot-${Math.min(slot, 2)} absolute left-1/2 top-0 flex h-[268px] w-[300px] -ml-[150px] cursor-pointer flex-col justify-between rounded-[22px] border border-[#E2E6ED] bg-white px-4 pb-5 pt-4 text-left shadow-[0_20px_44px_-24px_rgba(20,22,28,0.22)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-4 sm:h-[282px] sm:w-[368px] sm:-ml-[184px] sm:px-5 sm:pb-6 sm:pt-4 xl:w-[392px] xl:-ml-[196px]`}
              >
                <div className={slot === 1 ? 'max-w-[155px] pl-1 sm:max-w-[190px] sm:pl-3' : 'max-w-[115px] sm:max-w-[145px]'}>
                  <span className="block truncate text-[11px] font-medium text-[#6B7280]">{item.category}</span>
                  <h3 className="mt-0.5 line-clamp-1 text-[13.5px] font-semibold leading-[1.15] tracking-[-0.02em] text-[#1A1D26] sm:text-[16px]">
                    {item.shortTitle}
                  </h3>
                </div>
                <p className="truncate text-[12px] font-medium text-[#6B7280]">{item.value}</p>
              </button>
            )
          }

          return (
            <article
              key={item.id}
              aria-label={item.title}
              className="hero-stack-card hero-stack-slot-0 absolute left-1/2 top-0 flex h-[270px] w-[300px] -ml-[150px] flex-col justify-between rounded-[22px] bg-[#0061EF] p-5 text-white shadow-[0_32px_68px_-22px_rgba(0,97,239,0.48),0_14px_26px_-14px_rgba(20,22,28,0.2)] sm:h-[284px] sm:w-[368px] sm:-ml-[184px] sm:p-6 xl:w-[392px] xl:-ml-[196px]"
            >
              {/* Floating live deadline reminder pill */}
              <div
                key={`pill-${active.id}`}
                className="hero-pill-enter absolute -right-2 -top-4 z-40 inline-flex items-center gap-1.5 rounded-full bg-[#FCD34D] px-3.5 py-1.5 text-[12px] font-semibold text-[#3B2400] shadow-[0_12px_26px_-10px_rgba(138,75,8,0.48)] ring-2 ring-white sm:-right-4"
              >
                <span
                  className="hero-bell-ring material-symbols-outlined text-[15px]"
                  aria-hidden="true"
                >
                  notifications_active
                </span>
                <span className="whitespace-nowrap">{item.reminder}</span>
              </div>

              {/* Subtle interlocking-L watermark inside the active blue card */}
              <EurekaMark className="pointer-events-none absolute -bottom-8 -right-8 h-[144px] w-[144px] text-white/[0.08]" />

              <div className="relative z-10 min-w-0">
                <div className="flex items-center gap-2 text-[12px] font-medium text-white/80">
                  <EurekaMark className="h-3.5 w-3.5 shrink-0 text-white/90" />
                  <span className="truncate">{item.category}</span>
                </div>

                <Link
                  to={item.href}
                  className="mt-2.5 block rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white"
                >
                  <h3 className="line-clamp-2 text-[20px] font-semibold leading-[1.16] tracking-[-0.03em] text-white transition-opacity hover:opacity-90 sm:text-[23px]">
                    {item.title}
                  </h3>
                </Link>
                <p className="mt-1.5 truncate text-[13px] font-medium text-white/85 sm:text-[14px]">
                  {item.value}
                </p>
              </div>

              <div className="relative z-10 flex flex-col gap-3.5">
                {/* Short skill-focused mentorship sprint band */}
                <div className="flex items-center rounded-xl bg-white/[0.15] px-3.5 py-2 text-[12px] font-medium text-white backdrop-blur-[2px] sm:text-[12.5px]">
                  <span className="truncate">Sprint: {item.sprint}</span>
                </div>

                {/* Action row */}
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => toggleSave(item.id)}
                    aria-pressed={isSaved}
                    className={`inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-[12px] font-medium transition-[background-color,border-color,transform] active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0061EF] sm:px-4 sm:text-[12.5px] ${
                      isSaved
                        ? 'border-white/45 bg-white/20 text-white'
                        : 'border-white/30 bg-transparent text-white/95 hover:bg-white/12'
                    }`}
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                      {isSaved ? 'bookmark' : 'bookmark_add'}
                    </span>
                    <span>{isSaved ? 'Saved' : 'Save'}</span>
                  </button>

                  <Link
                    to={item.ctaHref}
                    className="group/btn inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-white px-3.5 text-[12px] font-semibold text-[#1A1D26] shadow-[0_8px_18px_-10px_rgba(20,22,28,0.45)] transition-transform duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0061EF] sm:px-5 sm:text-[13px]"
                  >
                    <span>Join a Sprint</span>
                    <span
                      className="material-symbols-outlined text-[15px] transition-transform duration-200 group-hover/btn:translate-x-0.5"
                      aria-hidden="true"
                    >
                      arrow_forward
                    </span>
                  </Link>
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {/* Quiet deck indicator dots */}
      {cards.length > 1 && (
        <div
          className="mt-6 flex items-center justify-center gap-2"
          role="tablist"
          aria-label="Featured opportunity preview"
        >
          {cards.map((item, index) => {
            const selected = index === safeIndex
            return (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={selected}
                aria-label={`Show ${item.title}`}
                onClick={() => setActiveIndex(index)}
                className={`h-1.5 rounded-full transition-all duration-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2 ${
                  selected
                    ? 'w-7 bg-[#0061EF]'
                    : 'w-2 bg-[#CBD2DC] hover:bg-[#94A3B8]'
                }`}
              />
            )
          })}
        </div>
      )}
    </div>
  )
}
