/**
 * "More like this" recommendations.
 *
 * Uses the opportunity's own category, tags, funding tier, eligibility region
 * and organizer to rank other open opportunities. Pure and dependency-free so
 * it can be unit tested directly with Node.
 */
import type { Opportunity } from '../data/mockData'
import { daysLeft, effectiveCategory, fundingTier, locationLabel } from './discovery.ts'

function normalizeTag(tag: string): string {
  return tag.trim().toLowerCase().replace(/[_-]+/g, ' ').replace(/\s+/g, ' ')
}

function tagSet(opp: Opportunity): Set<string> {
  return new Set((opp.tags ?? []).map(normalizeTag).filter(Boolean))
}

function sameOrganizer(a: Opportunity, b: Opportunity): boolean {
  const left = (a.organizer ?? a.sourceName ?? '').trim().toLowerCase()
  const right = (b.organizer ?? b.sourceName ?? '').trim().toLowerCase()
  return Boolean(left && right && left === right)
}

function isOpen(opp: Opportunity, now: Date): boolean {
  if (opp.published === false) return false
  const days = daysLeft(opp.deadlineDate, now)
  return days === null || days >= 0
}

export function similarityScore(current: Opportunity, candidate: Opportunity): number {
  let score = 0

  const currentCategory = effectiveCategory(current)
  const candidateCategory = effectiveCategory(candidate)
  if (currentCategory && candidateCategory && currentCategory === candidateCategory) {
    score += 4
  }

  const currentTags = tagSet(current)
  const candidateTags = tagSet(candidate)
  for (const tag of currentTags) {
    if (candidateTags.has(tag)) score += 1.5
  }

  if (sameOrganizer(current, candidate)) score += 0.75

  if (fundingTier(current) === fundingTier(candidate)) score += 0.5

  const currentLocation = locationLabel(current).toLowerCase()
  const candidateLocation = locationLabel(candidate).toLowerCase()
  if (
    currentLocation &&
    currentLocation === candidateLocation &&
    currentLocation !== 'multiple locations'
  ) {
    score += 0.5
  }

  return score
}

export function recommendSimilarOpportunities(
  current: Opportunity,
  pool: Opportunity[],
  limit = 4,
  now: Date = new Date(),
): Opportunity[] {
  if (!current || limit <= 0) return []
  const candidates = pool.filter((opp) => opp.id !== current.id && isOpen(opp, now))

  const ranked = candidates
    .map((opp) => ({ opp, score: similarityScore(current, opp) }))
    .sort((a, b) => {
      if (b.score !== a.score) return b.score - a.score
      const aDays = daysLeft(a.opp.deadlineDate, now)
      const bDays = daysLeft(b.opp.deadlineDate, now)
      if (aDays !== null && bDays !== null && aDays !== bDays) return aDays - bDays
      if (aDays !== null && bDays === null) return -1
      if (aDays === null && bDays !== null) return 1
      return a.opp.title.localeCompare(b.opp.title)
    })

  // Prefer genuinely related items, but fill remaining slots with other open
  // opportunities so the section never looks broken when the catalogue is small.
  const related = ranked.filter((entry) => entry.score > 0)
  const remaining = ranked.filter((entry) => entry.score === 0)
  return [...related, ...remaining].slice(0, limit).map((entry) => entry.opp)
}
