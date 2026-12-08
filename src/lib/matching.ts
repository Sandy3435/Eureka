/*
 * Rule-based opportunity matching.
 * Given a student profile and an opportunity's eligibility criteria, returns a
 * 0-100 match score. Designed to be swappable for an ML model later.
 */

import type { Profile } from './auth'

export interface OpportunityEligibility {
  minGpa?: number
  majors?: string[]
  firstGenOnly?: boolean
  lowIncomeOnly?: boolean
  urmOnly?: boolean
  interests?: string[]
  states?: string[]
  graduationYears?: number[]
  countries?: string[]
  nationalities?: string[]
  educationLevels?: string[]
  minActivities?: number
  requiresLeadership?: boolean
}

const LEADERSHIP_WORDS = ['lead', 'president', 'captain', 'founder', 'chair', 'director', 'head', 'coordinator']

export function matchScore(
  profile: Profile | null,
  eligibility?: OpportunityEligibility,
  fullRide = false,
): number {
  if (!profile) return 60
  if (!eligibility || Object.keys(eligibility).length === 0) return 78

  let score = 50
  if (fullRide) score += 10 // fully funded opportunities rank higher

  // GPA. Students outside the US often enter a percentage average (0–100), so
  // compare it against the 4.0/5.0 requirement scaled to 100 when needed.
  if (eligibility.minGpa != null) {
    if (profile.gpa != null) {
      const percentageScale = profile.gpa > 5
      const required = percentageScale && eligibility.minGpa <= 5
        ? eligibility.minGpa * 20
        : eligibility.minGpa
      if (profile.gpa >= required) score += 12
      else score -= 6
    }
  } else {
    score += 6
  }

  // Study level
  if (eligibility.educationLevels && eligibility.educationLevels.length > 0) {
    const levels = eligibility.educationLevels.map((l) => l.toLowerCase())
    const mine = (profile.educationLevel || '').toLowerCase()
    if (levels.includes('all levels')) score += 5
    else if (mine && levels.some((l) => l.includes(mine) || mine.includes(l))) score += 7
    else if (mine) score -= 5
  } else {
    score += 4
  }

  // Major
  if (eligibility.majors && eligibility.majors.length > 0) {
    if (
      profile.intendedMajor &&
      eligibility.majors.some((m) =>
        profile.intendedMajor.toLowerCase().includes(m.toLowerCase()),
      )
    ) {
      score += 12
    }
  } else {
    score += 4
  }

  // First-gen
  if (eligibility.firstGenOnly) {
    if (profile.firstGen) score += 12
    else score -= 8
  } else {
    score += 3
  }

  // Low-income
  if (eligibility.lowIncomeOnly) {
    if (profile.lowIncome) score += 12
    else score -= 8
  } else {
    score += 3
  }

  // URM
  if (eligibility.urmOnly) {
    if (profile.urm) score += 12
    else score -= 8
  } else {
    score += 3
  }

  // Interests overlap
  if (eligibility.interests && eligibility.interests.length > 0) {
    const overlap = eligibility.interests.filter((i) =>
      profile.interests.map((x) => x.toLowerCase()).includes(i.toLowerCase()),
    ).length
    score += Math.min(8, overlap * 4)
  } else {
    score += 4
  }

  // Location / state
  if (eligibility.states && eligibility.states.length > 0) {
    if (
      profile.location &&
      eligibility.states.some((s) =>
        profile.location.toLowerCase().includes(s.toLowerCase()),
      )
    ) {
      score += 6
    }
  } else {
    score += 3
  }

  // Graduation year
  if (eligibility.graduationYears && eligibility.graduationYears.length > 0) {
    if (
      profile.graduationYear != null &&
      eligibility.graduationYears.includes(profile.graduationYear)
    ) {
      score += 6
    }
  } else {
    score += 3
  }

  // Country of residence / nationality — favour Global / African-eligible and
  // deprioritise US-only or Europe-only opportunities.
  const AFRICA = /africa|niger|kenya|ghana|cameroon|rwanda|uganda|tanzania|zambia|malawi|ethiopia|egypt|morocco|developing|low-income/i
  const isGlobal = (arr?: string[]) =>
    !!arr &&
    arr.some((x) =>
      ['global', 'worldwide', 'any country', 'all countries', 'any'].includes(x.toLowerCase()),
    )
  const onlyUsEu = (arr?: string[]) =>
    !!arr &&
    arr.length > 0 &&
    !isGlobal(arr) &&
    !arr.some((x) => AFRICA.test(x)) &&
    arr.every((x) =>
      /united states|u\.s\.|\busa\b|america|europe|canada|australia|united kingdom|\buk\b/i.test(x),
    )

  if (eligibility.countries && eligibility.countries.length > 0) {
    const countries = eligibility.countries
    if (isGlobal(countries) || countries.some((c) => AFRICA.test(c))) {
      score += 9
    } else if (onlyUsEu(countries)) {
      score -= 10
    } else if (
      [profile.countryOfOrigin, profile.countryOfResidence]
        .filter(Boolean)
        .some((mine) => countries.some((c) => mine.toLowerCase().includes(c.toLowerCase())))
    ) {
      score += 6
    } else {
      score -= 2
    }
  } else {
    score += 4
  }
  if (eligibility.nationalities && eligibility.nationalities.length > 0) {
    if (isGlobal(eligibility.nationalities) || eligibility.nationalities.some((n) => AFRICA.test(n))) {
      score += 6
    } else if (onlyUsEu(eligibility.nationalities)) {
      score -= 8
    } else if (
      eligibility.nationalities.some((n) =>
        (profile.nationality || '').toLowerCase().includes(n.toLowerCase()),
      )
    ) {
      score += 6
    } else {
      score -= 2
    }
  } else {
    score += 3
  }

  // Leadership & extracurricular depth
  const activities = profile.activities ?? []
  if (eligibility.minActivities != null) {
    if (activities.length >= eligibility.minActivities) score += 8
    else score -= 6
  } else {
    score += Math.min(6, activities.length)
  }
  if (eligibility.requiresLeadership) {
    const hasLeadership = activities.some(
      (a) =>
        LEADERSHIP_WORDS.some((w) => a.role.toLowerCase().includes(w)) ||
        LEADERSHIP_WORDS.some((w) => a.title.toLowerCase().includes(w)),
    )
    if (hasLeadership) score += 8
    else score -= 4
  }

  return Math.max(40, Math.min(99, Math.round(score)))
}
