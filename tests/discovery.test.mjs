import test from 'node:test'
import assert from 'node:assert/strict'
import {
  PAGE_SIZE,
  MAX_ALL_OPPORTUNITIES,
  MAX_FEATURED_OPPORTUNITIES,
  MAX_CLOSING_SOON_OPPORTUNITIES,
  MAX_RECENTLY_ADDED_OPPORTUNITIES,
  DISCOVERY_PREVIEW_COUNT,
  CLOSING_SOON_DAYS,
  CATEGORY_OPTIONS,
  QUICK_CATEGORY_IDS,
  FUNDING_OPTIONS,
  AUDIENCE_OPTIONS,
  DEADLINE_OPTIONS,
  SORT_OPTIONS,
  COLLECTION_LABELS,
  daysLeft,
  isExpired,
  getOpenOpportunities,
  fundingTier,
  effectiveCategory,
  matchesCategory,
  matchesAudience,
  searchText,
  parseDiscoveryParams,
  buildDiscoveryParams,
  hasActiveCriteria,
  filterOpportunities,
  sortOpportunities,
  isClosingSoon,
  splitCollections,
  allOpportunities,
  countOpenOpportunities,
  getCollectionResults,
  paginate,
  getPageItems,
  deadlineLabel,
  locationLabel,
  organizerLabel,
  categoryPillLabel,
} from '../src/lib/discovery.ts'

const NOW = new Date('2026-12-29T12:00:00Z')
const DAY_MS = 24 * 60 * 60 * 1000

function isoFromNow(days) {
  const start = Date.UTC(NOW.getUTCFullYear(), NOW.getUTCMonth(), NOW.getUTCDate())
  return new Date(start + days * DAY_MS).toISOString().slice(0, 10)
}

function makeOpp(overrides = {}) {
  return {
    id: 'opp-base',
    title: 'Opportunity',
    summary: '',
    award: '',
    awardIcon: '',
    match: 0,
    tags: [],
    daysLeft: 0,
    deadline: '',
    deadlineDate: undefined,
    deadlineStatus: 'fixed',
    published: true,
    ...overrides,
  }
}

function emptyFilters(overrides = {}) {
  return {
    q: '',
    categories: [],
    funding: [],
    audiences: [],
    deadlines: [],
    sort: 'default',
    collection: null,
    page: 1,
    ...overrides,
  }
}

const ids = (list) => list.map((opp) => opp.id)

test('constants and option labels match the public discovery configuration', () => {
  assert.equal(PAGE_SIZE, 20)
  assert.equal(MAX_ALL_OPPORTUNITIES, 200)
  assert.equal(CLOSING_SOON_DAYS, 10)
  assert.deepEqual(
    CATEGORY_OPTIONS.map((o) => [o.id, o.label]),
    [
      ['Scholarship', 'Scholarships'],
      ['Fellowship', 'Fellowships'],
      ['Grant', 'Grants'],
      ['Internship', 'Internships'],
      ['Award', 'Award'],
      ['Competition', 'Competitions'],
      ['Conference', 'Conferences'],
      ['Workshop', 'Workshops'],
      ['Exchange', 'Exchanges'],
      ['Volunteer', 'Volunteer'],
    ],
  )
  assert.equal(
    CATEGORY_OPTIONS.every((option) => typeof option.description === 'string' && option.description.length > 20),
    true,
  )
  assert.deepEqual(QUICK_CATEGORY_IDS, [
    'Scholarship',
    'Fellowship',
    'Internship',
    'Grant',
    'Award',
    'Conference',
    'Workshop',
    'Volunteer',
  ])
  assert.deepEqual(FUNDING_OPTIONS.map((o) => o.label), [
    'Fully funded',
    'Partially funded',
    'Unfunded',
  ])
  assert.deepEqual(AUDIENCE_OPTIONS.map((o) => o.label), [
    'High school students',
    'Undergraduate students',
    'Graduate students',
    'Early-career professionals',
    'Youth (35 & under)',
    'Women & girls',
  ])
  assert.deepEqual(DEADLINE_OPTIONS.map((o) => o.id), [
    'week',
    'month',
    'three-months',
    'six-months',
  ])
  assert.deepEqual(SORT_OPTIONS.map((o) => o.id), [
    'default',
    'newest',
    'oldest',
    'closing-soonest',
    'closing-latest',
  ])
  assert.deepEqual(COLLECTION_LABELS, {
    featured: 'Featured opportunities',
    closing: 'Closing soon',
    recent: 'Recently added',
    all: 'All opportunities',
  })
})

test('daysLeft uses UTC calendar days and isExpired flags past dates only', () => {
  assert.equal(daysLeft(isoFromNow(0), NOW), 0)
  assert.equal(daysLeft(isoFromNow(10), NOW), 10)
  assert.equal(daysLeft(isoFromNow(-1), NOW), -1)
  assert.equal(daysLeft('2026-12-30T23:59:00Z', NOW), 1)
  assert.equal(daysLeft(undefined, NOW), null)
  assert.equal(daysLeft(null, NOW), null)
  assert.equal(daysLeft('', NOW), null)
  assert.equal(daysLeft('rolling', NOW), null)
  assert.equal(daysLeft('not-a-date', NOW), null)
  assert.equal(daysLeft('2026-13-01', NOW), null)

  assert.equal(isExpired(isoFromNow(-1), NOW), true)
  assert.equal(isExpired(isoFromNow(0), NOW), false)
  assert.equal(isExpired(isoFromNow(5), NOW), false)
  assert.equal(isExpired(undefined, NOW), false)
  assert.equal(isExpired('rolling', NOW), false)
})

test('getOpenOpportunities keeps rolling and future items, drops expired and unpublished', () => {
  const opps = [
    makeOpp({ id: 'today', deadlineDate: isoFromNow(0) }),
    makeOpp({ id: 'future', deadlineDate: isoFromNow(40) }),
    makeOpp({ id: 'rolling', deadline: 'Rolling', deadlineDate: undefined }),
    makeOpp({ id: 'expired', deadlineDate: isoFromNow(-1) }),
    makeOpp({ id: 'draft', deadlineDate: isoFromNow(10), published: false }),
  ]
  assert.deepEqual(ids(getOpenOpportunities(opps, NOW)), ['today', 'future', 'rolling'])
})

