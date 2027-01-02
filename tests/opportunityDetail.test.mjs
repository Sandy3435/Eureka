import test from 'node:test'
import assert from 'node:assert/strict'
import {
  aboutText,
  activityItems,
  ageRangeText,
  applicationSteps,
  benefitHeadline,
  benefitItems,
  contactEmail,
  eligibilityBullets,
  fundingLabel,
  hiddenCaveats,
  keyDateItems,
  limitWords,
  notesItems,
  organizerLogo,
  wordCount,
} from '../src/lib/opportunityDetail.ts'

function opp(overrides = {}) {
  return {
    id: 'opp-1',
    title: 'Test Fellowship',
    match: 80,
    tags: ['Fellowship', 'Leadership'],
    award: '',
    awardIcon: 'workspace_premium',
    summary: '',
    deadline: 'Rolling',
    daysLeft: 30,
    ...overrides,
  }
}

test('aboutText trims a 300-char truncated summary to a complete sentence and <=70 words', () => {
  const summary =
    'The International Postgraduate Merit Scholarship at the University of East Anglia offers postgraduate international students between £4,000 and £9,000 towards their tuition fees for eligible taught courses starting in September 2027 and January 2028. No separate application is required; the scholars'
  const about = aboutText(opp({ summary }))
  assert.ok(wordCount(about) <= 70)
  assert.ok(about.endsWith('January 2028.'))
  assert.ok(!about.includes('the scholars'))
})

test('limitWords never splits a word and respects the cap', () => {
  const text = Array.from({ length: 90 }, (_, i) => `word${i}`).join(' ')
  const trimmed = limitWords(text, 70)
  assert.equal(wordCount(trimmed), 70)
  assert.ok(trimmed.endsWith('word69.'))
  assert.ok(!trimmed.includes('…'))
})

test('explicit about and benefits win over derived values', () => {
  const o = opp({
    about: 'Explicit short description.',
    benefits: ['Explicit benefit A', 'Explicit benefit B'],
    award: 'Stipend + mentorship',
  })
  assert.equal(aboutText(o), 'Explicit short description.')
  assert.deepEqual(benefitItems(o), ['Explicit benefit A', 'Explicit benefit B'])
})

test('benefitItems splits award clauses without inventing anything', () => {
  const o = opp({ award: 'Stipend + research mentorship + travel support' })
  assert.deepEqual(benefitItems(o), ['Stipend', 'Research mentorship', 'Travel support'])
  const prize = opp({ award: '$100,000+ in prize money, mentoring, and resources' })
  assert.deepEqual(benefitItems(prize), ['$100,000+ in prize money', 'Mentoring', 'Resources'])
  const range = opp({ award: '£4,000 to £9,000 tuition fee discount' })
  assert.deepEqual(benefitItems(range), ['£4,000 to £9,000 tuition fee discount'])
  const funded = opp({ award: 'Fully funded: travel, accommodation, and living costs covered' })
  assert.ok(benefitItems(funded).includes('Fully funded'))
  assert.ok(benefitItems(funded).includes('Accommodation'))
  assert.equal(benefitItems(opp({ award: '' }))[0], undefined)
})

test('hidden caveats are lifted from instructions and notes respect explicit data', () => {
  const instructions = `1. Submit the form.
2. Upload your CV.

### Hidden Caveats & Costs
- Travel is not covered.
- A commitment deposit is required.

### Upcoming Info Sessions & Webinars
- Join our webinar.`
  const o = opp({ instructions })
  assert.deepEqual(hiddenCaveats(o), ['Travel is not covered.', 'A commitment deposit is required.'])
  assert.deepEqual(notesItems(o), ['Travel is not covered.', 'A commitment deposit is required.'])
  assert.deepEqual(notesItems(opp({ notes: ['explicit note'] })), ['Explicit note'])
  assert.deepEqual(
    notesItems(
      opp({
        notes: [
          'JavaScript must be enabled in your browser to use the application system.',
          'Deposit required.',
          'None stated.',
          'Deposit required',
        ],
      }),
    ),
    ['Deposit required.'],
  )
  assert.deepEqual(notesItems(opp({ instructions: '1. Apply.', noEssay: true })), [
    'No essay is required for this application.',
  ])
})

