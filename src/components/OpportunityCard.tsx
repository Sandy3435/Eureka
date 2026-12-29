import { Link } from 'react-router-dom'
import type { Opportunity } from '../data/mockData'
import {
  categoryPillLabel,
  deadlineLabel,
  locationLabel,
  organizerLabel,
} from '../lib/discovery'

type CardVariant = 'default' | 'featured-large' | 'featured-compact'

interface OpportunityCardProps {
  opp: Opportunity
  variant?: CardVariant
  onSave?: (opp: Opportunity) => void
  onOpen?: (opp: Opportunity) => void
}

const COVERS = [
  { src: '/landing/students-collaborating.webp', position: 'object-center' },
  { src: '/landing/stage-speaker.webp', position: 'object-[55%_42%]' },
  { src: '/landing/student-portrait.webp', position: 'object-center' },
  { src: '/landing/competition-winners.webp', position: 'object-[50%_40%]' },
]

const CATEGORY_ICON: Record<string, string> = {
  Scholarship: 'school',
  Fellowship: 'workspace_premium',
  Internship: 'business_center',
  Grant: 'payments',
  Conference: 'groups',
  Competition: 'emoji_events',
  Exchange: 'flight_takeoff',
}

/* Each category gets a consistent cover so a row of mixed cards stays varied. */
const CATEGORY_COVER_INDEX: Record<string, number> = {
  Scholarship: 2,
  Fellowship: 1,
  Internship: 0,
  Grant: 3,
  Conference: 0,
  Competition: 3,
  Exchange: 1,
}