test('isClosingSoon includes exact 10-day boundary and excludes 11 days, expired, rolling, unpublished', () => {
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: isoFromNow(0) }), NOW), true)
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: isoFromNow(10) }), NOW), true)
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: isoFromNow(11) }), NOW), false)
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: isoFromNow(-1) }), NOW), false)
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: undefined, deadline: 'Rolling' }), NOW), false)
  assert.equal(isClosingSoon(makeOpp({ deadlineDate: isoFromNow(5), published: false }), NOW), false)
})

test('fundingTier handles full rides, support signals, evidence, and negative overrides', () => {
  assert.equal(fundingTier(makeOpp({ fullRide: true, award: 'Unpaid volunteer role' })), 'fully')
  assert.equal(fundingTier(makeOpp({ award: '$5,000 stipend' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'Fully funded programme' })), 'fully')
  assert.equal(fundingTier(makeOpp({ tags: ['Fully Funded'] })), 'fully')
  assert.equal(
    fundingTier(makeOpp({ award: 'Full-ride scholarship (not full-ride: housing and meals excluded)' })),
    'partial',
  )
  assert.equal(
    fundingTier(makeOpp({ evidence: { funding: { quote: 'Fully funded exchange covering flights and housing' } } })),
    'fully',
  )
  assert.equal(fundingTier(makeOpp({ award: 'Travel grant for flights' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'Grant of $10,000' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'Accommodation and meals included' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'Application fee waiver available' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'No fee to participate' })), 'partial')
  assert.equal(fundingTier(makeOpp({ award: 'Free training programme' })), 'partial')
  assert.equal(fundingTier(makeOpp({ evidence: { funding: { quote: 'Travel costs covered' } } })), 'partial')
  assert.equal(fundingTier(makeOpp({ evidence: { funding: 'Monthly stipend provided' } })), 'partial')

  assert.equal(fundingTier(makeOpp({ award: 'Free' })), 'none')
  assert.equal(fundingTier(makeOpp({ award: 'Certificate of participation' })), 'none')
  assert.equal(fundingTier(makeOpp({ award: 'Unpaid internship' })), 'none')
  assert.equal(fundingTier(makeOpp({ award: 'Self-funded exchange with scholarship' })), 'none')
  assert.equal(fundingTier(makeOpp({ award: 'No funding available, stipend not included' })), 'none')
  assert.equal(
    fundingTier(
      makeOpp({
        title: 'Leadership Fellowship',
        award: 'Leadership programme',
        tags: ['Fellowship'],
        category: 'Fellowship',
      }),
    ),
    'none',
  )
  assert.equal(
    fundingTier(
      makeOpp({
        title: 'Grant writing workshop',
        award: 'Certificate of completion',
        tags: ['Grant'],
        category: 'Grant',
      }),
    ),
    'none',
  )
  assert.equal(
    fundingTier(makeOpp({ award: 'The grant does not provide a stipend' })),
    'none',
  )
  assert.equal(
    fundingTier(makeOpp({ award: 'This scholarship does not cover travel' })),
    'partial',
  )
})

test('effectiveCategory and matchesCategory normalize plurals and handle Exchange mentions', () => {
  assert.equal(effectiveCategory(makeOpp({ category: 'scholarships' })), 'Scholarship')
  assert.equal(effectiveCategory(makeOpp({ category: '  Fellowship ' })), 'Fellowship')
  assert.equal(effectiveCategory(makeOpp({ category: 'Internships' })), 'Internship')
  assert.equal(effectiveCategory(makeOpp({ category: 'grant' })), 'Grant')
  assert.equal(effectiveCategory(makeOpp({ category: 'Conferences' })), 'Conference')
  assert.equal(effectiveCategory(makeOpp({ category: 'competition' })), 'Competition')
  assert.equal(effectiveCategory(makeOpp({ category: 'Exchanges' })), 'Exchange')
  assert.equal(effectiveCategory(makeOpp({ category: 'Unknown' })), null)
  assert.equal(
    effectiveCategory(makeOpp({ title: 'Semester exchange programme' })),
    'Exchange',
  )
  assert.equal(
    effectiveCategory(makeOpp({ title: 'Summer programme', tags: ['Student Exchange'] })),
    'Exchange',
  )

  const fellowshipExchange = makeOpp({
    id: 'fe',
    title: 'Exchange semester fellowship',
    category: 'Fellowship',
    tags: ['Leadership'],
  })
  assert.equal(effectiveCategory(fellowshipExchange), 'Fellowship')
  assert.equal(matchesCategory(fellowshipExchange, 'Fellowship'), true)
  assert.equal(matchesCategory(fellowshipExchange, 'Exchange'), true)
  assert.equal(matchesCategory(fellowshipExchange, 'Grant'), false)

  const tagExchange = makeOpp({ id: 'te', title: 'Global leadership', tags: ['Exchange'] })
  assert.equal(matchesCategory(tagExchange, 'Exchange'), true)
  assert.equal(effectiveCategory(tagExchange), 'Exchange')

  // Award category + award/prize mentions (title or tag) both match Award.
  assert.equal(effectiveCategory(makeOpp({ category: 'Award' })), 'Award')
  assert.equal(effectiveCategory(makeOpp({ category: 'Awards' })), 'Award')
  assert.equal(effectiveCategory(makeOpp({ category: 'award' })), 'Award')
  assert.equal(matchesCategory(makeOpp({ category: 'Competition', title: 'Commonwealth Youth Awards' }), 'Award'), true)
  assert.equal(matchesCategory(makeOpp({ category: 'Grant', tags: ['Awards'] }), 'Award'), true)
  assert.equal(matchesCategory(makeOpp({ category: 'Competition', title: 'Essay Contest' }), 'Award'), false)
  assert.equal(matchesCategory(makeOpp({ category: 'Scholarship', tags: ['Automatic Award'] }), 'Award'), false)

  // New Workshop and Volunteer categories normalize from plural/verb variants.
  assert.equal(effectiveCategory(makeOpp({ category: 'workshops' })), 'Workshop')
  assert.equal(effectiveCategory(makeOpp({ category: 'volunteering' })), 'Volunteer')
  assert.equal(matchesCategory(makeOpp({ category: 'Workshop' }), 'Workshop'), true)
  assert.equal(matchesCategory(makeOpp({ category: 'Volunteer' }), 'Volunteer'), true)
})

