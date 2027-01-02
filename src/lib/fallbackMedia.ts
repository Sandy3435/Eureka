import type { Opportunity } from '../data/mockData'
import { categoryKey } from './opportunityDetail'

const CATEGORY_POOLS: Record<string, string[]> = {
  Scholarship: [
    '/fallbacks/scholarship-1.webp',
    '/fallbacks/scholarship-2.webp',
    '/fallbacks/workshop-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/conference-1.webp',
    '/fallbacks/internship-2.webp',
  ],
  Fellowship: [
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/conference-1.webp',
    '/fallbacks/scholarship-1.webp',
    '/fallbacks/grant-1.webp',
    '/fallbacks/competition-2.webp',
    '/fallbacks/internship-1.webp',
  ],
  Internship: [
    '/fallbacks/internship-1.webp',
    '/fallbacks/internship-2.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/workshop-1.webp',
    '/fallbacks/competition-2.webp',
    '/fallbacks/scholarship-1.webp',
    '/fallbacks/grant-1.webp',
  ],
  Competition: [
    '/fallbacks/competition-1.webp',
    '/fallbacks/competition-2.webp',
    '/fallbacks/grant-1.webp',
    '/fallbacks/conference-1.webp',
    '/fallbacks/workshop-1.webp',
    '/fallbacks/fellowship-2.webp',
  ],
  Award: [
    '/fallbacks/competition-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/scholarship-2.webp',
    '/fallbacks/conference-1.webp',
    '/fallbacks/grant-1.webp',
    '/fallbacks/scholarship-1.webp',
  ],
  Conference: [
    '/fallbacks/conference-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/competition-1.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/scholarship-2.webp',
    '/fallbacks/workshop-1.webp',
  ],
  Grant: [
    '/fallbacks/grant-1.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/internship-2.webp',
    '/fallbacks/volunteer-1.webp',
    '/fallbacks/competition-2.webp',
    '/fallbacks/fellowship-1.webp',
  ],
  Workshop: [
    '/fallbacks/workshop-1.webp',
    '/fallbacks/competition-2.webp',
    '/fallbacks/scholarship-1.webp',
    '/fallbacks/internship-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/conference-1.webp',
  ],
  Volunteer: [
    '/fallbacks/volunteer-1.webp',
    '/fallbacks/grant-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/scholarship-2.webp',
    '/fallbacks/workshop-1.webp',
    '/fallbacks/conference-1.webp',
  ],
  Exchange: [
    '/fallbacks/scholarship-2.webp',
    '/fallbacks/conference-1.webp',
    '/fallbacks/scholarship-1.webp',
    '/fallbacks/fellowship-1.webp',
    '/fallbacks/fellowship-2.webp',
    '/fallbacks/volunteer-1.webp',
  ],
}

const DEFAULT_POOL = [
  '/fallbacks/scholarship-1.webp',
  '/fallbacks/scholarship-2.webp',
  '/fallbacks/fellowship-1.webp',
  '/fallbacks/fellowship-2.webp',
  '/fallbacks/internship-1.webp',
  '/fallbacks/internship-2.webp',
  '/fallbacks/competition-1.webp',
  '/fallbacks/competition-2.webp',
  '/fallbacks/conference-1.webp',
  '/fallbacks/grant-1.webp',
  '/fallbacks/workshop-1.webp',
  '/fallbacks/volunteer-1.webp',
]

function stableHash(input: string): number {
  let hash = 2166136261
  for (let i = 0; i < input.length; i += 1) {
    hash ^= input.charCodeAt(i)
    hash = Math.imul(hash, 16777619)
  }
  return Math.abs(hash)
}

/**
 * Returns a deterministic, watermark-free curated category cover photo served
 * from `/public/fallbacks/` when an opportunity's official host blocks image
 * scraping or has no usable hero photo.
 */
export function getCategoryFallbackImage(opp: Opportunity): string {
  const category = categoryKey(opp)
  const pool = CATEGORY_POOLS[category] ?? DEFAULT_POOL
  const seed = `${opp.id || ''}|${opp.title || ''}|${opp.organizer || ''}`
  return pool[stableHash(seed) % pool.length]
}
