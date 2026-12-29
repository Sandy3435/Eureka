import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getSprints } from '../lib/platformStore'
import { getPublishedOpportunities } from '../lib/store'
import { evaluateMatch } from '../lib/matching'
import { formatDateLabel, safeImageSrc } from '../lib/format'
import type { SprintWithEnrollment } from '../lib/platformStore'
import type { Opportunity } from '../data/mockData'
import {
  defaultMilestones,
  getMyEnrollments,
  joinSprintDirect,
  leaveSprintApplication,
  OUTCOME_LABELS,
  type SprintEnrollment,
} from '../lib/sprintWorkspace'
import { EligibilityBadge, ProgressBar } from '../components/ui'

type SprintTab = 'active' | 'completed' | 'browse'

function dueForFollowup(sprint: SprintWithEnrollment): boolean {
  const today = new Date()
  const end =
    sprint.endDate && /^\d{4}-\d{2}-\d{2}$/.test(sprint.endDate)
      ? new Date(`${sprint.endDate}T00:00:00Z`)
      : null
  if (!end) return false
  const due = new Date(end)
  due.setUTCDate(due.getUTCDate() + 14)
  return due <= today
}

export default function SprintsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const contextOppId = searchParams.get('opportunity') ?? ''
  const [tab, setTab] = useState<SprintTab>(() => (contextOppId ? 'browse' : 'active'))
  const [sprints, setSprints] = useState<SprintWithEnrollment[]>([])
  const [enrollments, setEnrollments] = useState<SprintEnrollment[]>([])
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busySprint, setBusySprint] = useState<string | null>(null)

  const reload = async () => {
    if (!user) return
    setSprints(getSprints())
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

  const join = async (sprint: SprintWithEnrollment) => {
    setError('')
    setBusySprint(sprint.id)
    const res = await joinSprintDirect({
      userId: user.id,
      sprintId: sprint.id,
      opportunityId: (sprint.opportunityIds ?? [])[0] ?? '',
    })
    setBusySprint(null)
    if (!res.ok) {
      setError(res.error ?? 'Could not join this sprint.')
      return
    }
    await reload()
    navigate(`/sprints/${sprint.id}`)
  }

  const leave = async (sprintId: string) => {
    if (!window.confirm('Leave this sprint? This removes your progress for this sprint.')) return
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
          Short, guided cohorts that get one application finished. Join a sprint to open your
          workspace, work through milestones with a mentor, and share your outcome when you hear back.
        </p>
      </header>

      {contextOppId && (() => {
        const contextOpp = opps.find((o) => o.id === contextOppId)
        if (!contextOpp) return null
        return (
          <div className="flex flex-col gap-3 rounded-xl border border-primary-container/20 bg-primary-fixed/60 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="min-w-0">
              <p className="text-[13px] font-semibold text-on-surface">
                Applying to {contextOpp.title}?
              </p>
              <p className="mt-0.5 text-[12px] leading-5 text-on-surface-variant">
                Join an application sprint to work through eligibility, your essay and the final
                submission with mentor support.
              </p>
            </div>
            <div className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2">
              <Link
                to="/services"
                className="text-[12px] font-semibold text-primary-container underline-offset-4 hover:underline"
              >
                Mentor services
              </Link>
              <Link
                to={`/opportunities/${contextOpp.id}`}
                className="text-[12px] font-medium text-on-surface-variant hover:text-on-surface"
              >
                Back to opportunity
              </Link>
            </div>
          </div>
        )
      })()}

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
                  Browse open sprints and join the one you want to work on. Your workspace opens
                  immediately.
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
                    opps={opps}
                    enrollment={enr}
                    full={full}
                    busy={busySprint === sprint.id}
                    onOpen={() => navigate(`/sprints/${sprint.id}`)}
                    onJoin={() => join(sprint)}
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
  opps,
  enrollment,
  full = false,
  busy = false,
  followupDue = false,
  onOpen,
  onJoin,
  onLeave,
}: {
  sprint: SprintWithEnrollment
  opps: Opportunity[]
  enrollment: SprintEnrollment | null
  full?: boolean
  busy?: boolean
  followupDue?: boolean
  onOpen: () => void
  onJoin?: () => void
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
  const masterClasses = sprint.masterClasses ?? []
  const sprintImage = safeImageSrc(sprint.imageUrl)
  const milestones = sprint.milestones && sprint.milestones.length > 0 ? sprint.milestones : defaultMilestones()
  const linkedOpps = opps.filter((o) => (sprint.opportunityIds ?? []).includes(o.id))
  const targetOpp = linkedOpps.find((o) => o.id === enrollment?.opportunityId) ?? linkedOpps[0] ?? null
  const accepted = enrollment?.status === 'accepted'
  const applied = enrollment?.status === 'applied'
  const declined = enrollment?.status === 'declined'

  return (
    <article className={`flex flex-col overflow-hidden border bg-surface-container-lowest ${accepted ? 'border-primary-container' : 'border-line'}`}>
      {sprintImage && (
        <div className="h-36 w-full overflow-hidden border-b border-line bg-surface-container-low">
          <img src={sprintImage} alt="" className="h-full w-full object-cover" />
        </div>
      )}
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
              <span>{sprint.enrolledCount} joined</span>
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

        {masterClasses.length > 0 && (
          <div>
            <p className="text-[11px] font-medium text-on-surface-variant">Sprint master classes</p>
            <div className="mt-1 border-t border-line">
              {masterClasses.map((mc) => {
                const mcImage = safeImageSrc(mc.imageUrl)
                return (
                  <div key={mc.id} className="flex items-center gap-3 border-b border-line py-2 last:border-0">
                    {mcImage ? (
                      <img src={mcImage} alt="" className="h-10 w-14 shrink-0 rounded-md border border-line object-cover" />
                    ) : (
                      <span className="flex h-10 w-14 shrink-0 items-center justify-center rounded-md bg-surface-container-low text-on-surface-variant" aria-hidden="true">
                        <span className="material-symbols-outlined text-[18px]">school</span>
                      </span>
                    )}
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-[12px] font-medium text-on-surface">{mc.title}</p>
                      <p className="truncate text-[11px] text-on-surface-variant">
                        {[formatDateLabel(mc.date), mc.speaker ? `with ${mc.speaker}` : ''].filter(Boolean).join(' · ')}
                      </p>
                    </div>
                  </div>
                )
              })}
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
                  : 'Joined'}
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
        ) : onJoin ? (
          <button
            type="button"
            onClick={onJoin}
            disabled={busy}
            className="flex h-9 items-center gap-1 rounded-md bg-primary-container px-3.5 text-[12px] font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-60"
          >
            {busy ? 'Joining…' : 'Join sprint'}
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
          </button>
        ) : null}
      </div>
    </article>
  )
}