test('parseDiscoveryParams keeps legacy Awards URLs working and accepts new categories', () => {
  assert.deepEqual(
    parseDiscoveryParams(new URLSearchParams('category=Awards')).categories,
    ['Award'],
  )
  assert.deepEqual(
    parseDiscoveryParams(new URLSearchParams('category=Workshop,Volunteer')).categories,
    ['Workshop', 'Volunteer'],
  )
  assert.equal(
    buildDiscoveryParams(emptyFilters({ categories: ['Award'] })).get('category'),
    'Award',
  )
})

test('matchesAudience covers education levels, youth age, and women', () => {
  const allLevels = makeOpp({ eligibility: { educationLevels: ['All Levels'] } })
  assert.equal(matchesAudience(allLevels, 'high-school'), true)
  assert.equal(matchesAudience(allLevels, 'undergraduate'), true)
  assert.equal(matchesAudience(allLevels, 'graduate'), true)
  assert.equal(matchesAudience(allLevels, 'early-career'), true)
  assert.equal(matchesAudience(allLevels, 'youth'), false)
  assert.equal(matchesAudience(allLevels, 'women'), false)

  assert.equal(
    matchesAudience(makeOpp({ eligibility: { educationLevels: ['High School'] } }), 'high-school'),
    true,
  )
  assert.equal(
    matchesAudience(makeOpp({ eligibility: { educationLevels: ['high school'] } }), 'high-school'),
    true,
  )
  assert.equal(
    matchesAudience(
      makeOpp({ eligibility: { educationLevels: ['High School'] } }),
      'undergraduate',
    ),
    false,
  )
  assert.equal(
    matchesAudience(
      makeOpp({ eligibility: { educationLevels: ['Undergraduate'] } }),
      'undergraduate',
    ),
    true,
  )
  assert.equal(
    matchesAudience(makeOpp({ eligibility: { educationLevels: ['Masters'] } }), 'graduate'),
    true,
  )
  assert.equal(
    matchesAudience(makeOpp({ eligibility: { educationLevels: ['PhD'] } }), 'graduate'),
    true,
  )
  assert.equal(
    matchesAudience(
      makeOpp({ eligibility: { educationLevels: ['Early Career'] } }),
      'early-career',
    ),
    true,
  )
  assert.equal(
    matchesAudience(
      makeOpp({ eligibility: { educationLevels: ['Early-Career Professionals'] } }),
      'early-career',
    ),
    true,
  )

  assert.equal(matchesAudience(makeOpp({ eligibility: { ageMin: 18, ageMax: 35 } }), 'youth'), true)
  assert.equal(matchesAudience(makeOpp({ eligibility: { ageMin: 18, ageMax: 36 } }), 'youth'), false)
  assert.equal(matchesAudience(makeOpp({ eligibility: { ageMax: null } }), 'youth'), false)
  assert.equal(matchesAudience(makeOpp({}), 'youth'), false)

  assert.equal(matchesAudience(makeOpp({ eligibility: { gender: 'Female' } }), 'women'), true)
  assert.equal(matchesAudience(makeOpp({ eligibility: { gender: 'female ' } }), 'women'), true)
  assert.equal(matchesAudience(makeOpp({ eligibility: { gender: 'Male' } }), 'women'), false)
  assert.equal(matchesAudience(makeOpp({}), 'women'), false)
})

test('searchText includes organizer, eligibility, notes, and evidence quotes', () => {
  const opp = makeOpp({
    title: 'Climate Leaders Fellowship',
    summary: 'Mentorship for young innovators',
    category: 'Fellowship',
    organizer: 'Green Future Fund',
    sourceName: 'Opportunity Radar',
    award: 'Leadership programme',
    tags: ['Climate', 'Africa'],
    eligibility: {
      countries: ['Kenya'],
      nationalities: ['Kenyan'],
      educationLevels: ['Undergraduate'],
      majors: ['Environmental Science'],
      interests: ['Renewable Energy'],
      notes: ['Community project required'],
    },
    evidence: {
      deadline: { quote: 'Applications close via portal' },
      eligibility: { quote: 'Open to East African residents' },
      funding: { quote: 'Travel grant included' },
      application: 'Submit essay and transcript',
      open_status: { quote: 'Verified open last week' },
      ignored_key: { quote: 'Should not appear' },
    },
  })
  const text = searchText(opp)
  assert.equal(text, text.toLowerCase())
  for (const needle of [
    'climate leaders fellowship',
    'green future fund',
    'opportunity radar',
    'kenya',
    'environmental science',
    'renewable energy',
    'community project required',
    'applications close via portal',
    'open to east african residents',
    'travel grant included',
    'submit essay and transcript',
    'verified open last week',
  ]) {
    assert.ok(text.includes(needle), `expected searchText to include "${needle}"`)
  }
  assert.equal(text.includes('should not appear'), false)
})