test('contactEmail reads official emails and ignores placeholder domains', () => {
  assert.equal(
    contactEmail(opp({ instructions: 'Questions? Email admissions@university.edu.' })),
    'admissions@university.edu',
  )
  assert.equal(
    contactEmail(opp({ instructions: 'Contact test@example.com for help.' })),
    '',
  )
  assert.equal(contactEmail(opp({ contactEmail: 'hello@organiser.org' })), 'hello@organiser.org')
})

test('keyDateItems adds the deadline and sorts dates chronologically', () => {
  const NOW = new Date('2026-12-29T12:00:00Z')
  const o = opp({
    deadline: 'Mar 1, 2027',
    deadlineDate: '2027-03-01',
    keyDates: [
      { label: 'Programme start', date: 'June 2027', isoDate: '2027-06-01' },
      { label: 'Announcement', date: '15 April 2027', isoDate: '2027-04-15' },
      { label: 'Early bird deadline', date: '11 Dec 2026', isoDate: '2026-12-11' },
      { label: 'Regular applications due', date: '1 Mar 2027', isoDate: '2027-03-01' },
    ],
  })
  const dates = keyDateItems(o, NOW)
  assert.deepEqual(
    dates.map((d) => d.label),
    ['Application deadline', 'Announcement', 'Programme start'],
  )
  assert.equal(dates[0].date, '1 Mar 2027')

  const iso = keyDateItems(
    opp({
      deadlineDate: '2027-01-17',
      keyDates: [{ label: 'Application deadline', date: '2027-01-17', isoDate: '2027-01-17' }],
    }),
    NOW,
  )
  assert.equal(iso[0].date, '17 Jan 2027')
})

test('eligibilityBullets summarise stated criteria concisely', () => {
  const bullets = eligibilityBullets(
    opp({
      eligibility: {
        countries: ['Africa'],
        nationalities: ['Africa'],
        educationLevels: ['Undergraduate', 'Masters'],
        gender: 'female',
        ageMin: 18,
        ageMax: 35,
        majors: ['Engineering'],
        interests: ['Climate'],
        notes: ['Must be available for a 6-week placement.'],
      },
    }),
  )
  assert.ok(bullets.includes('Aged 18–35'))
  assert.ok(bullets.includes('Open to applicants from Africa'))
  assert.ok(bullets.includes('Study level: Undergraduate, Masters'))
  assert.ok(bullets.includes('Open to women applicants'))
  assert.ok(bullets.includes('Fields of study: Engineering'))
  assert.ok(bullets.includes('Must be available for a 6-week placement.'))
  assert.equal(ageRangeText(opp({ eligibility: { ageMax: 30 } })), 'Up to 30 years')
  assert.equal(ageRangeText(opp({ eligibility: {} })), 'Not specified')
})

test('applicationSteps keeps numbered steps and drops caveat sections', () => {
  const o = opp({
    instructions: `1. Complete the online form.
2. Upload your transcript.

Hidden Caveats & Costs:
- Travel is not covered.`,
  })
  assert.deepEqual(applicationSteps(o), ['Complete the online form.', 'Upload your transcript.'])
})

test('fundingLabel and benefitHeadline reflect verified value without exaggeration', () => {
  assert.equal(fundingLabel(opp({ fullRide: true, award: 'Full ride' })), 'Fully funded')
  assert.equal(fundingLabel(opp({ award: '$2,000 prize' })), 'Partially funded')
  assert.equal(
    fundingLabel(opp({ award: 'Certificate of participation', summary: 'An unpaid internship.' })),
    'Unfunded',
  )
  assert.equal(
    benefitHeadline(opp({ title: 'Climate Grant', award: 'Grant of CHF 20,000' })),
    'Win up to CHF 20,000 through this opportunity.',
  )
  assert.equal(
    benefitHeadline(opp({ title: 'Prize', award: '$100,000+ in prize money, mentoring, and resources' })),
    'Win up to USD 100,000+ through this opportunity.',
  )
  assert.equal(
    benefitHeadline(opp({ title: 'Fully Funded Fellowship', category: 'Fellowship', fullRide: true, award: 'Fully funded fellowship' })),
    'Access a fully funded fellowship through this opportunity.',
  )
  assert.equal(
    benefitHeadline(opp({ title: 'Essay Prize', award: '$2,000 prize + publication' })),
    'Win up to USD 2,000 through this opportunity.',
  )
})

