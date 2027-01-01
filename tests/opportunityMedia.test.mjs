import test from 'node:test'
import assert from 'node:assert/strict'
import { heroImage, organizerLogo } from '../src/lib/opportunityDetail.ts'

function opp(overrides = {}) {
  return {
    id: 'opp-1',
    title: 'Example Fellowship',
    match: 80,
    tags: ['Fellowship'],
    award: '',
    awardIcon: 'workspace_premium',
    summary: '',
    deadline: 'Rolling',
    daysLeft: 30,
    ...overrides,
  }
}

test('heroImage builds a responsive srcset, dimensions and attribution from pipeline fields', () => {
  const image = heroImage(
    opp({
      imageUrl: 'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/1200.webp',
      imageAlt: 'Fellows on campus',
      imageSource: 'og_image',
      imageAttribution: 'Photo by Ada Lens on Pexels',
      imageWidth: 1200,
      imageHeight: 675,
      imageVariants: {
        '1200': 'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/1200.webp',
        '480': 'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/480.webp',
        '800': 'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/800.webp',
      },
    }),
  )
  assert.ok(image)
  assert.equal(image.alt, 'Fellows on campus')
  assert.equal(image.attribution, 'Photo by Ada Lens on Pexels')
  assert.equal(image.width, 1200)
  assert.equal(image.height, 675)
  assert.equal(
    image.srcSet,
    [
      'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/480.webp 480w',
      'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/800.webp 800w',
      'https://proj.supabase.co/storage/v1/object/public/opportunity-media/opp/1200.webp 1200w',
    ].join(', '),
  )
  // Defaults when no explicit alt/dimensions were stored.
  const bare = heroImage(opp({ imageUrl: 'http://cdn.example.org/a.jpg' }))
  assert.equal(bare.src, 'https://cdn.example.org/a.jpg')
  assert.match(bare.alt, /Example Fellowship/)
  assert.equal(bare.srcSet, undefined)
  // Empty / unsafe sources return null.
  assert.equal(heroImage(opp({ imageUrl: 'javascript:alert(1)' })), null)
  assert.equal(heroImage(opp({ imageUrl: '' })), null)
})

test('heroImage accepts safe generated SVG cards, local media paths and admin data URLs', () => {
  const svgCard = heroImage(
    opp({
      imageUrl: 'data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciPjxwYXRoLz48L3N2Zz4=',
      imageSource: 'monogram',
    }),
  )
  assert.ok(svgCard?.src.startsWith('data:image/svg+xml;base64,'))
  const local = heroImage(opp({ imageUrl: '/opportunity-media/cards/ab/card.svg' }))
  assert.equal(local?.src, '/opportunity-media/cards/ab/card.svg')
  assert.equal(heroImage(opp({ imageUrl: '/opportunity-media/../../etc/passwd' })), null)
  const rasterData = heroImage(opp({ imageUrl: 'data:image/webp;base64,UklGRg==' }))
  assert.ok(rasterData?.src.startsWith('data:image/webp;base64,'))
  // Oversized embedded data URLs are rejected to keep the DOM light.
  const huge = `data:image/png;base64,${'A'.repeat(4_600_000)}`
  assert.equal(heroImage(opp({ imageUrl: huge })), null)
  // Variant http URLs are upgraded to https just like the primary source.
  const mixed = heroImage(
    opp({
      imageUrl: 'https://cdn.example.org/a.webp',
      imageVariants: { '480': 'http://cdn.example.org/a-480.webp' },
    }),
  )
  assert.equal(mixed?.srcSet, 'https://cdn.example.org/a-480.webp 480w')
})

test('organizerLogo accepts admin-uploaded or local logo assets and keeps listing protection', () => {
  const uploaded = organizerLogo(opp({ organizerLogoUrl: 'data:image/png;base64,iVBORw0KGgo=' }))
  assert.equal(uploaded, 'data:image/png;base64,iVBORw0KGgo=')
  const local = organizerLogo(opp({ organizerLogoUrl: '/opportunity-media/logos/ab/logo.svg' }))
  assert.equal(local, '/opportunity-media/logos/ab/logo.svg')
  // Listing-host logos are still rejected even when stored explicitly.
  const fromListing = organizerLogo(
    opp({
      applicationLink: 'https://www.uke.ac.uk/scholarship',
      organizerLogoUrl: 'https://opportunitydesk.org/wp-content/uploads/logo.png',
    }),
  )
  assert.equal(fromListing, null)
  assert.equal(
    organizerLogo(opp({ organizerLogoUrl: 'https://worldopportunitieshub.com/logo.png' })),
    null,
  )
})