test('filterOpportunities keyword search requires every token (AND) across fields', () => {
  const opps = [
    makeOpp({
      id: 'climate-africa',
      title: 'Climate Leaders Fellowship',
      summary: 'Mentorship for young innovators',
      category: 'Fellowship',
      organizer: 'Green Future Fund',
      tags: ['Climate'],
      eligibility: {
        countries: ['Kenya'],
        educationLevels: ['Undergraduate'],
        notes: ['Community project required'],
      },
      evidence: { application: { quote: 'Submit essay and transcript' } },
      deadlineDate: isoFromNow(40),
    }),
    makeOpp({
      id: 'health-women',
      title: 'Health Scholarship for Women',
      summary: 'Graduate study in public health',
      category: 'Scholarship',
      organizer: 'Health Org',
      tags: ['Health'],
      eligibility: { countries: ['Kenya'], educationLevels: ['Masters'], gender: 'female' },
      deadlineDate: isoFromNow(20),
    }),
    makeOpp({
      id: 'arts-youth',
      title: 'Arts Residency',
      summary: 'Creative residency',
      category: 'Grant',
      tags: ['Arts'],
      eligibility: { countries: ['Ghana'], educationLevels: ['All Levels'], ageMax: 30 },
      deadlineDate: isoFromNow(5),
    }),
  ]

  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ q: 'climate kenya' }), NOW)),
    ['climate-africa'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ q: 'KENYA essay' }), NOW)),
    ['climate-africa'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ q: 'green community' }), NOW)),
    ['climate-africa'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ q: 'kenya' }), NOW)).sort(),
    ['climate-africa', 'health-women'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ q: 'kenya scholarship' }), NOW)),
    ['health-women'],
  )
  assert.deepEqual(filterOpportunities(opps, emptyFilters({ q: 'nonexistent token' }), NOW), [])
})

test('multi-select categories are OR within the group and AND across groups', () => {
  const opps = [
    makeOpp({
      id: 'fs',
      title: 'Future Scholars',
      category: 'Scholarship',
      fullRide: true,
      deadlineDate: isoFromNow(5),
      tags: ['STEM'],
      eligibility: { educationLevels: ['High School'], countries: ['Kenya'] },
    }),
    makeOpp({
      id: 'wg',
      title: 'Women in Governance',
      category: 'Fellowship',
      award: '$3,000 stipend',
      deadlineDate: isoFromNow(20),
      tags: ['Leadership'],
      eligibility: { educationLevels: ['Masters'], gender: 'Female', countries: ['Kenya'] },
    }),
    makeOpp({
      id: 'ui',
      title: 'Unpaid Internship',
      category: 'Internship',
      award: 'Unpaid',
      deadlineDate: isoFromNow(40),
      tags: ['Media'],
      eligibility: { educationLevels: ['Undergraduate'], countries: ['Nigeria'] },
    }),
    makeOpp({
      id: 'gr',
      title: 'Community Grant',
      category: 'Grant',
      award: 'Grant of $10,000',
      deadlineDate: isoFromNow(80),
      tags: ['Arts'],
      eligibility: { educationLevels: ['All Levels'], countries: ['Ghana'], ageMax: 30 },
    }),
  ]

  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ categories: ['Scholarship', 'Grant'] }), NOW)),
    ['fs', 'gr'],
  )
  assert.deepEqual(
    ids(
      filterOpportunities(
        opps,
        emptyFilters({ categories: ['Scholarship', 'Grant'], funding: ['fully'] }),
        NOW,
      ),
    ),
    ['fs'],
  )
  assert.deepEqual(
    ids(
      filterOpportunities(
        opps,
        emptyFilters({
          categories: ['Scholarship', 'Grant'],
          funding: ['fully'],
          q: 'kenya',
        }),
        NOW,
      ),
    ),
    ['fs'],
  )

  // Clearing every criterion restores the open result set.
  const open = getOpenOpportunities(opps, NOW)
  assert.deepEqual(filterOpportunities(opps, emptyFilters(), NOW), open)
  assert.equal(filterOpportunities(opps, emptyFilters(), NOW).length, 4)
})

test('multi-select funding, audience, and deadline groups use OR within each group', () => {
  const opps = [
    makeOpp({
      id: 'fs',
      title: 'Future Scholars',
      category: 'Scholarship',
      fullRide: true,
      deadlineDate: isoFromNow(0),
      eligibility: { educationLevels: ['High School'] },
    }),
    makeOpp({
      id: 'wg',
      title: 'Women in Governance',
      category: 'Fellowship',
      award: '$3,000 stipend',
      deadlineDate: isoFromNow(7),
      eligibility: { educationLevels: ['Masters'], gender: 'Female' },
    }),
    makeOpp({
      id: 'ui',
      title: 'Unpaid Internship',
      category: 'Internship',
      award: 'Unpaid',
      deadlineDate: isoFromNow(8),
      eligibility: { educationLevels: ['Undergraduate'] },
    }),
    makeOpp({
      id: 'gr',
      title: 'Community Grant',
      category: 'Grant',
      award: 'Grant of $10,000',
      deadlineDate: isoFromNow(30),
      eligibility: { educationLevels: ['All Levels'], ageMax: 30 },
    }),
    makeOpp({
      id: 'late',
      title: 'Late Grant',
      category: 'Grant',
      award: 'Grant of $2,000',
      deadlineDate: isoFromNow(31),
      eligibility: { educationLevels: ['All Levels'] },
    }),
    makeOpp({
      id: 'rolling',
      title: 'Rolling Grant',
      category: 'Grant',
      award: 'Grant of $1,000',
      deadline: 'Rolling',
      deadlineDate: undefined,
      eligibility: { educationLevels: ['All Levels'] },
    }),
  ]

  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ funding: ['fully', 'partial'] }), NOW)),
    ['fs', 'wg', 'gr', 'late', 'rolling'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ funding: ['none'] }), NOW)),
    ['ui'],
  )

  // "High school" matches explicit High School plus All Levels; OR with women adds wg.
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ audiences: ['high-school', 'women'] }), NOW)),
    ['fs', 'wg', 'gr', 'late', 'rolling'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ audiences: ['youth'] }), NOW)),
    ['gr'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ audiences: ['women', 'youth'] }), NOW)),
    ['wg', 'gr'],
  )
  assert.deepEqual(
    ids(
      filterOpportunities(
        opps,
        emptyFilters({ audiences: ['high-school', 'women'], funding: ['fully'] }),
        NOW,
      ),
    ),
    ['fs'],
  )

  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ deadlines: ['week'] }), NOW)),
    ['fs', 'wg'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ deadlines: ['month'] }), NOW)),
    ['fs', 'wg', 'ui', 'gr'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ deadlines: ['week', 'month'] }), NOW)),
    ['fs', 'wg', 'ui', 'gr'],
  )
  assert.deepEqual(
    ids(filterOpportunities(opps, emptyFilters({ deadlines: ['week', 'six-months'] }), NOW)),
    ['fs', 'wg', 'ui', 'gr', 'late'],
  )
  // Rolling items never match a deadline window.
  assert.equal(
    filterOpportunities(opps, emptyFilters({ deadlines: ['six-months'] }), NOW).some(
      (o) => o.id === 'rolling',
    ),
    false,
  )
})

