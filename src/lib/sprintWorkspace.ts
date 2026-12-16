/*
 * Sprint workspace data layer.
 *
 * A sprint is a short guided cohort:
 *   1. Admin groups one or more opportunities into the sprint and defines
 *      milestones (defaults: eligibility check, essay deliverable, documents &
 *      submission, outcome received).
 *   2. A student applies to the sprint, choosing the opportunity they are
 *      targeting. An admin accepts or declines up to the sprint capacity.
 *   3. Accepted students work through the milestones, submit deliverables, and
 *      finally report their outcome. The sprint stays live until the outcome is
 *      shared, which is how Eureka learns what works.
 */

import type { SprintMilestone } from '../data/mockData'
import { isSupabaseConfigured, supabase } from './supabase'

export type EnrollmentStatus = 'applied' | 'accepted' | 'declined' | 'withdrawn'
export type OutcomeStatus = '' | 'selected' | 'waitlisted' | 'not_selected' | 'withdrawn'
export type MilestoneStatus = 'todo' | 'submitted' | 'done'

export interface SprintEnrollment {
  userId: string
  sprintId: string
  status: EnrollmentStatus
  opportunityId: string
  statement: string
  outcome: OutcomeStatus
  outcomeNote: string
  outcomeShared: boolean
  outcomeSubmittedAt?: string
  createdAt?: string
}

export interface MilestoneProgress {
  userId: string
  sprintId: string
  milestoneId: string
  status: MilestoneStatus
  deliverable: string
  submittedAt?: string
  updatedAt?: string
}

export interface WinningSample {
  id: string
  userId?: string
  title: string
  opportunityTitle: string
  field: string
  content: string
  link: string
  year?: number | null
  published: boolean
  createdAt?: string
}

export const OUTCOME_LABELS: Record<string, string> = {
  selected: 'Selected / accepted',
  waitlisted: 'Waitlisted',
  not_selected: 'Not selected',
  withdrawn: 'Withdrew / stopped',
}

export function defaultMilestones(): SprintMilestone[] {
  return [
    {
      id: 'ms-eligibility',
      title: 'Eligibility check',
      description: 'Confirm you meet every stated requirement and note anything you still need to verify.',
      kind: 'check',
      date: '',
    },
    {
      id: 'ms-essay',
      title: 'Essay / statement deliverable',
      description: 'Write, revise and share your final essay or motivation statement.',
      kind: 'deliverable',
      date: '',
    },
    {
      id: 'ms-submit',
      title: 'Documents & submission',
      description: 'Collect your documents, complete the application form and submit before the deadline.',
      kind: 'submission',
      date: '',
    },
    {
      id: 'ms-outcome',
      title: 'Outcome received',
      description: 'Share what happened after you applied — selected, waitlisted, not selected or withdrawn.',
      kind: 'outcome',
      date: '',
    },
  ]
}

function newId(prefix: string): string {
  if (typeof crypto !== 'undefined' && 'randomUUID' in crypto) return `${prefix}_${crypto.randomUUID()}`
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function readLocal<T>(key: string, fallback: T): T {
  try {
    const raw = localStorage.getItem(key)
    return raw ? (JSON.parse(raw) as T) : fallback
  } catch {
    return fallback
  }
}
function writeLocal(key: string, value: unknown): void {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // ignore storage failures in mock mode
  }
}

const ENROLL_KEY = 'eureka_sprint_enrollments_v2'
const PROGRESS_KEY = 'eureka_sprint_progress_v2'
const SAMPLES_KEY = 'eureka_winning_samples_v2'

type Row = Record<string, unknown>

function mapEnrollment(r: Row): SprintEnrollment {
  return {
    userId: r.user_id as string,
    sprintId: r.sprint_id as string,
    status: ((r.status as EnrollmentStatus) ?? 'accepted'),
    opportunityId: (r.opportunity_id as string) ?? '',
    statement: (r.statement as string) ?? '',
    outcome: ((r.outcome as OutcomeStatus) ?? ''),
    outcomeNote: (r.outcome_note as string) ?? '',
    outcomeShared: Boolean(r.outcome_shared),
    outcomeSubmittedAt: (r.outcome_submitted_at as string) ?? undefined,
    createdAt: (r.created_at as string) ?? undefined,
  }
}

