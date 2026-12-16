/*
 * Eligibility-first opportunity matching.
 *
 * Product rules:
 *  - Missing eligibility data is NEVER treated as "open to everyone". It is
 *    reported as an "unknown" requirement the student must verify.
 *  - Hard requirements produce a verdict: eligible / check / not_eligible.
 *  - Ranking (score) is separate from eligibility and factors urgency, funding
 *    and stated-interest overlap. The score is internal ordering only; the UI
 *    shows the verdict and reasons, never a misleading "78% match".
 */

import type { Profile } from './auth'
import { isAfricanCountry, isGlobalCountry, normalizeCountry, profileCountries } from './countries'

export interface OpportunityEligibility {
  countries?: string[]
  nationalities?: string[]
  educationLevels?: string[]
  gender?: string
  ageMin?: number | null
  ageMax?: number | null
  majors?: string[]
  interests?: string[]
  notes?: string[]
  /* Deprecated fields kept optional so old scraped rows still type-check. */
  [key: string]: unknown
}

export type EligibilityVerdict = 'eligible' | 'check' | 'not_eligible'

export interface MatchReason {
  label: string
  state: 'pass' | 'fail' | 'unknown'
}

export interface MatchResult {
  verdict: EligibilityVerdict
  label: string
  /** Internal ordering score (higher first) — not rendered as a percentage. */
  score: number
  reasons: MatchReason[]
  missingProfileFields: string[]
}

const VERDICT_LABEL: Record<EligibilityVerdict, string> = {
  eligible: 'Eligible',
  check: 'Check eligibility',
  not_eligible: 'Not eligible',
}

const LEVEL_ALIASES: Record<string, string> = {
  'high school': 'High School',
  'highschool': 'High School',
  'secondary school': 'High School',
  'secondary': 'High School',
  'undergraduate': 'Undergraduate',
  'undergrad': 'Undergraduate',
  'bachelors': 'Undergraduate',
  "bachelor's": 'Undergraduate',
  'bachelor': 'Undergraduate',
  'masters': 'Masters',
  "master's": 'Masters',
  'master': 'Masters',
  'postgraduate': 'Masters',
  'phd': 'PhD',
  'doctorate': 'PhD',
  'doctoral': 'PhD',
  'early career': 'Early Career',
  'early-career': 'Early Career',
  'graduate': 'Early Career',
  'recent graduate': 'Early Career',
  'gap year': 'High School',
  'all levels': 'All Levels',
  'all': 'All Levels',
  'any': 'All Levels',
}

function canonicalLevel(value?: string | null): string {
  if (!value) return ''
  const key = value.trim().toLowerCase()
  return LEVEL_ALIASES[key] ?? LEVEL_ALIASES[key.replace(/-/g, ' ')] ?? value.trim()
}

function isAllLevels(levels: string[]): boolean {
  return levels.some((l) => ['all levels', 'all', 'any'].includes(l.toLowerCase()))
}

function listOf(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value.map((v) => String(v ?? '').trim()).filter(Boolean)
}

function genderList(value?: string): string[] {
  if (!value) return []
  const v = value.trim().toLowerCase()
  if (!v || v === 'any' || v === 'all' || v === 'open') return []
  if (['female', 'women', 'woman', 'girls', 'girl'].includes(v)) return ['female']
  if (['male', 'men', 'man', 'boys', 'boy'].includes(v)) return ['male']
  return [v]
}

function isGlobalList(list: string[]): boolean {
  return list.some((c) => isGlobalCountry(c) || ['global', 'worldwide', 'any country', 'all countries', 'international'].includes(c.toLowerCase()))
}

function isAfricaList(list: string[]): boolean {
  return list.some((c) => /^(africa|african countries|sub-?saharan africa)$/i.test(c.trim()))
}

function listIntersects(eligibleList: string[], mine: string[]): boolean {
  const mineNorm = mine.map((c) => normalizeCountry(c).toLowerCase())
  return eligibleList.some((c) => mineNorm.includes(normalizeCountry(c).toLowerCase()))
}