test('sort newest and oldest are deterministic, non-mutating, and place missing dates last', () => {
  const a = makeOpp({ id: 'a', createdAt: '2026-12-01T00:00:00Z' })
  const b = makeOpp({ id: 'b', createdAt: '2026-12-03T00:00:00Z' })
  const c = makeOpp({ id: 'c', createdAt: '2026-12-02T00:00:00Z' })
  const missing = makeOpp({ id: 'z' })
  const opps = [a, b, c, missing]
  const before = ids(opps)

  const newest = sortOpportunities(opps, 'newest')
  assert.deepEqual(ids(newest), ['b', 'c', 'a', 'z'])
  assert.deepEqual(ids(opps), before)

  const oldest = sortOpportunities(opps, 'oldest')
  assert.deepEqual(ids(oldest), ['a', 'c', 'b', 'z'])
  assert.deepEqual(ids(opps), before)

  const tied = [
    makeOpp({ id: 'beta', createdAt: '2026-12-02T00:00:00Z' }),
    makeOpp({ id: 'alpha', createdAt: '2026-12-02T00:00:00Z' }),
  ]
  assert.deepEqual(ids(sortOpportunities(tied, 'newest')), ['alpha', 'beta'])
  assert.deepEqual(ids(sortOpportunities(tied, 'oldest')), ['alpha', 'beta'])

  const noDates = ['a', 'b', 'c'].map((id) => makeOpp({ id }))
  assert.deepEqual(ids(sortOpportunities(noDates, 'newest')), ['a', 'b', 'c'])
  assert.deepEqual(ids(sortOpportunities(noDates, 'oldest')), ['c', 'b', 'a'])
})

test('default sort interleaves newest and oldest without duplicates', () => {
  const dated = [
    makeOpp({ id: 'n1', createdAt: '2026-12-10T00:00:00Z' }),
    makeOpp({ id: 'n2', createdAt: '2026-12-08T00:00:00Z' }),
    makeOpp({ id: 'n3', createdAt: '2026-12-06T00:00:00Z' }),
    makeOpp({ id: 'n4', createdAt: '2026-12-04T00:00:00Z' }),
  ]
  const mixed = sortOpportunities(dated, 'default')
  assert.deepEqual(ids(mixed), ['n1', 'n4', 'n2', 'n3'])
  assert.equal(new Set(ids(mixed)).size, dated.length)

  const undated = ['a', 'b', 'c', 'd'].map((id) => makeOpp({ id }))
  const fallback = sortOpportunities(undated, 'default')
  assert.deepEqual(ids(fallback), ['a', 'd', 'b', 'c'])
  assert.equal(new Set(ids(fallback)).size, undated.length)
  assert.deepEqual(ids(undated), ['a', 'b', 'c', 'd'])
})

test('closing-soonest and closing-latest sort valid dates first with createdAt desc tiebreak', () => {
  const opps = [
    makeOpp({ id: 'c5', deadlineDate: isoFromNow(5), createdAt: '2026-12-01T00:00:00Z' }),
    makeOpp({ id: 'c1', deadlineDate: isoFromNow(1), createdAt: '2026-12-01T00:00:00Z' }),
    makeOpp({ id: 'c10', deadlineDate: isoFromNow(10), createdAt: '2026-12-01T00:00:00Z' }),
    makeOpp({ id: 'rolling', deadline: 'Rolling', deadlineDate: undefined }),
    makeOpp({
      id: 'tie-old',
      deadlineDate: isoFromNow(3),
      createdAt: '2026-12-01T00:00:00Z',
    }),
    makeOpp({
      id: 'tie-new',
      deadlineDate: isoFromNow(3),
      createdAt: '2026-12-05T00:00:00Z',
    }),
  ]

  assert.deepEqual(ids(sortOpportunities(opps, 'closing-soonest')), [
    'c1',
    'tie-new',
    'tie-old',
    'c5',
    'c10',
    'rolling',
  ])
  assert.deepEqual(ids(sortOpportunities(opps, 'closing-latest')), [
    'c10',
    'c5',
    'tie-new',
    'tie-old',
    'c1',
    'rolling',
  ])
})

test('splitCollections builds featured, closingSoon, and recentlyAdded from open items', () => {
  const opps = [
    makeOpp({
      id: 'feat-8',
      featured: true,
      deadlineDate: isoFromNow(8),
      createdAt: '2026-12-10T00:00:00Z',
    }),
    makeOpp({
      id: 'feat-2',
      featured: true,
      deadlineDate: isoFromNow(2),
      createdAt: '2026-12-12T00:00:00Z',
    }),
    makeOpp({
      id: 'feat-expired',
      featured: true,
      deadlineDate: isoFromNow(-1),
      createdAt: '2026-12-15T00:00:00Z',
    }),
    makeOpp({
      id: 'feat-unpub',
      featured: true,
      deadlineDate: isoFromNow(4),
      createdAt: '2026-12-16T00:00:00Z',
      published: false,
    }),
    makeOpp({
      id: 'close-0',
      deadlineDate: isoFromNow(0),
      createdAt: '2026-12-09T00:00:00Z',
    }),
    makeOpp({
      id: 'close-10',
      deadlineDate: isoFromNow(10),
      createdAt: '2026-12-08T00:00:00Z',
    }),
    makeOpp({
      id: 'future-11',
      deadlineDate: isoFromNow(11),
      createdAt: '2026-12-18T00:00:00Z',
    }),
    makeOpp({
      id: 'rolling',
      deadline: 'Rolling',
      deadlineDate: undefined,
      createdAt: '2026-12-20T00:00:00Z',
    }),
    makeOpp({
      id: 'feat-rolling',
      featured: true,
      deadline: 'Rolling',
      deadlineDate: undefined,
      createdAt: '2026-12-05T00:00:00Z',
    }),
  ]

  const { featured, closingSoon, recentlyAdded } = splitCollections(opps, NOW)
  assert.deepEqual(ids(featured), ['feat-2', 'feat-8', 'feat-rolling'])
  assert.deepEqual(ids(closingSoon), ['close-0', 'feat-2', 'feat-8', 'close-10'])
  assert.deepEqual(ids(recentlyAdded), [
    'rolling',
    'future-11',
    'feat-2',
    'feat-8',
    'close-0',
    'close-10',
    'feat-rolling',
  ])
})

