import { useEffect, useMemo, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import PublicHeader from '../components/PublicHeader'
import AuthPromptModal from '../components/AuthPromptModal'
import { getPublishedOpportunities } from '../lib/store'
import type { Opportunity } from '../data/mockData'
import { shortDeadline } from '../lib/format'
import { trackEvent } from '../lib/analytics'

function eligibilityRows(opp: Opportunity): { label: string; value: string }[] {
  const e = opp.eligibility ?? {}
  const rows: { label: string; value: string }[] = []
  if (e.countries?.length) rows.push({ label: 'Eligible countries', value: e.countries.join(', ') })
  if (e.nationalities?.length) rows.push({ label: 'Eligible nationalities', value: e.nationalities.join(', ') })
  if (e.educationLevels?.length) rows.push({ label: 'Study levels', value: e.educationLevels.join(', ') })
  if (e.majors?.length) rows.push({ label: 'Fields', value: e.majors.join(', ') })
  if (e.gender && e.gender !== 'any') rows.push({ label: 'Gender', value: e.gender })
  if (e.ageMin || e.ageMax) {
    rows.push({
      label: 'Age',
      value:
        e.ageMin && e.ageMax
          ? `${e.ageMin}–${e.ageMax}`
          : e.ageMin
            ? `${e.ageMin}+`
            : `Up to ${e.ageMax}`,
    })
  }
  if (e.notes?.length) rows.push({ label: 'Other conditions', value: e.notes.join(' ') })
  return rows
}

export default function PublicOpportunityDetailPage() {
  const { oppId } = useParams()
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [authOpen, setAuthOpen] = useState(false)

  useEffect(() => {
    getPublishedOpportunities()
      .then(setOpps)
      .finally(() => setLoading(false))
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
    meta.content = (opp.summary || '').slice(0, 300)

    const script = document.createElement('script')
    script.type = 'application/ld+json'
    script.id = 'eureka-opportunity-jsonld'
    script.textContent = JSON.stringify({
      '@context': 'https://schema.org',
      '@type': 'EducationalOccupationalProgram',
      name: opp.title,
      description: opp.summary,
      provider: { '@type': 'Organization', name: opp.organizer || opp.sourceName || 'Official provider' },
      applicationDeadline: opp.deadlineDate || undefined,
      url: window.location.href,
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
      <div className="min-h-dvh bg-white">
        <PublicHeader />
        <div className="flex h-52 items-center justify-center">
          <span className="material-symbols-outlined animate-spin text-[28px] text-primary-container" aria-label="Loading">
            progress_activity
          </span>
        </div>
      </div>
    )
  }

  if (!opp) {
    return (
      <div className="min-h-dvh bg-white">
        <PublicHeader />
        <main className="mx-auto flex min-h-[50vh] max-w-[720px] flex-col items-center justify-center px-4 text-center">
          <span className="material-symbols-outlined text-[38px] text-on-surface-variant/50" aria-hidden="true">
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

  const elig = eligibilityRows(opp)
  const docs = opp.requiredDocuments ?? []
  const closedSoon = opp.daysLeft > 0 && opp.daysLeft <= 21

  const openApplyPrompt = () => {
    trackEvent('public_opportunity_apply_prompt', {
      entityType: 'opportunity',
      entityId: opp.id,
      source: 'public_detail',
      metadata: { action: 'apply_now' },
    })
    setAuthOpen(true)
  }

  return (
    <div className="min-h-dvh bg-white text-on-surface">
      <PublicHeader />
      <main className="mx-auto w-full max-w-[1040px] px-4 pb-24 pt-8 md:px-8 md:pt-12 lg:pb-20">
        <Link
          to="/opportunities"
          className="inline-flex items-center gap-1.5 text-[12px] font-medium text-on-surface-variant transition-colors hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_back</span>
          All opportunities
        </Link>

        <header className="mt-6 max-w-[760px]">
          <div className="flex flex-wrap items-center gap-2">
            <span className="rounded-full bg-surface-container-low px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wide text-on-surface-variant">
              {opp.category ?? 'Opportunity'}
            </span>
            {opp.fullRide && (
              <span className="rounded-full bg-secondary-container px-2.5 py-1 text-[11px] font-semibold text-on-secondary-container">
                Fully funded
              </span>
            )}
            {closedSoon && (
              <span className="rounded-full bg-tertiary-container px-2.5 py-1 text-[11px] font-semibold text-on-tertiary-container">
                Closing soon
              </span>
            )}
            {opp.verifiedAt && (
              <span className="inline-flex items-center gap-1 rounded-full bg-primary-fixed px-2.5 py-1 text-[11px] font-semibold text-on-primary-fixed-variant">
                <span className="material-symbols-outlined text-[13px]" aria-hidden="true">verified</span>
                Checked against official page
              </span>
            )}
          </div>
          <h1 className="mt-4 text-[32px] font-bold leading-[1.15] tracking-[-0.035em] text-on-surface sm:text-[40px]">
            {opp.title}
          </h1>
          {(opp.organizer || opp.sourceName) && (
            <p className="mt-2 text-[13px] text-on-surface-variant">
              {opp.organizer || opp.sourceName}
            </p>
          )}
          <p className="mt-5 max-w-[68ch] whitespace-pre-line text-[14px] leading-7 text-on-surface-variant">
            {opp.summary}
          </p>
        </header>

        <div className="mt-8 grid gap-10 lg:grid-cols-[minmax(0,1fr)_320px]">
          <div className="flex flex-col gap-8">
            <section className="rounded-lg border border-line bg-white p-5">
              <h2 className="text-[17px] font-bold tracking-[-0.02em] text-on-surface">At a glance</h2>
              <dl className="mt-4 grid gap-4 sm:grid-cols-2">
                <div>
                  <dt className="text-[11px] uppercase tracking-wide text-on-surface-variant">Deadline</dt>
                  <dd className="mt-1 text-[13px] font-semibold text-on-surface">
                    {shortDeadline(opp.deadline) || 'Check official page'}
                    {opp.daysLeft > 0 && shortDeadline(opp.deadline) !== 'Rolling' && (
                      <span className="ml-1 font-normal text-on-surface-variant">· {opp.daysLeft} days left</span>
                    )}
                  </dd>
                </div>
                <div>
                  <dt className="text-[11px] uppercase tracking-wide text-on-surface-variant">Award</dt>
                  <dd className="mt-1 text-[13px] font-medium leading-5 text-on-surface">{opp.award || 'See official page'}</dd>
                </div>
                {opp.deadlineStatus === 'rolling' && (
                  <div className="sm:col-span-2">
                    <dt className="text-[11px] uppercase tracking-wide text-on-surface-variant">Application cycle</dt>
                    <dd className="mt-1 text-[13px] text-on-surface">
                      Rolling / currently open according to the official page. Rechecked weekly.
                    </dd>
                  </div>
                )}
              </dl>
            </section>

            <section className="border-t border-line pt-6">
              <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">
                Eligibility from the official page
              </h2>
              <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
                Provider-stated criteria. Sign in to check them against your profile and see a
                personal eligibility verdict.
              </p>
              {elig.length > 0 ? (
                <dl className="mt-4 flex flex-col divide-y divide-line">
                  {elig.map((r) => (
                    <div key={r.label} className="grid gap-1 py-3 sm:grid-cols-[180px_minmax(0,1fr)] sm:gap-4">
                      <dt className="text-[12px] text-on-surface-variant">{r.label}</dt>
                      <dd className="text-[13px] leading-6 text-on-surface">{r.value}</dd>
                    </div>
                  ))}
                </dl>
              ) : (
                <p className="mt-3 rounded-md border border-line bg-surface-container-low p-3 text-[12px] leading-5 text-on-surface-variant">
                  Eligibility details are not stated on the official page. Check the source before
                  applying.
                </p>
              )}
            </section>

            {opp.instructions && (
              <section className="border-t border-line pt-6">
                <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">How to apply</h2>
                <p className="mt-3 max-w-[68ch] whitespace-pre-line text-[13px] leading-6 text-on-surface-variant">
                  {opp.instructions}
                </p>
              </section>
            )}

            {docs.length > 0 && (
              <section className="border-t border-line pt-6">
                <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">Typical documents</h2>
                <ul className="mt-3 flex flex-col gap-2">
                  {docs.map((d) => (
                    <li key={d} className="flex items-start gap-2 text-[13px] leading-5 text-on-surface-variant">
                      <span className="material-symbols-outlined mt-0.5 text-[16px] text-primary-container" aria-hidden="true">
                        description
                      </span>
                      {d}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>

          <aside className="h-max rounded-lg border border-line bg-surface-container-lowest p-5 lg:sticky lg:top-24">
            <p className="text-[12px] font-semibold text-on-surface">Want to apply?</p>
            <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
              Create a free account to check your eligibility, save this opportunity and apply with
              guidance.
            </p>
            <button
              type="button"
              onClick={openApplyPrompt}
              className="mt-4 flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container px-3 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
            >
              Apply now
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
            </button>
            <Link
              to="/login"
              onClick={() =>
                trackEvent('public_opportunity_apply_prompt', {
                  entityType: 'opportunity',
                  entityId: opp.id,
                  source: 'public_detail',
                  metadata: { action: 'login' },
                })
              }
              className="mt-2 flex h-10 w-full items-center justify-center gap-1.5 rounded-md border border-line bg-surface-container-lowest px-3 text-[13px] font-semibold text-on-surface transition-colors hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
            >
              Sign in
            </Link>
            <p className="mt-4 text-[11px] leading-5 text-on-surface-variant">
              {opp.verifiedAt
                ? 'Summary checked against the official page. Dates, fees and eligibility can change — always confirm at the source before applying.'
                : 'Eureka summarises this programme from its official page. Dates, fees and eligibility can change — always confirm at the source before applying.'}
            </p>
          </aside>
        </div>
      </main>

      <div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white/95 px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur lg:hidden">
        <button
          type="button"
          onClick={openApplyPrompt}
          className="flex h-11 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        >
          Apply now
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">arrow_forward</span>
        </button>
      </div>

      <AuthPromptModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        variant="apply"
        opportunityTitle={opp.title}
        opportunityId={opp.id}
      />
    </div>
  )
}
