import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedSessions, getSprints } from '../lib/platformStore'
import { getPublishedOpportunities } from '../lib/store'
import { evaluateMatch } from '../lib/matching'
import type { SprintWithEnrollment } from '../lib/platformStore'
import type { LiveSession, Opportunity } from '../data/mockData'
import {
  applyToSprint,
  defaultMilestones,
  getMyEnrollments,
  leaveSprintApplication,
  OUTCOME_LABELS,
  type SprintEnrollment,
} from '../lib/sprintWorkspace'
import { EligibilityBadge, ProgressBar } from '../components/ui'

type SprintTab = 'active' | 'completed' | 'browse'

function dueForFollowup(sprint: SprintWithEnrollment): boolean {
  const today = new Date()
  const iso = (d?: string) => (d && /^\d{4}-\d{2}-\d{2}$/.test(d) ? new Date(`${d}T00:00:00Z`) : null)
  const end = iso(sprint.endDate)
  if (end) {
    const due = new Date(end)
    due.setUTCDate(due.getUTCDate() + 14)
    return due <= today
  }
  return false
}

export default function SprintsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [tab, setTab] = useState<SprintTab>('active')
  const [sprints, setSprints] = useState<SprintWithEnrollment[]>([])
  const [sessions, setSessions] = useState<LiveSession[]>([])
  const [enrollments, setEnrollments] = useState<SprintEnrollment[]>([])
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [applyingTo, setApplyingTo] = useState<SprintWithEnrollment | null>(null)
  const [chosenOpp, setChosenOpp] = useState('')
  const [statement, setStatement] = useState('')
  const [busy, setBusy] = useState(false)

  const reload = async () => {
    if (!user) return
    const today = new Date().toISOString().slice(0, 10)
    setSprints(getSprints())
    setSessions(getPublishedSessions().filter((s) => !s.date || s.date >= today))
    const enrs = await getMyEnrollments(user.id)
    setEnrollments(enrs)
    setLoading(false)
  }

  useEffect(() => {
    reload()
    getPublishedOpportunities().then(setOpps).catch(() => setOpps([]))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const enrollmentFor = (sprintId: string) =>
    enrollments.find((e) => e.sprintId === sprintId) ?? null

  if (!user) return null

  const accepted = enrollments.filter((e) => e.status === 'accepted')
  const activeSprints = sprints.filter(
    (s) => accepted.some((e) => e.sprintId === s.id && !e.outcome),
  )
  const completedSprints = sprints.filter(
    (s) => accepted.some((e) => e.sprintId === s.id && Boolean(e.outcome)),
  )
  const pendingSprints = sprints.filter((s) =>
    enrollments.some((e) => e.sprintId === s.id && e.status === 'applied'),
  )
  const browse = sprints.filter((s) => s.published !== false)

  const openApply = (sprint: SprintWithEnrollment) => {
    setError('')
    setApplyingTo(sprint)
    setChosenOpp((sprint.opportunityIds ?? [])[0] ?? '')
    setStatement('')
  }

  const submitApply = async () => {
    if (!applyingTo || busy) return
    setBusy(true)
    setError('')
    const res = await applyToSprint({
      userId: user.id,
      sprintId: applyingTo.id,
      opportunityId: chosenOpp,
      statement,
    })
    setBusy(false)
    if (!res.ok) {
      setError(res.error ?? 'Could not submit your application.')
      return
    }
    setApplyingTo(null)
    await reload()
    setTab('browse')
  }

  const leave = async (sprintId: string) => {
    if (!window.confirm('Leave this sprint? This removes your application/progress for this sprint.')) return
    const res = await leaveSprintApplication(user.id, sprintId)
    if (!res.ok) {
      setError(res.error ?? 'Could not leave the sprint.')
      return
    }
    await reload()
  }

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-8 pb-10">
      <header className="pt-2">
        <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">Sprints</h1>
        <p className="mt-1.5 max-w-[64ch] text-[13px] leading-6 text-on-surface-variant">
          Short, guided cohorts that get one application finished. Apply to a sprint, get selected,
          then work through milestones with a mentor until you share your outcome.
        </p>
      </header>

      <div className="flex items-center gap-6 border-b border-line">
        {([
          { id: 'active' as const, label: 'My sprints', count: activeSprints.length },
          { id: 'completed' as const, label: 'Completed', count: completedSprints.length },
          { id: 'browse' as const, label: 'Browse sprints', count: undefined },
        ]).map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => setTab(item.id)}
            className={`-mb-px flex items-center gap-2 border-b-2 pb-2.5 text-[13px] font-semibold transition-colors ${
              tab === item.id
                ? 'border-primary-container text-on-surface'
                : 'border-transparent text-on-surface-variant hover:text-on-surface'
            }`}
          >
            {item.label}
            {item.count !== undefined && (
              <span className="text-[11px] font-normal text-on-surface-variant tabular-nums">
                {item.count}
              </span>
            )}
          </button>
        ))}
      </div>

      {error && (
        <p className="border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">
          {error}
        </p>
      )}

      {pendingSprints.length > 0 && (
        <div className="flex flex-col gap-2 border border-primary-container/20 bg-primary-fixed/60 p-4">
          <p className="text-[12px] font-semibold text-on-surface">Pending sprint applications</p>
          {pendingSprints.map((s) => (
            <p key={s.id} className="text-[12px] text-on-surface-variant">
              {s.title} — waiting for mentor review.{' '}
              <button
                type="button"
                onClick={() => leave(s.id)}
                className="font-medium text-primary-container hover:underline"
              >
                Withdraw
              </button>
            </p>
          ))}
        </div>
      )}

      {tab === 'active' && (
        <>
          {loading ? (
            <p className="text-[13px] text-on-surface-variant">Loading your sprints…</p>
          ) : activeSprints.length === 0 ? (
            <div className="flex flex-col items-start gap-3 border border-line bg-surface-container-lowest p-6">
              <div>
                <p className="text-[16px] font-bold text-on-surface">No active sprints yet</p>
                <p className="mt-1 max-w-[56ch] text-[13px] leading-6 text-on-surface-variant">
                  Browse open sprints, apply to one with the opportunity you are targeting, and
                  your workspace will open here once you are accepted.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setTab('browse')}
                className="flex items-center gap-1 text-[12px] font-semibold text-primary-container transition-colors hover:text-primary"
              >
                Browse sprints
                <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
              {activeSprints.map((sprint) => {
                const enr = enrollmentFor(sprint.id)
                return (
                  <SprintCard
                    key={sprint.id}
                    sprint={sprint}
                    sessions={sessions}
                    opps={opps}
                    enrollment={enr}
                    onOpen={() => navigate(`/sprints/${sprint.id}`)}
                    onLeave={() => leave(sprint.id)}
                    followupDue={Boolean(enr && dueForFollowup(sprint))}
                  />
                )
              })}
            </div>
          )}
        </>
      )}

      {tab === 'completed' && (
        <>
          {completedSprints.length === 0 ? (
            <div className="border border-line bg-surface-container-lowest p-6">
              <p className="text-[13px] text-on-surface-variant">
                Completed sprints appear here once you share your outcome. Winning essays that
                students choose to share are published in the Resource Hub.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
              {completedSprints.map((sprint) => (
                <SprintCard
                  key={sprint.id}
                  sprint={sprint}
                  sessions={sessions}
                  opps={opps}
                  enrollment={enrollmentFor(sprint.id)}
                  onOpen={() => navigate(`/sprints/${sprint.id}`)}
                />
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'browse' && (
        <>
          {applyingTo && (
            <section className="flex flex-col gap-4 border border-primary-container/25 bg-surface-container-lowest p-5">
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-primary-container">
                    Apply to sprint
                  </p>
                  <h2 className="mt-1 text-[18px] font-bold text-on-surface">{applyingTo.title}</h2>
                  <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
                    Choose the opportunity you are targeting and tell the mentors what you want to finish.
                    Spots are limited; an admin reviews applications.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setApplyingTo(null)}
                  aria-label="Close application form"
                  className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-on-surface-variant hover:bg-surface-container-low"
                >
                  <span className="material-symbols-outlined text-[18px]" aria-hidden="true">close</span>
                </button>
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-[12px] font-medium text-on-surface">Opportunity you are applying for</label>
                <select
                  value={chosenOpp}
                  onChange={(e) => setChosenOpp(e.target.value)}
                  className="h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
                >
                  <option value="">Select an opportunity</option>
                  {opps
                    .filter((o) => (applyingTo.opportunityIds ?? []).includes(o.id))
                    .map((o) => (
                      <option key={o.id} value={o.id}>{o.title}</option>
                    ))}
                </select>
                {opps.filter((o) => (applyingTo.opportunityIds ?? []).includes(o.id)).length === 0 && (
                  <p className="text-[11px] text-tertiary">
                    No published opportunities are linked to this sprint yet. Check back soon.
                  </p>
                )}
              </div>

              <div className="flex flex-col gap-1.5">
                <label className="text-[12px] font-medium text-on-surface">Why this sprint, and what will you finish?</label>
                <textarea
                  value={statement}
                  onChange={(e) => setStatement(e.target.value)}
                  rows={3}
                  placeholder="e.g. I am applying to the fellowship and need help finishing my essay and document checklist before the deadline."
                  className="w-full resize-none rounded-md border border-line bg-white p-3 text-[13px] leading-6 text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
                />
              </div>

              <button
                type="button"
                onClick={submitApply}
                disabled={busy || !chosenOpp || !statement.trim()}
                className="flex h-10 w-max items-center gap-1.5 rounded-md bg-primary-container px-4 text-[12px] font-semibold text-white hover:opacity-95 disabled:opacity-50"
              >
                {busy ? 'Submitting…' : 'Submit application'}
                <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
              </button>
            </section>
          )}

          {browse.length === 0 ? (
            <div className="border border-line bg-surface-container-lowest p-6">
              <p className="text-[13px] text-on-surface-variant">
                No sprints are open right now. Check back soon.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
              {browse.map((sprint) => {
                const enr = enrollmentFor(sprint.id)
                const hasCapacity = (sprint.capacity ?? 0) > 0
                const remaining = hasCapacity
                  ? Math.max(0, (sprint.capacity ?? 0) - sprint.enrolledCount)
                  : null
                const full = hasCapacity && remaining === 0
                return (
                  <SprintCard
                    key={sprint.id}
                    sprint={sprint}
                    sessions={sessions}
                    opps={opps}
                    enrollment={enr}
                    full={full}
                    onOpen={() => navigate(`/sprints/${sprint.id}`)}
                    onApply={() => openApply(sprint)}
                    onLeave={() => leave(sprint.id)}
                  />
                )
              })}
            </div>
          )}
        </>
      )}
    </div>
  )
}

function SprintCard({
  sprint,
  sessions,
  opps,
  enrollment,
  full = false,
  followupDue = false,
  onOpen,
  onApply,
  onLeave,
}: {
  sprint: SprintWithEnrollment
  sessions: LiveSession[]
  opps: Opportunity[]
  enrollment: SprintEnrollment | null
  full?: boolean
  followupDue?: boolean
  onOpen: () => void
  onApply?: () => void
  onLeave?: () => void
}) {
  const { profile } = useAuth()
  const hasCapacity = (sprint.capacity ?? 0) > 0
  const remaining = hasCapacity
    ? Math.max(0, (sprint.capacity ?? 0) - sprint.enrolledCount)
    : null
  const pct = hasCapacity
    ? Math.min(100, (sprint.enrolledCount / (sprint.capacity ?? 1)) * 100)
    : 0
  const sprintSessions = sessions.filter((s) => (sprint.liveSessionIds ?? []).includes(s.id))
  const milestones = sprint.milestones && sprint.milestones.length > 0 ? sprint.milestones : defaultMilestones()
  const linkedOpps = opps.filter((o) => (sprint.opportunityIds ?? []).includes(o.id))
  const targetOpp = linkedOpps.find((o) => o.id === enrollment?.opportunityId) ?? linkedOpps[0] ?? null
  const accepted = enrollment?.status === 'accepted'
  const applied = enrollment?.status === 'applied'
  const declined = enrollment?.status === 'declined'

  return (
    <article className={`flex flex-col border bg-surface-container-lowest ${accepted ? 'border-primary-container' : 'border-line'}`}>
      <div className="flex flex-col gap-3 p-5">
        <div className="flex items-center justify-between gap-3">
          <span className="flex items-center gap-1.5 text-[11px] font-semibold text-primary-container">
            <span className="h-1.5 w-1.5 rounded-full bg-primary-container" aria-hidden="true" />
            {sprint.badge || 'Sprint'}
          </span>
          <span className="text-[11px] text-on-surface-variant">{sprint.meta}</span>
        </div>

        <h2 className="text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface">
          {sprint.title}
        </h2>
        <p className="text-[13px] leading-6 text-on-surface-variant">{sprint.description}</p>

        {targetOpp && (
          <div className="flex flex-wrap items-center gap-2 border-t border-line pt-3">
            <span className="text-[11px] text-on-surface-variant">Opportunity:</span>
            <Link
              to={`/opportunities/${targetOpp.id}`}
              className="text-[12px] font-medium text-primary-container hover:text-primary"
            >
              {targetOpp.title}
            </Link>
            <EligibilityBadge
              verdict={evaluateMatch(profile, targetOpp.eligibility, {
                fullRide: targetOpp.fullRide,
                daysLeft: targetOpp.daysLeft,
              }).verdict}
              label={evaluateMatch(profile, targetOpp.eligibility, {
                fullRide: targetOpp.fullRide,
                daysLeft: targetOpp.daysLeft,
              }).label}
            />
          </div>
        )}

        {hasCapacity && (
          <div className="mt-1 flex flex-col gap-1.5">
            <div className="flex items-center justify-between gap-3 text-[11px] text-on-surface-variant">
              <span>{sprint.enrolledCount} accepted</span>
              <span
                className={`tabular-nums ${
                  remaining !== null && remaining <= 5
                    ? 'font-bold text-tertiary'
                    : 'font-semibold text-on-surface'
                }`}
              >
                {remaining} of {sprint.capacity} spots left
              </span>
            </div>
            <ProgressBar value={pct} />
          </div>
        )}
      </div>

      <div className="flex flex-col gap-4 border-t border-line px-5 py-4">
        <div>
          <p className="text-[11px] font-medium text-on-surface-variant">Milestones</p>
          <ul className="mt-2 flex flex-col gap-1.5">
            {milestones.map((m) => (
              <li key={m.id} className="flex items-start gap-2 text-[12px] leading-5 text-on-surface">
                <span className="material-symbols-outlined mt-0.5 text-[14px] text-primary-container" aria-hidden="true">
                  check
                </span>
                <span>
                  {m.title}
                  {m.date ? <span className="text-on-surface-variant"> · {m.date}</span> : null}
                </span>
              </li>
            ))}
          </ul>
        </div>

        {sprintSessions.length > 0 && (
          <div>
            <p className="text-[11px] font-medium text-on-surface-variant">Live sessions</p>
            <div className="mt-1 border-t border-line">
              {sprintSessions.map((session) => (
                <div key={session.id} className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-0">
                  <span className="min-w-0 truncate text-[12px] text-on-surface">{session.title}</span>
                  <span className="shrink-0 text-[11px] text-on-surface-variant">{session.date || session.timeBadge}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {sprint.mentorNames && sprint.mentorNames.length > 0 && (
          <div className="flex items-center gap-2 text-[12px]">
            <span className="material-symbols-outlined text-[15px] text-on-surface-variant" aria-hidden="true">person</span>
            <span className="text-on-surface-variant">Mentors</span>
            <span className="truncate text-on-surface">{sprint.mentorNames.join(', ')}</span>
          </div>
        )}
      </div>

      {followupDue && accepted && !enrollment?.outcome && (
        <div className="mx-5 mb-4 border border-tertiary/25 bg-tertiary-container px-3 py-2 text-[12px] leading-5 text-on-tertiary-container">
          Have you heard back from the opportunity? Share your outcome to complete this sprint.
        </div>
      )}

      <div className="mt-auto flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-3.5">
        {accepted ? (
          <>
            <div className="flex items-center gap-3">
              <span className="flex items-center gap-1 text-[11px] font-medium text-secondary">
                <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                  {enrollment?.outcome ? 'task_alt' : 'check_circle'}
                </span>
                {enrollment?.outcome
                  ? `Outcome: ${OUTCOME_LABELS[enrollment.outcome] ?? enrollment.outcome}`
                  : 'Accepted'}
              </span>
              {onLeave && (
                <button
                  type="button"
                  onClick={onLeave}
                  className="text-[11px] text-on-surface-variant underline-offset-2 hover:text-on-surface hover:underline"
                >
                  Leave
                </button>
              )}
            </div>
            <button
              type="button"
              onClick={onOpen}
              className="flex h-9 items-center gap-1 rounded-md bg-primary-container px-3.5 text-[12px] font-semibold text-white hover:opacity-95"
            >
              {enrollment?.outcome ? 'View summary' : 'Open workspace'}
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
            </button>
          </>
        ) : applied ? (
          <>
            <span className="text-[11px] font-medium text-tertiary">Application pending review</span>
            {onLeave && (
              <button
                type="button"
                onClick={onLeave}
                className="text-[11px] text-on-surface-variant underline-offset-2 hover:text-on-surface hover:underline"
              >
                Withdraw
              </button>
            )}
          </>
        ) : declined ? (
          <span className="text-[11px] text-on-surface-variant">Not accepted this round</span>
        ) : full ? (
          <span className="text-[11px] text-on-surface-variant">Cohort full</span>
        ) : onApply ? (
          <button
            type="button"
            onClick={onApply}
            className="flex h-9 items-center gap-1 rounded-md bg-primary-container px-3.5 text-[12px] font-semibold text-white transition-opacity hover:opacity-95"
          >
            Apply to sprint
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
          </button>
        ) : null}
      </div>
    </article>
  )
}