test('allOpportunities caps results at 200 and respects sorting and open status', () => {
  const many = Array.from({ length: 205 }, (_, i) =>
    makeOpp({
      id: `bulk-${String(i).padStart(3, '0')}`,
      title: `Bulk ${i}`,
      createdAt: new Date(Date.UTC(2026, 0, 1) + i * DAY_MS).toISOString(),
      deadlineDate: isoFromNow(60),
      featured: true,
      category: 'Scholarship',
    }),
  )

  const all = allOpportunities(many, {}, NOW)
  assert.equal(all.length, MAX_ALL_OPPORTUNITIES)
  assert.equal(new Set(ids(all)).size, 200)
  assert.equal(countOpenOpportunities(many, NOW), 205)

  const newest = allOpportunities(many, { sort: 'newest' }, NOW)
  assert.equal(newest.length, 200)
  assert.equal(newest[0].id, 'bulk-204')
  assert.equal(newest.some((opp) => opp.id === 'bulk-000'), false)

  const mixed = [
    makeOpp({ id: 'open', deadlineDate: isoFromNow(5) }),
    makeOpp({ id: 'expired', deadlineDate: isoFromNow(-1) }),
    makeOpp({ id: 'unpub', deadlineDate: isoFromNow(5), published: false }),
  ]
  assert.deepEqual(ids(allOpportunities(mixed, {}, NOW)), ['open'])
})

test('getCollectionResults applies filters and collection-specific default sorts', () => {
  const opps = [
    makeOpp({
      id: 'f1',
      title: 'Alpha Scholarship',
      category: 'Scholarship',
      featured: true,
      fullRide: true,
      deadlineDate: isoFromNow(9),
      createdAt: '2026-12-01T00:00:00Z',
      tags: ['science'],
    }),
    makeOpp({
      id: 'f2',
      title: 'Beta Scholarship',
      category: 'Scholarship',
      featured: true,
      award: '$1,000 stipend',
      deadlineDate: isoFromNow(3),
      createdAt: '2026-12-05T00:00:00Z',
      tags: ['arts'],
    }),
    makeOpp({
      id: 'c1',
      title: 'Gamma Fellowship',
      category: 'Fellowship',
      deadlineDate: isoFromNow(1),
      createdAt: '2026-12-04T00:00:00Z',
    }),
    makeOpp({
      id: 'r1',
      title: 'Delta Grant',
      category: 'Grant',
      deadlineDate: isoFromNow(50),
      createdAt: '2026-12-20T00:00:00Z',
    }),
    makeOpp({
      id: 'roll',
      title: 'Epsilon Exchange',
      category: 'Exchange',
      deadline: 'Rolling',
      deadlineDate: undefined,
      createdAt: '2026-12-02T00:00:00Z',
    }),
    makeOpp({
      id: 'exp',
      title: 'Expired Scholarship',
      category: 'Scholarship',
      deadlineDate: isoFromNow(-1),
      createdAt: '2026-12-25T00:00:00Z',
    }),
  ]

  const nullCollection = getCollectionResults(opps, emptyFilters(), NOW)
  assert.deepEqual(
    ids(nullCollection),
    ids(sortOpportunities(filterOpportunities(opps, emptyFilters(), NOW), 'default')),
  )

  assert.deepEqual(
    ids(
      getCollectionResults(
        opps,
        emptyFilters({ collection: 'all', q: 'scholarship', sort: 'newest' }),
        NOW,
      ),
    ),
    ['f2', 'f1'],
  )

  assert.deepEqual(
    ids(getCollectionResults(opps, emptyFilters({ collection: 'featured' }), NOW)),
    ['f2', 'f1'],
  )
  assert.deepEqual(
    ids(
      getCollectionResults(
        opps,
        emptyFilters({ collection: 'featured', sort: 'oldest' }),
        NOW,
      ),
    ),
    ['f1', 'f2'],
  )

  assert.deepEqual(
    ids(getCollectionResults(opps, emptyFilters({ collection: 'closing' }), NOW)),
    ['c1', 'f2', 'f1'],
  )
  assert.deepEqual(
    ids(
      getCollectionResults(
        opps,
        emptyFilters({ collection: 'closing', q: 'scholarship' }),
        NOW,
      ),
    ),
    ['f2', 'f1'],
  )

  assert.deepEqual(
    ids(getCollectionResults(opps, emptyFilters({ collection: 'recent' }), NOW)),
    ['r1', 'f2', 'c1', 'roll', 'f1'],
  )
  assert.deepEqual(
    ids(
      getCollectionResults(
        opps,
        emptyFilters({ collection: 'recent', sort: 'oldest' }),
        NOW,
      ),
    ),
    ['f1', 'roll', 'c1', 'f2', 'r1'],
  )
  assert.deepEqual(
    ids(
      getCollectionResults(
        opps,
        emptyFilters({ collection: 'recent', q: 'exchange' }),
        NOW,
      ),
    ),
    ['roll'],
  )

  const manyFeatured = Array.from({ length: 205 }, (_, i) =>
    makeOpp({
      id: `feat-${i}`,
      featured: true,
      deadlineDate: isoFromNow(5),
      createdAt: new Date(Date.UTC(2026, 0, 1) + i * DAY_MS).toISOString(),
    }),
  )
  assert.equal(
    getCollectionResults(manyFeatured, emptyFilters({ collection: 'featured' }), NOW).length,
    MAX_FEATURED_OPPORTUNITIES,
  )
})