function ageFromBirthYear(birthYear: number | null | undefined): number | null {
  if (!birthYear || birthYear < 1900 || birthYear > 2100) return null
  return new Date().getFullYear() - birthYear
}

/**
 * Evaluate eligibility and fit for one opportunity.
 *
 * `daysLeft` is optional and only affects ranking (urgency), never the verdict.
 */
export function evaluateMatch(
  profile: Profile | null,
  eligibility?: OpportunityEligibility,
  opts?: { fullRide?: boolean; daysLeft?: number },
): MatchResult {
  const elig = eligibility ?? {}
  const reasons: MatchReason[] = []
  const missing = new Set<string>()
  let failed = false
  let unknownCount = 0
  let passedCount = 0

  const recordPass = (label: string) => {
    passedCount += 1
    reasons.push({ label, state: 'pass' })
  }
  const recordFail = (label: string) => {
    failed = true
    reasons.push({ label, state: 'fail' })
  }
  const recordUnknown = (label: string, field?: string) => {
    unknownCount += 1
    if (field) missing.add(field)
    reasons.push({ label, state: 'unknown' })
  }

  // ---- countries of residence / origin ----
  const countries = listOf(elig.countries)
  if (countries.length > 0) {
    if (isGlobalList(countries)) {
      recordPass('Open to applicants from any country')
    } else if (isAfricaList(countries)) {
      const mine = profile ? profileCountries(profile) : []
      if (!profile || mine.length === 0) {
        recordUnknown('Open to African applicants — add your country to confirm', 'country')
      } else if (mine.some((c) => isAfricanCountry(c))) {
        recordPass('Open to African applicants')
      } else {
        recordFail('Open only to applicants from Africa')
      }
    } else {
      const mine = profile ? profileCountries(profile) : []
      if (!profile || mine.length === 0) {
        recordUnknown(`Open to: ${countries.join(', ')} — add your country to check`, 'country')
      } else if (listIntersects(countries, mine)) {
        recordPass(`Open to applicants from ${countries.join(', ')}`)
      } else {
        recordFail(`Open only to applicants from ${countries.join(', ')}`)
      }
    }
  }

  // ---- nationalities ----
  const nationalities = listOf(elig.nationalities)
  if (nationalities.length > 0) {
    if (isGlobalList(nationalities)) {
      recordPass('Any nationality may apply')
    } else if (isAfricaList(nationalities)) {
      const nat = profile ? normalizeCountry(profile.nationality) : ''
      if (!profile || !nat) {
        recordUnknown('Open to African nationals — add your nationality to confirm', 'nationality')
      } else if (isAfricanCountry(nat)) {
        recordPass('Open to African nationals')
      } else {
        recordFail('Open only to African nationals')
      }
    } else {
      const nat = profile ? normalizeCountry(profile.nationality) : ''
      if (!nat) {
        recordUnknown(`Nationality: ${nationalities.join(', ')} — add your nationality to check`, 'nationality')
      } else if (nationalities.some((n) => normalizeCountry(n).toLowerCase() === nat.toLowerCase())) {
        recordPass(`Open to nationals of ${nationalities.join(', ')}`)
      } else {
        recordFail(`Open only to nationals of ${nationalities.join(', ')}`)
      }
    }
  }

  // ---- education / study level ----
  const levels = listOf(elig.educationLevels)
  if (levels.length > 0) {
    if (isAllLevels(levels)) {
      recordPass('Open to all study levels')
    } else {
      const canonical = levels.map(canonicalLevel)
      const mine = profile ? canonicalLevel(profile.educationLevel) : ''
      if (!profile || !mine || mine === 'Other') {
        recordUnknown(`Study level: ${levels.join(', ')} — add your current stage to check`, 'educationLevel')
      } else if (canonical.some((l) => l.toLowerCase() === mine.toLowerCase())) {
        recordPass(`Open to ${levels.join(', ')} students`)
      } else {
        recordFail(`Open only to ${levels.join(', ')} students`)
      }
    }
  }

  // ---- gender ----
  const genders = genderList(elig.gender)
  if (genders.length > 0) {
    const mine = (profile?.gender ?? '').trim().toLowerCase()
    if (!profile || !mine) {
      recordUnknown(`Open to ${genders.join('/')} applicants — add your gender to confirm`, 'gender')
    } else if (genders.includes(mine)) {
      recordPass(`Open to ${genders.join('/')} applicants`)
    } else {
      recordFail(`Open only to ${genders.join('/')} applicants`)
    }
  }

  // ---- age ----
  const ageMin = typeof elig.ageMin === 'number' ? elig.ageMin : null
  const ageMax = typeof elig.ageMax === 'number' ? elig.ageMax : null
  if (ageMin != null || ageMax != null) {
    const rangeLabel =
      ageMin != null && ageMax != null
        ? `Ages ${ageMin}–${ageMax}`
        : ageMin != null
          ? `Ages ${ageMin}+`
          : `Ages up to ${ageMax}`
    const age = profile ? ageFromBirthYear(profile.birthYear) : null
    if (age == null) {
      recordUnknown(`${rangeLabel} — add your birth year to check`, 'birthYear')
    } else if ((ageMin == null || age >= ageMin) && (ageMax == null || age <= ageMax)) {
      recordPass(`${rangeLabel} (you are ${age})`)
    } else {
      recordFail(`${rangeLabel} — you are ${age}`)
    }
  }

  // ---- fields of study / majors ----
  const majors = listOf(elig.majors)
  if (majors.length > 0) {
    const mine = (profile?.intendedMajor ?? '').trim().toLowerCase()
    if (!profile || !mine || mine === 'undecided' || mine === 'other') {
      recordUnknown(`Fields: ${majors.join(', ')} — add your field to check`, 'intendedMajor')
    } else if (majors.some((m) => mine.includes(m.toLowerCase()) || m.toLowerCase().includes(mine))) {
      recordPass(`Open to ${majors.join(', ')} students`)
    } else {
      recordFail(`Open only to students in ${majors.join(', ')}`)
    }
  }

  // ---- verdict ----
  let verdict: EligibilityVerdict
  if (failed) verdict = 'not_eligible'
  else if (unknownCount > 0) verdict = 'check'
  else if (passedCount > 0) verdict = 'eligible'
  else verdict = 'check' // no stated criteria at all: do not claim eligibility

  if (verdict === 'check' && passedCount === 0 && unknownCount === 0) {
    reasons.push({ label: 'Eligibility details not stated — check the official page', state: 'unknown' })
  }

  // ---- ranking score (internal only) ----
  let score = verdict === 'eligible' ? 100 : verdict === 'check' ? 70 : 20
  if (verdict !== 'not_eligible') {
    const days = opts?.daysLeft
    if (typeof days === 'number') {
      if (days <= 7) score += 14
      else if (days <= 21) score += 9
      else if (days <= 45) score += 4
    }
    if (opts?.fullRide) score += 8
    const interests = listOf(elig.interests)
    if (profile && interests.length > 0) {
      const mine = profile.interests.map((i) => i.toLowerCase())
      const overlap = interests.filter((i) => mine.includes(i.toLowerCase())).length
      score += Math.min(8, overlap * 4)
      if (overlap > 0) reasons.push({ label: 'Matches your interests', state: 'pass' })
    }
  }

  return {
    verdict,
    label: VERDICT_LABEL[verdict],
    score,
    reasons,
    missingProfileFields: [...missing],
  }
}

/** Convenience wrapper kept for callers that only need ordering. */
export function rankScore(
  profile: Profile | null,
  eligibility?: OpportunityEligibility,
  opts?: { fullRide?: boolean; daysLeft?: number },
): number {
  return evaluateMatch(profile, eligibility, opts).score
}

/** True when the student has the minimum profile fields for reliable eligibility checks. */
export function profileNeedsOnboarding(profile: Profile | null): boolean {
  if (!profile) return true
  return (
    !profile.educationLevel ||
    !profile.countryOfResidence ||
    !profile.nationality ||
    !profile.intendedMajor ||
    (profile.interests?.length ?? 0) === 0
  )
}
