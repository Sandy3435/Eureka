import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import OpportunityDetailView from '../components/OpportunityDetailView'
import {
  getOpportunityById,
  getOpportunityInfoSessions,
  getPublishedOpportunities,
  peekOpportunityById,
  peekPublishedOpportunities,
} from '../lib/store'
import type { OpportunityInfoSession } from '../lib/store'
import { isExpired } from '../lib/format'
import type { Opportunity } from '../data/mockData'
import { trackEvent } from '../lib/analytics'

function isOpenOpportunity(opp: Opportunity | null): opp is Opportunity {
  return Boolean(opp && opp.published !== false && !isExpired(opp.deadlineDate))
}

export default function OpportunityDetailPage() {
  const { oppId } = useParams()
  const [opp, setOpp] = useState<Opportunity | null>(() => {
    if (!oppId) return null
    const cached = peekOpportunityById(oppId)
    return isOpenOpportunity(cached) ? cached : null
  })
  const [loading, setLoading] = useState(() => !opp)
  const [opps, setOpps] = useState<Opportunity[]>(() => peekPublishedOpportunities() ?? [])
  const [sessions, setSessions] = useState<OpportunityInfoSession[]>([])

  /* The single opportunity row renders as soon as it arrives; the similar pool
     and linked info sessions load independently in parallel. */
  useEffect(() => {
    let alive = true
    if (!oppId) {
      setOpp(null)
      setLoading(false)
      return
    }

    const cached = peekOpportunityById(oppId)
    if (isOpenOpportunity(cached)) {
      setOpp(cached)
      setLoading(false)
    } else {
      setOpp(null)
      setLoading(true)
    }

    getOpportunityById(oppId)
      .then((row) => {
        if (!alive) return
        setOpp(isOpenOpportunity(row) ? row : null)
      })
      .catch(() => {
        if (alive) setOpp(null)
      })
      .finally(() => {
        if (!alive) return
        setLoading(false)
        getPublishedOpportunities()
          .then((rows) => {
            if (alive) setOpps(rows)
          })
          .catch(() => {
            if (alive) setOpps([])
          })
      })

    return () => {
      alive = false
    }
  }, [oppId])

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

  const shownOpp = opp && opp.id === oppId ? opp : null
  const switching = Boolean(opp && opp.id !== oppId)

  if (loading || switching) {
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

  if (!shownOpp) {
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
      <OpportunityDetailView opp={shownOpp} allOpps={opps} infoSessions={sessions} source="app" />
    </div>
  )
}
