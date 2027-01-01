import { useEffect, useState } from 'react'
import type { Opportunity } from '../data/mockData'
import { organizerInitials, organizerLogo, organizerName } from '../lib/opportunityDetail'

interface OrganizerLogoProps {
  opp: Opportunity
  size?: 'xs' | 'sm' | 'md' | 'lg'
  className?: string
}

const SIZE_CLASS = {
  xs: 'h-5 w-5 rounded-md text-[9px]',
  sm: 'h-7 w-7 rounded-[9px] text-[10px]',
  md: 'h-9 w-9 rounded-[10px] text-[11px]',
  lg: 'h-11 w-11 rounded-xl text-[13px]',
} as const

const ICON_SIZE = {
  xs: 'text-[15px]',
  sm: 'text-[20px]',
  md: 'text-[24px]',
  lg: 'text-[30px]',
} as const

/** Organiser logo with an initials fallback; never shows a broken image. */
export default function OrganizerLogo({ opp, size = 'md', className = '' }: OrganizerLogoProps) {
  const name = organizerName(opp)
  const src = organizerLogo(opp)
  const [failed, setFailed] = useState(false)
  const [loaded, setLoaded] = useState(false)

  useEffect(() => {
    setFailed(false)
    setLoaded(false)
  }, [src])

  useEffect(() => {
    // Never let a slow/blocked external logo delay the page: fall back to
    // clean initials after a short timeout and cancel the request.
    if (!src || loaded || failed) return
    const timer = window.setTimeout(() => setFailed(true), 2000)
    return () => window.clearTimeout(timer)
  }, [src, loaded, failed])

  if (src && !failed) {
    return (
      <span
        className={`flex shrink-0 items-center justify-center overflow-hidden border border-line bg-white ${SIZE_CLASS[size]} ${className}`}
      >
        <img
          src={src}
          alt={`${name} logo`}
          loading="lazy"
          decoding="async"
          referrerPolicy="no-referrer"
          onLoad={(event) => {
            const img = event.currentTarget
            const isVector = /\.svg(\?|$)/i.test(src) || src.startsWith('data:image/svg')
            // Avoid blowing up a 16px/32px favicon into a blurry chip; show the
            // clean initials fallback instead (stored official logos are >=128px).
            if (!isVector && img.naturalWidth > 0 && img.naturalWidth < 48) {
              setFailed(true)
            } else {
              setLoaded(true)
            }
          }}
          onError={() => setFailed(true)}
          className={`h-full w-full object-contain p-0.5 ${ICON_SIZE[size]}`}
        />
      </span>
    )
  }

  return (
    <span
      aria-hidden="true"
      className={`flex shrink-0 items-center justify-center bg-primary-fixed font-semibold tracking-[0.02em] text-primary-container ${SIZE_CLASS[size]} ${className}`}
    >
      {organizerInitials(name)}
    </span>
  )
}
