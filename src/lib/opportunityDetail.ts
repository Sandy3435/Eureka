/**
 * Pure helpers for the opportunity detail page.
 *
 * Everything here is derived from verified opportunity fields. When an explicit
 * scraper-extracted value exists it always wins; otherwise we gently summarise
 * what the record already says, or return an empty value so the UI can show an
 * honest "not stated" state. Nothing is invented.
 *
 * Runtime imports are limited to other pure modules so Node 24 can import this
 * file directly in unit tests via type stripping.
 */
import type { Opportunity, OpportunityKeyDate } from '../data/mockData'
import {
  categoryPillLabel,
  effectiveCategory,
  fundingTier,
  locationLabel,
  organizerLabel,
} from './discovery.ts'
import { extractFundingAmount, isFullyFundedOpportunity } from './valueTitle.ts'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function cleanText(value: unknown): string {
  return String(value ?? '').replace(/\s+/g, ' ').trim()
}

function nonEmptyStrings(value: unknown): string[] {
  if (!Array.isArray(value)) return []
  return value
    .map((item) => cleanText(item))
    .filter((item) => item.length > 0)
}

function capitaliseFirst(value: string): string {
  if (!value) return value
  // Leave acronyms and proper nouns alone when the first token is not a plain word.
  return value[0].toUpperCase() + value.slice(1)
}

export function wordCount(value: string): number {
  const text = cleanText(value)
  return text ? text.split(' ').length : 0
}

