import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getSprints } from '../lib/platformStore'
import { getPublishedOpportunities } from '../lib/store'
import { evaluateMatch } from '../lib/matching'
import { formatDateLabel, safeExternalUrl, safeImageSrc } from '../lib/format'
import type { Opportunity, SprintMilestone } from '../data/mockData'
import {
  defaultMilestones,
  getEnrollment,
  getMilestoneProgress,
  leaveSprintApplication,
  saveMilestoneProgress,
  submitSprintOutcome,
  OUTCOME_LABELS,
  type MilestoneProgress,
  type MilestoneStatus,
  type OutcomeStatus,
  type SprintEnrollment,
} from '../lib/sprintWorkspace'
import { EligibilityBadge, ProgressBar } from '../components/ui'

export default function SprintWorkspacePage() {
  const { sprintId } = useParams()
  const navigate = useNavigate()
  const { user, profile } = useAuth()
  const sprint = useMemo(() => getSprints().find((s) => s.id === sprintId), [sprintId])

  const [enrollment, setEnrollment] = useState<SprintEnrollment | null>(null)
  const [enrollmentLoaded, setEnrollmentLoaded] = useState(false)
  const [progress, setProgress] = useState<Record<string, MilestoneProgress>>({})
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [error, setError] = useState('')

  useEffect(() => {
    if (!user || !sprintId) return
    let alive = true
    ;(async () => {
      const [enr, prog] = await Promise.all([
        getEnrollment(user.id, sprintId),
        getMilestoneProgress(user.id, sprintId),
      ])
      if (!alive) return
      setEnrollment(enr)
      setProgress(Object.fromEntries(prog.map((p) => [p.milestoneId, p])))
      setEnrollmentLoaded(true)
    })()
    return () => {
      alive = false
    }
  }, [user, sprintId])

  useEffect(() => {
    getPublishedOpportunities().then(setOpps).catch(() => setOpps([]))
  }, [])

  if (!user) return null

  if (!sprint) {
    return (
      <div className="mx-auto flex min-h-[40vh] flex-col items-center justify-center gap-3 text-center">
        <p className="text-[16px] font-semibold text-on-surface">Sprint not found</p>
        <Link to="/sprints" className="text-[12px] font-medium text-primary-container hover:text-primary">
          Back to sprints
        </Link>
      </div>
    )
  }

  if (!enrollmentLoaded) {
    return (
      <div className="flex h-40 items-center justify-center">
        <span className="material-symbols-outlined animate-spin text-[28px] text-primary-container" aria-label="Loading">
          progress_activity
        </span>
      </div>
    )
  }

  const isAdminPreview = user.role === 'admin' && (!enrollment || enrollment.status !== 'accepted')
  const activeEnrollment: SprintEnrollment | null =
    enrollment && enrollment.status === 'accepted'
      ? enrollment
      : isAdminPreview
        ? {
            userId: user.id,
            sprintId: sprint.id,
            status: 'accepted',
            opportunityId: '',
            statement: '',
            outcome: '',
            outcomeNote: '',
            outcomeShared: false,
          }
        : null

  if (!activeEnrollment) {
    return (
      <div className="mx-auto flex max-w-[640px] flex-col gap-4 py-8">
        <div className="border border-line bg-surface-container-lowest p-6">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-primary-container">Sprint workspace</p>
          <h1 className="mt-2 text-[26px] font-bold leading-8 tracking-[-0.02em] text-on-surface">{sprint.title}</h1>
          <p className="mt-3 text-[13px] leading-6 text-on-surface-variant">
            {enrollment?.status === 'applied'
              ? 'Your application is with the mentors. You will get a notification once it is reviewed.'
              : enrollment?.status === 'declined'
                ? 'Your application for this sprint was not accepted this round.'
                : 'Join this sprint to open the workspace.'}
          </p>
          <Link
            to="/sprints"
            className="mt-4 flex h-9 w-max items-center gap-1 rounded-md bg-primary-container px-3 text-[12px] font-semibold text-white hover:opacity-95"
          >
            Back to sprints
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_forward</span>
          </Link>
        </div>
      </div>
    )
  }

  const milestones: SprintMilestone[] =
    sprint.milestones && sprint.milestones.length > 0 ? sprint.milestones : defaultMilestones()
  const doneCount = milestones.filter((m) => progress[m.id]?.status === 'done').length
  const pct = milestones.length ? Math.round((doneCount / milestones.length) * 100) : 0
  const linkedOpps = opps.filter((o) => (sprint.opportunityIds ?? []).includes(o.id))
  const targetOpp = opps.find((o) => o.id === activeEnrollment.opportunityId) ?? linkedOpps[0] ?? null
  const sprintImage = safeImageSrc(sprint.imageUrl)
  const masterClasses = sprint.masterClasses ?? []
  const completed = Boolean(activeEnrollment.outcome)

  const updateProgress = async (
    milestoneId: string,
    status: MilestoneStatus,
    deliverable: string,
  ) => {
    setError('')
    const res = await saveMilestoneProgress({
      userId: user.id,
      sprintId: sprint.id,
      milestoneId,
      status,
      deliverable,
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save your progress.')
      return
    }
    setProgress((prev) => ({
      ...prev,
      [milestoneId]: {
        userId: user.id,
        sprintId: sprint.id,
        milestoneId,
        status,
        deliverable,
        submittedAt: status === 'todo' ? undefined : new Date().toISOString(),
        updatedAt: new Date().toISOString(),
      },
    }))
  }

  const submitOutcome = async (input: {
    outcome: Exclude<OutcomeStatus, ''>
    note: string
    shareSample: boolean
    sampleTitle: string
    sampleContent: string
  }) => {
    setError('')
    const res = await submitSprintOutcome({
      userId: user.id,
      sprintId: sprint.id,
      outcome: input.outcome,
      note: input.note,
      opportunityTitle: targetOpp?.title ?? sprint.title,
      field: profile?.intendedMajor ?? '',
      shareSample: input.shareSample,
      sampleTitle: input.sampleTitle,
      sampleContent: input.sampleContent,
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save your outcome.')
      return
    }
    const outcomeMilestone =
      milestones.find((m) => m.kind === 'outcome') ??
      milestones.find((m) => /outcome/i.test(m.title)) ??
      milestones[milestones.length - 1]
    if (outcomeMilestone) {
      await updateProgress(outcomeMilestone.id, 'done', input.note)
    }
    setEnrollment((prev) =>
      prev
        ? {
            ...prev,
            outcome: input.outcome,
            outcomeNote: input.note.trim(),
            outcomeShared: Boolean(input.shareSample && input.sampleTitle.trim() && input.sampleContent.trim()),
            outcomeSubmittedAt: new Date().toISOString(),
          }
        : prev,
    )
  }

  const leave = async () => {
    if (!window.confirm('Leave this sprint? Your milestones and outcome will be removed from the workspace.')) return
    const res = await leaveSprintApplication(user.id, sprint.id)
    if (!res.ok) {
      setError(res.error ?? 'Could not leave the sprint.')
      return
    }
    navigate('/sprints', { replace: true })
  }

  return (
    <div className="mx-auto flex w-full max-w-[1040px] flex-col gap-8 pb-12">
      <header className="pt-2">
        <Link
          to="/sprints"
          className="flex w-max items-center gap-1 text-[12px] font-medium text-on-surface-variant hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">arrow_back</span>
          My sprints
        </Link>
        <div className="mt-4 flex flex-wrap items-start justify-between gap-4">
          <div className="max-w-[64ch]">
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded-full bg-primary-fixed px-2.5 py-1 text-[11px] font-semibold text-on-primary-fixed-variant">
                {isAdminPreview ? 'Admin preview' : completed ? 'Completed' : 'Active sprint'}
              </span>
              {sprint.meta && <span className="text-[11px] text-on-surface-variant">{sprint.meta}</span>}
            </div>
            <h1 className="mt-2 text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">{sprint.title}</h1>
            <p className="mt-2 text-[13px] leading-6 text-on-surface-variant">{sprint.description}</p>
          </div>
          {!completed && !isAdminPreview && (
            <button
              type="button"
              onClick={leave}
              className="text-[12px] font-medium text-on-surface-variant underline-offset-2 hover:text-error hover:underline"
            >
              Leave sprint
            </button>
          )}
        </div>

        {sprintImage && (
          <div className="mt-5 overflow-hidden rounded-lg border border-line bg-surface-container-low">
            <img src={sprintImage} alt="" className="h-44 w-full object-cover sm:h-56" />
          </div>
        )}

        <div className="mt-5 flex flex-col gap-1.5 border border-line bg-surface-container-lowest p-4">
          <div className="flex items-center justify-between text-[12px]">
            <span className="font-semibold text-on-surface">Sprint progress</span>
            <span className="font-bold text-primary-container tabular-nums">{doneCount}/{milestones.length} milestones</span>
          </div>
          <ProgressBar value={pct} />
          <p className="text-[11px] text-on-surface-variant">
            {isAdminPreview
              ? 'You are previewing this workspace as an admin. Join the sprint with an account to complete milestones.'
              : completed
                ? `Outcome shared: ${OUTCOME_LABELS[activeEnrollment.outcome] ?? activeEnrollment.outcome}. This sprint is complete.`
                : 'This sprint stays active until you receive your outcome from the opportunity and share it here.'}
          </p>
        </div>
      </header>

      {isAdminPreview && (
        <p className="border border-primary-container/20 bg-primary-fixed/60 px-3 py-2 text-[12px] text-on-surface-variant">
          Admin preview — milestones and outcomes are read-only here. Use the Admin Dashboard → Sprints tab to manage the sprint, or join it as a participant to test the student flow.
        </p>
      )}

      {error && (
        <p className="border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">{error}</p>
      )}

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_310px]">
        <div className="flex flex-col gap-8">
          {/* Target opportunity */}
          <section className="border-t border-line pt-5">
            <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">Your opportunity</h2>
            {targetOpp ? (
              <div className="mt-3 flex flex-col gap-2 border border-line bg-surface-container-lowest p-4">
                <div className="flex flex-wrap items-center gap-2">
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
                  <span className="text-[11px] text-on-surface-variant">Deadline: {targetOpp.deadline}</span>
                </div>
                <Link
                  to={`/opportunities/${targetOpp.id}`}
                  className="text-[16px] font-semibold leading-6 text-on-surface hover:text-primary-container"
                >
                  {targetOpp.title}
                </Link>
                <p className="text-[12px] leading-5 text-on-surface-variant">{targetOpp.award}</p>
                <div className="flex flex-wrap gap-3 pt-1">
                  <Link
                    to={`/opportunities/${targetOpp.id}`}
                    className="text-[12px] font-semibold text-primary-container hover:text-primary"
                  >
                    Open opportunity details
                  </Link>
                  {safeExternalUrl(targetOpp.applicationLink) && (
                    <a
                      href={safeExternalUrl(targetOpp.applicationLink)}
                      target="_blank"
                      rel="noreferrer"
                      className="text-[12px] font-semibold text-primary-container hover:text-primary"
                    >
                      Official application
                    </a>
                  )}
                </div>
              </div>
            ) : (
              <p className="mt-3 text-[13px] text-on-surface-variant">
                No opportunity details are linked yet. Ask your mentor in the next master class.
              </p>
            )}
            {linkedOpps.length > 1 && (
              <div className="mt-3 flex flex-col gap-1 border-t border-line pt-3">
                <p className="text-[11px] font-medium text-on-surface-variant">Other opportunities in this sprint</p>
                {linkedOpps
                  .filter((o) => o.id !== targetOpp?.id)
                  .map((o) => (
                    <Link
                      key={o.id}
                      to={`/opportunities/${o.id}`}
                      className="text-[12px] text-primary-container hover:text-primary"
                    >
                      {o.title} · closes {o.deadline}
                    </Link>
                  ))}
              </div>
            )}
          </section>

          {/* Milestones */}
          <section className="flex flex-col gap-4 border-t border-line pt-5">
            <div>
              <h2 className="text-[18px] font-bold tracking-[-0.02em] text-on-surface">Milestones & deliverables</h2>
              <p className="mt-1 text-[12px] text-on-surface-variant">
                Work through each milestone and save your progress. Your mentor can see what you submit.
              </p>
            </div>
            {milestones.map((m, index) => (
              <MilestoneCard
                key={m.id}
                index={index}
                milestone={m}
                progress={progress[m.id]}
                completed={completed}
                readOnly={isAdminPreview}
                onSave={(status, deliverable) => updateProgress(m.id, status, deliverable)}
                outcomeProps={{
                  enrollment: activeEnrollment,
                  opportunityTitle: targetOpp?.title ?? sprint.title,
                  onSubmit: submitOutcome,
                }}
              />
            ))}
          </section>
        </div>

        {/* Sidebar */}
        <aside className="flex h-max flex-col gap-6 border-t border-line pt-5 xl:sticky xl:top-24">
          <div>
            <h3 className="text-[13px] font-semibold text-on-surface">Mentors</h3>
            <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">
              {sprint.mentorNames && sprint.mentorNames.length > 0
                ? sprint.mentorNames.join(', ')
                : 'A mentor will be assigned to this cohort.'}
            </p>
          </div>

          <div className="border-t border-line pt-4">
            <h3 className="text-[13px] font-semibold text-on-surface">Cohort</h3>
            <p className="mt-1 text-[12px] text-on-surface-variant">
              {sprint.enrolledCount} {sprint.enrolledCount === 1 ? 'student' : 'students'} accepted
              {sprint.capacity ? ` · ${Math.max(0, sprint.capacity - sprint.enrolledCount)} spots left` : ''}
            </p>
          </div>

          <div className="border-t border-line pt-4">
            <h3 className="text-[13px] font-semibold text-on-surface">Sprint master classes</h3>
            {masterClasses.length === 0 ? (
              <p className="mt-1 text-[12px] text-on-surface-variant">No master classes scheduled for this sprint yet.</p>
            ) : (
              <div className="mt-2 flex flex-col gap-3">
                {masterClasses.map((mc) => {
                  const mcImage = safeImageSrc(mc.imageUrl)
                  const joinLink = safeExternalUrl(mc.joinLink)
                  return (
                    <div key={mc.id} className="overflow-hidden border border-line bg-surface-container-lowest">
                      {mcImage && (
                        <img src={mcImage} alt="" className="h-28 w-full object-cover" />
                      )}
                      <div className="p-3">
                        <p className="text-[12px] font-semibold leading-5 text-on-surface">{mc.title}</p>
                        <p className="mt-0.5 text-[11px] text-tertiary">{formatDateLabel(mc.date)}</p>
                        {mc.speaker && (
                          <p className="mt-0.5 text-[11px] text-on-surface-variant">Speaker: {mc.speaker}</p>
                        )}
                        {joinLink && (
                          <a
                            href={joinLink}
                            target="_blank"
                            rel="noreferrer"
                            className="mt-2 flex h-8 w-max items-center gap-1 rounded-md bg-primary-container px-3 text-[11px] font-semibold text-white hover:opacity-95"
                          >
                            Join master class
                            <span className="material-symbols-outlined text-[14px]" aria-hidden="true">arrow_forward</span>
                          </a>
                        )}
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>

          {sprint.objectives && sprint.objectives.length > 0 && (
            <div className="border-t border-line pt-4">
              <h3 className="text-[13px] font-semibold text-on-surface">What you will finish</h3>
              <ul className="mt-2 flex flex-col gap-1.5">
                {sprint.objectives.map((o) => (
                  <li key={o} className="flex items-start gap-2 text-[12px] leading-5 text-on-surface-variant">
                    <span className="material-symbols-outlined mt-0.5 text-[14px] text-primary-container" aria-hidden="true">
                      check
                    </span>
                    {o}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}

function MilestoneCard({
  index,
  milestone,
  progress,
  completed,
  readOnly = false,
  onSave,
  outcomeProps,
}: {
  index: number
  milestone: SprintMilestone
  progress?: MilestoneProgress
  completed: boolean
  readOnly?: boolean
  onSave: (status: MilestoneStatus, deliverable: string) => Promise<void>
  outcomeProps: {
    enrollment: SprintEnrollment
    opportunityTitle: string
    onSubmit: (input: {
      outcome: Exclude<OutcomeStatus, ''>
      note: string
      shareSample: boolean
      sampleTitle: string
      sampleContent: string
    }) => Promise<void>
  }
}) {
  const isOutcome =
    milestone.kind === 'outcome' || /outcome/i.test(milestone.title)
  const status = progress?.status ?? 'todo'
  const [text, setText] = useState(progress?.deliverable ?? '')
  const [busy, setBusy] = useState(false)
  const [outcome, setOutcome] = useState<Exclude<OutcomeStatus, ''>>('selected')
  const [note, setNote] = useState('')
  const [shareSample, setShareSample] = useState(false)
  const [sampleTitle, setSampleTitle] = useState('')
  const [sampleContent, setSampleContent] = useState('')

  useEffect(() => {
    if (progress?.deliverable != null) setText(progress.deliverable)
  }, [progress?.deliverable])

  const save = async (next: MilestoneStatus) => {
    setBusy(true)
    await onSave(next, text)
    setBusy(false)
  }

  const submitOutcome = async () => {
    if (shareSample && (!sampleTitle.trim() || !sampleContent.trim())) return
    setBusy(true)
    await outcomeProps.onSubmit({ outcome, note, shareSample, sampleTitle, sampleContent })
    setBusy(false)
  }

  const tone =
    status === 'done'
      ? 'border-secondary/25 bg-secondary-container text-secondary'
      : status === 'submitted'
        ? 'border-tertiary/25 bg-tertiary-container text-tertiary'
        : 'border-line text-on-surface-variant'

  return (
    <article className="border border-line bg-surface-container-lowest p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[11px] font-medium text-on-surface-variant">Milestone {index + 1}</p>
          <h3 className="mt-0.5 text-[16px] font-bold leading-6 text-on-surface">{milestone.title}</h3>
          {milestone.description && (
            <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">{milestone.description}</p>
          )}
        </div>
        <span className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold capitalize ${tone}`}>
          {status === 'todo' ? 'Not started' : status}
        </span>
      </div>
      {milestone.date && (
        <p className="mt-2 text-[11px] text-tertiary">Target: {milestone.date}</p>
      )}

      {isOutcome ? (
        outcomeProps.enrollment.outcome ? (
          <div className="mt-4 border-t border-line pt-4">
            <p className="text-[13px] font-semibold text-on-surface">
              Outcome: {OUTCOME_LABELS[outcomeProps.enrollment.outcome] ?? outcomeProps.enrollment.outcome}
            </p>
            {outcomeProps.enrollment.outcomeNote && (
              <p className="mt-1 text-[12px] leading-5 text-on-surface-variant">{outcomeProps.enrollment.outcomeNote}</p>
            )}
            {outcomeProps.enrollment.outcomeShared && (
              <p className="mt-2 text-[11px] text-secondary">
                You shared your essay as a sample. Thank you — the team will review it before publishing.
              </p>
            )}
          </div>
        ) : readOnly ? (
          <div className="mt-4 border-t border-line pt-4">
            <p className="text-[12px] text-on-surface-variant">
              Admin preview — join the sprint as a participant to submit an outcome.
            </p>
          </div>
        ) : (
          <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">What happened with your application?</label>
              <select
                value={outcome}
                onChange={(e) => setOutcome(e.target.value as Exclude<OutcomeStatus, ''>)}
                className="h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
              >
                <option value="selected">Selected / accepted</option>
                <option value="waitlisted">Waitlisted</option>
                <option value="not_selected">Not selected</option>
                <option value="withdrawn">Withdrew / stopped</option>
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Anything you learned? (optional)</label>
              <textarea
                value={note}
                onChange={(e) => setNote(e.target.value)}
                rows={3}
                placeholder="What helped? What was hard? What would you tell the next student?"
                className="w-full resize-none rounded-md border border-line bg-white p-3 text-[13px] leading-6 text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
              />
            </div>
            {outcome === 'selected' && (
              <div className="flex flex-col gap-3 border border-line bg-surface-container-low p-3">
                <label className="flex items-start gap-2 text-[12px] leading-5 text-on-surface">
                  <input
                    type="checkbox"
                    checked={shareSample}
                    onChange={(e) => setShareSample(e.target.checked)}
                    className="mt-1"
                  />
                  <span>
                    Share my final essay as an anonymous winning sample so future students can learn from it.
                    A mentor will review it before it is published.
                  </span>
                </label>
                {shareSample && (
                  <>
                    <input
                      value={sampleTitle}
                      onChange={(e) => setSampleTitle(e.target.value)}
                      placeholder="Sample title (e.g. Motivation statement — climate fellowship)"
                      className="h-10 w-full rounded-md border border-line bg-white px-3 text-[12px] text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
                    />
                    <textarea
                      value={sampleContent}
                      onChange={(e) => setSampleContent(e.target.value)}
                      rows={6}
                      placeholder="Paste your essay or statement here…"
                      className="w-full resize-none rounded-md border border-line bg-white p-3 text-[12px] leading-6 text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
                    />
                  </>
                )}
              </div>
            )}
            <button
              type="button"
              onClick={submitOutcome}
              disabled={busy || (shareSample && (!sampleTitle.trim() || !sampleContent.trim()))}
              className="flex h-9 w-max items-center gap-1.5 rounded-md bg-primary-container px-4 text-[12px] font-semibold text-white hover:opacity-95 disabled:opacity-50"
            >
              {busy ? 'Saving…' : 'Share outcome & complete sprint'}
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">task_alt</span>
            </button>
          </div>
        )
      ) : (
        <div className="mt-4 flex flex-col gap-3 border-t border-line pt-4">
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">
              {milestone.kind === 'deliverable'
                ? 'Paste your draft or a link to your document'
                : 'Add notes or a link to what you completed'}
            </label>
            <textarea
              value={text}
              onChange={(e) => setText(e.target.value)}
              rows={milestone.kind === 'deliverable' ? 5 : 3}
              disabled={completed || readOnly}
              placeholder={
                milestone.kind === 'deliverable'
                  ? 'Paste your essay/statement here, or paste a shareable link…'
                  : 'e.g. Checked eligibility: yes for age, nationality and study level. Still to confirm: transcript translation.'
              }
              className="w-full resize-none rounded-md border border-line bg-white p-3 text-[12px] leading-6 text-on-surface focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed disabled:bg-surface-container-low"
            />
          </div>
          {!completed && !readOnly && (
            <div className="flex flex-wrap items-center gap-2">
              <button
                type="button"
                onClick={() => save('done')}
                disabled={busy || !text.trim()}
                className="flex h-9 items-center gap-1.5 rounded-md bg-primary-container px-3.5 text-[12px] font-semibold text-white hover:opacity-95 disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[15px]" aria-hidden="true">check</span>
                {status === 'done' ? 'Saved as complete' : 'Mark complete'}
              </button>
              <button
                type="button"
                onClick={() => save(text.trim() ? 'submitted' : 'todo')}
                disabled={busy}
                className="flex h-9 items-center rounded-md border border-line px-3.5 text-[12px] font-medium text-on-surface-variant hover:border-outline-variant hover:text-on-surface disabled:opacity-50"
              >
                Save draft
              </button>
            </div>
          )}
        </div>
      )}
    </article>
  )
}
