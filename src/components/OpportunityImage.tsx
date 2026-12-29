import { useEffect, useState } from 'react'
import type { Opportunity } from '../data/mockData'
import {
  categoryIcon,
  categoryKey,
  categoryTagline,
  heroImage,
  organizerInitials,
  organizerLogo,
  organizerName,
} from '../lib/opportunityDetail'

type OpportunityImageVariant = 'hero' | 'card' | 'wide' | 'thumb'

interface OpportunityImageProps {
  opp: Opportunity
  variant?: OpportunityImageVariant
  className?: string
  imageClassName?: string
  priority?: boolean
  /** Responsive sizes hint matching the rendered card width. */
  sizes?: string
  /**
   * Show the host organisation's actual logo on a clean canvas instead of the
   * opportunity hero/banner (used for small compact tiles where promo banners
   * become unreadable "tiny animations"). Falls back to the monogram card.
   */
  preferLogo?: boolean
}

const DEFAULT_SIZES: Record<OpportunityImageVariant, string> = {
  card: '(min-width: 1024px) 340px, (min-width: 640px) 50vw, 100vw',
  wide: '(min-width: 1024px) 620px, 100vw',
  hero: '(min-width: 1024px) 380px, 100vw',
  thumb: '(min-width: 640px) 220px, 42vw',
}

/**
 * Renders the verified opportunity picture (responsive WebP srcset when the
 * pipeline stored variants) or the official logo/monogram card. If an image
 * fails to load for any reason it switches — never a broken <img> — to the
 * deterministic Eureka card built from the category and organiser monogram.
 */