test('paginate clamps pages, slices items, and handles empty sets', () => {
  const items = Array.from({ length: 45 }, (_, i) => i + 1)
  const third = paginate(items, 3)
  assert.deepEqual(third, {
    items: [41, 42, 43, 44, 45],
    page: 3,
    totalPages: 3,
    total: 45,
  })

  assert.equal(paginate(items, 0).page, 1)
  assert.deepEqual(paginate(items, 0).items.slice(0, 3), [1, 2, 3])
  assert.equal(paginate(items, 99).page, 3)
  assert.deepEqual(paginate(items, 99).items, [41, 42, 43, 44, 45])
  assert.equal(paginate(items, Number.NaN).page, 1)

  const custom = paginate(items, 2, 10)
  assert.deepEqual(custom, { items: [11, 12, 13, 14, 15, 16, 17, 18, 19, 20], page: 2, totalPages: 5, total: 45 })

  const empty = paginate([], 4)
  assert.deepEqual(empty, { items: [], page: 1, totalPages: 1, total: 0 })
})

test('getPageItems returns compact numbered pagination with ellipses', () => {
  assert.deepEqual(getPageItems(1, 1), [1])
  assert.deepEqual(getPageItems(3, 7), [1, 2, 3, 4, 5, 6, 7])
  assert.deepEqual(getPageItems(5, 10), [1, 'ellipsis', 4, 5, 6, 'ellipsis', 10])
  assert.deepEqual(getPageItems(1, 10), [1, 2, 'ellipsis', 10])
  assert.deepEqual(getPageItems(10, 10), [1, 'ellipsis', 9, 10])
  assert.deepEqual(getPageItems(4, 8), [1, 'ellipsis', 3, 4, 5, 'ellipsis', 8])
  assert.deepEqual(getPageItems(99, 10), [1, 'ellipsis', 9, 10])
})

test('parseDiscoveryParams validates, dedupes, lowercases IDs, and preserves q casing', () => {
  const parsed = parseDiscoveryParams(
    new URLSearchParams(
      'q=%20Women%20in%20STEM%20&category=scholarship,GRANT,Scholarship,bogus&funding=FULLY,partial&audience=women,youth,unknown&deadline=week,six-months&sort=NEWEST&collection=closing&page=3',
    ),
  )
  assert.deepEqual(
    parsed,
    emptyFilters({
      q: 'Women in STEM',
      categories: ['Scholarship', 'Grant'],
      funding: ['fully', 'partial'],
      audiences: ['women', 'youth'],
      deadlines: ['week', 'six-months'],
      sort: 'newest',
      collection: 'closing',
      page: 3,
    }),
  )

  assert.deepEqual(
    parseDiscoveryParams(new URLSearchParams('page=abc&sort=bogus&collection=bogus')),
    emptyFilters(),
  )
  assert.equal(parseDiscoveryParams(new URLSearchParams('page=0')).page, 1)
  assert.equal(parseDiscoveryParams(new URLSearchParams('page=-2')).page, 1)

  const repeated = parseDiscoveryParams(
    new URLSearchParams('category=Scholarship&category=Grant&category=Scholarship'),
  )
  assert.deepEqual(repeated.categories, ['Scholarship', 'Grant'])
})

test('buildDiscoveryParams omits defaults and round-trips through parseDiscoveryParams', () => {
  assert.equal(buildDiscoveryParams(emptyFilters()).toString(), '')
  assert.equal(
    buildDiscoveryParams(emptyFilters({ q: '   ', sort: 'default', collection: null, page: 1 })).toString(),
    '',
  )
  assert.equal(buildDiscoveryParams(emptyFilters({ page: 0 })).toString(), '')
  assert.equal(buildDiscoveryParams(emptyFilters({ q: '  hello  ' })).get('q'), 'hello')

  const full = emptyFilters({
    q: 'Women in STEM',
    categories: ['Scholarship', 'Grant'],
    funding: ['fully', 'partial'],
    audiences: ['women', 'youth'],
    deadlines: ['week', 'six-months'],
    sort: 'closing-soonest',
    collection: 'featured',
    page: 4,
  })
  const query = buildDiscoveryParams(full)
  assert.equal(query.get('q'), 'Women in STEM')
  assert.equal(query.get('category'), 'Scholarship,Grant')
  assert.equal(query.get('funding'), 'fully,partial')
  assert.equal(query.get('audience'), 'women,youth')
  assert.equal(query.get('deadline'), 'week,six-months')
  assert.equal(query.get('sort'), 'closing-soonest')
  assert.equal(query.get('collection'), 'featured')
  assert.equal(query.get('page'), '4')
  assert.deepEqual(parseDiscoveryParams(query), full)
  assert.deepEqual(parseDiscoveryParams(new URLSearchParams(query.toString())), full)
})

test('hasActiveCriteria ignores sort, collection, and page', () => {
  assert.equal(hasActiveCriteria(emptyFilters()), false)
  assert.equal(
    hasActiveCriteria(emptyFilters({ q: '   ', sort: 'newest', collection: 'all', page: 4 })),
    false,
  )
  assert.equal(hasActiveCriteria(emptyFilters({ q: ' stem ' })), true)
  assert.equal(hasActiveCriteria(emptyFilters({ categories: ['Scholarship'] })), true)
  assert.equal(hasActiveCriteria(emptyFilters({ funding: ['fully'] })), true)
  assert.equal(hasActiveCriteria(emptyFilters({ audiences: ['women'] })), true)
  assert.equal(hasActiveCriteria(emptyFilters({ deadlines: ['week'] })), true)
})