function mapProgress(r: Row): MilestoneProgress {
  return {
    userId: r.user_id as string,
    sprintId: r.sprint_id as string,
    milestoneId: r.milestone_id as string,
    status: ((r.status as MilestoneStatus) ?? 'todo'),
    deliverable: (r.deliverable as string) ?? '',
    submittedAt: (r.submitted_at as string) ?? undefined,
    updatedAt: (r.updated_at as string) ?? undefined,
  }
}

function mapSample(r: Row): WinningSample {
  return {
    id: r.id as string,
    userId: (r.user_id as string) ?? undefined,
    title: (r.title as string) ?? '',
    opportunityTitle: (r.opportunity_title as string) ?? '',
    field: (r.field as string) ?? '',
    content: (r.content as string) ?? '',
    link: (r.link as string) ?? '',
    year: (r.year as number | null) ?? null,
    published: Boolean(r.published),
    createdAt: (r.created_at as string) ?? undefined,
  }
}

// ---------- enrollments / applications ----------

export async function getMyEnrollments(userId: string): Promise<SprintEnrollment[]> {
  if (!isSupabaseConfigured) {
    return readLocal<SprintEnrollment[]>(ENROLL_KEY, []).filter((e) => e.userId === userId)
  }
  const { data, error } = await supabase
    .from('sprint_enrollments')
    .select('*')
    .eq('user_id', userId)
    .order('created_at', { ascending: false })
  if (error || !data) return []
  return (data as Row[]).map(mapEnrollment)
}

export async function getEnrollment(
  userId: string,
  sprintId: string,
): Promise<SprintEnrollment | null> {
  if (!isSupabaseConfigured) {
    return (
      readLocal<SprintEnrollment[]>(ENROLL_KEY, []).find(
        (e) => e.userId === userId && e.sprintId === sprintId,
      ) ?? null
    )
  }
  const { data, error } = await supabase
    .from('sprint_enrollments')
    .select('*')
    .eq('user_id', userId)
    .eq('sprint_id', sprintId)
    .maybeSingle()
  if (error || !data) return null
  return mapEnrollment(data as Row)
}

