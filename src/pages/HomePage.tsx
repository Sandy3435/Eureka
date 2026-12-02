import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getPublishedOpportunities, getOpportunityInfoSessions } from '../lib/store'
import type { OpportunityInfoSession } from '../lib/store'
import {
  getInfoSessions,
  getPublishedSprints,
  getUserSprints,
  getSavedOpportunityIds,
  toggleSessionRsvp,
  getSessionRsvps,
} from '../lib/platformStore'
import { matchScore } from '../lib/matching'
import type { Opportunity, LiveSession, Sprint } from '../data/mockData'
import { MatchBadge, SectionHeader, SeeAllLink } from '../components/ui'

function greeting(): string {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 18) return 'Good afternoon'
  return 'Good evening'
}

const QUICK_LINKS = [
  {
    href: '/opportunities',
    title: 'Opportunities',
    body: 'Scholarships, fellowships and programmes.',
    icon: 'explore',
    tone: 'bg-primary-fixed text-on-primary-fixed-variant',
    dot: 'matches',
  },
  {
    href: '/courses',
    title: 'Courses',
    body: 'Essays, tests and research, at your pace.',
    icon: 'auto_stories',
    tone: 'bg-secondary-container text-on-secondary-container',
    dot: null,
  },
  {
    href: '/sprints',
    title: 'Sprints',
    body: 'Short guided cohorts with real deadlines.',
    icon: 'school',
    tone: 'bg-tertiary-fixed text-on-tertiary-fixed',
    dot: 'sprint',
  },
  {
    href: '/services',
    title: 'Mentor services',
    body: 'Book help with one specific problem.',
    icon: 'handshake',
    tone: 'bg-surface-container text-on-surface',
    dot: null,
  },
  {
    href: '/profile',
    title: 'Profile',
    body: 'Keep your eligibility details current.',
    icon: 'person',
    tone: 'bg-surface-container text-on-surface',
    dot: 'profile',
  },
] as const