test('detail helpers preserve long informative content, approximate dates and complete notes', () => {
  const longAbout = Array.from({ length: 17 }, (_, i) =>
    `This programme sentence number ${i + 1} explains the opportunity purpose and participation.`,
  ).join(' ')
  const trimmedAbout = aboutText(opp({ about: longAbout }))
  assert.ok(wordCount(trimmedAbout) <= 70)
  assert.ok(trimmedAbout.endsWith('.'))

  assert.deepEqual(
    activityItems(
      opp({
        activities: [
          'Application: Applicants must complete the official application form by the specified deadline.',
          'After selection: Members provide practical advice to the Secretary-General.',
          'After selection: Members collaborate with other young leaders.',
        ],
      }),
    ),
    [
      'Members provide practical advice to the Secretary-General.',
      'Members collaborate with other young leaders.',
    ],
  )

  const detailed = opp({
    benefits: [
      'Selected participants receive full tuition, on-campus accommodation, round-trip economy airfare and a monthly living stipend.',
      'Fellows also receive health insurance and access to a global professional network of alumni and mentors.',
    ],
  })
  assert.equal(benefitItems(detailed).length, 2)
  assert.ok(benefitItems(detailed)[0].includes('round-trip economy airfare'))

  const all = opp({
    notes: [
      'For questions about the application process, contact the organising team at info@example.org.',
      'Note: upcoming info',
      'Applications close at 23:59 UTC on 1 February 2027.',
      'Funding details:',
      'Selected fellows must cover their own visa fees.',
    ],
    contactEmail: 'info@example.org',
  })
  assert.deepEqual(notesItems(all), [
    'For questions about the application process, contact the organising team at info@example.org.',
    'Applications close at 23:59 UTC on 1 February 2027.',
    'Selected fellows must cover their own visa fees.',
  ])

  const NOW = new Date('2026-12-29T12:00:00Z')
  const dates = keyDateItems(
    opp({
      deadline: '1 February 2027',
      deadlineDate: '2027-02-01',
      keyDates: [
        { label: 'Results announced', date: 'mid-March 2027', approximate: true },
        { label: 'Programme start', date: '27 April 2027', isoDate: '2027-04-27' },
        { label: 'Application deadline', date: '1 February 2027', isoDate: '2027-02-01' },
      ],
    }),
    NOW,
  )
  assert.deepEqual(
    dates.map((d) => d.label),
    ['Application deadline', 'Results announced', 'Programme start'],
  )
  assert.equal(dates[1].approximate, true)
})

test('organizerLogo never uses third-party favicon proxies or listing-site logos', () => {
  const official = opp({ applicationLink: 'https://www.example-university.edu/scholarship' })
  assert.equal(organizerLogo(official), null)
  const viaListing = opp({
    applicationLink: '',
    sourceUrl: 'https://www.opportunitydesk.org/2027/01/01/scholarship/',
  })
  assert.equal(organizerLogo(viaListing), null)
  const formHost = opp({ applicationLink: 'https://forms.cloud.microsoft/abc' })
  assert.equal(organizerLogo(formHost), null)
  assert.equal(
    organizerLogo(opp({ organizerLogoUrl: 'https://cdn.example.org/logo.png' })),
    'https://cdn.example.org/logo.png',
  )
  // Listing-site and blocked aggregator logos are rejected (initials fallback).
  assert.equal(
    organizerLogo(
      opp({
        applicationLink: 'https://www.uke.ac.uk/scholarship',
        sourceUrl: 'https://www.opportunitydesk.org/2027/01/01/scholarship/',
        organizerLogoUrl: 'https://opportunitydesk.org/wp-content/uploads/logo.png',
      }),
    ),
    null,
  )
  assert.equal(
    organizerLogo(
      opp({
        organizerLogoUrl: 'https://worldopportunitieshub.com/logo.png',
      }),
    ),
    null,
  )
})