export async function applyToSprint(input: {
  userId: string
  sprintId: string
  opportunityId: string
  statement: string
}): Promise<{ ok: boolean; error?: string }> {
  if (!input.opportunityId) {
    return { ok: false, error: 'Choose the opportunity you are applying for.' }
  }
  if (!input.statement.trim()) {
    return { ok: false, error: 'Tell the mentors what you want to finish in this sprint.' }
  }
  if (!isSupabaseConfigured) {
    const all = readLocal<SprintEnrollment[]>(ENROLL_KEY, [])
    if (all.some((e) => e.userId === input.userId && e.sprintId === input.sprintId)) {
      return { ok: false, error: 'You already have an application for this sprint.' }
    }
    all.push({
      userId: input.userId,
      sprintId: input.sprintId,
      status: 'applied',
      opportunityId: input.opportunityId,
      statement: input.statement.trim(),
      outcome: '',
      outcomeNote: '',
      outcomeShared: false,
      createdAt: new Date().toISOString(),
    })
    writeLocal(ENROLL_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase.from('sprint_enrollments').insert({
    user_id: input.userId,
    sprint_id: input.sprintId,
    status: 'applied',
    opportunity_id: input.opportunityId,
    statement: input.statement.trim(),
    outcome: '',
    outcome_note: '',
    outcome_shared: false,
  })
  if (error) {
    if (/duplicate key|23505/i.test(error.message)) {
      return { ok: false, error: 'You already have an application for this sprint.' }
    }
    return { ok: false, error: error.message }
  }
  return { ok: true }
}

/**
 * Direct join (temporary, while sprint applications are not gated): enrolls
 * the user as accepted immediately, subject to the DB capacity trigger.
 */
export async function joinSprintDirect(input: {
  userId: string
  sprintId: string
  opportunityId?: string
}): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    const all = readLocal<SprintEnrollment[]>(ENROLL_KEY, [])
    if (all.some((e) => e.userId === input.userId && e.sprintId === input.sprintId)) {
      return { ok: true }
    }
    all.push({
      userId: input.userId,
      sprintId: input.sprintId,
      status: 'accepted',
      opportunityId: input.opportunityId ?? '',
      statement: '',
      outcome: '',
      outcomeNote: '',
      outcomeShared: false,
      createdAt: new Date().toISOString(),
    })
    writeLocal(ENROLL_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase.from('sprint_enrollments').insert({
    user_id: input.userId,
    sprint_id: input.sprintId,
    status: 'accepted',
    opportunity_id: input.opportunityId ?? '',
    statement: '',
    outcome: '',
    outcome_note: '',
    outcome_shared: false,
  })
  if (error) {
    if (/duplicate key|23505/i.test(error.message)) return { ok: true }
    if (/full|capacity/i.test(error.message)) return { ok: false, error: 'This sprint is full.' }
    if (/not open/i.test(error.message)) return { ok: false, error: 'This sprint is not open.' }
    return { ok: false, error: error.message }
  }
  return { ok: true }
}

export async function decideSprintApplication(input: {
  userId: string
  sprintId: string
  status: 'accepted' | 'declined'
}): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    const all = readLocal<SprintEnrollment[]>(ENROLL_KEY, [])
    const idx = all.findIndex((e) => e.userId === input.userId && e.sprintId === input.sprintId)
    if (idx < 0) return { ok: false, error: 'Application not found.' }
    all[idx] = { ...all[idx], status: input.status }
    writeLocal(ENROLL_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase
    .from('sprint_enrollments')
    .update({ status: input.status })
    .eq('user_id', input.userId)
    .eq('sprint_id', input.sprintId)
  if (error) {
    if (/full|capacity/i.test(error.message)) {
      return { ok: false, error: 'This sprint is full.' }
    }
    return { ok: false, error: error.message }
  }
  return { ok: true }
}

export async function leaveSprintApplication(userId: string, sprintId: string): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    const all = readLocal<SprintEnrollment[]>(ENROLL_KEY, []).filter(
      (e) => !(e.userId === userId && e.sprintId === sprintId),
    )
    writeLocal(ENROLL_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase
    .from('sprint_enrollments')
    .delete()
    .eq('user_id', userId)
    .eq('sprint_id', sprintId)
  return error ? { ok: false, error: error.message } : { ok: true }
}

/** Roster for a sprint (admin/mentor view; RLS limits what each role can read). */
export async function getSprintRoster(sprintId: string): Promise<SprintEnrollment[]> {
  if (!isSupabaseConfigured) {
    return readLocal<SprintEnrollment[]>(ENROLL_KEY, []).filter((e) => e.sprintId === sprintId)
  }
  const { data, error } = await supabase
    .from('sprint_enrollments')
    .select('*')
    .eq('sprint_id', sprintId)
    .order('created_at', { ascending: false })
  if (error || !data) return []
  return (data as Row[]).map(mapEnrollment)
}

// ---------- milestones ----------

export async function getMilestoneProgress(
  userId: string,
  sprintId: string,
): Promise<MilestoneProgress[]> {
  if (!isSupabaseConfigured) {
    return readLocal<MilestoneProgress[]>(PROGRESS_KEY, []).filter(
      (p) => p.userId === userId && p.sprintId === sprintId,
    )
  }
  const { data, error } = await supabase
    .from('sprint_milestone_progress')
    .select('*')
    .eq('user_id', userId)
    .eq('sprint_id', sprintId)
  if (error || !data) return []
  return (data as Row[]).map(mapProgress)
}

export async function saveMilestoneProgress(input: {
  userId: string
  sprintId: string
  milestoneId: string
  status: MilestoneStatus
  deliverable: string
}): Promise<{ ok: boolean; error?: string }> {
  const now = new Date().toISOString()
  if (!isSupabaseConfigured) {
    const all = readLocal<MilestoneProgress[]>(PROGRESS_KEY, [])
    const idx = all.findIndex(
      (p) =>
        p.userId === input.userId &&
        p.sprintId === input.sprintId &&
        p.milestoneId === input.milestoneId,
    )
    const updated: MilestoneProgress = {
      userId: input.userId,
      sprintId: input.sprintId,
      milestoneId: input.milestoneId,
      status: input.status,
      deliverable: input.deliverable,
      submittedAt: input.status === 'todo' ? undefined : now,
      updatedAt: now,
    }
    if (idx >= 0) all[idx] = { ...all[idx], ...updated }
    else all.push(updated)
    writeLocal(PROGRESS_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase.from('sprint_milestone_progress').upsert(
    {
      user_id: input.userId,
      sprint_id: input.sprintId,
      milestone_id: input.milestoneId,
      status: input.status,
      deliverable: input.deliverable,
      submitted_at: input.status === 'todo' ? null : now,
      updated_at: now,
    },
    { onConflict: 'user_id,sprint_id,milestone_id' },
  )
  return error ? { ok: false, error: error.message } : { ok: true }
}

// ---------- outcomes & winning samples ----------

export async function submitSprintOutcome(input: {
  userId: string
  sprintId: string
  outcome: Exclude<OutcomeStatus, ''>
  note: string
  opportunityTitle?: string
  field?: string
  shareSample?: boolean
  sampleTitle?: string
  sampleContent?: string
}): Promise<{ ok: boolean; error?: string }> {
  const now = new Date().toISOString()
  const shared = Boolean(input.shareSample && input.sampleTitle?.trim() && input.sampleContent?.trim())
  if (!isSupabaseConfigured) {
    const all = readLocal<SprintEnrollment[]>(ENROLL_KEY, [])
    const idx = all.findIndex((e) => e.userId === input.userId && e.sprintId === input.sprintId)
    if (idx >= 0) {
      all[idx] = {
        ...all[idx],
        outcome: input.outcome,
        outcomeNote: input.note.trim(),
        outcomeShared: shared,
        outcomeSubmittedAt: now,
      }
      writeLocal(ENROLL_KEY, all)
    }
    if (shared) {
      const samples = readLocal<WinningSample[]>(SAMPLES_KEY, [])
      samples.unshift({
        id: newId('sample'),
        userId: input.userId,
        title: input.sampleTitle!.trim(),
        opportunityTitle: input.opportunityTitle ?? '',
        field: input.field ?? '',
        content: input.sampleContent!.trim(),
        link: '',
        year: new Date().getFullYear(),
        published: false,
        createdAt: now,
      })
      writeLocal(SAMPLES_KEY, samples)
    }
    return { ok: true }
  }
  const { error } = await supabase
    .from('sprint_enrollments')
    .update({
      outcome: input.outcome,
      outcome_note: input.note.trim(),
      outcome_shared: shared,
      outcome_submitted_at: now,
    })
    .eq('user_id', input.userId)
    .eq('sprint_id', input.sprintId)
  if (error) return { ok: false, error: error.message }
  if (shared) {
    const { error: sampleError } = await supabase.from('winning_samples').insert({
      user_id: input.userId,
      title: input.sampleTitle!.trim(),
      opportunity_title: input.opportunityTitle ?? '',
      field: input.field ?? '',
      content: input.sampleContent!.trim(),
      year: new Date().getFullYear(),
      published: false,
    })
    if (sampleError) return { ok: false, error: sampleError.message }
  }
  return { ok: true }
}

export async function getWinningSamples(includeUnpublished = false): Promise<WinningSample[]> {
  if (!isSupabaseConfigured) {
    const all = readLocal<WinningSample[]>(SAMPLES_KEY, [])
    return includeUnpublished ? all : all.filter((s) => s.published)
  }
  let query = supabase.from('winning_samples').select('*').order('created_at', { ascending: false })
  if (!includeUnpublished) query = query.eq('published', true)
  const { data, error } = await query
  if (error || !data) return []
  return (data as Row[]).map(mapSample).filter((s) => includeUnpublished || s.published)
}

export async function setSamplePublished(id: string, published: boolean): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    const all = readLocal<WinningSample[]>(SAMPLES_KEY, []).map((s) =>
      s.id === id ? { ...s, published } : s,
    )
    writeLocal(SAMPLES_KEY, all)
    return { ok: true }
  }
  const { error } = await supabase.from('winning_samples').update({ published }).eq('id', id)
  return error ? { ok: false, error: error.message } : { ok: true }
}

export async function deleteWinningSample(id: string): Promise<{ ok: boolean; error?: string }> {
  if (!isSupabaseConfigured) {
    writeLocal(
      SAMPLES_KEY,
      readLocal<WinningSample[]>(SAMPLES_KEY, []).filter((s) => s.id !== id),
    )
    return { ok: true }
  }
  const { error } = await supabase.from('winning_samples').delete().eq('id', id)
  return error ? { ok: false, error: error.message } : { ok: true }
}
