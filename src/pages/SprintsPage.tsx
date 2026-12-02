import { useEffect, useState } from 'react'
import { useAuth } from '../context/AuthContext'
import {
  getInfoSessions,
  getPublishedSprints,
  joinSprint,
  leaveSprint,
} from '../lib/platformStore'
import type { LiveSession, Sprint } from '../data/mockData'
import { ProgressBar } from '../components/ui'

type SprintTab = 'active' | 'browse'

type SprintWithEnrollment = Sprint & { enrolledUsers: string[] }

export default function SprintsPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<SprintTab>('active')
  const [sprints, setSprints] = useState<SprintWithEnrollment[]>([])
  const [sessions, setSessions] = useState<LiveSession[]>([])
  const [error, setError] = useState('')

  const reload = () => {
    setSprints(getPublishedSprints())
    setSessions(getInfoSessions())
  }

  useEffect(() => {
    reload()
  }, [user])

  if (!user) return null

  const joined = sprints.filter((s) => s.enrolledUsers.includes(user.id))

  const enroll = (id: string) => {
    const res = joinSprint(user.id, id)
    if (!res.ok) {
      setError(res.error ?? 'Unable to join this sprint.')
      return
    }
    setError('')
    reload()
    setTab('active')
  }

  const leave = (id: string) => {
    leaveSprint(user.id, id)
    reload()
  }

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-8 pb-10">
      <header className="pt-2">
        <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">Sprints</h1>
        <p className="mt-1.5 max-w-[60ch] text-[13px] leading-6 text-on-surface-variant">
          Short, guided cohorts that get one application task finished.
        </p>
      </header>

      <div className="flex items-center gap-6 border-b border-line">
        {([
          { id: 'active' as const, label: 'My sprints', count: joined.length },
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

      {tab === 'active' && (
        <>
          {joined.length === 0 ? (
            <div className="flex flex-col items-start gap-3 rounded-2xl border border-line bg-surface-container-lowest p-6">
              <div>
                <p className="text-[16px] font-bold text-on-surface">No sprints joined yet</p>
                <p className="mt-1 max-w-[52ch] text-[13px] leading-6 text-on-surface-variant">
                  Join a short cohort and finish one part of your application with other students.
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
            <div className="grid grid-cols-1 items-start gap-4 md:grid-cols-2">
              {joined.map((sprint) => (
                <SprintDetail
                  key={sprint.id}
                  sprint={sprint}
                  sessions={sessions}
                  joined
                  onLeave={() => leave(sprint.id)}
                />
              ))}
            </div>
          )}
        </>
      )}

      {tab === 'browse' && (
        <>
          {sprints.length === 0 ? (
            <div className="rounded-2xl border border-line bg-surface-container-lowest p-6">
              <p className="text-[13px] text-on-surface-variant">
                No sprints are open right now. Check back soon.
              </p>
            </div>
          ) : (
            <div className="grid grid-cols-1 items-start gap-4 md:grid-cols-2">
              {sprints.map((sprint) => {
                const isJoined = sprint.enrolledUsers.includes(user.id)
                const hasCapacity = (sprint.capacity ?? 0) > 0
                const remaining = hasCapacity
                  ? Math.max(0, (sprint.capacity ?? 0) - sprint.enrolledUsers.length)
                  : null
                return (
                  <SprintDetail
                    key={sprint.id}
                    sprint={sprint}
                    sessions={sessions}
                    joined={isJoined}
                    full={hasCapacity && remaining === 0}
                    onJoin={() => enroll(sprint.id)}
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

function SprintDetail({
  sprint,
  sessions,
  joined,
  full = false,
  onJoin,
  onLeave,
}: {
  sprint: SprintWithEnrollment
  sessions: LiveSession[]
  joined: boolean
  full?: boolean
  onJoin?: () => void
  onLeave?: () => void
}) {
  const hasCapacity = (sprint.capacity ?? 0) > 0
  const remaining = hasCapacity
    ? Math.max(0, (sprint.capacity ?? 0) - sprint.enrolledUsers.length)
    : null
  const pct = hasCapacity
    ? Math.min(100, (sprint.enrolledUsers.length / (sprint.capacity ?? 1)) * 100)
    : 0
  const sprintSessions = sessions.filter((s) => (sprint.liveSessionIds ?? []).includes(s.id))
  const badgeTone =
    sprint.badgeTone === 'secondary'
      ? { dot: 'bg-secondary', text: 'text-secondary' }
      : sprint.badgeTone === 'tertiary'
        ? { dot: 'bg-tertiary', text: 'text-tertiary' }
        : { dot: 'bg-primary-container', text: 'text-primary-container' }

  return (
    <article className={`flex flex-col overflow-hidden rounded-2xl border bg-surface-container-lowest ${
      joined ? 'border-midnight/20' : 'border-line'
    }`}>
      {joined && (
        <div className="flex items-center justify-between gap-3 bg-midnight px-5 py-3">
          <span className="flex items-center gap-1.5 text-[11px] font-semibold text-white/80">
            <span className="h-1.5 w-1.5 rounded-full bg-midnight-muted" aria-hidden="true" />
            Your sprint
          </span>
          <span className="text-[11px] text-white/60">{sprint.meta}</span>
        </div>
      )}

      <div className="flex flex-col gap-3 p-5">
        <div className="flex items-center justify-between gap-3">
          <span className={`flex items-center gap-1.5 text-[11px] font-semibold ${badgeTone.text}`}>
            <span className={`h-1.5 w-1.5 rounded-full ${badgeTone.dot}`} aria-hidden="true" />
            {sprint.badge}
          </span>
          {!joined && (
            <span className="text-[11px] text-on-surface-variant">{sprint.meta}</span>
          )}
        </div>

        <h2 className="text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface">
          {sprint.title}
        </h2>
        <p className="text-[13px] leading-6 text-on-surface-variant">{sprint.description}</p>

        {hasCapacity && (
          <div className="mt-1 flex flex-col gap-1.5">
            <div className="flex items-center justify-between gap-3 text-[11px] text-on-surface-variant">
              <span>{sprint.enrolledUsers.length} enrolled</span>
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

      {(sprint.objectives?.length ||
        sprint.milestones?.length ||
        sprint.mentorNames?.length ||
        sprintSessions.length > 0) && (
        <div className="flex flex-col gap-4 border-t border-line px-5 py-4">
          {sprint.objectives && sprint.objectives.length > 0 && (
            <div>
              <p className="text-[11px] font-medium text-on-surface-variant">What you will finish</p>
              <ul className="mt-2 flex flex-col gap-1.5">
                {sprint.objectives.map((objective) => (
                  <li key={objective} className="flex items-start gap-2 text-[12px] leading-5 text-on-surface">
                    <span className="material-symbols-outlined mt-0.5 text-[14px] text-primary-container" aria-hidden="true">
                      check
                    </span>
                    {objective}
                  </li>
                ))}
              </ul>
            </div>
          )}

          {sprint.milestones && sprint.milestones.length > 0 && (
            <div>
              <p className="text-[11px] font-medium text-on-surface-variant">Milestones</p>
              <div className="mt-1 border-t border-line">
                {sprint.milestones.map((milestone) => (
                  <div
                    key={milestone.id}
                    className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-0"
                  >
                    <span className="text-[12px] text-on-surface">{milestone.title}</span>
                    <span className="shrink-0 text-[11px] text-on-surface-variant tabular-nums">
                      {milestone.date}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {sprint.mentorNames && sprint.mentorNames.length > 0 && (
            <div className="flex items-center gap-2 text-[12px]">
              <span className="material-symbols-outlined text-[15px] text-on-surface-variant" aria-hidden="true">
                person
              </span>
              <span className="text-on-surface-variant">Mentors</span>
              <span className="truncate text-on-surface">{sprint.mentorNames.join(', ')}</span>
            </div>
          )}

          {sprintSessions.length > 0 && (
            <div>
              <p className="text-[11px] font-medium text-on-surface-variant">Live sessions</p>
              <div className="mt-1 border-t border-line">
                {sprintSessions.map((session) => (
                  <div
                    key={session.id}
                    className="flex items-center justify-between gap-3 border-b border-line py-2 last:border-0"
                  >
                    <span className="min-w-0 truncate text-[12px] text-on-surface">{session.title}</span>
                    <span className="shrink-0 text-[11px] text-on-surface-variant">{session.timeBadge}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      <div
        className={`mt-auto flex flex-wrap items-center gap-3 border-t border-line px-5 py-3.5 ${
          hasCapacity ? 'justify-end' : 'justify-between'
        }`}
      >
        {!hasCapacity && (
          <span className="text-[11px] text-on-surface-variant">
            {sprint.enrolledUsers.length} enrolled
          </span>
        )}

        {joined ? (
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1 text-[11px] font-medium text-secondary">
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">check_circle</span>
              Registered
            </span>
            <button
              type="button"
              onClick={onLeave}
              className="text-[11px] text-on-surface-variant underline-offset-2 transition-colors hover:text-on-surface hover:underline"
            >
              Leave
            </button>
          </div>
        ) : full ? (
          <span className="text-[11px] text-on-surface-variant">Cohort full</span>
        ) : (
          <button
            type="button"
            onClick={onJoin}
            className="flex h-9 items-center gap-1 rounded-xl bg-primary-container px-3.5 text-[12px] font-semibold text-white transition-opacity hover:opacity-95"
          >
            Register for sprint
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
          </button>
        )}
      </div>
    </article>
  )
}