/** Trim text to a maximum word count, keeping complete sentences (no "..." cut). */
export function limitWords(value: string, maxWords = 70): string {
  const text = cleanText(value)
  if (!text) return ''
  const words = text.split(' ')
  if (words.length <= maxWords) return text
  let clipped = words.slice(0, maxWords).join(' ').replace(/[\s,;:.-]+$/, '')
  const boundary = Math.max(
    clipped.lastIndexOf('. '),
    clipped.lastIndexOf('! '),
    clipped.lastIndexOf('? '),
  )
  if (boundary >= Math.min(40, Math.floor(clipped.length / 2))) {
    clipped = clipped.slice(0, boundary + 1)
  } else {
    clipped = clipped
      .replace(/\s+\b(?:and|or|but|with|for|from|to|of|in|on|at|by|the|a|an|as)\b\s*$/i, '')
      .replace(/[\s,;:.-]+$/, '')
    if (clipped && !/[.!?]["')\]]?$/.test(clipped)) clipped += '.'
  }
  return clipped
}

function isIncompleteEnding(value: string): boolean {
  const text = cleanText(value)
  if (!text) return true
  if (/(?:\.\.\.|…)\s*["')\]]?$/.test(text)) return true
  if (/[,;:\-–—]$/.test(text)) return true
  return /\b(?:and|or|but|with|for|from|to|of|in|on|at|by|the|a|an|as|including|such\s+as)\s*\.?$/i.test(text)
}

function formatIsoDate(iso: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso)
  if (!match) return iso
  const date = new Date(Date.UTC(Number(match[1]), Number(match[2]) - 1, Number(match[3])))
  if (Number.isNaN(date.getTime())) return iso
  return `${date.getUTCDate()} ${MONTHS[date.getUTCMonth()]} ${date.getUTCFullYear()}`
}

const MONTH_INDEX: Record<string, number> = {
  jan: 1, january: 1, feb: 2, february: 2, mar: 3, march: 3, apr: 4, april: 4,
  may: 5, jun: 6, june: 6, jul: 7, july: 7, aug: 8, august: 8,
  sep: 9, sept: 9, september: 9, oct: 10, october: 10,
  nov: 11, november: 11, dec: 12, december: 12,
}

function parseDateValue(value: string): number | null {
  const raw = value.trim()
  const iso = /^(\d{4})-(\d{2})-(\d{2})/.exec(raw)
  if (iso) {
    const utc = Date.UTC(Number(iso[1]), Number(iso[2]) - 1, Number(iso[3]))
    return Number.isNaN(utc) ? null : utc
  }
  // Approximate month/year dates ("mid-March 2027", "early 2027"): use the
  // month start as a sort key only — the displayed text stays unchanged.
  const monthYear =
    /\b([A-Za-z]{3,9})\.?\s*,?\s*(20\d{2})\b/.exec(raw) ??
    /\b(20\d{2})\s+([A-Za-z]{3,9})\b/.exec(raw)
  if (monthYear) {
    const monthToken =
      /^\d{4}$/.test(monthYear[1]) ? monthYear[2] : monthYear[1]
    const yearToken = /^\d{4}$/.test(monthYear[1]) ? monthYear[1] : monthYear[2]
    const month = MONTH_INDEX[monthToken.toLowerCase()]
    if (month) return Date.UTC(Number(yearToken), month - 1, 1)
  }
  const parsed = Date.parse(raw)
  return Number.isNaN(parsed) ? null : parsed
}

/* -------------------------------------------------------------------------- */
/* About                                                                      */
/* -------------------------------------------------------------------------- */

/**
 * The stored summary is capped at 300 chars by the scraper, which can leave a
 * dangling half-sentence. Prefer the explicit `about` field (which carries the
 * full informative description), otherwise trim a truncated summary back to its
 * last complete sentence, then keep up to 160 words so the About section can
 * present the real description without awkward mid-paragraph cuts.
 */
export function aboutText(opp: Opportunity): string {
  const explicit = cleanText(opp.about)
  const raw = explicit || cleanText(opp.summary)
  if (!raw) return ''

  let text = raw
  if (isIncompleteEnding(text) || (text.length >= 290 && !/[.!?]["')\]]?$/.test(text))) {
    const lastStop = Math.max(
      text.lastIndexOf('. '),
      text.lastIndexOf('! '),
      text.lastIndexOf('? '),
      /[.!?]["')\]]?$/.test(text) ? text.length - 1 : -1,
    )
    if (lastStop > 60) {
      text = text.slice(0, lastStop + 1).trim()
    } else {
      // No complete sentence survived the truncation: drop the partial tail.
      text = text
        .replace(/\s+\S*$/, '')
        .replace(/[,;:.\-\s]+$/, '')
        .replace(/\s+\b(?:and|or|but|with|for|from|to|of|in|on|at|by|the|a|an|as)\b\s*$/i, '')
    }
  }
  const capped = limitWords(text, 70)
  // If we trimmed past the end of the original text, prefer ending cleanly at
  // the last complete sentence boundary within the 70-word budget.
  if (capped.length < text.length && !/[.!?]["')\]]?$/.test(capped)) {
    const lastStop = Math.max(
      capped.lastIndexOf('. '),
      capped.lastIndexOf('! '),
      capped.lastIndexOf('? '),
    )
    if (lastStop > 40) return capped.slice(0, lastStop + 1).trim()
  }
  return capped
}

/* -------------------------------------------------------------------------- */
/* Funding / indicators                                                       */
/* -------------------------------------------------------------------------- */

const EXPLICIT_UNFUNDED =
  /\b(?:unfunded|self[\s-]?funded|not[\s-]?funded|no[\s-]?funding|unpaid|without[\s-]?funding|no[\s-]?stipend|no\s+financial\s+(?:support|aid))\b/i

export function fundingLabel(opp: Opportunity): string {
  if (fundingTier(opp) === 'fully') return 'Fully funded'
  if (fundingTier(opp) === 'partial') return 'Partially funded'
  const text = `${opp.award ?? ''} ${opp.summary ?? ''} ${(opp.tags ?? []).join(' ')}`
  if (EXPLICIT_UNFUNDED.test(text)) return 'Unfunded'
  return opp.award || opp.summary ? 'Not stated' : 'Not stated'
}

export function opportunityTypeLabel(opp: Opportunity): string {
  return categoryPillLabel(opp)
}

export function locationText(opp: Opportunity): string {
  return locationLabel(opp)
}

/** Compact indicator value for long multi-country lists (full list stays in Who can apply). */
export function locationIndicator(opp: Opportunity): string {
  const raw = locationLabel(opp)
  if (!raw || raw === 'Multiple locations') return raw || 'Not stated'
  const parts = raw.split(' · ').map((part) => part.trim()).filter(Boolean)
  if (parts.length > 3) return `${parts.slice(0, 3).join(', ')} +${parts.length - 3} more`
  return parts.join(', ')
}

export function deadlineIndicator(opp: Opportunity): { value: string; detail: string; urgent: boolean } {
  const iso = opp.deadlineDate?.trim()
  if (iso) {
    const days = opp.daysLeft
    let detail = ''
    if (typeof days === 'number' && Number.isFinite(days)) {
      if (days <= 0) detail = 'Closes today'
      else detail = `${days} ${days === 1 ? 'day' : 'days'} left`
    }
    return {
      value: formatIsoDate(iso),
      detail,
      urgent: typeof days === 'number' && days >= 0 && days <= 14,
    }
  }
  const raw = cleanText(opp.deadline)
  if (!raw || /rolling/i.test(raw)) {
    return { value: 'Rolling', detail: 'Check the official page', urgent: false }
  }
  return { value: raw, detail: '', urgent: false }
}

export function ageRangeText(opp: Opportunity): string {
  const { ageMin, ageMax } = opp.eligibility ?? {}
  if (ageMin != null && ageMax != null) return `${ageMin}–${ageMax} years`
  if (ageMin != null) return `${ageMin}+ years`
  if (ageMax != null) return `Up to ${ageMax} years`
  return 'Not specified'
}

export function ageBullet(opp: Opportunity): string | null {
  const { ageMin, ageMax } = opp.eligibility ?? {}
  if (ageMin != null && ageMax != null) return `Aged ${ageMin}–${ageMax}`
  if (ageMin != null) return `Aged ${ageMin} or older`
  if (ageMax != null) return `Aged ${ageMax} or younger`
  return null
}

/* -------------------------------------------------------------------------- */
/* Benefits (What you get)                                                    */
/* -------------------------------------------------------------------------- */

function splitBenefitClauses(raw: string): string[] {
  let text = cleanText(raw).replace(/[.;]+$/, '')
  if (!text) return []

  // "Fully funded: travel, accommodation, and living costs covered" -> keep the
  // funding promise as a benefit and split the clause list that follows.
  let prefix = ''
  const colon = /^([^:]{2,48}):\s*(.+)$/.exec(text)
  if (colon && /\b(?:fund|cover|include|provide|offer|award|prize|benefit)/i.test(colon[1])) {
    prefix = cleanText(colon[1])
    text = cleanText(colon[2])
  }

  const rawParts = text
    // Keep a trailing "+" attached to a number ($100,000+) intact; split only
    // standalone separators like "Stipend + mentorship" or semicolons.
    .split(/[;|•]|(?<!\d)\+/)
    .map((part) => part.replace(/^and\s+/i, '').trim())
    .filter(Boolean)

  const parts: string[] = []
  for (const part of rawParts) {
    const listPieces = part
      .split(/,\s+(?:and\s+)?|\s+and\s+/i)
      .map((piece) => cleanText(piece).replace(/^and\s+/i, ''))
      .filter(Boolean)
    if (
      listPieces.length > 1 &&
      listPieces.every((piece) => piece.split(' ').length <= 10) &&
      listPieces.every((piece) => !/[.!?]$/.test(piece))
    ) {
      parts.push(...listPieces)
    } else {
      parts.push(cleanText(part))
    }
  }

  const output: string[] = []
  if (prefix) {
    // Add the headline funding promise only if it is a readable standalone phrase.
    if (prefix.length <= 60) output.push(capitaliseFirst(prefix))
  }
  for (const part of parts) output.push(capitaliseFirst(part))
  return output
}

const MAX_DETAIL_ITEMS = 8
const MAX_DETAIL_WORDS = 70

export function benefitItems(opp: Opportunity): string[] {
  // Explicit extracted benefits are already full sentences; keep them intact and
  // allow a fuller list (up to 8 items / ~70 words each) rather than cutting
  // informative explanations down to fragments.
  const explicit = nonEmptyStrings(opp.benefits)
    .filter((item) => item.split(' ').length <= MAX_DETAIL_WORDS)
    .map((item) => capitaliseFirst(item))
  if (explicit.length > 0) return explicit.slice(0, MAX_DETAIL_ITEMS)

  const candidates: string[] = []
  if (cleanText(opp.award)) {
    candidates.push(...splitBenefitClauses(opp.award))
  }
  const fundingEvidence = opp.evidence?.funding
  const fundingQuote =
    typeof fundingEvidence === 'string'
      ? fundingEvidence
      : fundingEvidence && typeof fundingEvidence === 'object'
        ? cleanText(fundingEvidence.quote)
        : ''
  if (candidates.length === 0 && fundingQuote) {
    candidates.push(...splitBenefitClauses(fundingQuote))
  }

  const seen = new Set<string>()
  const result: string[] = []
  for (const item of candidates) {
    const cleaned = cleanText(item).replace(/^[•\-–]\s*/, '')
    const key = cleaned.toLowerCase()
    if (!cleaned || cleaned.split(' ').length > MAX_DETAIL_WORDS || seen.has(key)) continue
    seen.add(key)
    result.push(cleaned)
    if (result.length >= MAX_DETAIL_ITEMS) break
  }
  return result
}

/* -------------------------------------------------------------------------- */
/* Activities (What you'll do)                                                */
/* -------------------------------------------------------------------------- */

export function activityItems(opp: Opportunity): string[] {
  const seen = new Set<string>()
  const rawList = nonEmptyStrings(opp.activities).filter((raw) => {
    if (raw.split(' ').length > MAX_DETAIL_WORDS) return false
    if (/^(?:video|research|online|application|final)\s+interview$/i.test(raw.trim())) return false
    return true
  })
  const postSelection = rawList.filter((raw) => !/^\s*application\s*:/i.test(raw))
  const chosen = postSelection.length > 0 ? postSelection : rawList
  const out: string[] = []
  for (const raw of chosen) {
    const cleaned = raw.replace(/^\s*(?:after\s+selection|application)\s*:\s*/i, '').trim()
    if (!cleaned) continue
    const item = capitaliseFirst(cleaned)
    const key = item.toLowerCase()
    if (seen.has(key)) continue
    seen.add(key)
    out.push(item)
    if (out.length >= MAX_DETAIL_ITEMS) break
  }
  return out
}

/* -------------------------------------------------------------------------- */
/* Key dates                                                                  */
/* -------------------------------------------------------------------------- */

function normalizeKeyDate(raw: unknown): OpportunityKeyDate | null {
  if (!raw || typeof raw !== 'object') return null
  const item = raw as Record<string, unknown>
  const label = cleanText(item.label ?? item.title)
  const isoCandidate = cleanText(item.isoDate ?? item.iso_date ?? item.iso)
  let date = cleanText(item.date)
  let isoDate = ''
  if (/^\d{4}-\d{2}-\d{2}$/.test(isoCandidate)) {
    isoDate = isoCandidate
    if (!date) date = formatIsoDate(isoDate)
  }
  if (!date && /^\d{4}-\d{2}-\d{2}$/.test(isoCandidate)) date = formatIsoDate(isoCandidate)
  if (!label || !date) return null
  if (/^\d{4}-\d{2}-\d{2}$/.test(date)) {
    if (!isoDate) isoDate = date
    date = formatIsoDate(date)
  } else if (!isoDate && /^\d{4}-\d{2}-\d{2}$/.test(isoCandidate)) {
    isoDate = isoCandidate
  }
  const approximate = item.approximate === true || item.approximate === 'true'
  return {
    label,
    date: date || formatIsoDate(isoDate),
    ...(isoDate ? { isoDate } : {}),
    ...(approximate ? { approximate: true } : {}),
  }
}

export function keyDateItems(opp: Opportunity, now: Date = new Date()): OpportunityKeyDate[] {
  const explicit = Array.isArray(opp.keyDates)
    ? opp.keyDates
        .map((item) => normalizeKeyDate(item))
        .filter((item): item is OpportunityKeyDate => item !== null)
    : []

  const todayUtc = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate())
  const items: OpportunityKeyDate[] = explicit.filter((item) => {
    if (!item.isoDate) return true
    const ms = parseDateValue(item.isoDate)
    // Drop secondary dates that have already passed; current open rows keep their future cycle.
    return ms === null || ms >= todayUtc
  })
  const hasDeadline = items.some((item) => /deadline|closing|close/i.test(item.label))
  if (!hasDeadline) {
    if (opp.deadlineDate && /^\d{4}-\d{2}-\d{2}/.test(opp.deadlineDate.trim())) {
      const iso = opp.deadlineDate.trim().slice(0, 10)
      items.push({ label: 'Application deadline', date: formatIsoDate(iso), isoDate: iso })
    } else if (cleanText(opp.deadline) && !/rolling/i.test(opp.deadline)) {
      items.push({ label: 'Application deadline', date: cleanText(opp.deadline) })
    } else {
      // The deadline is always shown even when the only explicit deadline date
      // has already passed and the record has no separate deadline field.
      const pastDeadlines = explicit
        .filter((item) => /deadline|closing|applications?\s+due/i.test(item.label))
        .map((item, index) => ({
          item,
          index,
          ms: item.isoDate ? parseDateValue(item.isoDate) : parseDateValue(item.date),
        }))
        .sort((a, b) => (a.ms ?? 0) - (b.ms ?? 0) || a.index - b.index)
      const latest = pastDeadlines[pastDeadlines.length - 1]?.item
      if (latest) items.push(latest)
    }
  }

  const isDeadlineLabel = (label: string) => /deadline|closing|applications?\s+due|due\b/i.test(label)
  const canonicalDeadline = (label: string) => /deadline|closing|close/i.test(label)
  const deduped: OpportunityKeyDate[] = []
  const seen = new Set<string>()
  const deadlineIndex = new Map<string, number>()
  for (const item of items) {
    const key = `${item.label.toLowerCase()}|${item.date.toLowerCase()}`
    if (seen.has(key)) continue
    if (item.isoDate && isDeadlineLabel(item.label)) {
      const existingIndex = deadlineIndex.get(item.isoDate)
      if (existingIndex !== undefined) {
        if (!canonicalDeadline(deduped[existingIndex].label) && canonicalDeadline(item.label)) {
          deduped[existingIndex] = item
        }
        continue
      }
      deadlineIndex.set(item.isoDate, deduped.length)
    }
    seen.add(key)
    deduped.push(item)
  }

  return deduped
    .map((item, index) => ({ item, index, ms: item.isoDate ? parseDateValue(item.isoDate) : parseDateValue(item.date) }))
    .sort((a, b) => {
      if (a.ms !== null && b.ms !== null && a.ms !== b.ms) return a.ms - b.ms
      if (a.ms !== null && b.ms === null) return -1
      if (a.ms === null && b.ms !== null) return 1
      return a.index - b.index
    })
    .map(({ item }) => item)
}

/* -------------------------------------------------------------------------- */
/* Who can apply?                                                             */
/* -------------------------------------------------------------------------- */

function normalizeList(list: string[]): string[] {
  return list.map((item) => cleanText(item)).filter(Boolean)
}

function sameList(a: string[], b: string[]): boolean {
  if (a.length !== b.length) return false
  const aa = [...a].map((x) => x.toLowerCase()).sort()
  const bb = [...b].map((x) => x.toLowerCase()).sort()
  return aa.every((value, index) => value === bb[index])
}

function placePhrase(list: string[]): string {
  if (list.length === 1 && /^global$/i.test(list[0])) return 'Open to applicants worldwide'
  if (list.length === 1 && /^africa$/i.test(list[0])) return 'Open to applicants from Africa'
  return `Open to applicants from ${list.join(', ')}`
}

const VAGUE_BULLET_RE =
  /^(?:varies|various|see (?:the )?(?:official )?(?:website|page|call)|n\/?a|none|not specified|not stated|multiple|unknown|tbd|to be confirmed)\.?$/i

export function eligibilityBullets(opp: Opportunity): string[] {
  const e = opp.eligibility ?? {}
  const bullets: string[] = []
  const push = (value: string) => {
    const text = cleanText(value)
    if (!text || VAGUE_BULLET_RE.test(text)) return
    if (!bullets.some((b) => b.toLowerCase() === text.toLowerCase())) bullets.push(text)
  }

  const summary = cleanText(e.eligibilitySummary)
  if (summary) push(capitaliseFirst(summary))

  const age = ageBullet(opp)
  if (age) push(age)

  const countries = normalizeList(e.countries ?? [])
  const nationalities = normalizeList(e.nationalities ?? [])
  if (countries.length && nationalities.length && sameList(countries, nationalities)) {
    push(placePhrase(countries))
  } else {
    if (countries.length) push(placePhrase(countries))
    if (nationalities.length) push(`Nationality: ${nationalities.join(', ')}`)
  }

  const levels = normalizeList(e.educationLevels ?? [])
  if (levels.length) {
    if (levels.some((level) => /^all levels$/i.test(level))) push('Open to all study levels')
    else push(`Study level: ${levels.join(', ')}`)
  }

  const gender = cleanText(e.gender).toLowerCase()
  if (gender === 'female' || gender === 'women') push('Open to women applicants')
  else if (gender === 'male' || gender === 'men') push('Open to men applicants')

  const majors = normalizeList(e.majors ?? [])
  if (majors.length) push(`Fields of study: ${majors.join(', ')}`)

  const interests = normalizeList(e.interests ?? [])
  if (interests.length) push(`Relevant interests: ${interests.join(', ')}`)

  if (typeof e.internationalAccepted === 'boolean') {
    push(
      e.internationalAccepted
        ? 'Open to international applicants'
        : 'Not open to international applicants',
    )
  }

  const restrictions = normalizeList(e.institutionalRestrictions ?? [])
  if (restrictions.length) push(`Institutional restrictions: ${restrictions.join(', ')}`)

  const experience = cleanText(e.experienceRequired)
  if (experience) {
    // Full sentences read naturally on their own; short phrases get a label.
    push(
      /[.!?]$/.test(experience) || experience.split(' ').length >= 5
        ? capitaliseFirst(experience)
        : `Experience required: ${experience}`,
    )
  }

  for (const note of normalizeList(e.notes ?? [])) push(note)

  return bullets
}

/* -------------------------------------------------------------------------- */
/* Notes, documents, application steps, contact                               */
/* -------------------------------------------------------------------------- */

const EMAIL_RE = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi
const BAD_EMAIL_DOMAIN = /(?:example\.(?:com|org)|sentry\.io|wixpress\.com|domain\.com)$/i

export function contactEmail(opp: Opportunity): string {
  const explicit = cleanText(opp.contactEmail)
  if (explicit && EMAIL_RE.test(explicit)) {
    EMAIL_RE.lastIndex = 0
    return explicit
  }
  EMAIL_RE.lastIndex = 0
  const sources = [opp.instructions, opp.summary]
  for (const source of sources) {
    const text = String(source ?? '')
    const matches = text.match(EMAIL_RE)
    if (!matches) continue
    for (const candidate of matches) {
      const clean = candidate.replace(/[.,;:)]+$/, '')
      const domain = clean.split('@')[1] ?? ''
      if (!BAD_EMAIL_DOMAIN.test(domain)) return clean
    }
  }
  return ''
}

export function hiddenCaveats(opp: Opportunity): string[] {
  const instructions = String(opp.instructions ?? '')
  if (!instructions) return []
  const lines = instructions.split(/\r?\n/)
  const out: string[] = []
  let inCaveats = false
  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) continue
    const heading = /^(?:#{1,4}\s*)?(.+?)\s*:?\s*$/.exec(line)
    const looksLikeHeading =
      /^#{1,4}\s/.test(line) ||
      (/^[A-Z][A-Za-z &,'’/-]{3,60}:?$/.test(line) && !/^[-*•\d]/.test(line))
    if (looksLikeHeading) {
      const title = (heading?.[1] ?? line).toLowerCase()
      if (/hidden\s+(?:caveats?|costs?)/.test(title)) {
        inCaveats = true
        continue
      }
      if (inCaveats && /(?:upcoming\s+)?info\s+sessions?|webinars?|how to apply|application/.test(title)) {
        inCaveats = false
        continue
      }
    }
    if (!inCaveats) continue
    if (line.startsWith('#')) continue
    const bullet = line.replace(/^(?:[-*•]|\d+[.)])\s*/, '').trim()
    if (bullet && bullet.length > 2) out.push(bullet)
  }
  return Array.from(new Set(out)).slice(0, MAX_DETAIL_ITEMS)
}

const NOISE_NOTE_RE =
  /\b(?:javascript\s+must\s+be\s+enabled|enable\s+(?:javascript|cookies?)|browser\s+(?:is\s+)?(?:not\s+supported|required)|none\s+(?:identified|stated|reported)|no\s+(?:specific\s+)?(?:caveats?|notes?|restrictions?)\s+(?:identified|found|stated|reported))\b/i

const INCOMPLETE_ENDING_RE =
  /\b(?:and|or|for|to|of|with|the|a|an|in|on|at|by|from|as|is|are|be|will|can|may|should|must|upcoming\s+info|upcoming|info|such\s+as|including|including\s+the|etc)$/i

/** Reject scraped fragments that were cut off mid-sentence or end on a dangling word. */
function isCompleteNote(text: string): boolean {
  const value = cleanText(text)
  if (value.split(' ').length < 2 && !/[.!?]$/.test(value)) return false
  if (/(?:\.\.\.|…)\s*["')\]]?$/.test(value)) return false
  if (/[:;,\-–—([{]$/.test(value)) return false
  if (INCOMPLETE_ENDING_RE.test(value)) return false
  return true
}

function cleanNoteList(values: string[]): string[] {
  const out: { text: string; key: string }[] = []
  for (const raw of values) {
    const text = capitaliseFirst(cleanText(raw))
    if (!text || NOISE_NOTE_RE.test(text) || !isCompleteNote(text)) continue
    const key = text.toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()
    if (!key) continue
    const existingIndex = out.findIndex(
      (item) =>
        item.key === key ||
        item.key.includes(key) ||
        key.includes(item.key),
    )
    if (existingIndex >= 0) {
      // Keep the fuller version of a repeated caveat.
      if (text.length > out[existingIndex].text.length) {
        out[existingIndex] = { text, key }
      }
      continue
    }
    out.push({ text, key })
  }
  return out.map((item) => item.text)
}

const ANY_EMAIL_RE = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i

/** Add a display-only contact note when no other note already names an email. */
function withContactNote(items: string[], opp: Opportunity): string[] {
  const email = contactEmail(opp)
  if (!email) return items.slice(0, MAX_DETAIL_ITEMS)
  if (items.some((item) => ANY_EMAIL_RE.test(item))) return items.slice(0, MAX_DETAIL_ITEMS)
  const note = `For questions about the application process, contact ${email}.`
  return [...items.slice(0, MAX_DETAIL_ITEMS - 1), note]
}

export function notesItems(opp: Opportunity): string[] {
  const explicit = cleanNoteList(nonEmptyStrings(opp.notes))
  if (explicit.length > 0) return withContactNote(explicit, opp)
  const notes = hiddenCaveats(opp)
  if (opp.noEssay && !notes.some((note) => /no essay/i.test(note))) {
    notes.push('No essay is required for this application.')
  }
  const e = opp.eligibility
  // Avoid repeating notes that already appear verbatim under Who can apply.
  const eligNotes = new Set(nonEmptyStrings(e?.notes).map((n) => n.toLowerCase()))
  const cleaned = cleanNoteList(notes.filter((note) => !eligNotes.has(note.toLowerCase())))
  return withContactNote(cleaned, opp)
}

export function applicationSteps(opp: Opportunity): string[] {
  const instructions = String(opp.instructions ?? '')
  if (!instructions) return []
  const lines = instructions.split(/\r?\n/)
  const steps: string[] = []
  let inCaveats = false
  for (const rawLine of lines) {
    const line = rawLine.trim()
    if (!line) continue
    if (/^(?:#{1,4}\s*)?(?:hidden\s+(?:caveats?|costs?)|upcoming\s+info\s+sessions?|webinars?)/i.test(line)) {
      inCaveats = true
      continue
    }
    if (inCaveats) {
      if (/^#{1,4}\s/.test(line) && !/hidden|upcoming|webinar/i.test(line)) {
        inCaveats = false
      } else {
        continue
      }
    }
    const match = /^(?:\d+[.)]|step\s*\d+\s*[:.)-])\s*(.+)$/i.exec(line)
    if (match) {
      const step = cleanText(match[1])
      if (step && step.length > 2) steps.push(step)
    }
  }
  // If the instructions are a plain paragraph without numbering, keep one concise step.
  if (steps.length === 0) {
    const firstBlock = instructions.split(/\n\s*\n|(?:^|\n)#{1,4}\s/)[0]?.trim() ?? ''
    const plain = firstBlock
      .split(/\r?\n/)
      .map((line) => line.replace(/^[-*•]\s*/, '').trim())
      .filter(Boolean)
    if (plain.length && plain.length <= 5 && plain.every((line) => line.length <= 260)) {
      return plain.slice(0, 5)
    }
    const concise = cleanText(firstBlock)
    if (concise && concise.length <= 320) return [concise]
  }
  return steps.slice(0, 8)
}

export function documentItems(opp: Opportunity): string[] {
  return nonEmptyStrings(opp.requiredDocuments).slice(0, 8)
}

/* -------------------------------------------------------------------------- */
/* Application mentorship CTA headline                                        */
/* -------------------------------------------------------------------------- */

function displayAmount(amount: string): string {
  // "20,000 CHF/year" -> "CHF 20,000/year" for a natural headline.
  const match =
    /^(Up to )?([\d.,]+\+?(?:–[\d.,]+\+?)?(?:\s+(?:million|billion|thousand))?)\s+([A-Z]{3})(\/\w+)?$/.exec(
      amount.trim(),
    )
  if (!match) return amount.trim()
  const [, qualifier = '', number, currency, period = ''] = match
  return `${qualifier}${currency} ${number}${period}`
}

export function benefitHeadline(opp: Opportunity): string {
  const awardAmount = extractFundingAmount(opp.award)
  const titleAmount = extractFundingAmount(opp.title)
  const amount = awardAmount || titleAmount
  if (amount) {
    return `Win up to ${displayAmount(amount)} through this opportunity.`
  }

  const category = effectiveCategory(opp)
  if (isFullyFundedOpportunity(opp)) {
    switch (category) {
      case 'Scholarship':
        return 'Secure a fully funded scholarship through this opportunity.'
      case 'Fellowship':
        return 'Access a fully funded fellowship through this opportunity.'
      case 'Internship':
        return 'Gain a fully funded internship through this opportunity.'
      case 'Grant':
        return 'Secure a fully funded grant through this opportunity.'
      case 'Award':
        return 'Win recognition and support through this award.'
      case 'Workshop':
        return 'Build practical skills with this fully funded workshop.'
      case 'Volunteer':
        return 'Contribute your time and skills through this opportunity.'
      case 'Exchange':
      case 'Conference':
        return 'Secure a fully funded international experience.'
      case 'Competition':
        return 'Compete for a fully funded opportunity.'
      default:
        return 'Secure a fully funded opportunity.'
    }
  }

  const award = cleanText(opp.award).replace(/\.$/, '')
  if (award) {
    const short = award.length > 90 ? `${award.slice(0, 87).trimEnd()}…` : award
    if (/\btuition|fee waiver|fee discount|scholarship\b/i.test(short)) {
      return 'Get tuition support through this opportunity.'
    }
    if (/\bstipend|salary|paid\b/i.test(short)) {
      return 'Earn a stipend through this opportunity.'
    }
    return `Access ${short[0].toLowerCase()}${short.slice(1)} through this opportunity.`
  }

  switch (category) {
    case 'Scholarship':
      return 'Take the next step toward your scholarship.'
    case 'Fellowship':
      return 'Take the next step toward this fellowship.'
    case 'Internship':
      return 'Gain real experience through this internship.'
    case 'Grant':
      return 'Bring your idea to life with this grant.'
    case 'Award':
      return 'Put your work forward for this award.'
    case 'Workshop':
      return 'Build practical skills through this workshop.'
    case 'Volunteer':
      return 'Make an impact through this volunteer opportunity.'
    case 'Competition':
      return 'Put your work in front of the judges.'
    case 'Conference':
    case 'Exchange':
      return 'Open the door to an international experience.'
    default:
      return 'Turn this opportunity into your next step.'
  }
}

/* -------------------------------------------------------------------------- */
/* Images, logos and categories                                               */
/* -------------------------------------------------------------------------- */

const LISTING_HOSTS = [
  'opportunitydesk.org',
  'opportunitiesforafricans.com',
  'afterschoolafrica.com',
  'scholars4dev.com',
  'globalsouthopportunities.com',
  'opportunitiescorners.com',
  'scholarshiproar.com',
  'greatyop.com',
  'oyaop.com',
  'scholarshipunion.com',
  'yournextopportunity.org',
  'worldopportunitieshub.com',
  'worldopportunitieshub.org',
  'studentcompetitions.com',
  'scholarsbee.com',
  'scholarshipdesk.com',
  'opportunityportal.com',
  'opportunitiesforyouth.org',
  'mindshipglobal.com',
  'scholarships.co.zw',
  'opendoors.to',
  'scholarshipscorner.website',
  'menterprise.africa',
]

const BLOCKED_MEDIA_HOSTS = [
  ...LISTING_HOSTS,
  'public.blob.vercel-storage.com',
  'blob.vercel-storage.com',
  'images.weserv.nl',
  'canva.com',
  'canva.cn',
  'fbcdn.net',
  'cdninstagram.com',
  'licdn.com',
  'twimg.com',
  'pinimg.com',
  'ytimg.com',
  'google.com',
  'gstatic.com',
  'googleusercontent.com',
  'duckduckgo.com',
  'icons.duckduckgo.com',
  'placehold.co',
  'via.placeholder.com',
  'dummyimage.com',
  'picsum.photos',
  'loremflickr.com',
  'gravatar.com',
]

const GENERIC_HOSTS = [
  'forms.cloud.microsoft',
  'forms.office.com',
  'docs.google.com',
  'forms.gle',
  'google.com',
  'sites.google.com',
  'link.jobjack.co.za',
  'linkedin.com',
  'facebook.com',
  'instagram.com',
  'twitter.com',
  'x.com',
  'youtube.com',
  'bit.ly',
  'tinyurl.com',
]

export function hostOf(value?: string | null): string {
  if (!value) return ''
  try {
    return new URL(value).hostname.toLowerCase().replace(/^www\./, '')
  } catch {
    return ''
  }
}

export function isListingHost(host: string): boolean {
  return LISTING_HOSTS.some((item) => host === item || host.endsWith(`.${item}`))
}

export function isBlockedMediaHost(host: string): boolean {
  const clean = cleanText(host).toLowerCase().replace(/^www\./, '')
  if (!clean) return false
  return BLOCKED_MEDIA_HOSTS.some(
    (item) => clean === item || clean.endsWith(`.${item}`) || clean.includes(item),
  )
}

export function isBlockedMediaUrl(value?: string | null): boolean {
  const raw = cleanText(value)
  if (!raw || raw.startsWith('data:image/') || raw.startsWith('/opportunity-media/')) return false
  const host = hostOf(raw)
  return Boolean(host) && isBlockedMediaHost(host)
}

export function isGenericHost(host: string): boolean {
  return GENERIC_HOSTS.some((item) => host === item || host.endsWith(`.${item}`))
}

function httpUrl(value?: string | null): string {
  const raw = cleanText(value)
  if (!raw) return ''
  try {
    const url = new URL(raw)
    return url.protocol === 'http:' || url.protocol === 'https:' ? url.toString() : ''
  } catch {
    return ''
  }
}

/**
 * Accept the image URL shapes the media pipeline / admin uploader produces:
 * remote http(s), local `/opportunity-media/...` dev storage, and compressed
 * base64 data URLs (raster uploads or generated SVG fallback cards).
 */
function loadableImageUrl(value?: string | null): string {
  const raw = cleanText(value)
  if (!raw) return ''
  if (/^data:image\/(png|jpe?g|webp|gif);base64,[a-z0-9+/=]+$/i.test(raw)) {
    return raw.length <= 4_500_000 ? raw : ''
  }
  if (/^data:image\/svg\+xml;base64,[a-z0-9+/=]+$/i.test(raw)) {
    return raw.length <= 600_000 ? raw : ''
  }
  if (/^\/opportunity-media\/[^\s]+$/i.test(raw) && !raw.includes('..')) return raw
  const http = httpUrl(raw)
  if (!http || isBlockedMediaUrl(http)) return ''
  return http
}

export interface HeroImage {
  src: string
  srcSet?: string
  alt: string
  source: string
  attribution: string
  width?: number
  height?: number
}

export function heroImage(opp: Opportunity): HeroImage | null {
  if (cleanText(opp.imageSource).toLowerCase() === 'listing') return null
  let src = loadableImageUrl(opp.imageUrl)
  if (!src) return null
  // Avoid mixed-content blocking when the app is served over HTTPS.
  if (src.startsWith('http://')) src = `https://${src.slice('http://'.length)}`

  const variants =
    opp.imageVariants && typeof opp.imageVariants === 'object'
      ? Object.entries(opp.imageVariants)
          .map(([key, value]) => {
            const width = Number(key)
            const url = loadableImageUrl(value)
            if (!url || !Number.isFinite(width) || width <= 0) return null
            return [width, url.startsWith('http://') ? `https://${url.slice(7)}` : url] as const
          })
          .filter((entry): entry is readonly [number, string] => entry !== null)
          .sort((a, b) => a[0] - b[0])
      : []
  const srcSet = variants.length ? variants.map(([w, url]) => `${url} ${w}w`).join(', ') : ''
  const width = typeof opp.imageWidth === 'number' && opp.imageWidth > 0 ? opp.imageWidth : undefined
  const height = typeof opp.imageHeight === 'number' && opp.imageHeight > 0 ? opp.imageHeight : undefined

  return {
    src,
    ...(srcSet ? { srcSet } : {}),
    alt: cleanText(opp.imageAlt) || `${opp.title} — programme image`,
    source: cleanText(opp.imageSource),
    attribution: cleanText(opp.imageAttribution),
    ...(width ? { width } : {}),
    ...(height ? { height } : {}),
  }
}

export function organizerName(opp: Opportunity): string {
  return organizerLabel(opp)
}

function sameSiteHost(a: string, b: string): boolean {
  if (!a || !b) return false
  if (a === b) return true
  const aa = a.split('.')
  const bb = b.split('.')
  return aa.length >= 2 && bb.length >= 2 && aa.slice(-2).join('.') === bb.slice(-2).join('.')
}

export function organizerLogo(opp: Opportunity): string | null {
  const explicit = loadableImageUrl(opp.organizerLogoUrl)
  if (explicit) {
    // Re-hosted pipeline logos (our Storage bucket / local media / data URLs) and
    // admin uploads were already verified as the official organiser's logo.
    const managedAsset =
      explicit.startsWith('/opportunity-media/') ||
      explicit.includes('/storage/v1/object/public/opportunity-media/') ||
      /^data:image\//i.test(explicit)
    if (managedAsset) {
      // Stored copies are still checked against blocked provenance URLs below;
      // only admin uploads/data URLs or bucket objects are accepted here.
      return explicit
    }
    const logoHost = hostOf(explicit)
    const sourceHost = hostOf(opp.sourceUrl)
    const appHost = hostOf(opp.applicationLink)
    // Never show a listing site's, blocked host's, or form host's own logo.
    const fromListingSite =
      Boolean(logoHost) && (
        isListingHost(logoHost) ||
        isBlockedMediaHost(logoHost) ||
        isGenericHost(logoHost) ||
        (Boolean(sourceHost) &&
          isListingHost(sourceHost) &&
          !sameSiteHost(logoHost, appHost))
      )
    if (!fromListingSite) return explicit
  }
  // No verified official logo -> the UI shows clean organiser initials.
  return null
}

export function organizerInitials(name: string): string {
  const words = cleanText(name)
    .replace(/[^\p{L}\p{N}\s]/gu, ' ')
    .split(/\s+/)
    .filter((word) => word && !/^(?:the|of|for|and|de|la|du)$/i.test(word))
  if (!words.length) return 'E'
  if (words.length === 1) {
    return words[0].length <= 4
      ? words[0].toUpperCase()
      : words[0].slice(0, 2).toUpperCase()
  }
  return `${words[0][0]}${words[1][0]}`.toUpperCase()
}

export function categoryKey(opp: Opportunity): string {
  return effectiveCategory(opp) ?? categoryPillLabel(opp)
}

export function categoryIcon(category: string): string {
  switch (category) {
    case 'Scholarship':
      return 'school'
    case 'Fellowship':
      return 'workspace_premium'
    case 'Internship':
      return 'business_center'
    case 'Grant':
      return 'payments'
    case 'Award':
      return 'emoji_events'
    case 'Workshop':
      return 'build'
    case 'Volunteer':
      return 'volunteer_activism'
    case 'Conference':
      return 'groups'
    case 'Competition':
      return 'emoji_events'
    case 'Exchange':
      return 'flight_takeoff'
    default:
      return 'explore'
  }
}

export function categoryTagline(category: string): string {
  switch (category) {
    case 'Scholarship':
      return 'Study funding'
    case 'Fellowship':
      return 'Leadership programme'
    case 'Internship':
      return 'Career experience'
    case 'Grant':
      return 'Project funding'
    case 'Award':
      return 'Award & recognition'
    case 'Workshop':
      return 'Hands-on learning'
    case 'Volunteer':
      return 'Service & advocacy'
    case 'Conference':
      return 'Global gathering'
    case 'Competition':
      return 'Challenge & prize'
    case 'Exchange':
      return 'International exchange'
    default:
      return 'Opportunity'
  }
}

export function resolvedDetail(opp: Opportunity) {
  return {
    about: aboutText(opp),
    benefits: benefitItems(opp),
    activities: activityItems(opp),
    keyDates: keyDateItems(opp),
    whoCanApply: eligibilityBullets(opp),
    notes: notesItems(opp),
    contactEmail: contactEmail(opp),
    documents: documentItems(opp),
    steps: applicationSteps(opp),
    headline: benefitHeadline(opp),
  }
}
