/*
 * Canonical country names used by the profile pickers and the matching engine.
 * African countries come first because Eureka's primary audience is African
 * students; the remaining list covers common host/partner countries.
 */

export const AFRICAN_COUNTRIES = [
  'Algeria', 'Angola', 'Benin', 'Botswana', 'Burkina Faso', 'Burundi', 'Cabo Verde',
  'Cameroon', 'Central African Republic', 'Chad', 'Comoros', "Côte d'Ivoire",
  'Democratic Republic of the Congo', 'Djibouti', 'Egypt', 'Equatorial Guinea',
  'Eritrea', 'Eswatini', 'Ethiopia', 'Gabon', 'Gambia', 'Ghana', 'Guinea',
  'Guinea-Bissau', 'Kenya', 'Lesotho', 'Liberia', 'Libya', 'Madagascar', 'Malawi',
  'Mali', 'Mauritania', 'Mauritius', 'Morocco', 'Mozambique', 'Namibia', 'Niger',
  'Nigeria', 'Republic of the Congo', 'Rwanda', 'São Tomé and Príncipe', 'Senegal',
  'Seychelles', 'Sierra Leone', 'Somalia', 'South Africa', 'South Sudan', 'Sudan',
  'Tanzania', 'Togo', 'Tunisia', 'Uganda', 'Zambia', 'Zimbabwe',
] as const

export const OTHER_COUNTRIES = [
  'Afghanistan', 'Argentina', 'Australia', 'Austria', 'Bahrain', 'Bangladesh',
  'Belgium', 'Bolivia', 'Brazil', 'Brunei', 'Bulgaria', 'Cambodia', 'Canada',
  'Chile', 'China', 'Colombia', 'Costa Rica', 'Croatia', 'Cuba', 'Cyprus',
  'Czechia', 'Denmark', 'Dominican Republic', 'Ecuador', 'El Salvador', 'Estonia',
  'Fiji', 'Finland', 'France', 'Georgia', 'Germany', 'Greece', 'Guatemala', 'Haiti',
  'Honduras', 'Hong Kong', 'Hungary', 'Iceland', 'India', 'Indonesia', 'Iran', 'Iraq',
  'Ireland', 'Israel', 'Italy', 'Jamaica', 'Japan', 'Jordan', 'Kazakhstan', 'Kuwait',
  'Kyrgyzstan', 'Laos', 'Latvia', 'Lebanon', 'Lithuania', 'Luxembourg', 'Malaysia',
  'Maldives', 'Malta', 'Mexico', 'Moldova', 'Mongolia', 'Montenegro', 'Myanmar',
  'Nepal', 'Netherlands', 'New Zealand', 'North Macedonia', 'Norway', 'Oman',
  'Pakistan', 'Palestine', 'Panama', 'Papua New Guinea', 'Paraguay', 'Peru',
  'Philippines', 'Poland', 'Portugal', 'Qatar', 'Romania', 'Russia', 'Saudi Arabia',
  'Serbia', 'Singapore', 'Slovakia', 'Slovenia', 'South Korea', 'Spain', 'Sri Lanka',
  'Sweden', 'Switzerland', 'Syria', 'Taiwan', 'Tajikistan', 'Thailand',
  'Trinidad and Tobago', 'Türkiye', 'Uganda', 'Ukraine', 'United Arab Emirates',
  'United Kingdom', 'United States', 'Uruguay', 'Uzbekistan', 'Venezuela', 'Vietnam',
  'Yemen', 'Other',
]

export const COUNTRY_OPTIONS = [
  ...AFRICAN_COUNTRIES,
  ...OTHER_COUNTRIES.filter((c) => !(AFRICAN_COUNTRIES as readonly string[]).includes(c)),
]

const AFRICA_SET = new Set<string>(AFRICAN_COUNTRIES.map((c) => c.toLowerCase()))

const ALIASES: Record<string, string> = {
  usa: 'United States',
  'u.s.': 'United States',
  'u.s.a.': 'United States',
  us: 'United States',
  'united states of america': 'United States',
  america: 'United States',
  uk: 'United Kingdom',
  'u.k.': 'United Kingdom',
  'great britain': 'United Kingdom',
  britain: 'United Kingdom',
  england: 'United Kingdom',
  uae: 'United Arab Emirates',
  'south korea': 'South Korea',
  'republic of korea': 'South Korea',
  'ivory coast': "Côte d'Ivoire",
  'cote d ivoire': "Côte d'Ivoire",
  'cote d’ivoire': "Côte d'Ivoire",
  drc: 'Democratic Republic of the Congo',
  'dr congo': 'Democratic Republic of the Congo',
  'democratic republic of congo': 'Democratic Republic of the Congo',
  congo: 'Republic of the Congo',
  'republic of congo': 'Republic of the Congo',
  tanzania: 'Tanzania',
  'united republic of tanzania': 'Tanzania',
  'cabo verde': 'Cabo Verde',
  'cape verde': 'Cabo Verde',
  swaziland: 'Eswatini',
  'the gambia': 'Gambia',
  'türkiye': 'Türkiye',
  turkey: 'Türkiye',
  'czech republic': 'Czechia',
  'russian federation': 'Russia',
  'viet nam': 'Vietnam',
  'hong kong sar': 'Hong Kong',
  global: 'Global',
  worldwide: 'Global',
  'any country': 'Global',
  'all countries': 'Global',
  international: 'Global',
  any: 'Global',
  'african countries': 'Africa',
  'africa': 'Africa',
  'sub-saharan africa': 'Africa',
  'sub saharan africa': 'Africa',
}

/** Normalize a country string to its canonical English name. */
export function normalizeCountry(value?: string | null): string {
  if (!value) return ''
  const clean = value.trim().replace(/\s+/g, ' ')
  if (!clean) return ''
  const key = clean.toLowerCase().replace(/[.]/g, '').replace(/\s+/g, ' ')
  const alias = ALIASES[key] ?? ALIASES[clean.toLowerCase()]
  if (alias) return alias
  const found = COUNTRY_OPTIONS.find((c) => c.toLowerCase() === clean.toLowerCase())
  if (found) return found
  if (key === 'global' || key === 'worldwide') return 'Global'
  // Already canonical-looking
  return clean.replace(/\b\w/g, (m) => m.toUpperCase())
}

export function isAfricanCountry(value?: string | null): boolean {
  const c = normalizeCountry(value)
  return AFRICA_SET.has(c.toLowerCase())
}

export function isGlobalCountry(value?: string | null): boolean {
  return normalizeCountry(value) === 'Global'
}

/** Distinct canonical places a student is connected to (residence, origin, nationality). */
export function profileCountries(input: {
  countryOfOrigin?: string
  countryOfResidence?: string
  nationality?: string
}): string[] {
  return [...new Set(
    [input.countryOfResidence, input.countryOfOrigin, input.nationality]
      .map((c) => normalizeCountry(c))
      .filter(Boolean),
  )]
}
