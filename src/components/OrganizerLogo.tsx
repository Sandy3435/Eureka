import { useEffect, useState } from 'react'
import type { Opportunity } from '../data/mockData'
import { organizerInitials, organizerLogo, organizerName } from '../lib/opportunityDetail'

interface OrganizerLogoProps {
  opp: Opportunity
  size?: 'sm' | 'md' | 'lg'
  className?: string
}

const SIZE_CLASS = {
  sm: 'h-7 w-7 rounded-[9px] text-[10px]',
  md: 'h-9 w-9 rounded-[10px] text-[11px]',
  lg: 'h-11 w-11 rounded-xl text-[13px]',
} as const

const ICON_SIZE = { sm: 'text-[20px]', md: 'text-[24px]', lg: 'text-[30px]' } as const

/** Organiser logo with an initials fallback; never shows a broken image. */
export default function OrganizerLogo({ opp, size = 'md', className = '' }: OrganizerLogoProps) {
  const name = organizerName(opp)
  const src = organizerLogo(opp)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setFailed(false)
  }, [src])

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
          onError={() => setFailed(true)}
          className={`h-full w-full object-contain p-1 ${ICON_SIZE[size]}`}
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
