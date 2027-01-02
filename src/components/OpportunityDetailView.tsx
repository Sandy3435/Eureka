import { useEffect, useMemo, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import type { Opportunity } from '../data/mockData'
import type { OpportunityInfoSession } from '../lib/store'
import {
  ageRangeText,
  aboutText,
  activityItems,
  applicationSteps,
  benefitHeadline,
  benefitItems,
  contactEmail,
  deadlineIndicator,
  documentItems,
  eligibilityBullets,
  fundingLabel,
  isListingHost,
  keyDateItems,
  locationIndicator,
  locationText,
  notesItems,
  opportunityTypeLabel,
  organizerName,
} from '../lib/opportunityDetail'
import { recommendSimilarOpportunities } from '../lib/recommendations'
import { backDestination, withNext } from '../lib/navigation'
import { safeExternalUrl } from '../lib/format'
import { trackEvent } from '../lib/analytics'
import {
  getSavedOpportunityIds,
  SAVED_EVENT,
  saveOpportunityForUser,
  unsaveOpportunityForUser,
} from '../lib/platformStore'
import {
  clearPendingSave,
  peekPendingSave,
  queuePendingSave,
  takePendingSave,
} from '../lib/pendingAction'
import { evaluateMatch, profileNeedsOnboarding } from '../lib/matching'
import AuthPromptModal from './AuthPromptModal'
import OpportunityCard from './OpportunityCard'
import OpportunityImage from './OpportunityImage'
import OrganizerLogo from './OrganizerLogo'
import { EligibilityBadge, ReasonChips } from './ui'

interface OpportunityDetailViewProps {
  opp: Opportunity
  allOpps: Opportunity[]
  infoSessions?: OpportunityInfoSession[]
  source: 'public' | 'app'
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return true
    }
  } catch {
    // fall through to the legacy copy path
  }
  try {
    const area = document.createElement('textarea')
    area.value = text
    area.setAttribute('readonly', '')
    area.style.position = 'fixed'
    area.style.opacity = '0'
    document.body.appendChild(area)
    area.select()
    const ok = document.execCommand('copy')
    document.body.removeChild(area)
    return ok
  } catch {
    return false
  }
}

const ACTIVITY_PREFIX_RE =
  /^(Application|After selection|Before arrival|After arrival|During the programme|Programme|Selection|Interview|Online|In person):\s+(.+)$/i

function ActivityItemText({ text }: { text: string }) {
  const match = ACTIVITY_PREFIX_RE.exec(text)
  if (!match) return <span className="text-pretty">{text}</span>
  return (
    <span className="text-pretty">
      <span className="font-semibold text-on-surface">{match[1]}:</span> {match[2]}
    </span>
  )
}

function SectionHeading({
  icon,
  children,
  id,
}: {
  icon?: string
  children: React.ReactNode
  id?: string
}) {
  return (
    <div className="flex items-center gap-2.5">
      {icon && (
        <span
          aria-hidden="true"
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary-fixed text-primary-container"
        >
          <span className="material-symbols-outlined text-[18px]">{icon}</span>
        </span>
      )}
      <h2
        id={id}
        className="text-balance text-[19px] font-bold leading-6 tracking-[-0.02em] text-on-surface sm:text-[20px]"
      >
        {children}
      </h2>
    </div>
  )
}