export default function OpportunityImage({
  opp,
  variant = 'card',
  className = '',
  imageClassName = '',
  priority = false,
  sizes,
  preferLogo = false,
}: OpportunityImageProps) {
  const image = heroImage(opp)
  const logo = preferLogo ? organizerLogo(opp) : null
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const [failedLogoSrc, setFailedLogoSrc] = useState<string | null>(null)
  const src = image?.src ?? ''
  const failed = Boolean(src) && failedSrc === src
  const logoFailed = Boolean(logo) && failedLogoSrc === logo

  useEffect(() => {
    // A new image source gets a fresh chance to load.
    setFailedSrc(null)
  }, [src])

  const organizer = organizerName(opp)
  const category = categoryKey(opp)
  const icon = categoryIcon(category)
  const tagline = categoryTagline(category)
  const initials = organizerInitials(organizer)

  if (preferLogo) {
    if (logo && !logoFailed) {
      return (
        <div
          className={`relative flex items-center justify-center overflow-hidden bg-[linear-gradient(145deg,#f8faff_0%,#e9f0ff_58%,#f6f9ff_100%)] ${className}`}
        >
          <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-60" />
          <span
            aria-hidden="true"
            className="pointer-events-none absolute -bottom-6 -right-3 text-primary-container/10"
          >
            <span className="material-symbols-outlined text-[86px]">{icon}</span>
          </span>
          <img
            src={logo}
            alt={`${organizer} logo`}
            loading={priority ? 'eager' : 'lazy'}
            decoding="async"
            referrerPolicy="no-referrer"
            draggable={false}
            onLoad={(event) => {
              const img = event.currentTarget
              const isVector = /\.svg(\?|$)/i.test(logo) || logo.startsWith('data:image/svg')
              // A 32px favicon would look blurry when scaled up; fall back to
              // the crisp monogram card instead.
              if (!isVector && img.naturalWidth > 0 && img.naturalWidth < 64) {
                setFailedLogoSrc(logo)
              }
            }}
            onError={() => setFailedLogoSrc(logo)}
            className="relative max-h-[64%] max-w-[74%] object-contain p-1"
          />
        </div>
      )
    }
    // No usable official logo: draw the deterministic monogram card rather than
    // showing a shrunk promo banner/animation.
    return (
      <div
        role="img"
        aria-label={`${organizer} — ${tagline}`}
        className={`relative flex h-full w-full items-center justify-center overflow-hidden bg-[linear-gradient(145deg,#0b2a66_0%,#0061EF_100%)] text-white ${className}`}
      >
        <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-35" />
        <span
          aria-hidden="true"
          className="absolute -right-4 -top-6 text-[92px] leading-none text-white/10"
        >
          <span className="material-symbols-outlined text-[92px]">{icon}</span>
        </span>
        <span className="relative text-[22px] font-extrabold tracking-[-0.04em] text-white">
          {initials}
        </span>
      </div>
    )
  }

  if (image && !failed) {
    return (
      <div className={`relative isolate overflow-hidden bg-surface-container-low ${className}`}>
        <img
          src={image.src}
          {...(image.srcSet ? { srcSet: image.srcSet } : {})}
          sizes={image.srcSet ? (sizes ?? DEFAULT_SIZES[variant]) : undefined}
          alt={image.alt}
          width={image.width}
          height={image.height}
          loading={priority ? 'eager' : 'lazy'}
          decoding="async"
          fetchPriority={priority ? 'high' : 'auto'}
          referrerPolicy="no-referrer"
          draggable={false}
          onError={() => setFailedSrc(src)}
          className={`block h-full w-full object-cover ${imageClassName}`}
        />
        {image.attribution && (
          <span className="pointer-events-none absolute bottom-1.5 right-1.5 z-[1] max-w-[72%] truncate rounded bg-black/60 px-1.5 py-0.5 text-[9px] font-medium leading-none text-white/95 backdrop-blur-sm">
            {image.attribution}
          </span>
        )}
      </div>
    )
  }

  if (variant === 'thumb') {
    return (
      <div
        role="img"
        aria-label={`${organizer} — ${tagline}`}
        className={`relative flex h-full w-full items-center justify-center overflow-hidden bg-[linear-gradient(145deg,#0b2a66_0%,#0061EF_100%)] text-white ${className}`}
      >
        <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-35" />
        <span
          aria-hidden="true"
          className="absolute -right-4 -top-6 text-[92px] leading-none text-white/10"
        >
          <span className="material-symbols-outlined text-[92px]">{icon}</span>
        </span>
        <span className="relative text-[22px] font-extrabold tracking-[-0.04em] text-white">
          {initials}
        </span>
      </div>
    )
  }

  if (variant === 'wide') {
    return (
      <div
        role="img"
        aria-label={`${organizer} — ${tagline}`}
        className={`relative h-full w-full overflow-hidden bg-[linear-gradient(145deg,#0b2a66_0%,#0061EF_100%)] text-white ${className}`}
      >
        <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-35" />
        <div
          aria-hidden="true"
          className="absolute -right-8 -top-10 flex h-52 w-52 items-center justify-center rounded-[42px] border border-white/15 bg-white/10"
        >
          <span className="text-[76px] font-extrabold leading-none tracking-[-0.05em] text-white/35">
            {initials}
          </span>
        </div>
        <div className="relative flex h-full flex-col justify-end p-5 sm:p-6">
          <span className="flex w-fit items-center gap-1.5 rounded-md border border-white/20 bg-white/10 px-2.5 py-1 text-[11px] font-medium text-white/90 backdrop-blur-sm">
            <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
              {icon}
            </span>
            {tagline}
          </span>
          <p className="mt-3 max-w-[26ch] truncate text-[20px] font-bold leading-[1.2] tracking-[-0.02em] sm:text-[24px]">
            {organizer}
          </p>
        </div>
      </div>
    )
  }

  if (variant === 'hero') {
    return (
      <div
        role="img"
        aria-label={`${opp.title} — Eureka cover`}
        className={`relative h-full w-full overflow-hidden bg-[linear-gradient(140deg,#0b2a66_0%,#0d47b8_52%,#0061EF_100%)] text-white ${className}`}
      >
        <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-35" />
        <div
          aria-hidden="true"
          className="absolute -right-8 -top-8 h-44 w-44 rounded-[38px] border border-white/12 bg-white/8"
        />
        <div
          aria-hidden="true"
          className="absolute right-4 top-12 flex h-28 w-28 items-center justify-center rounded-[28px] border border-white/18 bg-white/12 backdrop-blur-sm sm:right-5 sm:h-32 sm:w-32"
        >
          <span className="text-[46px] font-extrabold leading-none tracking-[-0.05em] text-white sm:text-[54px]">
            {initials}
          </span>
        </div>
        <div className="relative flex h-full flex-col justify-between p-5 sm:p-6">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/20 bg-white/12 text-white">
              <span
                className="material-symbols-outlined text-[17px]"
                style={{ fontVariationSettings: "'FILL' 0" }}
                aria-hidden="true"
              >
                {icon}
              </span>
            </span>
            <span className="max-w-[24ch] truncate text-[12px] font-medium text-white/85">
              {organizer}
            </span>
          </div>
          <div className="max-w-[28ch]">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-white/75">
              {tagline}
            </p>
            <p className="mt-1.5 line-clamp-3 text-balance text-[18px] font-bold leading-[1.22] tracking-[-0.02em] text-white sm:text-[21px]">
              {opp.title}
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div
      role="img"
      aria-label={`${opp.title} — Eureka cover`}
      className={`relative flex h-full w-full flex-col items-center justify-center overflow-hidden bg-[linear-gradient(145deg,#0b2a66_0%,#0d47b8_55%,#0061EF_100%)] text-white ${className}`}
    >
      <div aria-hidden="true" className="eureka-media-grid absolute inset-0 opacity-35" />
      <span
        aria-hidden="true"
        className="absolute -bottom-8 -right-5 leading-none text-white/10"
      >
        <span className="material-symbols-outlined text-[116px]">{icon}</span>
      </span>
      <span className="relative flex h-[74px] w-[74px] items-center justify-center rounded-[22px] border border-white/20 bg-white/12 shadow-[inset_0_1px_0_rgba(255,255,255,0.25)] backdrop-blur-sm">
        <span className="text-[34px] font-extrabold leading-none tracking-[-0.05em] text-white">
          {initials}
        </span>
        <span
          aria-hidden="true"
          className="absolute -right-2 -top-2 flex h-7 w-7 items-center justify-center rounded-[9px] bg-white text-primary-container shadow-sm"
        >
          <span className="material-symbols-outlined text-[16px]">{icon}</span>
        </span>
      </span>
      <span className="relative mt-3 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-white/85">
        {tagline}
      </span>
      <span className="relative mt-1 max-w-[78%] truncate text-[12px] font-medium text-white/75">
        {organizer}
      </span>
    </div>
  )
}
