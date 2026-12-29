import { Link, useLocation } from 'react-router-dom'
import type { Opportunity } from '../data/mockData'
import {
  categoryPillLabel,
  deadlineLabel,
  locationLabel,
  organizerLabel,
} from '../lib/discovery'
import OpportunityImage from './OpportunityImage'

type CardVariant = 'default' | 'featured-large' | 'featured-compact'

interface OpportunityCardProps {
  opp: Opportunity
  variant?: CardVariant
  onSave?: (opp: Opportunity) => void
  onOpen?: (opp: Opportunity) => void
}

const CATEGORY_ICON: Record<string, string> = {
  Scholarship: 'school',
  Fellowship: 'workspace_premium',
  Internship: 'business_center',
  Grant: 'payments',
  Conference: 'groups',
  Competition: 'emoji_events',
  Exchange: 'flight_takeoff',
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
  size = 'default',
  className = '',
}: {
  opp: Opportunity
  onSave?: (opp: Opportunity) => void
  tone?: 'light' | 'overlay' | 'tile'
  size?: 'default' | 'compact' | 'tile'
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
      aria-label={`Save ${opp.title}`}
      className={`z-[2] flex items-center justify-center border border-line transition-colors duration-200 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
        size === 'compact'
          ? 'h-9 w-9 rounded-xl lg:h-8 lg:w-8'
          : size === 'tile'
            ? 'h-10 w-10 rounded-xl'
            : 'h-9 w-9 rounded-md'
      } ${
        tone === 'overlay'
          ? 'bg-white text-on-surface hover:bg-primary-fixed hover:text-primary-container'
          : tone === 'tile'
            ? 'bg-white text-on-surface shadow-[0_4px_12px_-6px_rgba(16,24,40,0.25)] hover:bg-primary-fixed hover:text-primary-container'
            : 'bg-white/95 text-on-surface-variant hover:bg-primary-fixed hover:text-primary-container'
      } ${className}`}
    >
      <span
        className={`material-symbols-outlined ${
          size === 'compact'
            ? 'text-[19px] lg:text-[17px]'
            : size === 'tile'
              ? 'text-[22px]'
              : 'text-[19px]'
        }`}
        aria-hidden="true"
      >
        bookmark_border
      </span>
    </button>
  )
}

