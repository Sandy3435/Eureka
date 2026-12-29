import test from 'node:test'
import assert from 'node:assert/strict'
import {
  backDestination,
  postAuthPath,
  safeNextPath,
  withNext,
} from '../src/lib/navigation.ts'

test('safeNextPath only accepts same-origin relative paths', () => {
  assert.equal(safeNextPath('/opportunities/abc?save=1'), '/opportunities/abc?save=1')
  assert.equal(safeNextPath('https://evil.example/phish', '/'), '/')
  assert.equal(safeNextPath('//evil.example/phish', '/'), '/')
  assert.equal(safeNextPath('/\\evil.example', '/'), '/')
  assert.equal(safeNextPath('/opportunities\n/evil', '/'), '/')
  assert.equal(safeNextPath(null, '/fallback'), '/fallback')
})

test('postAuthPath routes login to next and signup through onboarding', () => {
  assert.equal(postAuthPath('login', '/opportunities/abc'), '/opportunities/abc')
  assert.equal(postAuthPath('login', '//evil.example'), '/')
  assert.equal(postAuthPath('login', ''), '/')
  assert.equal(
    postAuthPath('signup', '/opportunities/abc?save=1'),
    `/onboarding?next=${encodeURIComponent('/opportunities/abc?save=1')}`,
  )
  assert.equal(postAuthPath('signup', ''), '/onboarding')
})

test('withNext encodes the return path onto auth links', () => {
  assert.equal(
    withNext('/login', '/opportunities/abc'),
    '/login?next=%2Fopportunities%2Fabc',
  )
  assert.equal(withNext('/signup', '//evil.example'), '/signup')
})

test('backDestination prefers directory history state and rejects redirects', () => {
  assert.equal(
    backDestination({ from: '/opportunities?category=Competition&page=2' }),
    '/opportunities?category=Competition&page=2',
  )
  assert.equal(backDestination({ from: '//evil.example' }), '/opportunities')
  assert.equal(backDestination({ from: 'https://evil.example' }), '/opportunities')
  assert.equal(backDestination(null), '/opportunities')
})