test('deadlineLabel formats rolling, closed, urgent, and calendar labels', () => {
  assert.deepEqual(
    deadlineLabel(makeOpp({ deadline: 'Rolling admissions', deadlineDate: undefined }), NOW),
    { text: 'Rolling deadline', urgent: false, critical: false },
  )
  assert.deepEqual(deadlineLabel(makeOpp({ deadline: '', deadlineDate: undefined }), NOW), {
    text: 'Check official page',
    urgent: false,
    critical: false,
  })
  assert.deepEqual(
    deadlineLabel(makeOpp({ deadline: 'Open until filled', deadlineDate: undefined }), NOW),
    { text: 'Open until filled', urgent: false, critical: false },
  )
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(-1) }), NOW), {
    text: 'Closed',
    urgent: false,
    critical: false,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(0) }), NOW), {
    text: 'Closes today',
    urgent: true,
    critical: true,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(1) }), NOW), {
    text: 'Closes in 1 day',
    urgent: true,
    critical: true,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(5) }), NOW), {
    text: 'Closes in 5 days',
    urgent: true,
    critical: true,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(6) }), NOW), {
    text: 'Closes in 6 days',
    urgent: true,
    critical: false,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(10) }), NOW), {
    text: 'Closes in 10 days',
    urgent: true,
    critical: false,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(11) }), NOW), {
    text: 'Closes in 11 days',
    urgent: false,
    critical: false,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(30) }), NOW), {
    text: 'Closes in 30 days',
    urgent: false,
    critical: false,
  })
  assert.deepEqual(deadlineLabel(makeOpp({ deadlineDate: isoFromNow(31) }), NOW), {
    text: 'Closes on 29 Jan',
    urgent: false,
    critical: false,
  })
})

test('location, organizer, and category pill labels fall back gracefully', () => {
  assert.equal(
    locationLabel(makeOpp({ eligibility: { countries: ['Kenya', 'Uganda'] } })),
    'Kenya · Uganda',
  )
  assert.equal(
    locationLabel(
      makeOpp({ eligibility: { countries: ['Kenya'], nationalities: ['Ghana'] } }),
    ),
    'Kenya',
  )
  assert.equal(
    locationLabel(makeOpp({ eligibility: { nationalities: ['Ghana', 'Nigeria'] } })),
    'Ghana · Nigeria',
  )
  assert.equal(locationLabel(makeOpp({ eligibility: {} })), 'Multiple locations')
  assert.equal(locationLabel(makeOpp({ eligibility: { countries: ['', '  '] } })), 'Multiple locations')
  assert.equal(locationLabel(makeOpp({})), 'Multiple locations')

  assert.equal(
    organizerLabel(makeOpp({ organizer: 'Eureka Org', sourceName: 'Source Site' })),
    'Eureka Org',
  )
  assert.equal(organizerLabel(makeOpp({ organizer: '   ', sourceName: 'Source Site' })), 'Source Site')
  assert.equal(organizerLabel(makeOpp({})), 'Organizer not listed')
  // Placeholder/aggregator names are never shown as a provider.
  assert.notEqual(organizerLabel(makeOpp({ organizer: 'Official Provider' })), 'Official Provider')
  assert.equal(
    organizerLabel(makeOpp({ organizer: 'Official Provider', sourceName: 'worldopportunitieshub.com' })),
    'Organizer not listed',
  )

  assert.equal(categoryPillLabel(makeOpp({ category: 'scholarships' })), 'Scholarship')
  assert.equal(categoryPillLabel(makeOpp({ category: '  Fellowship ' })), 'Fellowship')
  assert.equal(
    categoryPillLabel(makeOpp({ title: 'Student exchange programme', category: undefined })),
    'Exchange',
  )
  assert.equal(categoryPillLabel(makeOpp({ category: 'Other' })), 'Other')
  assert.equal(categoryPillLabel(makeOpp({ category: undefined })), 'Opportunity')
})

test('collection caps match 10 featured, 40 closing soon, 40 recent, 200 all, 4 preview', () => {
  assert.equal(MAX_FEATURED_OPPORTUNITIES, 10)
  assert.equal(MAX_CLOSING_SOON_OPPORTUNITIES, 40)
  assert.equal(MAX_RECENTLY_ADDED_OPPORTUNITIES, 40)
  assert.equal(MAX_ALL_OPPORTUNITIES, 200)
  assert.equal(DISCOVERY_PREVIEW_COUNT, 4)

  // Build 260 open items: 15 featured (some old), 50 closing soon (<=10 days, some old).
  const opps = []
  for (let i = 0; i < 260; i++) {
    const isFeatured = i >= 245 // oldest 15 items
    const isClosing = i >= 210 // oldest 50 items
    opps.push(
      makeOpp({
        id: `opp-${i}`,
        title: `Opportunity ${i}`,
        featured: isFeatured,
        deadlineDate: isClosing ? isoFromNow(1 + (i % 9)) : isoFromNow(45 + (i % 60)),
        createdAt: `2026-12-${String(Math.max(1, 29 - Math.floor(i / 10))).padStart(2, '0')}T00:00:00Z`,
      }),
    )
  }

  const cols = splitCollections(opps, NOW)
  assert.equal(cols.featured.length, 10)
  assert.equal(cols.closingSoon.length, 40)
  assert.equal(cols.recentlyAdded.length, 40)
  assert.equal(allOpportunities(opps, {}, NOW).length, 200)
  assert.equal(countOpenOpportunities(opps, NOW), 260)

  // Older featured & closing-soon items survive even when > 200 total items exist.
  assert.ok(cols.featured.every((o) => o.featured === true))
  assert.ok(cols.closingSoon.every((o) => isClosingSoon(o, NOW)))

  // Collection results enforce the same caps.
  assert.equal(getCollectionResults(opps, emptyFilters({ collection: 'featured' }), NOW).length, 10)
  assert.equal(getCollectionResults(opps, emptyFilters({ collection: 'closing' }), NOW).length, 40)
  assert.equal(getCollectionResults(opps, emptyFilters({ collection: 'recent' }), NOW).length, 40)
  assert.equal(getCollectionResults(opps, emptyFilters({ collection: 'all' }), NOW).length, 200)
})