export default function OpportunityCard({
  opp,
  variant = 'default',
  onSave,
  onOpen,
}: OpportunityCardProps) {
  const location = useLocation()
  const pill = categoryPillLabel(opp)
  const organizer = organizerLabel(opp)
  const locationLabelText = locationLabel(opp)
  const deadline = deadlineLabel(opp)
  const detailPath = `/opportunities/${opp.id}`
  const linkState =
    location.pathname === '/opportunities'
      ? { from: `${location.pathname}${location.search}` }
      : undefined

  if (variant === 'featured-large') {
    return (
      <article className="group relative flex min-h-[360px] flex-col justify-end overflow-hidden rounded-lg border border-line bg-primary text-white lg:min-h-[400px]">
        <div className="absolute inset-0">
          <OpportunityImage
            opp={opp}
            variant="wide"
            priority
            sizes="(min-width: 1024px) 640px, 100vw"
            className="h-full w-full"
            imageClassName="transition-transform duration-200 ease-out group-hover:scale-[1.02]"
          />
        </div>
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
            state={linkState}
            onClick={() => onOpen?.(opp)}
            className="mt-2 block rounded-sm focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
          >
            <h3 className="text-balance text-[22px] font-bold leading-[28px] tracking-[-0.02em] text-white sm:text-[24px] sm:leading-[31px]">
              {opp.title}
            </h3>
          </Link>
          <p className="mt-1.5 text-[13px] leading-5 text-white/75">{locationLabelText}</p>
          <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
            <span
              className={`text-[12px] font-medium tabular-nums ${
                deadline.critical
                  ? 'font-semibold text-[#ff7b7b]'
                  : deadline.urgent
                    ? 'font-semibold text-tertiary-fixed-dim'
                    : 'text-white/85'
              }`}
            >
              {deadline.text}
            </span>
            <Link
              to={detailPath}
              state={linkState}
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
      <article className="group relative flex min-h-[148px] flex-1 items-stretch gap-1 overflow-hidden rounded-2xl border border-line bg-white shadow-[0_10px_28px_-20px_rgba(23,37,84,0.22)] transition-shadow duration-200 hover:shadow-[0_16px_36px_-22px_rgba(23,37,84,0.32)] sm:min-h-[160px] lg:min-h-[136px] xl:min-h-[142px]">
        <Link
          to={detailPath}
          state={linkState}
          onClick={() => onOpen?.(opp)}
          className="absolute inset-0 z-[1] rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          aria-label={`View ${opp.title}`}
        />
        <div className="pointer-events-none relative z-[2] flex min-w-0 flex-1 flex-col px-4 pb-3 pt-3.5 sm:px-5 sm:pb-3.5 sm:pt-4 lg:px-4 lg:pb-2.5 lg:pt-3 xl:px-5 xl:pb-3 xl:pt-3.5">
          <div className="flex items-start justify-between gap-2">
            <h3 className="line-clamp-2 min-w-0 flex-1 text-[18px] font-bold leading-[1.16] tracking-[-0.02em] text-on-surface sm:text-[20px] sm:leading-[1.15] lg:text-[17px] xl:text-[18px]">
              {opp.title}
            </h3>
            <SaveButton
              opp={opp}
              onSave={onSave}
              size="compact"
              className="pointer-events-auto shrink-0"
            />
          </div>
          <p className="mt-2 flex min-w-0 items-center gap-2 text-[12px] leading-5 text-on-surface-variant sm:mt-1.5 sm:text-[13px] lg:mt-1.5 lg:gap-1.5 lg:text-[12px]">
            <span
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-[7px] bg-gradient-to-br from-[#57b95f] to-[#2e9a44] text-white shadow-[inset_0_1px_0_rgba(255,255,255,0.35)] lg:h-[22px] lg:w-[22px]"
              aria-hidden="true"
            >
              <span className="material-symbols-outlined text-[15px] sm:text-[16px] lg:text-[14px]">
                {CATEGORY_ICON[pill] ?? 'podcasts'}
              </span>
            </span>
            <span className="truncate">{organizer}</span>
          </p>
          <div className="mt-auto pt-3 lg:pt-2.5">
            <div className="border-t border-[#e6e9ef] pt-2.5 lg:pt-2">
              <p className="flex min-w-0 items-center gap-1.5 whitespace-nowrap text-[12px] leading-5 text-on-surface-variant sm:text-[13px] lg:text-[12px] xl:text-[12.5px]">
                <span className="truncate">{locationLabelText}</span>
                <span aria-hidden="true" className="shrink-0 text-outline">
                  ·
                </span>
                <span
                  className={`truncate tabular-nums ${
                    deadline.critical
                      ? 'font-medium text-error'
                      : deadline.urgent
                        ? 'font-medium text-tertiary'
                        : 'font-normal text-on-surface'
                  }`}
                >
                  {deadline.text}
                </span>
              </p>
            </div>
          </div>
        </div>
        <div className="pointer-events-none relative z-[0] flex w-[38%] shrink-0 items-center py-2.5 pr-2.5 sm:w-[40%] sm:pr-3">
          <div className="aspect-[16/9] w-full overflow-hidden rounded-xl border border-line/70 bg-surface-container-low">
            <OpportunityImage
              opp={opp}
              variant="thumb"
              preferLogo
              sizes="(min-width: 1280px) 260px, (min-width: 640px) 230px, 38vw"
              className="h-full w-full"
              imageClassName="transition-transform duration-300 ease-out group-hover:scale-[1.03]"
            />
          </div>
        </div>
      </article>
    )
  }

  return (
    <article className="group relative flex h-full flex-col overflow-hidden rounded-2xl border border-line bg-white shadow-[0_8px_26px_-20px_rgba(23,37,84,0.22)] transition-shadow duration-200 hover:shadow-[0_16px_34px_-22px_rgba(23,37,84,0.32)]">
      <Link
        to={detailPath}
        state={linkState}
        onClick={() => onOpen?.(opp)}
        className="absolute inset-0 z-[1] rounded-2xl focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        aria-label={`View ${opp.title}`}
      />
      <div className="relative">
        <div className="aspect-[16/9] overflow-hidden bg-surface-container-low">
          <OpportunityImage
            opp={opp}
            variant="card"
            sizes="(min-width: 1280px) 340px, (min-width: 1024px) 300px, (min-width: 640px) 50vw, 100vw"
            className="h-full w-full"
            imageClassName="transition-transform duration-300 ease-out group-hover:scale-[1.03]"
          />
        </div>
        <SaveButton
          opp={opp}
          onSave={onSave}
          tone="tile"
          size="tile"
          className="absolute right-4 top-4"
        />
        <span className="pointer-events-none absolute bottom-0 left-0 z-[2] inline-flex h-9 translate-y-1/2 items-center bg-primary-container px-4 text-[14px] font-medium leading-none text-white sm:h-10 sm:px-5 sm:text-[15px]">
          {pill}
        </span>
      </div>
      <div className="flex flex-1 flex-col px-5 pb-5 pt-10 sm:pt-11">
        <p className="truncate text-[14px] leading-5 text-on-surface-variant sm:text-[15px]">
          {locationLabelText}
        </p>
        <h3 className="mt-2 line-clamp-3 text-[21px] font-bold leading-[1.22] tracking-[-0.02em] text-on-surface sm:mt-2.5 sm:text-[22px] sm:leading-[1.24]">
          {opp.title}
        </h3>
        <p className="mt-3 flex min-w-0 items-center gap-1.5 text-[14px] leading-5 text-on-surface-variant sm:text-[15px]">
          <span
            className="material-symbols-outlined shrink-0 text-[20px] leading-none text-primary-container"
            aria-hidden="true"
          >
            {CATEGORY_ICON[pill] ?? 'podcasts'}
          </span>
          <span className="truncate">{organizer}</span>
        </p>
      </div>
      <div className="border-t border-line px-5 py-[18px]">
        <span
          className={`text-[14px] leading-5 tabular-nums sm:text-[15px] ${
            deadline.critical
              ? 'font-medium text-error'
              : deadline.urgent
                ? 'font-medium text-tertiary'
                : 'text-on-surface'
          }`}
        >
          {deadline.text}
        </span>
      </div>
    </article>
  )
}