function hashId(id: string): number {
  let hash = 2166136261
  for (let i = 0; i < id.length; i += 1) {
    hash ^= id.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return hash >>> 0
}

function coverFor(opp: Opportunity) {
  const pill = categoryPillLabel(opp)
  const index =
    CATEGORY_COVER_INDEX[pill] ?? hashId(`${opp.id}:${opp.title}`) % COVERS.length
  return COVERS[index]
}

/*
 * Eureka design rules: one interface accent. Category labels use the single
 * blue tint instead of a per-category colour palette.
 */
function CategoryPill({ opp, className = '' }: { opp: Opportunity; className?: string }) {
  const label = categoryPillLabel(opp)
  return (
    <span
      className={`inline-flex items-center rounded-md bg-primary-fixed px-2 py-1 text-[11px] font-medium leading-none text-primary-container ${className}`}
    >
      {label}
    </span>
  )
}

function SaveButton({
  opp,
  onSave,
  tone = 'light',
  className = '',
}: {
  opp: Opportunity
  onSave?: (opp: Opportunity) => void
  tone?: 'light' | 'overlay'
  className?: string
}) {
  return (
    <button
      type="button"
      onClick={(event) => {
        event.preventDefault()
        event.stopPropagation()
        onSave?.(opp)
      }}
      aria-label={`Sign in to save ${opp.title}`}
      className={`z-[2] flex h-9 w-9 items-center justify-center rounded-md border border-line transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
        tone === 'overlay'
          ? 'bg-white text-on-surface hover:bg-primary-fixed hover:text-primary-container'
          : 'bg-white/95 text-on-surface-variant hover:bg-primary-fixed hover:text-primary-container'
      } ${className}`}
    >
      <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
        bookmark_border
      </span>
    </button>
  )
}

function CheckedBadge() {
  return (
    <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-on-surface-variant">
      <span
        className="flex h-[18px] w-[18px] items-center justify-center rounded-full bg-secondary-container text-on-secondary-container"
        aria-hidden="true"
      >
        <span className="material-symbols-outlined text-[12px]">check</span>
      </span>
      Checked
    </span>
  )
}

export default function OpportunityCard({
  opp,
  variant = 'default',
  onSave,
  onOpen,
}: OpportunityCardProps) {
  const cover = coverFor(opp)
  const pill = categoryPillLabel(opp)
  const organizer = organizerLabel(opp)
  const location = locationLabel(opp)
  const deadline = deadlineLabel(opp)
  const detailPath = `/opportunities/${opp.id}`

  if (variant === 'featured-large') {
    return (
      <article className="group relative flex min-h-[360px] flex-col justify-end overflow-hidden rounded-lg border border-line bg-primary text-white lg:min-h-[400px]">
        <img
          src={cover.src}
          alt=""
          loading="eager"
          className={`absolute inset-0 h-full w-full object-cover transition-transform duration-200 ease-out group-hover:scale-[1.02] ${cover.position}`}
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-primary/95 via-primary/55 to-primary/5"
        />
        <CategoryPill opp={opp} className="absolute left-4 top-4 z-[2] sm:left-5 sm:top-5" />
        <SaveButton
          opp={opp}
          onSave={onSave}
          tone="overlay"
          className="absolute right-4 top-4 sm:right-5 sm:top-5"
        />
        <div className="relative z-[1] p-5 sm:p-6">
          <p className="flex items-center gap-1.5 truncate text-[12px] font-medium text-white/80">
            <span
              className="material-symbols-outlined text-[15px] text-white/85"
              aria-hidden="true"
            >
              {CATEGORY_ICON[pill] ?? 'podcasts'}
            </span>
            <span className="truncate">{organizer}</span>
          </p>
          <Link
            to={detailPath}
            onClick={() => onOpen?.(opp)}
            className="mt-2 block rounded-sm focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
          >
            <h3 className="text-balance text-[22px] font-bold leading-[28px] tracking-[-0.02em] text-white sm:text-[24px] sm:leading-[31px]">
              {opp.title}
            </h3>
          </Link>
          <p className="mt-1.5 text-[13px] leading-5 text-white/75">{location}</p>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <span
              className={`text-[12px] font-medium tabular-nums ${
                deadline.urgent ? 'font-semibold text-tertiary-fixed-dim' : 'text-white/85'
              }`}
            >
              {deadline.text}
            </span>
            <Link
              to={detailPath}
              onClick={() => onOpen?.(opp)}
              className="inline-flex h-9 items-center gap-1.5 rounded-md bg-white px-3.5 text-[12px] font-semibold text-on-surface transition-colors duration-200 hover:bg-primary-fixed hover:text-primary-container focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
            >
              View opportunity
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                arrow_forward
              </span>
            </Link>
          </div>
        </div>
      </article>
    )
  }

  if (variant === 'featured-compact') {
    return (
      <article className="group relative flex min-h-[112px] flex-1 overflow-hidden rounded-lg border border-line bg-surface-container-lowest transition-colors duration-200 hover:border-outline-variant">
        <Link
          to={detailPath}
          onClick={() => onOpen?.(opp)}
          className="absolute inset-0 z-[1] rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          aria-label={`View ${opp.title}`}
        />
        <div className="flex min-w-0 flex-1 flex-col justify-between p-4">
          <div className="min-w-0">
            <p className="flex items-center gap-1.5 truncate text-[12px] font-medium text-on-surface-variant">
              <span
                className="material-symbols-outlined text-[15px] text-primary-container"
                aria-hidden="true"
              >
                {CATEGORY_ICON[pill] ?? 'podcasts'}
              </span>
              <span className="truncate">{organizer}</span>
            </p>
            <h3 className="mt-1.5 line-clamp-2 text-[14px] font-bold leading-5 tracking-[-0.01em] text-on-surface transition-colors group-hover:text-primary-container">
              {opp.title}
            </h3>
            <p className="mt-1 truncate text-[12px] leading-5 text-on-surface-variant">
              {location}
            </p>
          </div>
          <span
            className={`mt-2 text-[12px] font-medium tabular-nums ${
              deadline.urgent ? 'font-semibold text-tertiary' : 'text-on-surface'
            }`}
          >
            {deadline.text}
          </span>
        </div>
        <div className="relative w-[112px] shrink-0 overflow-hidden bg-surface-container-low sm:w-[132px]">
          <img
            src={cover.src}
            alt=""
            loading="lazy"
            className={`absolute inset-0 h-full w-full object-cover transition-transform duration-200 ease-out group-hover:scale-[1.02] ${cover.position}`}
          />
          <SaveButton
            opp={opp}
            onSave={onSave}
            className="absolute right-2 top-2 h-8 w-8"
          />
        </div>
      </article>
    )
  }

  return (
    <article className="group relative flex h-full flex-col overflow-hidden rounded-lg border border-line bg-surface-container-lowest transition-colors duration-200 hover:border-outline-variant">
      <Link
        to={detailPath}
        onClick={() => onOpen?.(opp)}
        className="absolute inset-0 z-[1] rounded-lg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        aria-label={`View ${opp.title}`}
      />
      <div className="relative aspect-[16/9] overflow-hidden bg-surface-container-low">
        <img
          src={cover.src}
          alt=""
          loading="lazy"
          className={`h-full w-full object-cover transition-transform duration-200 ease-out group-hover:scale-[1.02] ${cover.position}`}
        />
        <CategoryPill opp={opp} className="absolute left-3 top-3" />
        <SaveButton opp={opp} onSave={onSave} className="absolute right-3 top-3" />
      </div>
      <div className="flex flex-1 flex-col p-5">
        <p className="flex min-w-0 items-center gap-1.5 text-[12px] font-medium text-on-surface-variant">
          <span
            className="material-symbols-outlined text-[15px] text-primary-container"
            aria-hidden="true"
          >
            {CATEGORY_ICON[pill] ?? 'podcasts'}
          </span>
          <span className="truncate">{organizer}</span>
        </p>
        <h3 className="mt-2 line-clamp-2 text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface transition-colors group-hover:text-primary-container">
          {opp.title}
        </h3>
        <p className="mt-1.5 truncate text-[13px] leading-5 text-on-surface-variant">
          {location}
        </p>
        <div className="mt-auto pt-4">
          <div className="flex items-center justify-between gap-2 border-t border-line pt-3">
            <span
              className={`min-w-0 truncate text-[12px] font-medium tabular-nums ${
                deadline.urgent ? 'font-semibold text-tertiary' : 'text-on-surface'
              }`}
            >
              {deadline.text}
            </span>
            <CheckedBadge />
          </div>
        </div>
      </div>
    </article>
  )
}

