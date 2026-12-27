import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getOpportunityInfoSessions, getPublishedOpportunities } from '../lib/store'
import type { OpportunityInfoSession } from '../lib/store'
import { evaluateMatch, profileNeedsOnboarding } from '../lib/matching'
import { safeExternalUrl } from '../lib/format'
import { trackEvent } from '../lib/analytics'
import {
  getSavedOpportunityIds,
  saveOpportunityForUser,
  unsaveOpportunityForUser,
} from '../lib/platformStore'
import type { Opportunity } from '../data/mockData'
import { EligibilityBadge, ReasonChips } from '../components/ui'

export default function OpportunityDetailPage() {
  const { oppId } = useParams()
  const navigate = useNavigate()
  const { user, profile } = useAuth()
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [saved, setSaved] = useState(false)
  const [loading, setLoading] = useState(true)
  const [sessions, setSessions] = useState<OpportunityInfoSession[]>([])

  useEffect(() => {
    getPublishedOpportunities()
      .then(setOpps)
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (user) setSaved(getSavedOpportunityIds(user.id).includes(oppId ?? ''))
  }, [user, oppId])

  useEffect(() => {
    if (!oppId) return
    getOpportunityInfoSessions(oppId).then(setSessions).catch(() => setSessions([]))
  }, [oppId])

  const opp = opps.find((o) => o.id === oppId)

  useEffect(() => {
    if (opp) {
      trackEvent('opportunity_view', {
        entityType: 'opportunity',
        entityId: opp.id,
        source: 'app_detail',
        metadata: { category: opp.category ?? '', full_ride: Boolean(opp.fullRide) },
      })
    }
  }, [opp])

  const result = useMemo(
    () =>
      opp
        ? evaluateMatch(profile, opp.eligibility, {
            fullRide: opp.fullRide,
            daysLeft: opp.daysLeft,
          })
        : null,
    [opp, profile],
  )

  if (loading) {
    return (
      <div className="flex h-40 items-center justify-center">
        <span className="material-symbols-outlined animate-spin text-[28px] text-primary-container" aria-label="Loading">
          progress_activity
        </span>
      </div>
    )
  }

  if (!opp || !result) {
    return (
      <div className="flex min-h-[50vh] flex-col items-center justify-center gap-3 text-center">
        <span className="material-symbols-outlined text-[36px] text-on-surface-variant/50" aria-hidden="true">
          search_off
        </span>
        <p className="text-[15px] font-medium text-on-surface">Opportunity not found</p>
        <Link to="/opportunities" className="text-[12px] font-medium text-primary-container hover:text-primary">
          Back to opportunities
        </Link>
      </div>
    )
  }

  const docs = opp.requiredDocuments ?? []
  const e = opp.eligibility ?? {}
  const needsProfile = profileNeedsOnboarding(profile) && result.verdict === 'check'

  const toggleSave = () => {
    if (!user) return
    if (saved) {
      unsaveOpportunityForUser(user.id, opp.id)
      setSaved(false)
      trackEvent('opportunity_unsave', { entityType: 'opportunity', entityId: opp.id, source: 'app_detail' })
    } else {
      saveOpportunityForUser(user.id, opp.id)
      setSaved(true)
      trackEvent('opportunity_save', { entityType: 'opportunity', entityId: opp.id, source: 'app_detail' })
    }
  }

  const levels = e.educationLevels?.join(' / ') || 'Not stated — check official page'
  const meta = [opp.category ?? 'Opportunity', levels].filter(Boolean).join(' · ')
  const countries = e.countries?.filter(Boolean) ?? []
  const nationalities = e.nationalities?.filter(Boolean) ?? []

  return (
    <div className="mx-auto w-full max-w-[1040px] pb-12">
      {/* Top bar */}
      <div className="flex items-center justify-between border-b border-line py-3">
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="flex items-center gap-1.5 text-[12px] font-medium text-on-surface-variant transition-colors hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_back</span>
          Back to opportunities
        </button>
        <button
          type="button"
          onClick={toggleSave}
          className={`flex items-center gap-1.5 text-[12px] font-medium transition-colors ${
            saved ? 'text-primary-container' : 'text-on-surface-variant hover:text-on-surface'
          }`}
        >
          <span
            className="material-symbols-outlined text-[17px]"
            aria-hidden="true"
            style={{ fontVariationSettings: saved ? "'FILL' 1" : "'FILL' 0" }}
          >
            bookmark
          </span>
          {saved ? 'Saved' : 'Save'}
        </button>
      </div>

      {/* Title block */}
      <header className="mt-8 max-w-[68ch]">
        <p className="text-[12px] text-on-surface-variant">{meta}</p>
        <h1 className="mt-2 text-[32px] font-bold leading-10 tracking-[-0.03em] text-on-surface text-balance">
          {opp.title}
        </h1>
        <p className="mt-4 text-[14px] leading-7 text-on-surface-variant text-pretty">
          {opp.summary}
        </p>
      </header>

      <div className="mt-10 grid gap-12 xl:grid-cols-[minmax(0,1fr)_300px]">
        {/* Main content */}
        <div className="flex flex-col gap-10">
          <Section title="Eligibility check">
            <div className="flex flex-col gap-3">
              <EligibilityBadge verdict={result.verdict} label={result.label} />
              {result.reasons.length > 0 && (
                <ReasonChips reasons={result.reasons} limit={8} />
              )}
              {needsProfile && (
                <p className="text-[12px] leading-5 text-on-surface-variant">
                  Some requirements could not be checked because your profile is incomplete.{' '}
                  <Link to="/onboarding" className="font-medium text-primary-container hover:text-primary">
                    Complete your profile
                  </Link>{' '}
                  for a definitive answer.
                </p>
              )}
            </div>
          </Section>

          <Section title="Stated requirements">
            <ul className="flex flex-col gap-2.5">
              <Requirement
                text={
                  countries.length
                    ? `Country eligibility: ${countries.join(', ')}`
                    : 'Country eligibility: not stated by provider — check official page'
                }
              />
              {nationalities.length > 0 && (
                <Requirement text={`Nationality eligibility: ${nationalities.join(', ')}`} />
              )}
              <Requirement
                text={
                  e.educationLevels?.length
                    ? `Study level: ${e.educationLevels.join(', ')}`
                    : 'Study level: not stated by provider — check official page'
                }
              />
              {e.gender && e.gender.toLowerCase() !== 'any' && (
                <Requirement text={`Gender: open to ${e.gender} applicants`} />
              )}
              {(e.ageMin != null || e.ageMax != null) && (
                <Requirement
                  text={
                    e.ageMin != null && e.ageMax != null
                      ? `Age: ${e.ageMin}–${e.ageMax}`
                      : e.ageMin != null
                        ? `Age: ${e.ageMin}+`
                        : `Age: up to ${e.ageMax}`
                  }
                />
              )}
              {e.majors?.length ? <Requirement text={`Fields of study: ${e.majors.join(', ')}`} /> : null}
              {e.interests?.length ? <Requirement text={`Relevant interests: ${e.interests.join(', ')}`} /> : null}
              {(e.notes ?? []).map((note) => (
                <Requirement key={note} text={note} />
              ))}
            </ul>
          </Section>

          <Section title="Required documents">
            {docs.length > 0 ? (
              <ul className="flex flex-col gap-2.5">
                {docs.map((doc) => (
                  <Requirement key={doc} text={doc} />
                ))}
              </ul>
            ) : (
              <p className="text-[13px] leading-6 text-on-surface-variant">
                The provider has not listed required documents here. Check the official page and
                note exactly what they ask for before you start writing.
              </p>
            )}
          </Section>

          <Section title="How to apply">
            <p className="max-w-[68ch] whitespace-pre-line text-[13px] leading-6 text-on-surface-variant">
              {opp.instructions ||
                'Open the official application page, read the full call and eligibility rules, prepare the requested documents, and submit before the deadline. Keep a copy of your confirmation.'}
            </p>
          </Section>

          {sessions.length > 0 && (
            <Section title="Info sessions & webinars">
              <div className="border-t border-line">
                {sessions.map((s) => (
                  <div key={s.id} className="flex items-start justify-between gap-4 border-b border-line py-3">
                    <div className="min-w-0">
                      <p className="text-[13px] font-medium text-on-surface">{s.title}</p>
                      {(s.sessionDate || s.sessionTime) && (
                        <p className="mt-0.5 text-[12px] text-tertiary">
                          {[s.sessionDate, s.sessionTime].filter(Boolean).join(' · ')}
                        </p>
                      )}
                    </div>
                    {safeExternalUrl(s.registrationLink) && (
                      <a
                        href={safeExternalUrl(s.registrationLink)}
                        target="_blank"
                        rel="noreferrer"
                        className="shrink-0 text-[12px] font-medium text-primary-container hover:text-primary"
                      >
                        Register
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </Section>
          )}

          <Section title="How to strengthen your application">
            <ul className="flex flex-col gap-3">
              {result.verdict === 'not_eligible' ? (
                <Guidance text="You do not appear to meet one or more stated requirements above. If you believe a requirement does not apply to you, confirm with the provider before spending time on an application." />
              ) : result.verdict === 'eligible' ? (
                <Guidance text="You appear to meet the stated eligibility criteria. Save this opportunity, note the deadline, and start with the first document on the list." />
              ) : (
                <Guidance text="Some eligibility details are missing or unconfirmed. Check the official page or ask the provider before writing a full application." />
              )}
              {opp.fullRide === false && (
                <Guidance text="This opportunity is not marked fully funded. Check what costs (travel, accommodation, fees) you would need to cover yourself." />
              )}
              {opp.noEssay && (
                <Guidance text="The provider states no essay is required — prioritise the form and documents." />
              )}
              <Guidance text="Ask a mentor or someone you trust to read your statement once, and submit at least 48 hours before the deadline." />
            </ul>
          </Section>
        </div>

        {/* Deadline rail */}
        <aside className="h-max border-t border-line pt-5 xl:sticky xl:top-24">
          <div className="flex items-start justify-between gap-4">
            <div>
              <p className="text-[11px] text-on-surface-variant">Deadline</p>
              <p className={`mt-1 text-[14px] font-semibold ${opp.daysLeft <= 21 ? 'text-tertiary' : 'text-on-surface'}`}>
                {opp.deadline}
              </p>
              <p className="mt-0.5 text-[12px] text-on-surface-variant">
                {opp.daysLeft > 0 ? `${opp.daysLeft} days left` : 'Rolling / check official page'}
              </p>
            </div>
            <div className="text-right">
              <p className="text-[11px] text-on-surface-variant">Eligibility</p>
              <div className="mt-1">
                <EligibilityBadge verdict={result.verdict} label={result.label} />
              </div>
            </div>
          </div>

          <dl className="mt-5 flex flex-col gap-3 border-t border-line pt-4 text-[12px]">
            <div>
              <dt className="text-[11px] text-on-surface-variant">Award</dt>
              <dd className="mt-0.5 leading-5 text-on-surface">{opp.award || 'Not stated'}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-on-surface-variant">Level</dt>
              <dd className="text-right font-medium text-on-surface">{levels}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-on-surface-variant">Funding</dt>
              <dd className="text-right font-medium text-on-surface">
                {opp.fullRide ? 'Fully funded' : 'Partial / unclear'}
              </dd>
            </div>
          </dl>

          {safeExternalUrl(opp.applicationLink) && (
            <a
              href={safeExternalUrl(opp.applicationLink)}
              target="_blank"
              rel="noreferrer"
              onClick={() =>
                trackEvent('opportunity_apply_click', {
                  entityType: 'opportunity',
                  entityId: opp.id,
                  source: 'app_detail',
                  immediate: true,
                  metadata: { deadline_status: opp.deadlineStatus ?? '' },
                })
              }
              className="mt-6 flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container px-3 text-center text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
            >
              Open official application
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">open_in_new</span>
            </a>
          )}
          <button
            type="button"
            onClick={toggleSave}
            className={`mt-2 flex h-10 w-full items-center justify-center gap-1.5 rounded-md border text-[13px] font-semibold transition-colors ${
              saved
                ? 'border-primary-container/30 bg-primary-fixed text-on-primary-fixed-variant'
                : 'border-line text-on-surface-variant hover:border-outline-variant hover:text-on-surface'
            }`}
          >
            {saved ? 'Saved to your list' : 'Save to your list'}
          </button>
          <p className="mt-3 text-[11px] leading-5 text-on-surface-variant">
            Eureka summarises this programme from its official page. Dates, fees and eligibility
            can change — always confirm on the official page before you apply.
          </p>
        </aside>
      </div>
    </div>
  )
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="border-t border-line pt-6">
      <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">{title}</h2>
      <div className="mt-3.5">{children}</div>
    </section>
  )
}

function Requirement({ text }: { text: string }) {
  return (
    <li className="flex items-start gap-2.5 text-[13px] leading-6 text-on-surface">
      <span className="material-symbols-outlined mt-1 text-[13px] text-on-surface-variant/50" aria-hidden="true">
        check
      </span>
      <span>{text}</span>
    </li>
  )
}

function Guidance({ text }: { text: string }) {
  return (
    <li className="flex items-start gap-2.5 text-[13px] leading-6 text-on-surface">
      <span className="material-symbols-outlined mt-0.5 text-[16px] text-primary-container/80" aria-hidden="true">
        lightbulb
      </span>
      <span className="text-pretty">{text}</span>
    </li>
  )
}
