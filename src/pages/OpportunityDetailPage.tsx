import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import OpportunityDetailView from '../components/OpportunityDetailView'
import { getOpportunityInfoSessions, getPublishedOpportunities } from '../lib/store'
import type { OpportunityInfoSession } from '../lib/store'
import type { Opportunity } from '../data/mockData'
import { trackEvent } from '../lib/analytics'

export default function OpportunityDetailPage() {
  const { oppId } = useParams()
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [sessions, setSessions] = useState<OpportunityInfoSession[]>([])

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

  useEffect(() => {
    if (!oppId) {
      setSessions([])
      return
    }
    let alive = true
    getOpportunityInfoSessions(oppId)
      .then((rows) => {
        if (alive) setSessions(rows)
      })
      .catch(() => {
        if (alive) setSessions([])
      })
    return () => {
      alive = false
    }
  }, [oppId])

  const opp = useMemo(() => opps.find((o) => o.id === oppId), [opps, oppId])

  useEffect(() => {
    if (!opp) return
    document.title = `${opp.title} — Eureka`
    trackEvent('opportunity_view', {
      entityType: 'opportunity',
      entityId: opp.id,
      source: 'app_detail',
      metadata: { category: opp.category ?? '', full_ride: Boolean(opp.fullRide) },
    })
  }, [opp])

  if (loading) {
    return (
      <div className="flex h-52 items-center justify-center">
        <span
          className="material-symbols-outlined animate-spin text-[28px] text-primary-container"
          aria-label="Loading"
        >
          progress_activity
        </span>
      </div>
    )
  }

  if (!opp) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-center">
        <span
          className="material-symbols-outlined text-[36px] text-on-surface-variant/50"
          aria-hidden="true"
        >
          search_off
        </span>
        <p className="text-[15px] font-medium text-on-surface">Opportunity not found</p>
        <Link to="/opportunities" className="text-[12px] font-medium text-primary-container hover:text-primary">
          Back to opportunities
        </Link>
      </div>
    )
  }

  return (
    <div className="mx-auto w-full max-w-[1120px] pb-5">
      <OpportunityDetailView opp={opp} allOpps={opps} infoSessions={sessions} source="app" />
    </div>
  )
}
