import { useEffect, useState } from 'react'
import type { Opportunity } from '../data/mockData'
import {
  categoryIcon,
  categoryKey,
  categoryTagline,
  heroImage,
  organizerInitials,
  organizerName,
} from '../lib/opportunityDetail'
import { getCategoryFallbackImage } from '../lib/fallbackMedia'

type OpportunityImageVariant = 'hero' | 'card' | 'wide' | 'thumb'

interface OpportunityImageProps {
  opp: Opportunity
  variant?: OpportunityImageVariant
  className?: string
  imageClassName?: string
  priority?: boolean
  /** Responsive sizes hint matching the rendered card width. */
  sizes?: string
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
}: OpportunityImageProps) {
  const image = heroImage(opp)
  const fallbackSrc = getCategoryFallbackImage(opp)
  const [failedSrc, setFailedSrc] = useState<string | null>(null)
  const [fallbackFailed, setFallbackFailed] = useState(false)
  const [loadedSrc, setLoadedSrc] = useState<string | null>(null)
  const src = image?.src ?? ''
  const failed = Boolean(src) && failedSrc === src

  useEffect(() => {
    // A new image source gets a fresh chance to load.
    setFailedSrc(null)
    setFallbackFailed(false)
    setLoadedSrc(null)
  }, [src, fallbackSrc])

  useEffect(() => {
    // Fail fast instead of letting a slow/blocked remote host hang the card or
    // page load event; the branded Eureka fallback replaces the <img>.
    if (!src || loadedSrc === src || failedSrc === src) return
    const timer = window.setTimeout(
      () => setFailedSrc(src),
      priority ? 2500 : 4500,
    )
    return () => window.clearTimeout(timer)
  }, [src, priority, loadedSrc, failedSrc])

  const organizer = organizerName(opp)
  const category = categoryKey(opp)
  const icon = categoryIcon(category)
  const tagline = categoryTagline(category)
  const initials = organizerInitials(organizer)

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
          onLoad={() => setLoadedSrc(src)}
          onError={() => setFailedSrc(src)}
          className={`block h-full w-full object-cover ${imageClassName}`}
        />
      </div>
    )
  }

  if (!fallbackFailed) {
    if (variant === 'thumb') {
      return (
        <div className={`relative isolate overflow-hidden bg-surface-container-low ${className}`}>
          <img
            src={fallbackSrc}
            alt={`${organizer} — ${tagline}`}
            width={960}
            height={540}
            loading={priority ? 'eager' : 'lazy'}
            decoding="async"
            draggable={false}
            onError={() => setFallbackFailed(true)}
            className={`block h-full w-full object-cover ${imageClassName}`}
          />
        </div>
      )
    }
    if (variant === 'wide') {
      return (
        <div className={`relative isolate overflow-hidden bg-surface-container-low ${className}`}>
          <img
            src={fallbackSrc}
            alt={`${organizer} — ${tagline}`}
            width={960}
            height={540}
            loading={priority ? 'eager' : 'lazy'}
            decoding="async"
            draggable={false}
            onError={() => setFallbackFailed(true)}
            className={`block h-full w-full object-cover ${imageClassName}`}
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#0b2a66]/80 via-[#0b2a66]/20 to-transparent"
          />
          <div className="absolute inset-x-0 bottom-0 flex flex-col justify-end p-5 text-white sm:p-6">
            <span className="flex w-fit items-center gap-1.5 rounded-md border border-white/25 bg-[#0b2a66]/55 px-2.5 py-1 text-[11px] font-medium text-white backdrop-blur-sm">
              <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                {icon}
              </span>
              {tagline}
            </span>
            <p className="mt-2.5 max-w-[26ch] truncate text-[20px] font-bold leading-[1.2] tracking-[-0.02em] sm:text-[24px]">
              {organizer}
            </p>
          </div>
        </div>
      )
    }
    if (variant === 'hero') {
      return (
        <div className={`relative isolate overflow-hidden bg-surface-container-low ${className}`}>
          <img
            src={fallbackSrc}
            alt={`${opp.title} — ${tagline}`}
            width={960}
            height={540}
            loading={priority ? 'eager' : 'lazy'}
            decoding="async"
            draggable={false}
            onError={() => setFallbackFailed(true)}
            className={`block h-full w-full object-cover ${imageClassName}`}
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 bg-gradient-to-t from-[#0b2a66]/85 via-[#0b2a66]/25 to-[#0b2a66]/10"
          />
          <div className="absolute inset-0 flex flex-col justify-between p-5 text-white sm:p-6">
            <div className="flex items-center gap-2">
              <span className="flex h-8 w-8 items-center justify-center rounded-lg border border-white/25 bg-[#0b2a66]/60 text-white backdrop-blur-sm">
                <span className="text-[11px] font-extrabold tracking-tight">{initials}</span>
              </span>
              <span className="max-w-[24ch] truncate text-[12px] font-medium text-white/95 drop-shadow-sm">
                {organizer}
              </span>
            </div>
            <div className="max-w-[28ch]">
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-white/85">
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
      <div className={`relative isolate overflow-hidden bg-surface-container-low ${className}`}>
        <img
          src={fallbackSrc}
          alt={`${opp.title} — ${tagline}`}
          width={960}
          height={540}
          loading={priority ? 'eager' : 'lazy'}
          decoding="async"
          draggable={false}
          onError={() => setFallbackFailed(true)}
          className={`block h-full w-full object-cover ${imageClassName}`}
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 bottom-0 h-16 bg-gradient-to-t from-black/35 to-transparent"
        />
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
      className={`relative flex h-full w-full flex-col items-center justify-center overflow-hidden bg-[linear-gradient(145deg,#0b2a66_0%,#0d47b8_55%,#0061EF_100%)] pb-8 pt-1 text-white ${className}`}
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
