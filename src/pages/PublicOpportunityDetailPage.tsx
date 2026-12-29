import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import PublicHeader from '../components/PublicHeader'
import OpportunityDetailView from '../components/OpportunityDetailView'
import { getPublishedOpportunities } from '../lib/store'
import type { Opportunity } from '../data/mockData'
import { resolveHeroImageForMetadata } from '../lib/opportunityDetailMeta'
import { trackEvent } from '../lib/analytics'

export default function PublicOpportunityDetailPage() {
  const { oppId } = useParams()
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let alive = true
    getPublishedOpportunities()
      .then((rows) => {
        if (alive) setOpps(rows)
      })
      .catch(() => {
        if (alive) setOpps([])
      })
      .finally(() => {
        if (alive) setLoading(false)
      })
    return () => {
      alive = false
    }
  }, [])

  const opp = useMemo(() => opps.find((o) => o.id === oppId), [opps, oppId])

  useEffect(() => {
    if (!opp) return
    document.title = `${opp.title} — Eureka`
    let meta = document.querySelector('meta[name="description"]') as HTMLMetaElement | null
    if (!meta) {
      meta = document.createElement('meta')
      meta.name = 'description'
      document.head.appendChild(meta)
    }
    meta.content = (opp.about || opp.summary || '').slice(0, 300)

    const image = resolveHeroImageForMetadata(opp)
    let ogImage = document.querySelector('meta[property="og:image"]') as HTMLMetaElement | null
    if (image) {
      if (!ogImage) {
        ogImage = document.createElement('meta')
        ogImage.setAttribute('property', 'og:image')
        document.head.appendChild(ogImage)
      }
      ogImage.content = image
    } else if (ogImage) {
      ogImage.remove()
    }

    const script = document.createElement('script')
    script.type = 'application/ld+json'
    script.id = 'eureka-opportunity-jsonld'
    script.textContent = JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'EducationalOccupationalProgram',
      name: opp.title,
      description: opp.about || opp.summary,
      provider: { '@type': 'Organization', name: opp.organizer || opp.sourceName || 'Official provider' },
      applicationDeadline: opp.deadlineDate || undefined,
      url: window.location.href,
      image: image || undefined,
      educationalProgramMode: 'full-time',
    })
    document.getElementById('eureka-opportunity-jsonld')?.remove()
    document.head.appendChild(script)

    trackEvent('opportunity_view', {
      entityType: 'opportunity',
      entityId: opp.id,
      source: 'public_web',
      metadata: { category: opp.category ?? '', full_ride: Boolean(opp.fullRide) },
    })
    return () => {
      script.remove()
    }
  }, [opp])

  if (loading) {
    return (
      <div className="min-h-dvh bg-surface">
        <PublicHeader />
        <div className="flex h-52 items-center justify-center">
          <span
            className="material-symbols-outlined animate-spin text-[28px] text-primary-container"
            aria-label="Loading"
          >
            progress_activity
          </span>
        </div>
      </div>
    )
  }

  if (!opp) {
    return (
      <div className="min-h-dvh bg-surface">
        <PublicHeader />
        <main className="mx-auto flex min-h-[50vh] max-w-[720px] flex-col items-center justify-center px-4 text-center">
          <span
            className="material-symbols-outlined text-[38px] text-on-surface-variant/50"
            aria-hidden="true"
          >
            search_off
          </span>
          <h1 className="mt-3 text-[22px] font-bold tracking-[-0.02em] text-on-surface">
            This opportunity is no longer listed
          </h1>
          <p className="mt-2 max-w-[46ch] text-[13px] leading-6 text-on-surface-variant">
            It may have expired or been unpublished after a link or deadline check. Browse the
            current open opportunities instead.
          </p>
          <Link
            to="/opportunities"
            className="mt-5 flex h-10 items-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white hover:opacity-95"
          >
            Browse open opportunities
          </Link>
        </main>
      </div>
    )
  }

  return (
    <div className="min-h-dvh bg-surface font-sans text-on-surface antialiased">
      <PublicHeader />
      <main className="mx-auto w-full max-w-[1120px] px-4 pb-28 pt-5 md:px-8 md:pb-16 md:pt-7">
        <OpportunityDetailView opp={opp} allOpps={opps} source="public" />
      </main>
    </div>
  )
}
