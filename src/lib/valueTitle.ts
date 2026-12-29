/*
 * Value-led opportunity titles (TypeScript mirror of scraper/quality.py).
 *
 * Every opportunity name leads with its known value:
 *   - "Fully Funded <name>" for verified full rides / explicit full-funding awards
 *   - "<amount> <ISO currency> <name>" for known monetary awards
 *
 * Keeping this on the client too means admin saves and offline/local rows follow
 * the same rule as scraped rows.
 */

export interface ValueTitleContext {
  award?: string | null
  fullRide?: boolean | null
  tags?: string[] | null
}

const CURRENCY_ALIASES: Record<string, string> = {
  'us$': 'USD', 'us $': 'USD', 'usd $': 'USD', usd: 'USD', $: 'USD',
  'us dollars': 'USD', 'us dollar': 'USD', dollars: 'USD', dollar: 'USD',
  'ca$': 'CAD', 'c$': 'CAD', cad: 'CAD', 'canadian dollars': 'CAD',
  'au$': 'AUD', 'a$': 'AUD', aud: 'AUD', 'australian dollars': 'AUD',
  'sg$': 'SGD', 's$': 'SGD', sgd: 'SGD',
  'hk$': 'HKD', hkd: 'HKD',
  'nz$': 'NZD', nzd: 'NZD',
  'nt$': 'TWD', ntd: 'TWD', twd: 'TWD',
  chf: 'CHF', 'swiss francs': 'CHF', 'swiss franc': 'CHF',
  sek: 'SEK', nok: 'NOK', dkk: 'DKK',
  '£': 'GBP', gbp: 'GBP', 'british pounds': 'GBP', 'british pound': 'GBP',
  pounds: 'GBP', pound: 'GBP',
  '€': 'EUR', eur: 'EUR', euros: 'EUR', euro: 'EUR',
  '¥': 'JPY', jpy: 'JPY', yen: 'JPY',
  cny: 'CNY', rmb: 'CNY', yuan: 'CNY', '元': 'CNY',
  '₩': 'KRW', krw: 'KRW',
  '₹': 'INR', inr: 'INR', 'rs.': 'INR', rs: 'INR', rupees: 'INR', rupee: 'INR',
  '₦': 'NGN', ngn: 'NGN', naira: 'NGN',
  kes: 'KES', ksh: 'KES', shillings: 'KES', shilling: 'KES',
  ghs: 'GHS', 'gh₵': 'GHS', cedis: 'GHS', cedi: 'GHS',
  zar: 'ZAR', rand: 'ZAR',
  ils: 'ILS', nis: 'ILS', '₪': 'ILS', shekels: 'ILS', shekel: 'ILS',
  idr: 'IDR', rp: 'IDR',
  thb: 'THB', baht: 'THB',
  myr: 'MYR', rm: 'MYR',
  php: 'PHP', '₱': 'PHP',
  pkr: 'PKR',
  rwf: 'RWF', ugx: 'UGX', tzs: 'TZS', zmw: 'ZMW', mwk: 'MWK',
  bwp: 'BWP', nad: 'NAD', mzn: 'MZN',
  brl: 'BRL', 'r$': 'BRL',
  mxn: 'MXN',
  try: 'TRY', '₺': 'TRY',
  aed: 'AED', sar: 'SAR', qar: 'QAR', egp: 'EGP',
  mad: 'MAD', dzd: 'DZD', tnd: 'TND',
  'â‚¬': 'EUR', 'â‚¦': 'NGN', 'â‚¹': 'INR', 'Â£': 'GBP',
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function currencyAlt(): string {
  const parts = Object.keys(CURRENCY_ALIASES)
    .sort((a, b) => b.length - a.length)
    .map((key) => {
      let escaped = escapeRegExp(key)
      if (/^[a-z]/i.test(key)) escaped = `(?<![A-Za-z])${escaped}`
      if (/[a-z]|\.$/i.test(key)) escaped = `${escaped}(?![A-Za-z])`
      return escaped
    })
  return `(?:${parts.join('|')})`
}

const TITLE_NUM = '(?:\\d{1,3}(?:,\\d{3})+|\\d+)(?:\\.\\d+)?'
const TITLE_MAG = '(?:\\s*(?:million|billion|thousand|k)\\b)?'
const CURRENCY_ALT = currencyAlt()
const AMOUNT_RE = new RegExp(
  `(?:(?<cur1>${CURRENCY_ALT})\\s?(?<num1>${TITLE_NUM}${TITLE_MAG}\\+?)|(?<num2>${TITLE_NUM}${TITLE_MAG}\\+?)\\s*(?<cur2>${CURRENCY_ALT}))`,
  'gi',
)
const BARE_RANGE_RE = /^\s*(?:[-–—]|\bto\b)\s*(?<num>(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:\s*(?:million|billion|thousand|k)\b)?\+?)/i
const PARTIAL_RE =
  /\b(?:partially[\s-]?funded|partial[\s-]?funding|partial\s+scholarships?|part\s+or\s+all|small\s+number\s+of\s+fully[\s-]?funded|some\s+fully[\s-]?funded|full\s+or\s+partial|partial\s+or\s+full)\b/i
const FULL_START_RE =
  /^\s*(?:a\s+|the\s+|this\s+)?(?:fully[\s-]?funded|full[\s-]?funding|full[\s-]?ride|full\s+scholarship|full\s+financial\s+support)\b/i
const FULL_PRIMARY_RE = /^\s*(?:a\s+|the\s+)?full\s+scholarship\s+cover(?:s|ing)\b/i
const FULL_IS_RE =
  /\b(?:scholarship|programme|program|fellowship|opportunity|position|place|places|training|internship|participation|exchange|workshop|course|degree|phd|studentship|study)\s+(?:is|are)\s+fully[\s-]?funded\b/i
const FULL_SPOTS_RE = /\bfully[\s-]?funded\s+(?:spots?|places?|recipients?|delegates?)\b/i
const FULL_TAGS = new Set(['fully funded', 'fully-funded', 'full funding', 'full scholarship', 'full ride'])
const VALUE_PREFIX_RE =
  /^(?:Fully Funded|(?:Up to )?\d[\d,]*(?:\.\d+)?\+?(?:–\d[\d,]*(?:\.\d+)?\+?)?(?: (?:million|billion|thousand|k))? [A-Z]{3}(?:\/(?:year|month|week|day|hour))?) /

function cleanText(value: unknown): string {
  return String(value ?? '').replace(/\s+/g, ' ').trim()
}

function currencyCode(raw: string): string {
  const key = raw.replace(/\s+/g, ' ').trim().toLowerCase()
  return CURRENCY_ALIASES[key] ?? raw.trim().toUpperCase()
}

function formatNumber(raw: string): string {
  let value = cleanText(raw)
  const plus = value.endsWith('+')
  if (plus) value = value.slice(0, -1).trim()
  const m = value.match(/^(.*?)(?:\s+(million|billion|thousand|k))?$/i)
  let core = m?.[1] ?? value
  const magnitude = m?.[2]
  if (/^\d{1,3}\.\d{3}$/.test(core)) core = core.replace('.', '')
  if (core.includes('.')) {
    const [head, tail] = core.split('.', 1 + 1)
    core = `${Number(head.replace(/,/g, '')).toLocaleString('en-US')}.${tail}`
  } else {
    core = Number(core.replace(/,/g, '')).toLocaleString('en-US')
  }
  return `${core}${magnitude ? ` ${magnitude.toLowerCase()}` : ''}${plus ? '+' : ''}`
}

interface AmountMatch {
  start: number
  end: number
  amount: string
  currency: string
}

function collectAmounts(text: string): AmountMatch[] {
  const out: AmountMatch[] = []
  AMOUNT_RE.lastIndex = 0
  for (const match of text.matchAll(AMOUNT_RE)) {
    const groups = match.groups ?? {}
    const start = match.index ?? 0
    const end = start + match[0].length
    const before = text.slice(Math.max(0, start - 80), start)
    const after = text.slice(end, end + 30)
    if (/(?:application|registration|entry)\s+fee\b/i.test(after)) continue
    if (/(?:application|registration|entry)\s+fee(?:\s+of)?\s*$/i.test(before.slice(-30))) continue
    if (/weekly\s+contribution/i.test(before)) continue
    if (/tuition\s+is\s*$/i.test(before.slice(-20))) continue
    if (/(?:applicants?|you)\s+(?:will\s+)?pay\s*$/i.test(before.slice(-30))) continue
    if (/^\s*program(?:me)?\s+fee\b/i.test(after) && /waiv/i.test(before.slice(-50))) continue
    if (groups.cur1) {
      out.push({ start, end, amount: formatNumber(groups.num1 ?? ''), currency: currencyCode(groups.cur1) })
    } else {
      out.push({ start, end, amount: formatNumber(groups.num2 ?? ''), currency: currencyCode(groups.cur2 ?? '') })
    }
  }
  return out
}

export function extractFundingAmount(award: unknown): string {
  const text = cleanText(award)
  if (!text) return ''
  const matches = collectAmounts(text)
  if (matches.length === 0) return ''
  const first = matches[0]
  let amount = first.amount
  let firstEnd = first.end
  let isRange = false
  const before = text.slice(Math.max(0, first.start - 32), first.start)
  if (matches.length > 1) {
    const second = matches[1]
    const gap = text.slice(firstEnd, second.start)
    const rangeGap =
      /^\s*(?:[-–—]|\bto\b)\s*$/i.test(gap) ||
      (/between\s*$/i.test(before) && /^\s*and\s*$/i.test(gap))
    if (rangeGap && second.currency === first.currency) {
      amount = `${amount.replace(/\+$/, '')}–${second.amount.replace(/\+$/, '')}`
      firstEnd = second.end
      isRange = true
    }
  }
  if (!isRange) {
    const bare = text.slice(firstEnd).match(BARE_RANGE_RE)
    if (bare?.groups?.num) {
      amount = `${amount.replace(/\+$/, '')}–${formatNumber(bare.groups.num).replace(/\+$/, '')}`
      firstEnd += bare[0].length
      isRange = true
    }
  }
  const qualifier =
    !isRange && /\b(?:up\s+to|max(?:imum)?(?:\s+of)?|as\s+much\s+as)\s*$/i.test(before)
      ? 'Up to '
      : ''
  const after = text.slice(firstEnd, firstEnd + 22)
  const unitMatch = after.match(
    /^\s*(?:(?:\/|per\s+)(year|month|week|day|hour|mo)\b|(annually|monthly|weekly|daily|hourly)\b)/i,
  )
  let period = ''
  if (unitMatch) {
    const raw = (unitMatch[1] ?? unitMatch[2] ?? '').toLowerCase()
    const unit = { mo: 'month', annually: 'year', monthly: 'month', weekly: 'week', daily: 'day', hourly: 'hour' }[raw] ?? raw
    period = `/${unit}`
  }
  return `${qualifier}${amount} ${first.currency}${period}`.trim()
}

export function isFullyFundedOpportunity(opp: ValueTitleContext): boolean {
  if (opp.fullRide) return true
  const tags = (opp.tags ?? []).map((tag) => cleanText(tag).toLowerCase()).filter(Boolean)
  const partialTag = tags.some((tag) => tag.includes('partial'))
  const fullTag = tags.some((tag) => FULL_TAGS.has(tag))
  const award = cleanText(opp.award)
  const partialAward = PARTIAL_RE.test(award)
  const primaryFull = FULL_PRIMARY_RE.test(award)
  if (fullTag && !partialTag && !(partialAward && !primaryFull)) return true
  if (award) {
    if (FULL_START_RE.test(award)) {
      if (FULL_SPOTS_RE.test(award)) return false
      if (/\b(?:partial|partially)\b/i.test(award.slice(0, 100)) && !primaryFull) return false
      return true
    }
    if (FULL_IS_RE.test(award) && !partialAward) return true
  }
  return false
}

export function fundingValueLabel(opp: ValueTitleContext): string {
  if (isFullyFundedOpportunity(opp)) return 'Fully Funded'
  return extractFundingAmount(opp.award)
}

export function stripValuePrefix(title: unknown): string {
  let text = cleanText(title)
  while (true) {
    const match = text.match(VALUE_PREFIX_RE)
    if (!match) return text
    text = text.slice(match[0].length).trim()
  }
}

export function formatValueLedTitle(title: unknown, opp: ValueTitleContext): string {
  const base = stripValuePrefix(title)
  const label = fundingValueLabel(opp)
  if (!base) return label
  return label ? `${label} ${base}` : base
}
