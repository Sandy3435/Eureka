import test from 'node:test'
import assert from 'node:assert/strict'
import {
  extractFundingAmount,
  formatValueLedTitle,
  fundingValueLabel,
  shortenTitle,
  stripValuePrefix,
  titleWordCount,
} from '../src/lib/valueTitle.ts'

test('value-led titles mirror the scraper rules', () => {
  assert.equal(
    formatValueLedTitle('University of Rwanda Scholarship', {
      fullRide: false,
      award: 'Up to $10,000 award for tuition',
    }),
    'Up to 10,000 USD University of Rwanda Scholarship',
  )
  assert.equal(
    formatValueLedTitle('Mastercard Foundation Scholars Program at UGHE', { fullRide: true }),
    'Fully Funded Mastercard Foundation Scholars Program at UGHE',
  )
  assert.equal(extractFundingAmount('$3,000 to $7,500'), '3,000–7,500 USD')
  assert.equal(extractFundingAmount('Grant of €5.375 or €10.750 per year'), '5,375 EUR')
  assert.equal(extractFundingAmount('Up to 400,000€ endowment'), 'Up to 400,000 EUR')
  assert.equal(extractFundingAmount('1 million Swiss Francs'), '1 million CHF')
  assert.equal(extractFundingAmount('NT$16,000 living stipend'), '16,000 TWD')
  assert.equal(extractFundingAmount('$10 registration fee'), '')
  assert.equal(extractFundingAmount('a $22 application fee'), '')
  assert.equal(extractFundingAmount('weekly contribution to $350 per week'), '')
})

test('value-led titles are capped at ten words and drop secondary subtitles', () => {
  const long = formatValueLedTitle(
    '310 EUR/month Ghent University Special Research Fund - Doctoral Scholarships for Candidates from the Global South 2027',
    { award: '310 EUR/month' },
  )
  assert.ok(titleWordCount(long) <= 10)
  assert.ok(long.startsWith('310 EUR/month Ghent University'))
  assert.ok(long.includes('Scholarships'))

  const out = formatValueLedTitle(
    'African STARS Fellowship Programme - Advanced and Translational Training (ATT) Fellowship 2027',
    { fullRide: true },
  )
  assert.equal(out, 'Fully Funded African STARS Fellowship Programme')
  assert.ok(titleWordCount(out) <= 10)

  const truncated = shortenTitle(
    'Fully Funded Sustainability and Conservation Science Postdoctoral Fellowship at the University of Pennsylvania',
  )
  assert.ok(titleWordCount(truncated) <= 10)
  assert.ok(!/\b(?:and|for|of|the|with|at)$/i.test(truncated))
})

test('value prefixes are idempotent and partial schemes are not overclaimed', () => {
  assert.equal(
    formatValueLedTitle('Fully Funded Old Scholarship', { fullRide: true }),
    'Fully Funded Old Scholarship',
  )
  assert.equal(
    formatValueLedTitle('Up to 5,000 USD Old Scholarship', { award: 'Up to $10,000' }),
    'Up to 10,000 USD Old Scholarship',
  )
  assert.equal(stripValuePrefix('Full ADOPT Grant: Round 11'), 'Full ADOPT Grant: Round 11')
  for (const award of [
    'Fully funded, partially funded, and forum access scholarship places available.',
    'Fully funded spots waive the USD 910 program fee and cover accommodation.',
    'Partial or full tuition fee waiver for selected students.',
  ]) {
    assert.equal(fundingValueLabel({ award, fullRide: false }), '')
  }
})
