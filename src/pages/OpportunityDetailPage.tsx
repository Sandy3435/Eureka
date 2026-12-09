import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedOpportunities } from '../lib/store'
import { matchScore } from '../lib/matching'
import { safeExternalUrl } from '../lib/format'
import {
  getSavedOpportunityIds,
  saveOpportunityForUser,
  unsaveOpportunityForUser,
} from '../lib/platformStore'
import type { Opportunity } from '../data/mockData'

const DEFAULT_DOCS = [
  'High school transcript',
  'Two teacher or counselor recommendations',
  'Personal statement / essay',
  'Proof of income or financial aid documents (if applicable)',
]

export default function OpportunityDetailPage() {
  const { oppId } = useParams()
  const navigate = useNavigate()
  const { user, profile } = useAuth()
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [saved, setSaved] = useState(false)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    getPublishedOpportunities()
      .then(setOpps)
      .finally(() => setLoading(false))
  }, [])

  useEffect(() => {
    if (user) setSaved(getSavedOpportunityIds(user.id).includes(oppId ?? ''))
  }, [user, oppId])

  const opp = opps.find((o) => o.id === oppId)

  const score = useMemo(
    () => (opp ? matchScore(profile, opp.eligibility, opp.fullRide) : 0),
    [opp, profile],
  )

  if (loading) {
    return (
      <div className="flex h-40 items-center justify-center">
        <span className="material-symbols-outlined animate-spin text-[28px] text-primary" aria-label="Loading">
          progress_activity
        </span>
      </div>
    )
  }

  if (!opp) {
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

  const docs = opp.requiredDocuments?.length ? opp.requiredDocuments : DEFAULT_DOCS
  const tips: string[] = []
  if (opp.eligibility?.firstGenOnly || profile?.firstGen) {
    tips.push('As a first-generation student, prioritise the first-gen essay prompt and ask your counselor to confirm fee-waiver eligibility.')
  }
  if (opp.eligibility?.lowIncomeOnly || profile?.lowIncome) {
    tips.push("Gather your family's most recent tax returns early — income documentation is usually the slowest item to obtain.")
  }
  if (opp.eligibility?.minGpa != null) {
    tips.push(
      profile?.gpa != null && profile.gpa >= opp.eligibility.minGpa
        ? `Your GPA (${profile.gpa}) clears the ${opp.eligibility.minGpa} minimum. Keep an unofficial transcript handy.`
        : `This programme asks for a ${opp.eligibility.minGpa} GPA. Speak with your counselor about contextual review options.`,
    )
  }
  if (opp.eligibility?.requiresLeadership) {
    tips.push('Select 2–3 activities where you held a named leadership role; quantify your impact in the activity description.')
  }
  if (opp.eligibility?.nationalities?.length && profile?.nationality) {
    tips.push(`Your nationality (${profile.nationality}) is relevant to this opportunity's eligibility — verify the official rules before applying.`)
  }
  if (tips.length === 0) {
    tips.push('Complete the academic and activities sections of your profile so Eureka can personalise document guidance.')
  }

  const toggleSave = () => {
    if (!user) return
    if (saved) {
      unsaveOpportunityForUser(user.id, opp.id)
      setSaved(false)
    } else {
      saveOpportunityForUser(user.id, opp.id)
      setSaved(true)
    }
  }

  const levels = opp.eligibility?.educationLevels?.join(' / ') || 'Open to all levels'
  const meta = [opp.category ?? 'Scholarship', levels].filter(Boolean).join(' · ')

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
          <Section title="Eligibility">
            <ul className="flex flex-col gap-2.5">
              <Requirement text={opp.eligibility?.minGpa ? `Minimum GPA: ${opp.eligibility.minGpa}` : 'No stated GPA minimum'} />
              {opp.eligibility?.majors?.length ? (
                <Requirement text={`Intended majors: ${opp.eligibility.majors.join(', ')}`} />
              ) : null}
              {opp.eligibility?.educationLevels?.length ? (
                <Requirement text={`Study level: ${opp.eligibility.educationLevels.join(', ')}`} />
              ) : null}
              {opp.eligibility?.firstGenOnly && <Requirement text="First-generation college student" />}
              {opp.eligibility?.lowIncomeOnly && <Requirement text="Low-income / Pell-eligible" />}
              {opp.eligibility?.urmOnly && <Requirement text="Underrepresented minority" />}
              {opp.eligibility?.countries?.length ? (
                <Requirement text={`Country eligibility: ${opp.eligibility.countries.join(', ')}`} />
              ) : null}
              {opp.eligibility?.nationalities?.length ? (
                <Requirement text={`Nationality eligibility: ${opp.eligibility.nationalities.join(', ')}`} />
              ) : null}
              {opp.eligibility?.minActivities ? (
                <Requirement text={`At least ${opp.eligibility.minActivities} extracurricular activities`} />
              ) : null}
              {opp.eligibility?.requiresLeadership && <Requirement text="Demonstrated leadership experience" />}
            </ul>
          </Section>

          <Section title="Required documents">
            <ul className="flex flex-col gap-2.5">
              {docs.map((doc) => (
                <Requirement key={doc} text={doc} />
              ))}
            </ul>
          </Section>

          <Section title="How to apply">
            <p className="max-w-[68ch] whitespace-pre-line text-[13px] leading-6 text-on-surface-variant">
              {opp.instructions ||
                'Create an account on the official application portal, complete each section, upload the required documents, and submit before the deadline. Keep a copy of your submission confirmation.'}
            </p>
          </Section>

          <Section title="Guidance for you">
            <ul className="flex flex-col gap-3">
              {tips.map((tip) => (
                <li key={tip} className="flex items-start gap-2.5 text-[13px] leading-6 text-on-surface">
                  <span className="material-symbols-outlined mt-0.5 text-[16px] text-primary-container/80" aria-hidden="true">
                    lightbulb
                  </span>
                  <span className="text-pretty">{tip}</span>
                </li>
              ))}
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
                {opp.daysLeft > 0 ? `${opp.daysLeft} days left` : 'Check the official page'}
              </p>
            </div>
            <div className="text-right">
              <p className="text-[11px] text-on-surface-variant">Match</p>
              <p className="mt-1 text-[24px] font-bold leading-none tracking-[-0.03em] text-on-surface tabular-nums">
                {score}%
              </p>
            </div>
          </div>

          <dl className="mt-5 flex flex-col gap-3 border-t border-line pt-4 text-[12px]">
            <div>
              <dt className="text-[11px] text-on-surface-variant">Award</dt>
              <dd className="mt-0.5 leading-5 text-on-surface">{opp.award}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-on-surface-variant">Level</dt>
              <dd className="text-right font-medium text-on-surface">{levels}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-4">
              <dt className="text-on-surface-variant">Funding</dt>
              <dd className="text-right font-medium text-on-surface">
                {opp.fullRide ? 'Fully funded' : 'Partial or unclear'}
              </dd>
            </div>
          </dl>

          {safeExternalUrl(opp.applicationLink) && (
            <a
              href={safeExternalUrl(opp.applicationLink)}
              target="_blank"
              rel="noreferrer"
              className="mt-6 flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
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
            {saved ? 'Saved to tracker' : 'Save to tracker'}
          </button>
          <p className="mt-3 text-[11px] leading-5 text-on-surface-variant">
            Eureka summarises this programme. Always confirm dates, fees and eligibility on the official page.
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