function Indicator({
  icon,
  label,
  value,
  detail,
  muted,
  urgent,
  fullValue,
}: {
  icon: string
  label: string
  value: string
  detail?: string
  muted?: boolean
  urgent?: boolean
  fullValue?: string
}) {
  return (
    <div
      className="flex min-w-0 items-start gap-2.5 bg-surface-container-lowest p-3.5 sm:p-4"
      title={fullValue}
    >
      <span
        aria-hidden="true"
        className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
          urgent ? 'bg-tertiary-container text-tertiary' : 'bg-primary-fixed text-primary-container'
        }`}
      >
        <span className="material-symbols-outlined text-[18px]">{icon}</span>
      </span>
      <div className="min-w-0">
        <p className="text-[10px] font-semibold uppercase tracking-[0.08em] text-on-surface-variant">
          {label}
        </p>
        <p
          className={`mt-0.5 text-balance text-[13px] font-semibold leading-5 ${
            muted ? 'text-on-surface-variant' : 'text-on-surface'
          }`}
        >
          {value}
        </p>
        {detail && (
          <p
            className={`mt-0.5 text-[11px] leading-4 ${
              urgent ? 'font-medium text-tertiary' : 'text-on-surface-variant'
            }`}
          >
            {detail}
          </p>
        )}
      </div>
    </div>
  )
}

export default function OpportunityDetailView({
  opp,
  allOpps,
  infoSessions = [],
  source,
}: OpportunityDetailViewProps) {
  const { user, profile } = useAuth()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()

  const [saved, setSaved] = useState(false)
  const [shareLabel, setShareLabel] = useState<'Share' | 'Link copied'>('Share')
  const [notice, setNotice] = useState('')
  const [authPrompt, setAuthPrompt] = useState<{
    title?: string
    id?: string
    nextPath?: string
  } | null>(null)

  const backTo = backDestination(location.state)
  const officialUrl = (raw?: string | null): string => {
    const safe = safeExternalUrl(raw)
    if (!safe) return ''
    try {
      const host = new URL(safe).hostname.toLowerCase().replace(/^www\./, '')
      if (isListingHost(host)) return ''
    } catch {
      return ''
    }
    return safe
  }
  const applyUrl = officialUrl(opp.applicationLink) || officialUrl(opp.sourceUrl)
  const detailPath = `/opportunities/${opp.id}`
  const signInToApplyPath = withNext('/login', detailPath)

  const about = aboutText(opp)
  const benefits = benefitItems(opp)
  const activities = activityItems(opp)
  const keyDates = keyDateItems(opp)
  const eligibility = eligibilityBullets(opp)
  const notes = notesItems(opp)
  const email = contactEmail(opp)
  const documents = documentItems(opp)
  const steps = applicationSteps(opp)
  const headline = benefitHeadline(opp)
  const funding = fundingLabel(opp)
  const deadline = deadlineIndicator(opp)
  const age = ageRangeText(opp)
  const organizer = organizerName(opp)
  const showNotes = notes.length > 0 || documents.length > 0 || steps.length > 0 || Boolean(email)

  const similar = useMemo(
    () => recommendSimilarOpportunities(opp, allOpps, 4),
    [opp, allOpps],
  )

  const matchResult = useMemo(
    () =>
      source === 'app' && user
        ? evaluateMatch(profile, opp.eligibility, {
            fullRide: opp.fullRide,
            daysLeft: opp.daysLeft,
          })
        : null,
    [source, user, profile, opp],
  )
  const needsProfile = Boolean(
    matchResult && source === 'app' && profileNeedsOnboarding(profile) && matchResult.verdict === 'check',
  )

  /* Scroll to the top when moving between opportunities via More like this. */
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [opp.id])

  /* Keep the saved state in sync across local save events. */
  useEffect(() => {
    const sync = () => {
      setSaved(Boolean(user && getSavedOpportunityIds(user.id).includes(opp.id)))
    }
    sync()
    window.addEventListener(SAVED_EVENT, sync)
    return () => window.removeEventListener(SAVED_EVENT, sync)
  }, [user, opp.id])

  /* Complete a save that was started before sign-in. */
  useEffect(() => {
    if (!user || !opp.id) return
    const saveParam = searchParams.get('save') === '1'
    const pending = peekPendingSave() === opp.id
    if (!saveParam && !pending) return
    if (!getSavedOpportunityIds(user.id).includes(opp.id)) {
      saveOpportunityForUser(user.id, opp.id)
      trackEvent('opportunity_save', {
        entityType: 'opportunity',
        entityId: opp.id,
        source: `${source}_detail_auth`,
      })
      setNotice('Saved to your opportunities.')
    }
    if (pending) takePendingSave()
    if (saveParam) {
      const next = new URLSearchParams(searchParams)
      next.delete('save')
      setSearchParams(next, { replace: true })
    }
  }, [user, opp.id, searchParams, setSearchParams, source])

  useEffect(() => {
    if (!notice) return
    const timer = window.setTimeout(() => setNotice(''), 2400)
    return () => window.clearTimeout(timer)
  }, [notice])

  useEffect(() => {
    if (shareLabel !== 'Link copied') return
    const timer = window.setTimeout(() => setShareLabel('Share'), 2200)
    return () => window.clearTimeout(timer)
  }, [shareLabel])

  const trackSave = (id: string, saving: boolean, surface: string) => {
    trackEvent(saving ? 'opportunity_save' : 'opportunity_unsave', {
      entityType: 'opportunity',
      entityId: id,
      source: surface,
    })
  }

  const toggleSave = () => {
    if (!user) {
      queuePendingSave(opp.id)
      setAuthPrompt({
        title: opp.title,
        id: opp.id,
        nextPath: detailPath,
      })
      return
    }
    if (saved) {
      unsaveOpportunityForUser(user.id, opp.id)
      setSaved(false)
      setNotice('Removed from your saved opportunities.')
      trackSave(opp.id, false, `${source}_detail`)
    } else {
      saveOpportunityForUser(user.id, opp.id)
      setSaved(true)
      setNotice('Saved to your opportunities.')
      trackSave(opp.id, true, `${source}_detail`)
    }
  }

  const handleSimpleSave = (target: Opportunity) => {
    if (!user) {
      queuePendingSave(target.id)
      setAuthPrompt({
        title: target.title,
        id: target.id,
        nextPath: detailPath,
      })
      return
    }
    const already = getSavedOpportunityIds(user.id).includes(target.id)
    if (already) {
      unsaveOpportunityForUser(user.id, target.id)
      trackSave(target.id, false, `${source}_similar`)
      setNotice(`Removed “${target.title}” from saved opportunities.`)
    } else {
      saveOpportunityForUser(user.id, target.id)
      trackSave(target.id, true, `${source}_similar`)
      setNotice(`Saved “${target.title}” to your opportunities.`)
    }
  }

  const handleShare = async () => {
    const url = `${window.location.origin}${detailPath}`
    const ok = await copyText(url)
    if (ok) {
      setShareLabel('Link copied')
      trackEvent('opportunity_share', {
        entityType: 'opportunity',
        entityId: opp.id,
        source: `${source}_detail`,
        metadata: { method: 'copy_link' },
      })
    } else {
      setNotice('Could not copy the link. Copy it from your browser address bar.')
    }
  }

  const handleApply = () => {
    trackEvent('opportunity_apply_click', {
      entityType: 'opportunity',
      entityId: opp.id,
      source: `${source}_detail`,
      immediate: true,
      metadata: { deadline_status: opp.deadlineStatus ?? '' },
    })
  }

  const mentorshipNext = `/sprints?opportunity=${encodeURIComponent(opp.id)}`

  const glanceItems: { label: string; value: string; title?: string; urgent?: boolean }[] = [
    { label: 'Organizer', value: organizer },
    { label: 'Type', value: opportunityTypeLabel(opp) },
    {
      label: 'Location',
      value: locationIndicator(opp),
      title: locationText(opp),
    },
    {
      label: 'Deadline',
      value: deadline.detail ? `${deadline.value} · ${deadline.detail}` : deadline.value,
      urgent: deadline.urgent,
    },
    { label: 'Funding', value: funding },
  ]

  return (
    <div className="w-full pb-8 text-on-surface">
      {/* Hero + indicators */}
      <section className="rounded-2xl border border-line bg-surface-container-lowest p-4 sm:p-6 lg:p-8">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <Link
            to={backTo}
            className="inline-flex h-11 items-center gap-1.5 rounded-md px-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container sm:h-10"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              arrow_back
            </span>
            Back
            <span className="hidden font-normal text-on-surface-variant/80 sm:inline">
              to opportunities
            </span>
          </Link>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={handleShare}
              aria-label={shareLabel === 'Share' ? 'Copy link to this opportunity' : 'Link copied'}
              className="inline-flex h-11 items-center gap-1.5 rounded-md border border-line bg-surface-container-lowest px-3 text-[12px] font-semibold text-on-surface transition-colors hover:border-outline-variant hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container sm:h-10"
            >
              <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                {shareLabel === 'Link copied' ? 'check' : 'share'}
              </span>
              <span aria-live="polite">{shareLabel}</span>
            </button>
            <button
              type="button"
              onClick={toggleSave}
              aria-pressed={saved}
              className={`inline-flex h-11 items-center gap-1.5 rounded-md border px-3 text-[12px] font-semibold transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container sm:h-10 ${
                saved
                  ? 'border-primary-container/30 bg-primary-fixed text-primary-container'
                  : 'border-line bg-surface-container-lowest text-on-surface hover:border-outline-variant hover:bg-surface-container-low'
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
        </div>

        <div className="mt-5 grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(300px,380px)] lg:items-start lg:gap-10">
          <div className="min-w-0">
            <div className="flex items-center gap-2.5">
              <OrganizerLogo opp={opp} size="md" />
              <div className="min-w-0">
                <p className="truncate text-[13px] font-semibold leading-5 text-on-surface">
                  {organizer}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] leading-4 text-on-surface-variant">
                  <span>{opportunityTypeLabel(opp)}</span>
                  {opp.verifiedAt && (
                    <span className="inline-flex items-center gap-1 text-secondary">
                      <span className="material-symbols-outlined text-[13px]" aria-hidden="true">
                        verified
                      </span>
                      Checked against official page
                    </span>
                  )}
                </p>
              </div>
            </div>

            <h1 className="mt-4 text-balance text-[30px] font-bold leading-[1.12] tracking-[-0.035em] text-on-surface sm:text-[36px] lg:text-[40px]">
              {opp.title}
            </h1>

            <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-3">
              {!user ? (
                <Link
                  to={signInToApplyPath}
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-md bg-primary-container px-5 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
                >
                  Sign in to apply
                  <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                    login
                  </span>
                </Link>
              ) : applyUrl ? (
                <a
                  href={applyUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={handleApply}
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-md bg-primary-container px-5 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
                >
                  Apply now
                  <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                    arrow_outward
                  </span>
                </a>
              ) : (
                <span className="inline-flex h-11 items-center rounded-md border border-line bg-surface-container-low px-5 text-[13px] font-semibold text-on-surface-variant">
                  Official link unavailable
                </span>
              )}
              <p className="text-[12px] leading-5 text-on-surface-variant">
                <span className="font-medium text-on-surface">Deadline:</span> {deadline.value}
                {deadline.detail ? ` · ${deadline.detail}` : ''}
              </p>
            </div>
          </div>

          <div className="aspect-[16/9] overflow-hidden rounded-2xl border border-line bg-surface-container-low">
            <OpportunityImage
              opp={opp}
              variant="hero"
              priority
              sizes="(min-width: 1024px) 420px, 100vw"
              className="h-full w-full"
            />
          </div>
        </div>

        <div className="mt-7 grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-line bg-line sm:grid-cols-3 lg:grid-cols-5">
          <Indicator
            icon="category"
            label="Type"
            value={opportunityTypeLabel(opp)}
          />
          <Indicator
            icon="payments"
            label="Funding"
            value={funding}
            muted={funding === 'Not stated'}
          />
          <Indicator
            icon="public"
            label="Location"
            value={locationIndicator(opp)}
            fullValue={locationText(opp)}
          />
          <Indicator
            icon="event"
            label="Deadline"
            value={deadline.value}
            detail={deadline.detail}
            urgent={deadline.urgent}
          />
          <Indicator
            icon="cake"
            label="Age"
            value={age}
            muted={age === 'Not specified'}
          />
        </div>
      </section>

      <div className="mt-6 flex flex-col gap-6">
        {/* About */}
        <section
          aria-labelledby="about-heading"
          className="rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-7"
        >
          <SectionHeading icon="auto_stories" id="about-heading">
            About this opportunity
          </SectionHeading>
          <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1fr)_280px] lg:items-start lg:gap-8">
            {about ? (
              <p className="w-full text-pretty text-[15px] leading-7 text-on-surface sm:text-[16px]">
                {about}
              </p>
            ) : (
              <p className="w-full text-pretty text-[13px] leading-6 text-on-surface-variant">
                The organiser has not provided a description for this opportunity yet. Check the
                official page for the full details.
              </p>
            )}
            <aside
              aria-label="At a glance"
              className="rounded-xl border border-line bg-surface-container-low p-4"
            >
              <p className="text-[11px] font-semibold uppercase tracking-[0.08em] text-on-surface-variant">
                At a glance
              </p>
              <dl className="mt-3 flex flex-col gap-2.5 text-[13px] leading-5">
                {glanceItems
                  .filter((item) => item.value)
                  .map((item) => (
                    <div
                      key={item.label}
                      className="flex items-start justify-between gap-3 border-b border-line/70 pb-2.5 last:border-b-0 last:pb-0"
                      title={item.title}
                    >
                      <dt className="shrink-0 text-on-surface-variant">{item.label}</dt>
                      <dd
                        className={`min-w-0 break-words text-right font-medium ${
                          item.urgent ? 'text-tertiary' : 'text-on-surface'
                        }`}
                      >
                        {item.value}
                      </dd>
                    </div>
                  ))}
              </dl>
            </aside>
          </div>
        </section>

        {/* What you get / What you'll do */}
        <div className="grid gap-4 lg:grid-cols-2">
          <section
            aria-labelledby="benefits-heading"
            className="flex h-full flex-col rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-6"
          >
            <SectionHeading icon="redeem" id="benefits-heading">
              What you get
            </SectionHeading>
            {benefits.length > 0 ? (
              <ul className="mt-4 flex flex-col gap-3">
                {benefits.map((item, index) => (
                  <li
                    key={`${item}-${index}`}
                    className="flex items-start gap-2.5 text-[14px] leading-6 text-on-surface"
                  >
                    <span
                      className="material-symbols-outlined mt-0.5 shrink-0 text-[18px] text-primary-container"
                      aria-hidden="true"
                    >
                      check_circle
                    </span>
                    <span className="text-pretty">{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 rounded-lg bg-surface-container-low p-4 text-[13px] leading-6 text-on-surface-variant">
                The funding and benefits for this opportunity are not listed on the official page.
                Confirm what is covered before applying.
              </p>
            )}
          </section>

          <section
            aria-labelledby="activities-heading"
            className="flex h-full flex-col rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-6"
          >
            <SectionHeading icon="route" id="activities-heading">
              What you&rsquo;ll do
            </SectionHeading>
            {activities.length > 0 ? (
              <ul className="mt-4 flex flex-col gap-3">
                {activities.map((item, index) => (
                  <li
                    key={`${item}-${index}`}
                    className="flex items-start gap-2.5 text-[14px] leading-6 text-on-surface"
                  >
                    <span
                      className="material-symbols-outlined mt-0.5 shrink-0 text-[18px] text-primary-container"
                      aria-hidden="true"
                    >
                      subdirectory_arrow_right
                    </span>
                    <ActivityItemText text={item} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 rounded-lg bg-surface-container-low p-4 text-[13px] leading-6 text-on-surface-variant">
                The organiser has not listed specific activities for this programme. Check the
                official page for what participation involves.
              </p>
            )}
          </section>
        </div>

        {/* Key dates */}
        <section
          aria-labelledby="dates-heading"
          className="rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-7"
        >
          <SectionHeading icon="calendar_month" id="dates-heading">
            Key dates
          </SectionHeading>

          {keyDates.length > 0 ? (
            <ol className="mt-5 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {keyDates.map((item, index) => (
                <li
                  key={`${item.label}-${item.date}-${index}`}
                  className="rounded-xl border border-line bg-surface-container-lowest p-4"
                >
                  <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[11px] font-semibold uppercase tracking-[0.08em] text-on-surface-variant">
                    <span>{item.label}</span>
                    {item.approximate && (
                      <span className="rounded-full bg-tertiary-container px-2 py-0.5 text-[10px] font-semibold normal-case tracking-normal text-on-tertiary-container">
                        Approx.
                      </span>
                    )}
                  </p>
                  <p className="mt-1 text-[15px] font-bold leading-6 tracking-[-0.01em] text-on-surface tabular-nums">
                    {item.date}
                  </p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="mt-4 max-w-[68ch] text-[13px] leading-6 text-on-surface-variant">
              Applications are accepted on a rolling basis. Confirm the current cycle and any
              programme dates on the official page.
            </p>
          )}

          {infoSessions.length > 0 && (
            <div className="mt-5 border-t border-line pt-4">
              <p className="text-[12px] font-semibold text-on-surface">
                Info sessions &amp; webinars
              </p>
              <ul className="mt-2 flex flex-col divide-y divide-line">
                {infoSessions.map((session) => {
                  const registration = safeExternalUrl(session.registrationLink)
                  return (
                    <li
                      key={session.id}
                      className="flex flex-col gap-1 py-2.5 sm:flex-row sm:items-center sm:justify-between sm:gap-4"
                    >
                      <div className="min-w-0">
                        <p className="text-[13px] font-medium text-on-surface">{session.title}</p>
                        {(session.sessionDate || session.sessionTime) && (
                          <p className="mt-0.5 text-[12px] text-tertiary">
                            {[session.sessionDate, session.sessionTime].filter(Boolean).join(' · ')}
                          </p>
                        )}
                      </div>
                      {registration && (
                        <a
                          href={registration}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="shrink-0 text-[12px] font-semibold text-primary-container hover:text-primary"
                        >
                          Register
                        </a>
                      )}
                    </li>
                  )
                })}
              </ul>
            </div>
          )}
        </section>

        {/* Who can apply + Notes */}
        <div className={`grid gap-4 ${showNotes ? 'lg:grid-cols-[minmax(0,1.2fr)_minmax(0,0.8fr)]' : ''}`}>
          <section
            aria-labelledby="eligibility-heading"
            className="rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-7"
          >
            <SectionHeading icon="how_to_reg" id="eligibility-heading">
              Who can apply?
            </SectionHeading>

            {matchResult && (
              <div className="mt-4 flex flex-col gap-2.5 rounded-xl border border-line bg-surface-container-low p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-[12px] font-semibold text-on-surface">Your eligibility</p>
                  <EligibilityBadge verdict={matchResult.verdict} label={matchResult.label} />
                </div>
                {matchResult.reasons.length > 0 && (
                  <ReasonChips reasons={matchResult.reasons} limit={8} />
                )}
                {needsProfile && (
                  <p className="text-[12px] leading-5 text-on-surface-variant">
                    Some requirements could not be checked because your profile is incomplete.{' '}
                    <Link
                      to="/onboarding"
                      className="font-medium text-primary-container hover:text-primary"
                    >
                      Complete your profile
                    </Link>{' '}
                    for a definitive answer.
                  </p>
                )}
              </div>
            )}

            {eligibility.length > 0 ? (
              <ul className="mt-4 flex flex-col gap-3">
                {eligibility.map((item, index) => (
                  <li
                    key={`${item}-${index}`}
                    className="flex items-start gap-2.5 text-[14px] leading-6 text-on-surface"
                  >
                    <span
                      className="material-symbols-outlined mt-0.5 shrink-0 text-[18px] text-primary-container"
                      aria-hidden="true"
                    >
                      check
                    </span>
                    <span className="text-pretty">{item}</span>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="mt-4 rounded-lg bg-surface-container-low p-4 text-[13px] leading-6 text-on-surface-variant">
                Eligibility details are not stated on the official page. Check the source before
                applying.
              </p>
            )}

            {!user && (
              <p className="mt-5 border-t border-line pt-4 text-[12px] leading-5 text-on-surface-variant">
                <Link
                  to={withNext('/login', detailPath)}
                  className="font-medium text-primary-container hover:text-primary"
                >
                  Sign in
                </Link>{' '}
                to check these criteria against your profile and see your personal eligibility
                verdict.
              </p>
            )}
          </section>

          {showNotes && (
            <section
              aria-labelledby="notes-heading"
              className="rounded-2xl border border-line bg-surface-container-lowest p-5 sm:p-6"
            >
              <SectionHeading icon="info" id="notes-heading">
                Notes
              </SectionHeading>

              {notes.length > 0 && (
                <ul className="mt-4 flex flex-col gap-3">
                  {notes.map((note, index) => (
                    <li
                      key={`${note}-${index}`}
                      className="flex items-start gap-2.5 text-[13px] leading-6 text-on-surface"
                    >
                      <span
                        className="material-symbols-outlined mt-0.5 shrink-0 text-[17px] text-tertiary"
                        aria-hidden="true"
                      >
                        priority_high
                      </span>
                      <span className="text-pretty">{note}</span>
                    </li>
                  ))}
                </ul>
              )}

              {documents.length > 0 && (
                <div className={notes.length > 0 ? 'mt-5 border-t border-line pt-4' : 'mt-4'}>
                  <p className="text-[12px] font-semibold text-on-surface">Documents to prepare</p>
                  <ul className="mt-2.5 flex flex-col gap-2">
                    {documents.map((document, index) => (
                      <li
                        key={`${document}-${index}`}
                        className="flex items-start gap-2 text-[13px] leading-5 text-on-surface-variant"
                      >
                        <span
                          className="material-symbols-outlined mt-0.5 shrink-0 text-[16px] text-on-surface-variant/70"
                          aria-hidden="true"
                        >
                          description
                        </span>
                        <span>{document}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {steps.length > 0 && (
                <details className="group mt-4 border-t border-line pt-4">
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-2 text-[12px] font-semibold text-on-surface">
                    How to apply
                    <span
                      className="material-symbols-outlined text-[18px] text-on-surface-variant transition-transform group-open:rotate-180"
                      aria-hidden="true"
                    >
                      expand_more
                    </span>
                  </summary>
                  <ol className="mt-3 flex list-decimal flex-col gap-2 pl-4 text-[13px] leading-6 text-on-surface-variant">
                    {steps.map((step, index) => (
                      <li key={`${step}-${index}`}>{step}</li>
                    ))}
                  </ol>
                </details>
              )}

              {email && (
                <div className="mt-4 border-t border-line pt-4">
                  <p className="text-[12px] font-semibold text-on-surface">Contact</p>
                  <a
                    href={`mailto:${email}`}
                    className="mt-1 inline-flex break-all text-[13px] font-medium text-primary-container underline-offset-4 hover:underline"
                  >
                    {email}
                  </a>
                </div>
              )}
            </section>
          )}
        </div>

        {/* More like this */}
        {similar.length > 0 && (
          <section aria-labelledby="similar-heading" className="pt-2">
            <div className="mb-5 flex items-end justify-between gap-3">
              <SectionHeading icon="diversity_3" id="similar-heading">
                More like this
              </SectionHeading>
              <Link
                to="/opportunities"
                className="hidden shrink-0 text-[12px] font-semibold text-primary-container underline-offset-4 hover:underline sm:inline"
              >
                Browse all opportunities
              </Link>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {similar.map((item) => (
                <OpportunityCard
                  key={item.id}
                  opp={item}
                  onSave={handleSimpleSave}
                  onOpen={(target) =>
                    trackEvent('opportunity_open', {
                      entityType: 'opportunity',
                      entityId: target.id,
                      source: `${source}_similar`,
                    })
                  }
                />
              ))}
            </div>
          </section>
        )}

        {/* Disclaimer */}
        <p className="flex items-start gap-2 rounded-xl border border-line bg-surface-container-low px-4 py-3 text-[12px] leading-5 text-on-surface-variant">
          <span
            className="material-symbols-outlined mt-px shrink-0 text-[16px] text-on-surface-variant/80"
            aria-hidden="true"
          >
            verified
          </span>
          <span>
            Eureka finds and checks opportunities, but always confirm the details on the
            organiser&rsquo;s official page before applying.
          </span>
        </p>

        {/* Application mentorship CTA */}
        <section
          aria-labelledby="mentorship-heading"
          className="relative overflow-hidden rounded-2xl bg-primary-container px-5 py-7 text-white sm:px-8 sm:py-9"
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-20 -top-24 h-72 w-72 rounded-full border border-white/15"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute -right-8 -top-12 h-48 w-48 rounded-full border border-white/10"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute bottom-[-70px] left-[38%] h-44 w-44 rounded-full bg-white/5 blur-2xl"
          />

          <div className="relative grid gap-7 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-end lg:gap-10">
            <div>
              <p className="inline-flex items-center gap-2 text-[12px] font-medium text-white/80">
                <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                  school
                </span>
                Eureka application mentorship
              </p>
              <h2
                id="mentorship-heading"
                className="mt-3 max-w-[24ch] text-balance text-[26px] font-bold leading-[1.15] tracking-[-0.03em] text-white sm:text-[32px]"
              >
                {headline}
              </h2>
              <p className="mt-3 max-w-[56ch] text-pretty text-[13px] leading-6 text-white/80 sm:text-[14px]">
                A strong application is easier with a plan and someone in your corner. Join a
                Eureka application sprint to shape your essay, organise your documents and submit
                before the deadline with mentor support.
              </p>
              <div className="mt-6 flex flex-wrap items-center gap-x-4 gap-y-3">
                <Link
                  to={user ? mentorshipNext : withNext('/signup', mentorshipNext)}
                  onClick={() =>
                    trackEvent('mentorship_cta_click', {
                      entityType: 'opportunity',
                      entityId: opp.id,
                      source: `${source}_detail`,
                      metadata: { signed_in: Boolean(user) },
                    })
                  }
                  className="inline-flex h-11 items-center justify-center gap-2 rounded-md bg-white px-5 text-[13px] font-semibold text-primary-container transition-colors hover:bg-primary-fixed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                >
                  Get application mentorship
                  <span className="material-symbols-outlined text-[17px]" aria-hidden="true">
                    arrow_forward
                  </span>
                </Link>
                {!user && (
                  <Link
                    to={withNext('/login', mentorshipNext)}
                    className="text-[12px] font-medium text-white/85 underline-offset-4 hover:text-white hover:underline"
                  >
                    Already have an account? Sign in
                  </Link>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-white/15 bg-white/10 p-4 backdrop-blur-sm">
              <p className="text-[11px] font-medium text-white/75">Inside an application sprint</p>
              <ol className="mt-3 flex flex-col gap-3">
                {[
                  { step: '1', label: 'Check your eligibility', icon: 'fact_check' },
                  { step: '2', label: 'Draft and refine your essay', icon: 'edit_note' },
                  { step: '3', label: 'Submit with a checklist', icon: 'task_alt' },
                ].map((item) => (
                  <li key={item.step} className="flex items-center gap-2.5 text-[12px] leading-5">
                    <span
                      className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-white/15 text-white"
                      aria-hidden="true"
                    >
                      <span className="material-symbols-outlined text-[16px]">{item.icon}</span>
                    </span>
                    <span className="text-white/90">{item.label}</span>
                  </li>
                ))}
              </ol>
            </div>
          </div>
        </section>
      </div>

      {/* Mobile sticky Apply */}
      {!user ? (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white/95 px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur lg:hidden">
          <Link
            to={signInToApplyPath}
            className="flex h-11 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            Sign in to apply
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              login
            </span>
          </Link>
        </div>
      ) : applyUrl ? (
        <div className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-white/95 px-3 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur lg:hidden">
          <a
            href={applyUrl}
            target="_blank"
            rel="noopener noreferrer"
            onClick={handleApply}
            className="flex h-11 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            Apply now
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
              arrow_outward
            </span>
          </a>
        </div>
      ) : null}

      {/* Toast */}
      <div
        role="status"
        aria-live="polite"
        className={`pointer-events-none fixed inset-x-0 bottom-24 z-50 flex justify-center px-4 transition-opacity duration-200 lg:bottom-8 ${
          notice ? 'opacity-100' : 'opacity-0'
        }`}
      >
        {notice && (
          <span className="rounded-lg bg-primary px-4 py-2.5 text-center text-[12px] font-medium text-white shadow-md">
            {notice}
          </span>
        )}
      </div>

      <AuthPromptModal
        open={authPrompt !== null}
        onClose={() => {
          clearPendingSave()
          setAuthPrompt(null)
        }}
        variant="save"
        opportunityTitle={authPrompt?.title}
        opportunityId={authPrompt?.id}
        nextPath={authPrompt?.nextPath}
      />
    </div>
  )
}