export default function HomePage() {
  const navigate = useNavigate()
  const { user, profile } = useAuth()
  const [attending, setAttending] = useState<string[]>([])
  const [sessions, setSessions] = useState<LiveSession[]>([])
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [joinedSprints, setJoinedSprints] = useState<(Sprint & { enrolledUsers: string[] })[]>([])
  const [linkedSessions, setLinkedSessions] = useState<
    { session: OpportunityInfoSession; opp: Opportunity }[]
  >([])

  const loadLinkedSessions = async (userId: string) => {
    const savedIds = getSavedOpportunityIds(userId)
    if (savedIds.length === 0) {
      setLinkedSessions([])
      return
    }
    const all = await getPublishedOpportunities()
    const saved = all.filter((o) => savedIds.includes(o.id))
    const today = new Date().toISOString().slice(0, 10)
    const rows: { session: OpportunityInfoSession; opp: Opportunity }[] = []
    for (const opp of saved) {
      const rowsForOpp = await getOpportunityInfoSessions(opp.id)
      for (const s of rowsForOpp) {
        if (!s.title.trim()) continue
        if (s.sessionDate && s.sessionDate < today) continue
        rows.push({ session: s, opp })
      }
    }
    rows.sort((a, b) =>
      (a.session.sessionDate || '').localeCompare(b.session.sessionDate || ''),
    )
    setLinkedSessions(rows)
  }

  useEffect(() => {
    setSessions(getInfoSessions().filter((s) => s.published !== false && s.audience !== 'mentors'))
    getPublishedOpportunities().then(setOpps)
    if (user) {
      setJoinedSprints(getUserSprints(user.id))
      setAttending(getSessionRsvps(user.id))
      loadLinkedSessions(user.id)
    } else {
      setLinkedSessions([])
    }
  }, [user])

  const toggleRsvp = (id: string) => {
    if (!user) return
    toggleSessionRsvp(user.id, id)
    setAttending(getSessionRsvps(user.id))
  }

  const watchlist = useMemo(() => {
    if (!profile || opps.length === 0) return []
    const saved = user ? getSavedOpportunityIds(user.id) : []
    return opps
      .map((opp) => ({ opp, score: matchScore(profile, opp.eligibility, opp.fullRide) }))
      .filter(({ opp, score }) => score >= 80 && !saved.includes(opp.id))
      .sort((a, b) => b.score - a.score)
      .slice(0, 3)
  }, [profile, opps, user])

  const activeSprint = joinedSprints[0] ?? null
  const nextMilestone = activeSprint?.milestones?.[0]
  const sprints = getPublishedSprints()
  const featured = watchlist[0]
  const rest = watchlist.slice(1)
  const firstName = profile?.firstName || user?.name?.split(' ')[0] || 'there'
  const needsProfile =
    !profile || !profile.intendedMajor || (!profile.countryOfOrigin && !profile.nationality)

  const showDot = (kind: 'matches' | 'sprint' | 'profile' | null) => {
    if (kind === 'matches') return watchlist.length > 0
    if (kind === 'sprint') return Boolean(activeSprint)
    if (kind === 'profile') return needsProfile
    return false
  }

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-12 pb-10">
      {/* Page intro — small, calm, one clear statement */}
      <section className="pt-2">
        <h1 className="text-[26px] font-semibold tracking-[-0.02em] text-on-surface">
          {greeting()}, {firstName}
        </h1>
        <p className="mt-1 max-w-[52ch] text-[13px] leading-6 text-on-surface-variant">
          One opportunity, one deadline, one next step.
        </p>
      </section>

      {/* Quick destinations — the five paths through the product */}
      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {QUICK_LINKS.map((item) => (
          <Link
            key={item.href}
            to={item.href}
            className="group relative flex min-h-[148px] flex-col border border-line bg-surface-container-lowest p-4 transition-colors hover:border-outline-variant last:col-span-2 last:min-h-[92px] last:flex-row last:items-center last:gap-3 sm:last:col-span-1 sm:last:min-h-[148px] sm:last:flex-col sm:last:items-start sm:last:gap-0"
          >
            {showDot(item.dot) && (
              <span className="absolute right-4 top-4 h-1.5 w-1.5 rounded-full bg-primary-container">
                <span className="sr-only">New</span>
              </span>
            )}
            <span className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-md ${item.tone}`}>
              <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                {item.icon}
              </span>
            </span>
            <div className="flex flex-col sm:mt-3">
              <span className="text-[14px] font-medium text-on-surface">{item.title}</span>
              <span className="mt-1 text-[11px] leading-4 text-on-surface-variant">{item.body}</span>
            </div>
          </Link>
        ))}
      </section>

      {/* Active sprint — the one strong band on the page */}
      {activeSprint && (
        <section className="overflow-hidden rounded-lg bg-[#1b2a6b] text-white">
          <div className="flex flex-col gap-6 p-7 sm:flex-row sm:items-center sm:justify-between sm:p-8">
            <div className="min-w-0">
              <p className="flex items-center gap-2 text-[12px] font-medium text-[#b9c6ff]">
                <span className="h-1.5 w-1.5 rounded-full bg-[#8fa3ff]" aria-hidden="true" />
                Active sprint
              </p>
              <h2 className="mt-2 text-[21px] font-semibold tracking-[-0.01em] text-white">
                {activeSprint.title}
              </h2>
              <p className="mt-1.5 max-w-[58ch] text-[13px] leading-6 text-white/70">
                {activeSprint.meta}
                {nextMilestone ? ` · Next: ${nextMilestone.title}` : ''}
              </p>
            </div>
            <div className="flex items-center justify-between gap-4 sm:flex-col sm:items-end">
              <p className="text-[12px] text-white/55">
                {activeSprint.enrolledUsers.length}{' '}
                {activeSprint.enrolledUsers.length === 1 ? 'student' : 'students'}
              </p>
              <button
                type="button"
                onClick={() => navigate('/sprints')}
                className="flex h-10 items-center gap-1 rounded-md bg-white px-4 text-[13px] font-medium text-[#1b2a6b] transition-colors hover:bg-[#eef2ff]"
              >
                Open workspace
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Focal point: the next opportunity worth acting on */}
      <section className="flex flex-col gap-4">
        <SectionHeader
          title="Suggested for you"
          action={<SeeAllLink label="Browse all" onClick={() => navigate('/opportunities')} />}
        />

        {featured ? (
          <>
            <button
              type="button"
              onClick={() => navigate(`/opportunities/${featured.opp.id}`)}
              className="group grid grid-cols-1 gap-5 border border-line bg-surface-container-lowest p-5 text-left transition-colors hover:border-outline-variant sm:grid-cols-[1fr_auto] sm:items-start sm:p-6"
            >
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[11px] font-medium text-primary-container">Recommended</span>
                  <MatchBadge score={featured.score} />
                </div>
                <h2 className="mt-3 max-w-[44ch] text-[21px] font-semibold leading-7 tracking-[-0.015em] text-on-surface text-balance">
                  {featured.opp.title}
                </h2>
                <p className="mt-2 text-[13px] leading-6 text-on-surface-variant">
                  {featured.opp.award}
                </p>
                <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-on-surface-variant">
                  <span>{featured.opp.eligibility?.educationLevels?.join(' · ') || 'Open to all levels'}</span>
                  {featured.opp.fullRide && (
                    <span className="flex items-center gap-1 text-secondary">
                      <span className="h-1.5 w-1.5 rounded-full bg-secondary" aria-hidden="true" />
                      Fully funded
                    </span>
                  )}
                  <span className="text-tertiary">{featured.opp.deadline}</span>
                </div>
              </div>
              <div className="flex items-end justify-between gap-3 sm:w-32 sm:flex-col sm:items-end sm:border-l sm:border-line sm:pl-6">
                <div className="text-right">
                  <p className="text-[28px] font-semibold leading-none tracking-[-0.03em] text-on-surface tabular-nums">
                    {featured.opp.daysLeft}
                  </p>
                  <p className="mt-1 text-[11px] text-on-surface-variant">days left</p>
                </div>
                <span className="flex h-8 items-center gap-1 text-[12px] font-medium text-primary-container">
                  View
                  <span className="material-symbols-outlined text-[15px] transition-transform group-hover:translate-x-0.5" aria-hidden="true">
                    arrow_forward
                  </span>
                </span>
              </div>
            </button>

            {rest.length > 0 && (
              <div className="grid gap-3 sm:grid-cols-2">
                {rest.map(({ opp, score }) => (
                  <button
                    key={opp.id}
                    type="button"
                    onClick={() => navigate(`/opportunities/${opp.id}`)}
                    className="group flex flex-col border border-line bg-surface-container-lowest p-4 text-left transition-colors hover:border-outline-variant"
                  >
                    <div className="flex items-center justify-between gap-2 text-[11px]">
                      <span className="font-medium text-primary-container tabular-nums">{score}% match</span>
                      <span className={opp.daysLeft <= 21 ? 'text-tertiary' : 'text-on-surface-variant'}>
                        {opp.deadline}
                      </span>
                    </div>
                    <p className="mt-2 text-[14px] font-medium leading-5 text-on-surface">{opp.title}</p>
                    <p className="mt-1 line-clamp-1 text-[11px] text-on-surface-variant">{opp.award}</p>
                    <span className="mt-3 flex items-center gap-1 text-[11px] font-medium text-primary-container">
                      View
                      <span className="material-symbols-outlined text-[14px] transition-transform group-hover:translate-x-0.5" aria-hidden="true">
                        arrow_forward
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="border border-line bg-surface-container-lowest p-5">
            <p className="text-[14px] font-medium text-on-surface">
              {profile ? 'No strong matches yet' : 'Set up your profile to see matches'}
            </p>
            <p className="mt-1 max-w-[52ch] text-[13px] leading-6 text-on-surface-variant">
              {profile
                ? 'Add your study level, countries and interests so we can rank opportunities for you.'
                : 'Tell us your study level, where you are applying from and what you are interested in.'}
            </p>
            <button
              type="button"
              onClick={() => navigate('/profile')}
              className="mt-3 flex h-8 items-center gap-1 text-[12px] font-medium text-primary-container hover:text-primary"
            >
              {profile ? 'Update your profile' : 'Complete your profile'}
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
            </button>
          </div>
        )}
      </section>

      {/* Agenda + cohorts — a different composition from the cards above */}
      <div className="grid gap-10 lg:grid-cols-[1.45fr_0.75fr] lg:gap-12">
        {/* Live sessions timeline */}
        <section className="flex flex-col gap-5">
          <SectionHeader
            title="Live info sessions"
            action={<span className="text-[11px] text-on-surface-variant">This week</span>}
          />
          {sessions.length === 0 ? (
            <p className="border-t border-line pt-4 text-[13px] text-on-surface-variant">
              No live sessions are scheduled this week.
            </p>
          ) : (
            <div className="relative ml-1 border-l border-line pl-6">
              {sessions.slice(0, 4).map((session) => {
                const isAttending = attending.includes(session.id)
                const isLive = session.timeTone === 'error'
                const [dayLabel, ...timeParts] = session.timeBadge
                  .split(/[·•]/)
                  .map((part) => part.trim())
                  .filter(Boolean)
                return (
                  <div key={session.id} className="relative pb-8 last:pb-0">
                    <span
                      className={`absolute -left-[29px] top-1.5 h-2.5 w-2.5 rounded-full ring-4 ring-surface ${
                        isLive ? 'bg-error' : 'bg-primary-container'
                      }`}
                      aria-hidden="true"
                    />
                    <div className="min-w-0">
                      <p className={`text-[11px] font-medium ${isLive ? 'text-error' : 'text-on-surface-variant'}`}>
                        {dayLabel} · {timeParts.join(' · ')}
                      </p>
                      <p className="mt-1 text-[15px] font-medium leading-5 text-on-surface">
                        {session.title}
                      </p>
                      <p className="mt-1 text-[12px] text-on-surface-variant">
                        {session.host} · {session.hostDetail}
                      </p>
                      <div className="mt-2.5 flex flex-wrap items-center gap-3">
                        <span className="flex items-center gap-1 text-[11px] text-on-surface-variant">
                          <span className="material-symbols-outlined text-[13px]" aria-hidden="true">group</span>
                          {session.attendees} attending
                        </span>
                        {session.meetingLink ? (
                          <a
                            href={session.meetingLink}
                            target="_blank"
                            rel="noreferrer"
                            className="flex h-8 items-center gap-1 rounded-md bg-primary-container px-3 text-[12px] font-medium text-white transition-opacity hover:opacity-90"
                          >
                            Join room
                          </a>
                        ) : (
                          <button
                            type="button"
                            onClick={() => toggleRsvp(session.id)}
                            className={`flex h-8 items-center gap-1 rounded-md border px-3 text-[12px] font-medium transition-colors ${
                              isAttending
                                ? 'border-secondary/30 bg-secondary-container text-on-secondary-container'
                                : 'border-line text-on-surface-variant hover:border-outline-variant hover:text-on-surface'
                            }`}
                          >
                            <span className="material-symbols-outlined text-[14px]" aria-hidden="true">
                              {isAttending ? 'check' : 'notifications'}
                            </span>
                            {isAttending ? 'Attending' : 'RSVP'}
                          </button>
                        )}
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </section>

        {/* Upcoming sprints as cohort cards */}
        <section className="flex flex-col gap-5">
          <SectionHeader
            title="Upcoming sprints"
            action={<SeeAllLink label="Browse" onClick={() => navigate('/sprints')} />}
          />
          <div className="flex flex-col gap-3">
            {sprints.slice(0, 3).map((sprint) => {
              const dot =
                sprint.badgeTone === 'secondary'
                  ? 'bg-secondary'
                  : sprint.badgeTone === 'tertiary'
                    ? 'bg-tertiary'
                    : 'bg-primary-container'
              const label =
                sprint.badgeTone === 'secondary'
                  ? 'text-secondary'
                  : sprint.badgeTone === 'tertiary'
                    ? 'text-tertiary'
                    : 'text-primary-container'
              const tone =
                sprint.badgeTone === 'secondary'
                  ? 'bg-secondary-container text-on-secondary-container'
                  : sprint.badgeTone === 'tertiary'
                    ? 'bg-tertiary-fixed text-on-tertiary-fixed'
                    : 'bg-surface-container text-on-surface'
              return (
                <button
                  key={sprint.id}
                  type="button"
                  onClick={() => navigate('/sprints')}
                  className="group flex flex-col border border-line bg-surface-container-lowest p-4 text-left transition-colors hover:border-outline-variant"
                >
                  <div className="flex items-start justify-between gap-2">
                    <span className={`flex h-9 w-9 items-center justify-center rounded-md ${tone}`}>
                      <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                        {sprint.icon}
                      </span>
                    </span>
                    <span className="material-symbols-outlined text-[15px] text-on-surface-variant/50" aria-hidden="true">
                      arrow_outward
                    </span>
                  </div>
                  <p className="mt-3 text-[14px] font-medium leading-5 text-on-surface">{sprint.title}</p>
                  <p className="mt-1 text-[11px] text-on-surface-variant">{sprint.meta}</p>
                  <span className={`mt-2 flex items-center gap-1.5 text-[11px] font-medium ${label}`}>
                    <span className={`h-1.5 w-1.5 rounded-full ${dot}`} aria-hidden="true" />
                    {sprint.badge}
                  </span>
                </button>
              )
            })}
          </div>
        </section>
      </div>

      {/* Info sessions from saved opportunities */}
      {linkedSessions.length > 0 && (
        <section className="flex flex-col gap-4">
          <SectionHeader title="Sessions from your saved list" />
          <div className="border-t border-line">
            {linkedSessions.map(({ session, opp }) => (
              <div
                key={session.id}
                className="flex items-start justify-between gap-4 border-b border-line py-3.5"
              >
                <div className="min-w-0">
                  <p className="text-[14px] font-medium text-on-surface">{session.title}</p>
                  <p className="mt-0.5 truncate text-[12px] text-on-surface-variant">{opp.title}</p>
                  {(session.sessionDate || session.sessionTime) && (
                    <p className="mt-0.5 text-[12px] text-tertiary">
                      {[session.sessionDate, session.sessionTime].filter(Boolean).join(' · ')}
                    </p>
                  )}
                </div>
                {session.registrationLink && (
                  <a
                    href={session.registrationLink}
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
        </section>
      )}
    </div>
  )
}
