import test from 'node:test'
import assert from 'node:assert/strict'
import {
  recommendSimilarOpportunities,
  similarityScore,
} from '../src/lib/recommendations.ts'

const NOW = new Date('2026-12-29T12:00:00Z')

function opp(id, overrides = {}) {
  return {
    id,
    title: id,
    match: 80,
    tags: [],
    award: 'Fully funded',
    awardIcon: 'workspace_premium',
    summary: '',
    deadline: '1 Feb 2027',
    deadlineDate: '2027-02-01',
    daysLeft: 34,
    fullRide: true,
    category: 'Fellowship',
    ...overrides,
  }
}

test('same category and shared tags rank higher than unrelated opportunities', () => {
  const current = opp('current', { tags: ['Leadership', 'Climate'], category: 'Fellowship' })
  const related = opp('related', { tags: ['Leadership', 'Climate', 'Africa'], category: 'Fellowship' })
  const sameCategory = opp('same-category', { tags: ['Health'], category: 'Fellowship' })
  const unrelated = opp('unrelated', { tags: ['Finance'], category: 'Grant' })

  assert.ok(similarityScore(current, related) > similarityScore(current, sameCategory))
  assert.ok(similarityScore(current, sameCategory) > similarityScore(current, unrelated))
})

test('recommendations exclude the current and expired opportunities, then fill to the limit', () => {
  const current = opp('current', { tags: ['Leadership'], category: 'Fellowship' })
  const pool = [
    current,
    opp('expired', { deadlineDate: '2026-01-01', tags: ['Leadership'] }),
    opp('match-1', { tags: ['Leadership'] }),
    opp('match-2', { tags: ['Leadership', 'Climate'] }),
    opp('other-1', { category: 'Grant' }),
    opp('other-2', { category: 'Scholarship' }),
  ]
  const results = recommendSimilarOpportunities(current, pool, 4, NOW)
  assert.equal(results.length, 4)
  assert.ok(!results.some((o) => o.id === 'current'))
  assert.ok(!results.some((o) => o.id === 'expired'))
  assert.deepEqual(
    results.slice(0, 2).map((o) => o.id).sort(),
    ['match-1', 'match-2'],
  )
})

test('recommendations prefer opportunities closing sooner on ties and respect limit', () => {
  const current = opp('current', { tags: ['STEM'], category: 'Scholarship' })
  const sooner = opp('sooner', { tags: ['STEM'], category: 'Scholarship', deadlineDate: '2027-01-10', daysLeft: 12 })
  const later = opp('later', { tags: ['STEM'], category: 'Scholarship', deadlineDate: '2027-05-10', daysLeft: 132 })
  const results = recommendSimilarOpportunities(current, [current, later, sooner], 2, NOW)
  assert.deepEqual(results.map((o) => o.id), ['sooner', 'later'])
  assert.deepEqual(recommendSimilarOpportunities(current, [], 4, NOW), [])
})
