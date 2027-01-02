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

const FALLBACK_TONES = [
  'bg-primary-fixed text-primary-container',
  'bg-[#e8f0fe] text-[#174ea6]',
  'bg-[#e6f4ea] text-[#137333]',
  'bg-[#fef3e0] text-[#b06000]',
  'bg-[#eef2ff] text-[#3730a3]',
  'bg-[#e6f7f7] text-[#0f766e]',
] as const

function toneForOrganizer(name: string): string {
  let hash = 2166136261
  for (let i = 0; i < name.length; i += 1) {
    hash ^= name.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return FALLBACK_TONES[Math.abs(hash) % FALLBACK_TONES.length]
}

/** Organiser logo with a distinctive initials fallback; never shows a broken image. */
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
    // Give slow university/NGO hosts enough time before falling back to initials.
    if (!src || loaded || failed) return
    const timer = window.setTimeout(() => setFailed(true), 4500)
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
            // Avoid blowing up tiny 16px favicons into a blurry chip, while keeping
            // crisp >=24px official icons (32x32 PNG/ICO used by many universities/NGOs).
            const minWidth = size === 'lg' ? 40 : 24
            if (!isVector && img.naturalWidth > 0 && img.naturalWidth < minWidth) {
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
      className={`flex shrink-0 items-center justify-center font-semibold tracking-[0.02em] ${toneForOrganizer(name)} ${SIZE_CLASS[size]} ${className}`}
    >
      {organizerInitials(name)}
    </span>
  )
}
