import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import {
  deleteCourse,
  deleteOpportunity,
  deleteOpportunityInfoSession,
  deleteService,
  deleteSourcingItem,
  addSourcingUrls,
  getCourses,
  getOpportunities,
  getOpportunityInfoSessions,
  getServices,
  getSourcingItems,
  newContentId,
  saveCourse,
  saveOpportunity,
  saveOpportunityInfoSession,
  saveService,
  setOpportunityFeatured,
} from '../lib/store'
import type { OpportunityInfoSession, SourcingItem, SourcingStatus } from '../lib/store'
import {
  getBookings,
  getInfoSessions,
  getMentorTracks,
  getSprints,
  refreshPlatformStore,
  saveInfoSession,
  deleteInfoSession,
  saveSprint,
  deleteSprint,
  setMentorTracks,
  updateBooking,
  deleteBooking,
} from '../lib/platformStore'
import type { Booking, BookingStatus } from '../lib/platformStore'
import { getProfile, listUsers, updateUserRole } from '../lib/auth'
import type { AuthUser, Profile, UserRole } from '../lib/auth'
import {
  decideSprintApplication,
  defaultMilestones,
  deleteWinningSample,
  getSprintRoster,
  getWinningSamples,
  OUTCOME_LABELS,
  setSamplePublished,
  type SprintEnrollment,
  type WinningSample,
} from '../lib/sprintWorkspace'
import { safeExternalUrl, safeImageSrc } from '../lib/format'
import type {
  Course,
  CourseLesson,
  CourseResource,
  LiveSession,
  Opportunity,
  Service,
  Sprint,
  SprintMasterClass,
  SprintMilestone,
} from '../data/mockData'
import { SectionHeader, Toggle } from '../components/ui'
import OpportunityMediaEditor from '../components/OpportunityMediaEditor'

type AdminTab =
  | 'overview'
  | 'opportunities'
  | 'sourcing'
  | 'courses'
  | 'sprints'
  | 'sessions'
  | 'mentors'
  | 'services'
  | 'bookings'
  | 'students'
  | 'samples'

const tabs: { id: AdminTab; label: string; icon: string }[] = [
  { id: 'overview', label: 'Overview', icon: 'dashboard' },
  { id: 'opportunities', label: 'Opportunities', icon: 'explore' },
  { id: 'sourcing', label: 'Sourcing', icon: 'travel_explore' },
  { id: 'courses', label: 'Courses', icon: 'auto_stories' },
  { id: 'sprints', label: 'Sprints', icon: 'school' },
  { id: 'sessions', label: 'Live Sessions', icon: 'sensors' },
  { id: 'mentors', label: 'Mentors', icon: 'supervisor_account' },
  { id: 'services', label: 'Services', icon: 'handshake' },
  { id: 'bookings', label: 'Bookings', icon: 'calendar_month' },
  { id: 'students', label: 'Students', icon: 'group' },
  { id: 'samples', label: 'Winning Samples', icon: 'workspace_premium' },
]

const MENTOR_TRACKS = [
  'Undergraduate Admissions',
  'Graduate Admissions',
  'Scholarship Applications',
  'Essay Writing',
  'SAT Preparation',
  'Research',
  'Financial Aid',
  'Interview Preparation',
]

export default function AdminPage() {
  const { user } = useAuth()
  const [tab, setTab] = useState<AdminTab>('overview')
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [courses, setCourses] = useState<Course[]>([])
  const [services, setServices] = useState<Service[]>([])
  const [sourcing, setSourcing] = useState<SourcingItem[]>([])
  const [users, setUsers] = useState<AuthUser[]>([])
  const [sprints, setSprints] = useState<ReturnType<typeof getSprints>>([])
  const [sessions, setSessions] = useState<LiveSession[]>([])
  const [bookings, setBookings] = useState<Booking[]>([])

  const reload = () => {
    const loadSync = () => {
      setSprints(getSprints())
      setSessions(getInfoSessions())
      setBookings(getBookings())
    }
    getOpportunities().then(setOpps)
    getCourses().then(setCourses)
    getServices().then(setServices)
    getSourcingItems().then(setSourcing)
    listUsers().then(setUsers)
    loadSync()
    if (user) {
      refreshPlatformStore(user.id).then(loadSync).catch(loadSync)
    }
  }

  useEffect(() => {
    reload()
  }, [])

  if (!user || user.role !== 'admin') {
    return (
      <div className="flex flex-col items-center justify-center gap-3 py-space-xl text-center">
        <span className="material-symbols-outlined text-[48px] text-error">lock</span>
        <h2 className="text-headline-sm font-bold text-on-surface">Admin access required</h2>
        <p className="font-body-sm text-body-sm text-on-surface-variant">
          You need an admin account to view this page.
        </p>
      </div>
    )
  }

  const students = users.filter((u) => u.role === 'student')
  const mentors = users.filter((u) => u.role === 'mentor')

  return (
    <div className="mx-auto flex w-full max-w-6xl flex-col gap-space-lg pb-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-headline-lg-mobile font-bold tracking-tight text-primary md:text-headline-lg">
            Admin Dashboard
          </h1>
          <p className="font-body-sm text-body-sm text-on-surface-variant">
            Version 1.0 platform management.
          </p>
        </div>
        <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary-container text-on-primary">
          <span className="material-symbols-outlined text-[22px]">admin_panel_settings</span>
        </div>
      </div>

      <div className="no-scrollbar flex flex-wrap items-center gap-1 overflow-x-auto rounded-lg border border-line bg-surface-container p-1 md:overflow-visible">
        {tabs.map((t) => (
          <button
            key={t.id}
            type="button"
            onClick={() => setTab(t.id)}
            className={`flex shrink-0 items-center gap-1.5 rounded-lg px-3 py-2 font-label-sm text-label-sm transition-all ${
              tab === t.id
                ? 'bg-surface-container-lowest font-bold text-primary'
                : 'text-on-surface-variant hover:text-primary'
            }`}
          >
            <span className="material-symbols-outlined text-[18px]">{t.icon}</span>
            {t.label}
          </button>
        ))}
      </div>

      {tab === 'overview' && (
        <Overview
          students={students.length}
          mentors={mentors.length}
          opps={opps.length}
          courses={courses.length}
          sprints={sprints.length}
          sessions={sessions.length}
          bookings={bookings.length}
          onJump={setTab}
        />
      )}
      {tab === 'opportunities' && <OpportunitiesAdmin opps={opps} onChange={reload} />}
      {tab === 'sourcing' && <SourcingAdmin items={sourcing} onChange={reload} />}
      {tab === 'courses' && <CoursesAdmin courses={courses} onChange={reload} />}
      {tab === 'sprints' && (
        <SprintsAdmin
          sprints={sprints}
          mentors={mentors}
          users={users}
          opps={opps}
          onChange={reload}
        />
      )}
      {tab === 'sessions' && (
        <SessionsAdmin sessions={sessions} opps={opps} onChange={reload} />
      )}
      {tab === 'mentors' && (
        <MentorsAdmin
          mentors={mentors}
          students={students}
          sprints={sprints}
          services={services}
          onChange={reload}
        />
      )}
      {tab === 'services' && (
        <ServicesAdmin services={services} mentors={mentors} onChange={reload} />
      )}
      {tab === 'bookings' && (
        <BookingsAdmin bookings={bookings} mentors={mentors} onChange={reload} />
      )}
      {tab === 'students' && <StudentsAdmin students={students} />}
      {tab === 'samples' && <SamplesAdmin />}
    </div>
  )
}

/* ------------------------------- Overview -------------------------------- */

function Overview({
  students,
  mentors,
  opps,
  courses,
  sprints,
  sessions,
  bookings,
  onJump,
}: {
  students: number
  mentors: number
  opps: number
  courses: number
  sprints: number
  sessions: number
  bookings: number
  onJump: (tab: AdminTab) => void
}) {
  const stats = [
    { label: 'Students', value: students, icon: 'group', tab: 'students' as AdminTab },
    { label: 'Mentors', value: mentors, icon: 'supervisor_account', tab: 'mentors' as AdminTab },
    { label: 'Opportunities', value: opps, icon: 'explore', tab: 'opportunities' as AdminTab },
    { label: 'Courses', value: courses, icon: 'auto_stories', tab: 'courses' as AdminTab },
    { label: 'Sprints', value: sprints, icon: 'school', tab: 'sprints' as AdminTab },
    { label: 'Live sessions', value: sessions, icon: 'sensors', tab: 'sessions' as AdminTab },
    { label: 'Bookings', value: bookings, icon: 'calendar_month', tab: 'bookings' as AdminTab },
  ]
  return (
    <div className="flex flex-col gap-space-md">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4 xl:grid-cols-7">
        {stats.map((s) => (
          <button
            key={s.label}
            type="button"
            onClick={() => onJump(s.tab)}
            className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md text-left transition-colors hover:border-outline-variant"
          >
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-surface-container text-primary">
              <span className="material-symbols-outlined text-[22px]">{s.icon}</span>
            </div>
            <div>
              <p className="text-headline-lg font-bold text-primary">{s.value}</p>
              <p className="font-label-xs text-label-xs text-on-surface-variant">{s.label}</p>
            </div>
          </button>
        ))}
      </div>
      <div className="rounded-lg border border-line bg-surface-container-lowest p-space-md">
        <p className="font-label-sm text-label-sm font-bold text-primary">Version 1.0 scope</p>
        <p className="mt-1 font-body-sm text-body-sm text-on-surface-variant">
          Payments, membership tiers, mentor commissions, student-created sprints, and
          advanced milestone enforcement are intentionally excluded from this release.
        </p>
      </div>
    </div>
  )
}

/* ----------------------------- Opportunities ----------------------------- */

const emptyOpp = (): Opportunity => ({
  id: newContentId('opp'),
  title: '',
  match: 85,
  tags: [],
  award: '',
  awardIcon: 'workspace_premium',
  summary: '',
  deadline: '',
  daysLeft: 30,
  category: 'Scholarship',
  requiredDocuments: [],
  instructions: '',
  applicationLink: '',
  published: true,
  featured: false,
  eligibility: {},
})

function OpportunitiesAdmin({ opps, onChange }: { opps: Opportunity[]; onChange: () => void }) {
  const [draft, setDraft] = useState<Opportunity | null>(null)
  const [tags, setTags] = useState('')
  const [docs, setDocs] = useState('')
  const [majors, setMajors] = useState('')
  const [interests, setInterests] = useState('')
  const [countries, setCountries] = useState('')
  const [nationalities, setNationalities] = useState('')
  const [educationLevels, setEducationLevels] = useState('')
  const [gender, setGender] = useState('any')
  const [ageMin, setAgeMin] = useState('')
  const [ageMax, setAgeMax] = useState('')
  const [fullRide, setFullRide] = useState(false)
  const [flyIn, setFlyIn] = useState(false)
  const [noEssay, setNoEssay] = useState(false)
  const [error, setError] = useState('')
  const [onlyFeatured, setOnlyFeatured] = useState(false)
  const [infoSessions, setInfoSessions] = useState<OpportunityInfoSession[]>([])
  const [originalInfoSessions, setOriginalInfoSessions] = useState<OpportunityInfoSession[]>([])

  const openCreate = () => {
    const fresh = emptyOpp()
    setDraft(fresh)
    resetExtras(fresh)
    setError('')
    setInfoSessions([])
    setOriginalInfoSessions([])
  }
  const openEdit = async (opp: Opportunity) => {
    setDraft({ ...opp })
    resetExtras(opp)
    setError('')
    const sessions = await getOpportunityInfoSessions(opp.id)
    setInfoSessions(sessions)
    setOriginalInfoSessions(sessions)
  }
  const resetExtras = (opp: Opportunity) => {
    setTags(opp.tags.join(', '))
    setDocs((opp.requiredDocuments ?? []).join('\n'))
    setMajors((opp.eligibility?.majors ?? []).join(', '))
    setInterests((opp.eligibility?.interests ?? []).join(', '))
    setCountries((opp.eligibility?.countries ?? []).join(', '))
    setNationalities((opp.eligibility?.nationalities ?? []).join(', '))
    setEducationLevels((opp.eligibility?.educationLevels ?? []).join(', '))
    setGender(opp.eligibility?.gender ?? 'any')
    setAgeMin(opp.eligibility?.ageMin?.toString() ?? '')
    setAgeMax(opp.eligibility?.ageMax?.toString() ?? '')
    setFullRide(Boolean(opp.fullRide))
    setFlyIn(Boolean(opp.flyIn))
    setNoEssay(Boolean(opp.noEssay))
  }
  const patch = (p: Partial<Opportunity>) => setDraft((d) => (d ? { ...d, ...p } : d))

  const addInfoSession = () => {
    if (!draft) return
    setInfoSessions((prev) => [
      ...prev,
      {
        id: newContentId('is'),
        opportunityId: draft.id,
        title: '',
        sessionDate: '',
        sessionTime: '',
        registrationLink: '',
      },
    ])
  }
  const updateInfoSession = (id: string, patch: Partial<OpportunityInfoSession>) => {
    setInfoSessions((prev) => prev.map((s) => (s.id === id ? { ...s, ...patch } : s)))
  }
  const removeInfoSession = (id: string) => {
    setInfoSessions((prev) => prev.filter((s) => s.id !== id))
  }

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft || !draft.title.trim()) return
    setError('')
    const rolling = /rolling|ongoing|varies/i.test(draft.deadline)
    if (!draft.deadlineDate && !rolling) {
      setError('Add a YYYY-MM-DD deadline date, or write "Rolling" in the deadline field.')
      return
    }
    if (draft.deadlineDate) {
      const parsed = new Date(`${draft.deadlineDate}T00:00:00Z`)
      if (
        !/^\d{4}-\d{2}-\d{2}$/.test(draft.deadlineDate) ||
        Number.isNaN(parsed.getTime()) ||
        parsed.toISOString().slice(0, 10) !== draft.deadlineDate
      ) {
        setError('Use YYYY-MM-DD for the machine-readable deadline.')
        return
      }
    }
    if (draft.applicationLink && !safeExternalUrl(draft.applicationLink)) {
      setError('The official application link must be a valid http(s) URL.')
      return
    }
    if ((ageMin && Number.isNaN(Number(ageMin))) || (ageMax && Number.isNaN(Number(ageMax)))) {
      setError('Age limits must be numbers.')
      return
    }
    const eligibility: Opportunity['eligibility'] = {}
    if (majors.trim()) eligibility.majors = splitList(majors)
    if (interests.trim()) eligibility.interests = splitList(interests)
    if (countries.trim()) eligibility.countries = splitList(countries)
    if (nationalities.trim()) eligibility.nationalities = splitList(nationalities)
    if (educationLevels.trim()) eligibility.educationLevels = splitList(educationLevels)
    if (gender && gender !== 'any') eligibility.gender = gender
    if (ageMin) eligibility.ageMin = Number(ageMin)
    if (ageMax) eligibility.ageMax = Number(ageMax)

    const hasPicture = Boolean((draft.imageUrl ?? '').trim())
    const nowIso = new Date().toISOString()
    const mediaNormalized: Opportunity = hasPicture
      ? {
          ...draft,
          imageSource: draft.imageSource || 'admin_upload',
          imageStatus:
            draft.imageStatus && draft.imageStatus !== 'removed' ? draft.imageStatus : 'ready',
          imageCheckedAt: draft.imageCheckedAt || nowIso,
          imageAlt:
            (draft.imageAlt ?? '').trim() ||
            `${draft.title.trim() || draft.organizer?.trim() || 'Opportunity'} picture`,
        }
      : {
          ...draft,
          imageUrl: '',
          imageSource: '',
          imageAttribution: '',
          imageStatus: draft.imageStatus === 'removed' ? 'removed' : draft.imageStatus || 'missing',
          imageCheckedAt: draft.imageCheckedAt || nowIso,
          imageHash: '',
          imageWidth: null,
          imageHeight: null,
          imageBytes: null,
          imageFormat: '',
          imageVariants: {},
          imageOriginalUrl: '',
        }
    const res = await saveOpportunity({
      ...mediaNormalized,
      title: draft.title.trim(),
      tags: splitList(tags),
      requiredDocuments: splitLines(docs),
      eligibility,
      fullRide,
      flyIn,
      noEssay,
      featured: Boolean(draft.featured),
      deadlineDate: draft.deadlineDate || undefined,
      daysLeft: 0,
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save this opportunity.')
      return
    }

    // Reconcile linked info sessions. They inherit publish visibility from the
    // opportunity (no separate toggle), enforced by the info_sessions RLS.
    for (const s of infoSessions) {
      if (s.title.trim()) {
        await saveOpportunityInfoSession({
          ...s,
          opportunityId: draft.id,
          title: s.title.trim(),
        })
      }
    }
    for (const s of originalInfoSessions) {
      if (!infoSessions.some((d) => d.id === s.id)) {
        await deleteOpportunityInfoSession(s.id)
      }
    }

    setDraft(null)
    onChange()
  }

  const togglePublished = async (opp: Opportunity) => {
    const res = await saveOpportunity({ ...opp, published: opp.published === false })
    if (!res.ok) window.alert(res.error ?? 'Could not update publish state.')
    onChange()
  }

  const toggleFeatured = async (opp: Opportunity) => {
    const res = await setOpportunityFeatured(opp, !opp.featured)
    if (!res.ok) {
      window.alert(res.error ?? 'Could not update featured status.')
      return
    }
    onChange()
  }

  // Drafts always stay at the top of the admin list so review never requires
  // sorting. JavaScript's stable sort preserves the existing order within each
  // group.
  const orderedOpps = [...opps].sort(
    (a, b) => Number(a.published !== false) - Number(b.published !== false),
  )
  const visibleOpps = onlyFeatured ? orderedOpps.filter((o) => o.featured) : orderedOpps
  const draftCount = opps.filter((o) => o.published === false).length
  const featuredCount = opps.filter((o) => o.featured).length

  return (
    <div className="flex flex-col gap-space-md">
      <div className="flex items-center justify-between">
        <div className="flex flex-wrap items-center gap-2">
          <SectionHeader icon="explore" title={`Opportunities (${opps.length})`} />
          {draftCount > 0 && (
            <span className="rounded-full bg-tertiary-container px-2 py-0.5 font-label-xs text-[10px] font-bold text-on-tertiary-container">
              {draftCount} draft{draftCount === 1 ? '' : 's'} first
            </span>
          )}
          {featuredCount > 0 && (
            <span className="rounded-full bg-secondary-container px-2 py-0.5 font-label-xs text-[10px] font-bold text-on-secondary-container">
              {featuredCount} featured
            </span>
          )}
        </div>
        <button type="button" onClick={openCreate} className="flex h-9 items-center gap-1.5 rounded-lg bg-primary-container px-3 font-label-sm text-label-sm font-bold text-on-primary">
          <span className="material-symbols-outlined text-[18px]">add</span>
          Add
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => setOnlyFeatured(false)}
          className={`rounded-full px-3 py-1 font-label-xs text-label-xs font-bold transition-colors ${
            onlyFeatured
              ? 'bg-surface-container text-on-surface-variant hover:text-primary'
              : 'bg-primary-container text-on-primary'
          }`}
        >
          All ({opps.length})
        </button>
        <button
          type="button"
          onClick={() => setOnlyFeatured(true)}
          className={`rounded-full px-3 py-1 font-label-xs text-label-xs font-bold transition-colors ${
            onlyFeatured
              ? 'bg-primary-container text-on-primary'
              : 'bg-surface-container text-on-surface-variant hover:text-primary'
          }`}
        >
          Featured ({featuredCount})
        </button>
      </div>

      {draft && (
        <form onSubmit={save} className="flex flex-col gap-space-md rounded-lg border border-line bg-surface-container-lowest p-space-lg">
          <div className="flex items-center justify-between">
            <h3 className="font-label-md text-label-md font-bold text-primary">
              {opps.some((o) => o.id === draft.id) ? 'Edit opportunity' : 'New opportunity'}
            </h3>
            <button type="button" onClick={() => setDraft(null)} aria-label="Close" className="text-on-surface-variant">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <AdminField label="Title" value={draft.title} onChange={(v) => patch({ title: v })} required />
            <div className="grid grid-cols-2 gap-2">
              <AdminField label="Category" value={draft.category ?? ''} onChange={(v) => patch({ category: v })} placeholder="Scholarship" />
              <AdminField label="Award value" value={draft.award} onChange={(v) => patch({ award: v })} placeholder="$20,000 award" />
              <AdminField label="Deadline" value={draft.deadline} onChange={(v) => patch({ deadline: v })} placeholder="Jan 15, 2027" />
              <AdminField
                label="Deadline date (YYYY-MM-DD)"
                value={draft.deadlineDate ?? ''}
                onChange={(v) => patch({ deadlineDate: v.trim() || undefined })}
                placeholder="2027-01-15"
              />
            </div>
            <AdminField label="Summary" value={draft.summary} onChange={(v) => patch({ summary: v })} textarea />
            <AdminField label="Tags (comma separated)" value={tags} onChange={setTags} placeholder="Fully Funded, Youth Forum" />
            <AdminField label="Required documents (one per line)" value={docs} onChange={setDocs} textarea placeholder={'Passport / ID\nMotivation statement\nReference letter'} />
            <AdminField label="Application instructions" value={draft.instructions ?? ''} onChange={(v) => patch({ instructions: v })} textarea />
            <AdminField label="Official application link" value={draft.applicationLink ?? ''} onChange={(v) => patch({ applicationLink: v })} placeholder="https://..." />
            <div className="grid grid-cols-2 gap-2">
              <Toggle label="Fully funded" checked={fullRide} onChange={setFullRide} size="sm" />
              <Toggle label="Travel / fly-in covered" checked={flyIn} onChange={setFlyIn} size="sm" />
              <Toggle label="No essay required" checked={noEssay} onChange={setNoEssay} size="sm" />
              <Toggle label="Published to students" checked={draft.published !== false} onChange={(v) => patch({ published: v })} size="sm" />
              <Toggle label="Featured opportunity" checked={Boolean(draft.featured)} onChange={(v) => patch({ featured: v })} size="sm" />
            </div>
          </div>

          <OpportunityMediaEditor opp={draft} onChange={patch} />

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <p className="mb-2 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
              Eligibility (leave unknown fields blank — never mark unknown as Global)
            </p>
            <div className="grid grid-cols-2 gap-2">
              <AdminField label="Countries (comma; or Africa / Global)" value={countries} onChange={setCountries} placeholder="Africa, Kenya, Global" />
              <AdminField label="Nationalities (comma)" value={nationalities} onChange={setNationalities} placeholder="Africa, Global" />
              <AdminField label="Education levels (comma)" value={educationLevels} onChange={setEducationLevels} placeholder="High School, Undergraduate, Masters" />
              <SelectField
                label="Gender"
                value={gender}
                onChange={setGender}
                options={[
                  { value: 'any', label: 'Open to any gender' },
                  { value: 'female', label: 'Female applicants' },
                  { value: 'male', label: 'Male applicants' },
                ]}
              />
              <AdminField label="Minimum age" value={ageMin} onChange={setAgeMin} type="number" />
              <AdminField label="Maximum age" value={ageMax} onChange={setAgeMax} type="number" />
              <AdminField label="Fields of study (comma)" value={majors} onChange={setMajors} placeholder="Engineering, Agriculture" />
              <AdminField label="Interests (comma)" value={interests} onChange={setInterests} placeholder="STEM Research, Climate & Environment" />
            </div>
          </div>

          {error && (
            <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
              {error}
            </p>
          )}

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <div className="flex items-center justify-between">
              <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                Linked info sessions ({infoSessions.length})
              </p>
              <button
                type="button"
                onClick={addInfoSession}
                className="flex h-7 items-center gap-1 rounded-lg bg-primary-container px-2 font-label-xs text-label-xs font-bold text-on-primary"
              >
                <span className="material-symbols-outlined text-[15px]">add</span>
                Add session
              </button>
            </div>
            <p className="mb-2 mt-0.5 font-label-xs text-label-xs text-on-surface-variant">
              Sessions are only visible to students while this opportunity is published.
            </p>
            {infoSessions.length === 0 && (
              <p className="font-label-xs text-label-xs text-on-surface-variant">
                No info sessions linked yet.
              </p>
            )}
            {infoSessions.map((s) => (
              <div key={s.id} className="mb-2 rounded-lg bg-surface-container-lowest p-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-label-xs text-label-xs font-bold text-on-surface">Info session</span>
                  <button type="button" onClick={() => removeInfoSession(s.id)} aria-label="Remove session" className="text-error">
                    <span className="material-symbols-outlined text-[16px]">delete</span>
                  </button>
                </div>
                <div className="mt-1 grid grid-cols-2 gap-2">
                  <div className="col-span-2">
                    <AdminField label="Title" value={s.title} onChange={(v) => updateInfoSession(s.id, { title: v })} placeholder="Info session title" />
                  </div>
                  <AdminField label="Date" value={s.sessionDate} onChange={(v) => updateInfoSession(s.id, { sessionDate: v })} type="date" />
                  <AdminField label="Time" value={s.sessionTime} onChange={(v) => updateInfoSession(s.id, { sessionTime: v })} placeholder="6:00 PM EST" />
                  <div className="col-span-2">
                    <AdminField label="Registration link" value={s.registrationLink} onChange={(v) => updateInfoSession(s.id, { registrationLink: v })} placeholder="https://..." />
                  </div>
                </div>
              </div>
            ))}
          </div>

          <button type="submit" className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-md text-label-md font-bold text-on-primary">
            <span className="material-symbols-outlined text-[18px]">publish</span>
            {draft.published !== false ? 'Save & publish' : 'Save draft'}
          </button>
        </form>
      )}

      <div className="flex flex-col gap-2">
        {visibleOpps.map((opp) => (
          <div key={opp.id} className="flex items-start justify-between gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{opp.title}</p>
                <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
                  opp.published === false ? 'bg-surface-container-high text-on-surface-variant' : 'bg-secondary-container text-on-secondary-container'
                }`}>
                  {opp.published === false ? 'Draft' : 'Published'}
                </span>
                {opp.featured && (
                  <span className="rounded-full bg-tertiary-container px-2 py-0.5 font-label-xs text-[10px] font-bold text-on-tertiary-container">
                    Featured
                  </span>
                )}
              </div>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                {opp.award || 'Award TBD'} • {opp.deadline || 'TBD'} •{' '}
                {opp.eligibility?.educationLevels?.join(', ') || 'Level not stated'} •{' '}
                {opp.eligibility?.countries?.join(', ') || 'Eligibility not stated'}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <IconButton
                icon={opp.featured ? 'star' : 'star_border'}
                label={opp.featured ? 'Remove from featured' : 'Mark as featured'}
                onClick={() => toggleFeatured(opp)}
              />
              <IconButton icon="edit" label="Edit" onClick={() => openEdit(opp)} />
              <IconButton icon={opp.published === false ? 'visibility' : 'visibility_off'} label="Toggle publish" onClick={() => togglePublished(opp)} />
              <IconButton
                icon="delete"
                label="Delete"
                danger
                onClick={async () => {
                  if (!window.confirm(`Delete "${opp.title}"? This cannot be undone.`)) return
                  const res = await deleteOpportunity(opp.id)
                  if (!res.ok) window.alert(res.error ?? 'Could not delete this opportunity.')
                  onChange()
                }}
              />
            </div>
          </div>
        ))}
        {visibleOpps.length === 0 && (
          <Empty
            text={
              onlyFeatured
                ? 'No featured opportunities yet. Use the star on any opportunity to feature it.'
                : 'No opportunities yet. Add the first one.'
            }
          />
        )}
      </div>
    </div>
  )
}

/* -------------------------------- Sourcing -------------------------------- */

function SourcingAdmin({
  items,
  onChange,
}: {
  items: SourcingItem[]
  onChange: () => void
}) {
  const [urls, setUrls] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async () => {
    if (!urls.trim()) return
    setBusy(true)
    const list = urls.split('\n').map((s) => s.trim()).filter(Boolean)
    await addSourcingUrls(list)
    setUrls('')
    setBusy(false)
    onChange()
  }

  const statusTone: Record<SourcingStatus, string> = {
    pending: 'bg-surface-container-high text-on-surface-variant',
    open: 'bg-secondary-container text-on-secondary-container',
    closed: 'bg-tertiary-container text-on-tertiary-container',
    rejected: 'bg-error-container text-error',
    error: 'bg-error-container text-error',
  }

  return (
    <div className="flex flex-col gap-space-md">
      <SectionHeader icon="travel_explore" title={`Sourcing (${items.length})`} />

      <div className="flex flex-col gap-space-sm rounded-lg border border-line bg-surface-container-lowest p-space-lg">
        <p className="font-body-sm text-body-sm text-on-surface-variant">
          Paste opportunity URLs you find online (one per line). The scraper vets each
          one, adds it if applications are open, or keeps it on its radar and re-checks
          it every run.
        </p>
        <textarea
          value={urls}
          onChange={(e) => setUrls(e.target.value)}
          rows={4}
          placeholder={'https://example.org/scholarship\nhttps://example.org/fellowship'}
          className="w-full resize-none rounded-md border border-line bg-surface-container-low p-3 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
        />
        <button
          type="button"
          onClick={submit}
          disabled={busy || !urls.trim()}
          className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-sm text-label-sm font-bold text-on-primary disabled:opacity-50"
        >
          <span className="material-symbols-outlined text-[18px]">add_link</span>
          {busy ? 'Adding…' : 'Add to sourcing'}
        </button>
      </div>

      <div className="flex flex-col gap-2">
        {items.map((s) => (
          <div key={s.id} className="flex items-start justify-between gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{s.title || s.url}</p>
                <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold capitalize ${statusTone[s.status]}`}>
                  {s.status}
                </span>
              </div>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">{s.url}</p>
              {s.lastChecked && (
                <p className="font-label-xs text-[10px] text-on-surface-variant">
                  last checked {new Date(s.lastChecked).toLocaleString()}
                </p>
              )}
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <IconButton icon="delete" label="Remove" danger onClick={async () => { if (!window.confirm('Remove this URL from the sourcing radar?')) return; await deleteSourcingItem(s.id); onChange() }} />
            </div>
          </div>
        ))}
        {items.length === 0 && <Empty text="No sourced URLs yet. Paste URLs above to start your radar list." />}
      </div>
    </div>
  )
}

/* -------------------------------- Courses -------------------------------- */

const emptyCourse = (): Course => ({
  id: newContentId('course'),
  category: 'foundations',
  modules: 1,
  free: true,
  title: '',
  description: '',
  topics: [],
  stats: [],
  cta: 'View syllabus & modules',
  ctaIcon: 'arrow_forward',
  gradient: 'from-primary-container via-primary to-secondary-fixed',
  icon: 'auto_stories',
  published: true,
  lessons: [],
  resources: [],
})

function CoursesAdmin({ courses, onChange }: { courses: Course[]; onChange: () => void }) {
  const [draft, setDraft] = useState<Course | null>(null)
  const [topics, setTopics] = useState('')
  const [lesson, setLesson] = useState({ moduleTitle: '', title: '', content: '', duration: '', resourceLabel: '', resourceUrl: '' })
  const [resource, setResource] = useState({ label: '', url: '' })
  const [error, setError] = useState('')

  const open = (course?: Course) => {
    const next = course ? { ...course } : emptyCourse()
    setDraft(next)
    setTopics(next.topics.join(', '))
    setLesson({ moduleTitle: '', title: '', content: '', duration: '', resourceLabel: '', resourceUrl: '' })
    setResource({ label: '', url: '' })
  }
  const patch = (p: Partial<Course>) => setDraft((d) => (d ? { ...d, ...p } : d))

  const addLesson = () => {
    if (!draft || !lesson.title.trim() || !lesson.moduleTitle.trim()) return
    const newLesson: CourseLesson = {
      id: newContentId('lesson'),
      moduleTitle: lesson.moduleTitle.trim(),
      title: lesson.title.trim(),
      content: lesson.content.trim() || 'Lesson content coming soon.',
      duration: lesson.duration.trim() || undefined,
      resourceLabel: lesson.resourceLabel.trim() || undefined,
      resourceUrl: lesson.resourceUrl.trim() || undefined,
    }
    const lessons = [...(draft.lessons ?? []), newLesson]
    patch({
      lessons,
      modules: new Set(lessons.map((l) => l.moduleTitle)).size,
    })
    setLesson({ moduleTitle: '', title: '', content: '', duration: '', resourceLabel: '', resourceUrl: '' })
  }

  const addResource = () => {
    if (!draft || !resource.label.trim()) return
    const resources: CourseResource[] = [...(draft.resources ?? []), { label: resource.label.trim(), url: resource.url.trim() }]
    patch({ resources })
    setResource({ label: '', url: '' })
  }

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft || !draft.title.trim()) return
    setError('')
    const res = await saveCourse({
      ...draft,
      title: draft.title.trim(),
      topics: splitList(topics),
      modules: Math.max(1, new Set((draft.lessons ?? []).map((l) => l.moduleTitle)).size),
      stats: [{ icon: 'videocam', label: `${draft.lessons?.length ?? 0} lessons` }],
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save this course.')
      return
    }
    setDraft(null)
    onChange()
  }

  return (
    <div className="flex flex-col gap-space-md">
      <div className="flex items-center justify-between">
        <SectionHeader icon="auto_stories" title={`Courses (${courses.length})`} />
        <button type="button" onClick={() => open()} className="flex h-9 items-center gap-1.5 rounded-lg bg-primary-container px-3 font-label-sm text-label-sm font-bold text-on-primary">
          <span className="material-symbols-outlined text-[18px]">add</span>
          Add
        </button>
      </div>

      {draft && (
        <form onSubmit={save} className="flex flex-col gap-space-md rounded-lg border border-line bg-surface-container-lowest p-space-lg">
          <div className="flex items-center justify-between">
            <h3 className="font-label-md text-label-md font-bold text-primary">
              {courses.some((c) => c.id === draft.id) ? 'Edit course' : 'New course'}
            </h3>
            <button type="button" onClick={() => setDraft(null)} aria-label="Close" className="text-on-surface-variant">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
          <AdminField label="Title" value={draft.title} onChange={(v) => patch({ title: v })} required />
          <AdminField label="Description" value={draft.description} onChange={(v) => patch({ description: v })} textarea />
          <div className="grid grid-cols-2 gap-2">
            <SelectField
              label="Category"
              value={draft.category}
              onChange={(v) => patch({ category: v as Course['category'] })}
              options={[
                { value: 'foundations', label: 'Foundations' },
                { value: 'essay', label: 'Essay Lab' },
                { value: 'research', label: 'Research' },
                { value: 'financial', label: 'Admissions Systems' },
                { value: 'progress', label: 'Progress' },
              ]}
            />
            <AdminField label="Topics (comma)" value={topics} onChange={setTopics} />
          </div>
          <Toggle label="Published to students" checked={draft.published !== false} onChange={(v) => patch({ published: v })} size="sm" />

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <p className="mb-2 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
              Modules & lessons ({draft.lessons?.length ?? 0})
            </p>
            <div className="flex flex-col gap-1">
              {(draft.lessons ?? []).map((l) => (
                <div key={l.id} className="flex items-center justify-between gap-2 rounded-lg bg-surface-container-lowest px-2.5 py-1.5">
                  <div className="min-w-0">
                    <p className="truncate font-label-xs text-label-xs font-semibold text-on-surface">{l.moduleTitle} — {l.title}</p>
                    <p className="truncate font-label-xs text-[10px] text-on-surface-variant">{l.duration ?? 'Self-paced'}</p>
                  </div>
                  <button type="button" onClick={() => {
                    const lessons = (draft.lessons ?? []).filter((x) => x.id !== l.id)
                    patch({ lessons, modules: Math.max(1, new Set(lessons.map((x) => x.moduleTitle)).size) })
                  }} className="text-error" aria-label="Remove lesson">
                    <span className="material-symbols-outlined text-[16px]">delete</span>
                  </button>
                </div>
              ))}
            </div>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <AdminField label="Module title" value={lesson.moduleTitle} onChange={(v) => setLesson({ ...lesson, moduleTitle: v })} placeholder="Module 1: Foundations" />
              <AdminField label="Lesson title" value={lesson.title} onChange={(v) => setLesson({ ...lesson, title: v })} />
              <AdminField label="Duration" value={lesson.duration} onChange={(v) => setLesson({ ...lesson, duration: v })} placeholder="12 min" />
              <AdminField label="Resource label" value={lesson.resourceLabel} onChange={(v) => setLesson({ ...lesson, resourceLabel: v })} placeholder="Worksheet PDF" />
            </div>
            <AdminField label="Lesson content" value={lesson.content} onChange={(v) => setLesson({ ...lesson, content: v })} textarea />
            <AdminField label="Resource URL" value={lesson.resourceUrl} onChange={(v) => setLesson({ ...lesson, resourceUrl: v })} placeholder="https://..." />
            <button type="button" onClick={addLesson} className="mt-2 flex h-9 items-center justify-center gap-1 rounded-lg bg-secondary-container font-label-xs text-label-xs font-bold text-on-secondary-container">
              <span className="material-symbols-outlined text-[16px]">add</span>
              Add lesson
            </button>
          </div>

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <p className="mb-2 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
              Downloadable resources
            </p>
            {(draft.resources ?? []).map((r) => (
              <div key={r.label} className="mb-1 flex items-center justify-between gap-2 rounded-lg bg-surface-container-lowest px-2.5 py-1.5">
                <span className="truncate font-label-xs text-label-xs text-on-surface">{r.label}</span>
                <button type="button" onClick={() => patch({ resources: (draft.resources ?? []).filter((x) => x.label !== r.label) })} className="text-error" aria-label="Remove resource">
                  <span className="material-symbols-outlined text-[16px]">delete</span>
                </button>
              </div>
            ))}
            <div className="grid grid-cols-2 gap-2">
              <AdminField label="Resource label" value={resource.label} onChange={(v) => setResource({ ...resource, label: v })} />
              <AdminField label="URL" value={resource.url} onChange={(v) => setResource({ ...resource, url: v })} placeholder="https://..." />
            </div>
            <button type="button" onClick={addResource} className="mt-2 flex h-9 items-center justify-center gap-1 rounded-lg bg-surface-container-lowest font-label-xs text-label-xs font-bold text-primary">
              <span className="material-symbols-outlined text-[16px]">add</span>
              Add resource
            </button>
          </div>

          {error && (
            <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
              {error}
            </p>
          )}
          <button type="submit" className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-md text-label-md font-bold text-on-primary">
            <span className="material-symbols-outlined text-[18px]">publish</span>
            Save course
          </button>
        </form>
      )}

      <div className="flex flex-col gap-2">
        {courses.map((c) => (
          <div key={c.id} className="flex items-start justify-between gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{c.title}</p>
                <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
                  c.published === false ? 'bg-surface-container-high text-on-surface-variant' : 'bg-secondary-container text-on-secondary-container'
                }`}>
                  {c.published === false ? 'Draft' : 'Published'}
                </span>
              </div>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                {c.modules} modules • {c.lessons?.length ?? 0} lessons
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <IconButton icon="edit" label="Edit" onClick={() => open(c)} />
              <IconButton icon={c.published === false ? 'visibility' : 'visibility_off'} label="Toggle publish" onClick={async () => { const res = await saveCourse({ ...c, published: c.published === false }); if (!res.ok) window.alert(res.error ?? 'Could not update course.'); onChange() }} />
              <IconButton icon="delete" label="Delete" danger onClick={async () => { if (!window.confirm(`Delete course "${c.title}"?`)) return; const res = await deleteCourse(c.id); if (!res.ok) window.alert(res.error ?? 'Could not delete course.'); onChange() }} />
            </div>
          </div>
        ))}
        {courses.length === 0 && <Empty text="No courses yet." />}
      </div>
    </div>
  )
}

/* -------------------------------- Sprints -------------------------------- */

function inferMilestoneKind(title: string): string {
  if (/eligib/i.test(title)) return 'check'
  if (/essay|statement|draft/i.test(title)) return 'deliverable'
  if (/submit|document/i.test(title)) return 'submission'
  if (/outcome/i.test(title)) return 'outcome'
  return 'check'
}

function SprintsAdmin({
  sprints,
  mentors,
  users,
  opps,
  onChange,
}: {
  sprints: ReturnType<typeof getSprints>
  mentors: AuthUser[]
  users: AuthUser[]
  opps: Opportunity[]
  onChange: () => void
}) {
  const [draft, setDraft] = useState<Sprint | null>(null)
  const [objectives, setObjectives] = useState('')
  const [milestones, setMilestones] = useState<SprintMilestone[]>([])
  const [masterClasses, setMasterClasses] = useState<SprintMasterClass[]>([])
  const [oppSearch, setOppSearch] = useState('')
  const [expanded, setExpanded] = useState<string | null>(null)
  const [roster, setRoster] = useState<SprintEnrollment[]>([])
  const [error, setError] = useState('')

  const open = (sprint?: Sprint) => {
    setError('')
    setOppSearch('')
    const next: Sprint = sprint
      ? {
          ...sprint,
          imageUrl: sprint.imageUrl ?? '',
          masterClasses: sprint.masterClasses ?? [],
          milestones: sprint.milestones ?? [],
        }
      : {
          id: newContentId('sprint'),
          badge: 'Free Cohort',
          badgeTone: 'secondary',
          title: '',
          meta: '',
          description: '',
          // Kept internally for legacy rows; the admin form no longer exposes it.
          icon: 'school',
          spots: 'Open enrollment',
          spotsTone: 'secondary',
          cta: 'Apply to sprint',
          objectives: [],
          capacity: 30,
          milestones: defaultMilestones(),
          masterClasses: [],
          imageUrl: '',
          mentorIds: [],
          mentorNames: [],
          liveSessionIds: [],
          opportunityIds: [],
          published: true,
        }
    setDraft(next)
    setObjectives((next.objectives ?? []).join('\n'))
    setMilestones(
      (next.milestones ?? []).map((m, index) => ({
        ...m,
        id: m.id || newContentId('ms'),
        title: m.title ?? '',
        date: m.date ?? '',
        description: m.description ?? '',
        kind: m.kind ?? inferMilestoneKind(m.title ?? `Milestone ${index + 1}`),
      })),
    )
    setMasterClasses(
      (next.masterClasses ?? []).map((mc) => ({
        ...mc,
        id: mc.id || newContentId('mc'),
        title: mc.title ?? '',
        date: mc.date ?? '',
        speaker: mc.speaker ?? '',
        imageUrl: mc.imageUrl ?? '',
        joinLink: mc.joinLink ?? '',
      })),
    )
  }
  const patch = (p: Partial<Sprint>) => setDraft((d) => (d ? { ...d, ...p } : d))

  const addMilestone = () => {
    setMilestones((prev) => [
      ...prev,
      { id: newContentId('ms'), title: '', date: '', description: '', kind: 'check' },
    ])
  }
  const updateMilestone = (id: string, p: Partial<SprintMilestone>) => {
    setMilestones((prev) => prev.map((m) => (m.id === id ? { ...m, ...p } : m)))
  }
  const removeMilestone = (id: string) => {
    setMilestones((prev) => prev.filter((m) => m.id !== id))
  }
  const moveMilestone = (id: string, direction: -1 | 1) => {
    setMilestones((prev) => {
      const index = prev.findIndex((m) => m.id === id)
      const target = index + direction
      if (index < 0 || target < 0 || target >= prev.length) return prev
      const next = [...prev]
      ;[next[index], next[target]] = [next[target], next[index]]
      return next
    })
  }

  const addMasterClass = () => {
    setMasterClasses((prev) => [
      ...prev,
      { id: newContentId('mc'), title: '', date: '', speaker: '', imageUrl: '', joinLink: '' },
    ])
  }
  const updateMasterClass = (id: string, p: Partial<SprintMasterClass>) => {
    setMasterClasses((prev) => prev.map((mc) => (mc.id === id ? { ...mc, ...p } : mc)))
  }
  const removeMasterClass = (id: string) => {
    setMasterClasses((prev) => prev.filter((mc) => mc.id !== id))
  }

  const toggleOpportunity = (id: string) => {
    if (!draft) return
    const ids = draft.opportunityIds ?? []
    patch({
      opportunityIds: ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id],
    })
  }

  const expandSprint = async (sprintId: string) => {
    if (expanded === sprintId) {
      setExpanded(null)
      setRoster([])
      return
    }
    setExpanded(sprintId)
    setRoster(await getSprintRoster(sprintId))
  }

  const toggleMentor = (id: string) => {
    if (!draft) return
    const ids = draft.mentorIds ?? []
    const nextIds = ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id]
    patch({
      mentorIds: nextIds,
      mentorNames: mentors.filter((m) => nextIds.includes(m.id)).map((m) => m.name),
    })
  }
  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft || !draft.title.trim()) return
    setError('')

    const sprintImage = draft.imageUrl?.trim() ?? ''
    if (sprintImage && !safeImageSrc(sprintImage)) {
      setError('Add the sprint picture by uploading an image or using a valid http(s) image URL.')
      return
    }

    const ms: SprintMilestone[] = milestones
      .filter(
        (m) =>
          m.title.trim() ||
          m.date.trim() ||
          (m.description ?? '').trim(),
      )
      .map((m) => {
        const title = m.title.trim() || 'Untitled milestone'
        return {
          id: m.id || newContentId('ms'),
          title,
          date: m.date.trim(),
          description: (m.description ?? '').trim(),
          kind: inferMilestoneKind(title),
        }
      })

    const classesToSave = masterClasses.filter(
      (mc) =>
        mc.title.trim() ||
        mc.date.trim() ||
        (mc.speaker ?? '').trim() ||
        (mc.imageUrl ?? '').trim() ||
        mc.joinLink.trim(),
    )
    const cleanedClasses: SprintMasterClass[] = []
    for (let i = 0; i < classesToSave.length; i += 1) {
      const mc = classesToSave[i]
      const title = mc.title.trim()
      const date = mc.date.trim()
      const image = (mc.imageUrl ?? '').trim()
      if (!title) {
        setError(`Master class ${i + 1} needs a name.`)
        return
      }
      if (!date) {
        setError(`Master class ${i + 1} needs a date.`)
        return
      }
      const joinLink = safeExternalUrl(mc.joinLink)
      if (!joinLink) {
        setError(`Master class ${i + 1} needs a valid http(s) join link (Zoom, Google Meet, etc.).`)
        return
      }
      if (image && !safeImageSrc(image)) {
        setError(`Master class ${i + 1} picture must be an uploaded image or a valid http(s) image URL.`)
        return
      }
      cleanedClasses.push({
        id: mc.id || newContentId('mc'),
        title,
        date,
        speaker: (mc.speaker ?? '').trim(),
        imageUrl: image || undefined,
        joinLink,
      })
    }

    const enrolled = sprints.find((s) => s.id === draft.id)?.enrolledCount ?? 0
    const capacity = draft.capacity ?? 50
    const res = await saveSprint({
      ...draft,
      title: draft.title.trim(),
      imageUrl: sprintImage || undefined,
      objectives: splitLines(objectives),
      milestones: ms,
      masterClasses: cleanedClasses,
      opportunityIds: draft.opportunityIds ?? [],
      spots: `${Math.max(0, capacity - enrolled)} spots remaining`,
      spotsTone: capacity - enrolled === 0 ? 'tertiary' : 'secondary',
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save this sprint.')
      return
    }
    setDraft(null)
    onChange()
  }

  const decide = async (userId: string, sprintId: string, status: 'accepted' | 'declined') => {
    setError('')
    const res = await decideSprintApplication({ userId, sprintId, status })
    if (!res.ok) {
      setError(res.error ?? 'Could not update this application.')
      return
    }
    setRoster(await getSprintRoster(sprintId))
    onChange()
  }

  const oppQuery = oppSearch.trim().toLowerCase()
  const selectedOppIds = new Set(draft?.opportunityIds ?? [])
  const filteredOpps = opps.filter((o) => {
    if (!oppQuery) return true
    return [o.title, o.category, o.award, o.summary, ...(o.tags ?? [])]
      .filter(Boolean)
      .join(' ')
      .toLowerCase()
      .includes(oppQuery)
  })

  return (
    <div className="flex flex-col gap-space-md">
      <div className="flex items-center justify-between">
        <SectionHeader icon="school" title={`Sprints (${sprints.length})`} />
        <button type="button" onClick={() => open()} className="flex h-9 items-center gap-1.5 rounded-lg bg-primary-container px-3 font-label-sm text-label-sm font-bold text-on-primary">
          <span className="material-symbols-outlined text-[18px]">add</span>
          Add
        </button>
      </div>

      {draft && (
        <form onSubmit={save} className="flex flex-col gap-space-md rounded-lg border border-line bg-surface-container-lowest p-space-lg">
          <div className="flex items-center justify-between">
            <h3 className="font-label-md text-label-md font-bold text-primary">
              {sprints.some((s) => s.id === draft.id) ? 'Edit sprint' : 'New sprint'}
            </h3>
            <button type="button" onClick={() => setDraft(null)} aria-label="Close" className="text-on-surface-variant">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
          <AdminField label="Title" value={draft.title} onChange={(v) => patch({ title: v })} required />
          <AdminField label="Description" value={draft.description} onChange={(v) => patch({ description: v })} textarea />
          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <ImageField
              label="Sprint picture"
              value={draft.imageUrl ?? ''}
              onChange={(v) => patch({ imageUrl: v })}
              help="Shown on the sprint card and inside the student workspace."
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <AdminField label="Dates / duration" value={draft.meta} onChange={(v) => patch({ meta: v })} placeholder="5 days • Oct 1–Oct 5" />
            <AdminField label="Capacity" value={String(draft.capacity ?? 50)} onChange={(v) => patch({ capacity: Number(v) || 0 })} type="number" />
            <AdminField label="Badge" value={draft.badge} onChange={(v) => patch({ badge: v })} />
            <AdminField label="Start date" value={draft.startDate ?? ''} onChange={(v) => patch({ startDate: v })} type="date" />
            <AdminField label="End date" value={draft.endDate ?? ''} onChange={(v) => patch({ endDate: v })} type="date" />
          </div>
          <AdminField label="Objectives (one per line)" value={objectives} onChange={setObjectives} textarea />

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                  Milestones ({milestones.length})
                </p>
                <p className="mt-0.5 font-label-xs text-label-xs text-on-surface-variant">
                  Students work through these in order inside the sprint workspace.
                </p>
              </div>
              <button
                type="button"
                onClick={addMilestone}
                className="flex h-7 items-center gap-1 rounded-lg bg-primary-container px-2 font-label-xs text-label-xs font-bold text-on-primary"
              >
                <span className="material-symbols-outlined text-[15px]">add</span>
                Add milestone
              </button>
            </div>
            {milestones.length === 0 && (
              <p className="mt-2 font-label-xs text-label-xs text-on-surface-variant">
                No milestones yet. Add the first step students should complete.
              </p>
            )}
            <div className="mt-2 flex flex-col gap-2">
              {milestones.map((m, index) => (
                <div key={m.id} className="flex flex-col gap-2 rounded-md border border-line bg-surface-container-lowest p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                      Milestone {index + 1}
                    </span>
                    <div className="flex items-center gap-0.5">
                      {index > 0 && (
                        <IconButton icon="arrow_upward" label="Move milestone up" onClick={() => moveMilestone(m.id, -1)} />
                      )}
                      {index < milestones.length - 1 && (
                        <IconButton icon="arrow_downward" label="Move milestone down" onClick={() => moveMilestone(m.id, 1)} />
                      )}
                      <IconButton icon="delete" label="Remove milestone" danger onClick={() => removeMilestone(m.id)} />
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-[minmax(0,1.5fr)_minmax(0,0.8fr)]">
                    <AdminField
                      label="Title"
                      value={m.title}
                      onChange={(v) => updateMilestone(m.id, { title: v })}
                      placeholder="e.g. Eligibility check"
                    />
                    <AdminField
                      label="Target date / day"
                      value={m.date}
                      onChange={(v) => updateMilestone(m.id, { date: v })}
                      placeholder="e.g. Day 3 or 2026-12-30"
                    />
                  </div>
                  <AdminField
                    label="Description (optional)"
                    value={m.description ?? ''}
                    onChange={(v) => updateMilestone(m.id, { description: v })}
                    placeholder="What should the student do for this step?"
                  />
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
              Opportunities in this sprint ({selectedOppIds.size} selected)
            </p>
            <div className="mt-2 flex items-center gap-2 rounded-md border border-line bg-white px-2.5">
              <span className="material-symbols-outlined text-[17px] text-on-surface-variant" aria-hidden="true">search</span>
              <input
                type="search"
                value={oppSearch}
                onChange={(e) => setOppSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') e.preventDefault()
                }}
                placeholder="Quick search opportunities by title, award, category or tag"
                aria-label="Search opportunities to add to this sprint"
                className="h-9 min-w-0 flex-1 bg-transparent font-body-sm text-body-sm text-on-surface outline-none placeholder:text-on-surface-variant"
              />
              {oppSearch && (
                <button
                  type="button"
                  onClick={() => setOppSearch('')}
                  aria-label="Clear opportunity search"
                  className="text-on-surface-variant hover:text-on-surface"
                >
                  <span className="material-symbols-outlined text-[17px]">close</span>
                </button>
              )}
            </div>
            <p className="mb-2 mt-1 font-label-xs text-label-xs text-on-surface-variant">
              {oppQuery ? `${filteredOpps.length} of ${opps.length} shown` : `${opps.length} available`}
            </p>
            {opps.length === 0 && <p className="font-label-xs text-label-xs text-on-surface-variant">No opportunities yet. Add one in the Opportunities tab first.</p>}
            {opps.length > 0 && filteredOpps.length === 0 && (
              <p className="font-label-xs text-label-xs text-on-surface-variant">
                No opportunities match “{oppSearch.trim()}”.
              </p>
            )}
            <div className="flex max-h-56 flex-col gap-1 overflow-y-auto">
              {filteredOpps.map((o) => (
                <Toggle
                  key={o.id}
                  label={`${o.title}${o.published === false ? ' (draft)' : ''}`}
                  checked={selectedOppIds.has(o.id)}
                  onChange={() => toggleOpportunity(o.id)}
                  size="sm"
                />
              ))}
            </div>
          </div>

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <p className="mb-2 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">Assign mentors</p>
            {mentors.length === 0 && <p className="font-label-xs text-label-xs text-on-surface-variant">No mentors yet. Promote a user in the Mentors tab.</p>}
            <div className="flex flex-col gap-1">
              {mentors.map((m) => (
                <Toggle key={m.id} label={m.name} checked={(draft.mentorIds ?? []).includes(m.id)} onChange={() => toggleMentor(m.id)} size="sm" />
              ))}
            </div>
          </div>

          <div className="rounded-md border border-line bg-surface-container-low p-space-md">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                  Sprint master classes ({masterClasses.length})
                </p>
                <p className="mt-0.5 font-label-xs text-label-xs text-on-surface-variant">
                  Live sessions only for this sprint — these are not listed under general Live Sessions.
                </p>
              </div>
              <button
                type="button"
                onClick={addMasterClass}
                className="flex h-7 items-center gap-1 rounded-lg bg-primary-container px-2 font-label-xs text-label-xs font-bold text-on-primary"
              >
                <span className="material-symbols-outlined text-[15px]">add</span>
                Add master class
              </button>
            </div>
            {masterClasses.length === 0 && (
              <p className="mt-2 font-label-xs text-label-xs text-on-surface-variant">
                No master classes yet. Add a live class with a name, date, speaker, picture and join link.
              </p>
            )}
            <div className="mt-2 flex flex-col gap-2">
              {masterClasses.map((mc, index) => (
                <div key={mc.id} className="flex flex-col gap-2 rounded-md border border-line bg-surface-container-lowest p-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                      Master class {index + 1}
                    </span>
                    <IconButton icon="delete" label="Remove master class" danger onClick={() => removeMasterClass(mc.id)} />
                  </div>
                  <AdminField
                    label="Name"
                    value={mc.title}
                    onChange={(v) => updateMasterClass(mc.id, { title: v })}
                    placeholder="e.g. Writing a winning motivation statement"
                  />
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                    <AdminField
                      label="Date"
                      value={mc.date}
                      onChange={(v) => updateMasterClass(mc.id, { date: v })}
                      type="date"
                    />
                    <AdminField
                      label="Speaker name (optional)"
                      value={mc.speaker ?? ''}
                      onChange={(v) => updateMasterClass(mc.id, { speaker: v })}
                      placeholder="e.g. Dr. Amina Bello"
                    />
                  </div>
                  <AdminField
                    label="Link to join"
                    value={mc.joinLink}
                    onChange={(v) => updateMasterClass(mc.id, { joinLink: v })}
                    placeholder="https://zoom.us/... or https://meet.google.com/..."
                  />
                  <ImageField
                    label="Picture"
                    value={mc.imageUrl ?? ''}
                    onChange={(v) => updateMasterClass(mc.id, { imageUrl: v })}
                    help="Shown on the master class card in the sprint workspace."
                  />
                </div>
              ))}
            </div>
          </div>

          {error && (
            <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
              {error}
            </p>
          )}
          <button type="submit" className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-md text-label-md font-bold text-on-primary">
            <span className="material-symbols-outlined text-[18px]">publish</span>
            Save sprint
          </button>
        </form>
      )}

      {error && !draft && (
        <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
          {error}
        </p>
      )}

      <div className="flex flex-col gap-2">
        {sprints.map((s) => {
          const thumb = safeImageSrc(s.imageUrl)
          return (
            <div key={s.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
              <div className="flex items-start justify-between gap-2">
                {thumb && (
                  <img
                    src={thumb}
                    alt=""
                    className="h-16 w-24 shrink-0 rounded-md border border-line bg-surface-container-low object-cover"
                  />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <p className="truncate font-label-md text-label-md font-bold text-on-surface">{s.title}</p>
                    <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
                      s.published === false ? 'bg-surface-container-high text-on-surface-variant' : 'bg-secondary-container text-on-secondary-container'
                    }`}>
                      {s.published === false ? 'Draft' : 'Published'}
                    </span>
                  </div>
                  <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                    {s.meta} • {s.enrolledCount}/{s.capacity} enrolled
                    {s.masterClasses && s.masterClasses.length > 0 ? ` • ${s.masterClasses.length} master ${s.masterClasses.length === 1 ? 'class' : 'classes'}` : ''}
                  </p>
                </div>
                <div className="flex shrink-0 items-center gap-1">
                  <Link
                    to={`/sprints/${s.id}`}
                    className="flex h-8 items-center gap-1 rounded-lg px-2 font-label-xs text-label-xs font-semibold text-primary hover:bg-surface-container"
                    title="Open workspace preview"
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">open_in_new</span>
                    Workspace
                  </Link>
                  <IconButton icon="edit" label="Edit" onClick={() => open(s)} />
                  <IconButton icon={s.published === false ? 'visibility' : 'visibility_off'} label="Toggle publish" onClick={async () => { const res = await saveSprint({ ...s, published: s.published === false }); if (!res.ok) window.alert(res.error ?? 'Could not update sprint.'); onChange() }} />
                  <IconButton icon="delete" label="Delete" danger onClick={async () => { if (!window.confirm(`Delete sprint "${s.title}"? Applications and progress will be lost.`)) return; const res = await deleteSprint(s.id); if (!res.ok) window.alert(res.error ?? 'Could not delete sprint.'); onChange() }} />
                </div>
              </div>
              <button
                type="button"
                onClick={() => expandSprint(s.id)}
                className="flex w-max items-center gap-1 font-label-xs text-label-xs font-semibold text-on-surface"
              >
                <span className="material-symbols-outlined text-[15px]">group</span>
                {expanded === s.id ? 'Hide applications & participants' : 'Applications & participants'}
              </button>
              {expanded === s.id && (
                <div className="flex flex-col gap-3 rounded-lg bg-surface-container-low p-2.5">
                  {(() => {
                    const applied = roster.filter((r) => r.status === 'applied')
                    const accepted = roster.filter((r) => r.status === 'accepted')
                    return (
                      <>
                        <div>
                          <p className="mb-1 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                            Applications ({applied.length})
                          </p>
                          {applied.length === 0 ? (
                            <p className="font-label-xs text-label-xs text-on-surface-variant">No pending applications.</p>
                          ) : (
                            <div className="flex flex-col gap-2">
                              {applied.map((app) => {
                                const student = users.find((u) => u.id === app.userId)
                                const opp = opps.find((o) => o.id === app.opportunityId)
                                return (
                                  <div key={app.userId} className="flex flex-col gap-1 rounded-md border border-line bg-surface-container-lowest p-2.5">
                                    <p className="font-label-sm text-label-sm font-bold text-on-surface">
                                      {student?.name ?? app.userId.slice(0, 8)}
                                      {student?.email ? ` · ${student.email}` : ''}
                                    </p>
                                    <p className="font-label-xs text-label-xs text-on-surface-variant">
                                      Target: {opp?.title || app.opportunityId || 'Not specified'}
                                    </p>
                                    {app.statement && (
                                      <p className="font-body-sm text-body-sm text-on-surface-variant">“{app.statement}”</p>
                                    )}
                                    <div className="mt-1 flex gap-2">
                                      <button
                                        type="button"
                                        onClick={() => decide(app.userId, s.id, 'accepted')}
                                        className="flex h-7 items-center rounded-md bg-primary-container px-2.5 font-label-xs text-label-xs font-bold text-on-primary hover:opacity-95"
                                      >
                                        Accept
                                      </button>
                                      <button
                                        type="button"
                                        onClick={() => decide(app.userId, s.id, 'declined')}
                                        className="flex h-7 items-center rounded-md border border-line px-2.5 font-label-xs text-label-xs font-semibold text-on-surface-variant hover:border-outline-variant hover:text-on-surface"
                                      >
                                        Decline
                                      </button>
                                    </div>
                                  </div>
                                )
                              })}
                            </div>
                          )}
                        </div>
                        <div>
                          <p className="mb-1 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                            Accepted ({accepted.length})
                          </p>
                          {accepted.length === 0 ? (
                            <p className="font-label-xs text-label-xs text-on-surface-variant">No accepted students yet.</p>
                          ) : (
                            <div className="flex flex-col gap-1">
                              {accepted.map((app) => {
                                const student = users.find((u) => u.id === app.userId)
                                const opp = opps.find((o) => o.id === app.opportunityId)
                                return (
                                  <p key={app.userId} className="font-label-xs text-label-xs text-on-surface-variant">
                                    {student?.name ?? 'Student'} ({app.userId.slice(0, 8)})
                                    {opp ? ` — ${opp.title}` : ''}
                                    {app.outcome ? ` · Outcome: ${OUTCOME_LABELS[app.outcome] ?? app.outcome}` : ' · In progress'}
                                  </p>
                                )
                              })}
                            </div>
                          )}
                        </div>
                      </>
                    )
                  })()}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

/* ----------------------------- Live sessions ----------------------------- */

function SessionsAdmin({
  sessions,
  opps,
  onChange,
}: {
  sessions: LiveSession[]
  opps: Opportunity[]
  onChange: () => void
}) {
  const blank: LiveSession = {
    id: newContentId('session'),
    title: '',
    host: '',
    hostDetail: 'Mentor',
    timeBadge: '',
    timeTone: 'neutral',
    attendees: 0,
    description: '',
    date: '',
    time: '',
    meetingLink: '',
    relatedOpportunityId: '',
    audience: 'all',
    published: true,
  }
  const [draft, setDraft] = useState<LiveSession | null>(null)
  const patch = (p: Partial<LiveSession>) => setDraft((d) => (d ? { ...d, ...p } : d))

  const save = (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft || !draft.title.trim()) return
    saveInfoSession({
      ...draft,
      title: draft.title.trim(),
      host: draft.host.trim() || 'Eureka Mentor',
      timeBadge: draft.timeBadge.trim() || [draft.date, draft.time].filter(Boolean).join(' • ') || 'TBD',
    })
    setDraft(null)
    onChange()
  }

  return (
    <div className="flex flex-col gap-space-md">
      <div className="flex items-center justify-between">
        <SectionHeader icon="sensors" title={`Live sessions (${sessions.length})`} />
        <button type="button" onClick={() => setDraft({ ...blank })} className="flex h-9 items-center gap-1.5 rounded-lg bg-primary-container px-3 font-label-sm text-label-sm font-bold text-on-primary">
          <span className="material-symbols-outlined text-[18px]">add</span>
          Add
        </button>
      </div>

      {draft && (
        <form onSubmit={save} className="flex flex-col gap-space-md rounded-lg border border-line bg-surface-container-lowest p-space-lg">
          <div className="flex items-center justify-between">
            <h3 className="font-label-md text-label-md font-bold text-primary">
              {sessions.some((s) => s.id === draft.id) ? 'Edit live session' : 'New live session'}
            </h3>
            <button type="button" onClick={() => setDraft(null)} aria-label="Close" className="text-on-surface-variant">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
          <AdminField label="Title" value={draft.title} onChange={(v) => patch({ title: v })} required />
          <AdminField label="Description" value={draft.description ?? ''} onChange={(v) => patch({ description: v })} textarea />
          <div className="grid grid-cols-2 gap-2">
            <AdminField label="Date" value={draft.date ?? ''} onChange={(v) => patch({ date: v })} type="date" />
            <AdminField label="Time" value={draft.time ?? ''} onChange={(v) => patch({ time: v })} type="time" />
            <AdminField label="Host / facilitator" value={draft.host} onChange={(v) => patch({ host: v })} />
            <AdminField label="Host detail" value={draft.hostDetail} onChange={(v) => patch({ hostDetail: v })} placeholder="Stanford '27" />
            <AdminField label="Time badge" value={draft.timeBadge} onChange={(v) => patch({ timeBadge: v })} placeholder="Today • 6:30 PM EST" />
            <AdminField label="Attendees" value={String(draft.attendees)} onChange={(v) => patch({ attendees: Number(v) || 0 })} type="number" />
          </div>
          <AdminField label="Meeting link" value={draft.meetingLink ?? ''} onChange={(v) => patch({ meetingLink: v })} placeholder="https://zoom.us/..." />
          <SelectField
            label="Related opportunity"
            value={draft.relatedOpportunityId ?? ''}
            onChange={(v) => patch({ relatedOpportunityId: v })}
            options={[{ value: '', label: 'None' }, ...opps.map((o) => ({ value: o.id, label: o.title }))]}
          />
          <SelectField
            label="Target audience"
            value={draft.audience ?? 'all'}
            onChange={(v) => patch({ audience: v as LiveSession['audience'] })}
            options={[
              { value: 'all', label: 'Everyone' },
              { value: 'students', label: 'Students' },
              { value: 'mentors', label: 'Mentors' },
            ]}
          />
          <SelectField
            label="Badge tone"
            value={draft.timeTone}
            onChange={(v) => patch({ timeTone: v as LiveSession['timeTone'] })}
            options={[
              { value: 'error', label: 'Live / today (red)' },
              { value: 'neutral', label: 'Upcoming (neutral)' },
              { value: 'secondary', label: 'Featured (green)' },
            ]}
          />
          <Toggle label="Published to dashboards" checked={draft.published !== false} onChange={(v) => patch({ published: v })} size="sm" />
          <button type="submit" className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-md text-label-md font-bold text-on-primary">
            <span className="material-symbols-outlined text-[18px]">publish</span>
            Save session
          </button>
        </form>
      )}

      <div className="flex flex-col gap-2">
        {sessions.map((s) => (
          <div key={s.id} className="flex items-start justify-between gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{s.title}</p>
                <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
                  s.published === false ? 'bg-surface-container-high text-on-surface-variant' : 'bg-secondary-container text-on-secondary-container'
                }`}>
                  {s.published === false ? 'Draft' : 'Published'}
                </span>
              </div>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                {s.host} • {s.timeBadge} • {s.audience ?? 'all'}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <IconButton icon="edit" label="Edit" onClick={() => setDraft({ ...s })} />
              <IconButton icon={s.published === false ? 'visibility' : 'visibility_off'} label="Toggle publish" onClick={() => { saveInfoSession({ ...s, published: s.published === false }); onChange() }} />
              <IconButton icon="delete" label="Delete" danger onClick={() => { if (!window.confirm(`Delete session "${s.title}"?`)) return; deleteInfoSession(s.id); onChange() }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

/* -------------------------------- Mentors -------------------------------- */

function MentorsAdmin({
  mentors,
  students,
  sprints,
  services,
  onChange,
}: {
  mentors: AuthUser[]
  students: AuthUser[]
  sprints: ReturnType<typeof getSprints>
  services: Service[]
  onChange: () => void
}) {
  const [selectedStudent, setSelectedStudent] = useState('')
  const [tracks, setTracks] = useState<Record<string, string[]>>({})

  useEffect(() => {
    const map: Record<string, string[]> = {}
    for (const m of mentors) map[m.id] = getMentorTracks(m.id)
    setTracks(map)
  }, [mentors])

  const promote = async () => {
    if (!selectedStudent) return
    await updateUserRole(selectedStudent, 'mentor' as UserRole)
    setSelectedStudent('')
    onChange()
  }

  const toggleTrack = (mentorId: string, track: string) => {
    const current = tracks[mentorId] ?? []
    const next = current.includes(track) ? current.filter((t) => t !== track) : [...current, track]
    setTracks((prev) => ({ ...prev, [mentorId]: next }))
    setMentorTracks(mentorId, next)
  }

  return (
    <div className="flex flex-col gap-space-md">
      <SectionHeader icon="supervisor_account" title={`Mentors (${mentors.length})`} />

      <div className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
        <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
          Promote an existing user to mentor
        </p>
        <SelectField
          label="Student account"
          value={selectedStudent}
          onChange={setSelectedStudent}
          options={[{ value: '', label: 'Select a student…' }, ...students.map((s) => ({ value: s.id, label: `${s.name} (${s.email})` }))]}
        />
        <button type="button" onClick={promote} disabled={!selectedStudent} className="flex h-10 items-center justify-center gap-1.5 rounded-lg bg-primary-container font-label-sm text-label-sm font-bold text-on-primary disabled:opacity-50">
          <span className="material-symbols-outlined text-[17px]">upgrade</span>
          Grant mentor access
        </button>
        <p className="font-label-xs text-label-xs text-on-surface-variant">
          Mentor and admin access codes are managed privately in the database and are never
          printed in the app or repository.
        </p>
      </div>

      {mentors.map((m) => {
        const assignedSprints = sprints.filter((s) => (s.mentorIds ?? []).includes(m.id))
        const assignedServices = services.filter((s) => s.mentorId === m.id)
        return (
          <div key={m.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="flex items-center gap-2">
              <div className="flex h-9 w-9 items-center justify-center rounded-full bg-secondary-container">
                <span className="material-symbols-outlined text-[18px] text-on-secondary-container">school</span>
              </div>
              <div className="min-w-0">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{m.name}</p>
                <p className="truncate font-label-xs text-label-xs text-on-surface-variant">{m.email}</p>
              </div>
            </div>
            <p className="font-label-xs text-label-xs text-on-surface-variant">
              Sprints: {assignedSprints.map((s) => s.title).join(', ') || 'None'} •
              Services: {assignedServices.map((s) => s.title).join(', ') || 'None'}
            </p>
            <div>
              <p className="mb-1 font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
                Specialisation tracks
              </p>
              <div className="flex flex-wrap gap-1.5">
                {MENTOR_TRACKS.map((track) => (
                  <button
                    key={track}
                    type="button"
                    onClick={() => toggleTrack(m.id, track)}
                    className={`rounded-full px-2.5 py-1 font-label-xs text-[10px] font-bold transition-colors ${
                      (tracks[m.id] ?? []).includes(track)
                        ? 'bg-secondary-container text-on-secondary-container'
                        : 'bg-surface-container-low text-on-surface-variant'
                    }`}
                  >
                    {track}
                  </button>
                ))}
              </div>
            </div>
          </div>
        )
      })}
      {mentors.length === 0 && <Empty text="No mentors yet. Promote a student or share the mentor signup code." />}
    </div>
  )
}

/* -------------------------------- Services ------------------------------- */

const emptyService = (): Service => ({
  id: newContentId('svc'),
  category: 'writing',
  badgeTone: 'neutral',
  title: '',
  price: '$0',
  priceUnit: 'per session',
  description: '',
  cta: 'Request service',
  ctaTone: 'primary',
  published: true,
})

function ServicesAdmin({
  services,
  mentors,
  onChange,
}: {
  services: Service[]
  mentors: AuthUser[]
  onChange: () => void
}) {
  const [draft, setDraft] = useState<Service | null>(null)
  const patch = (p: Partial<Service>) => setDraft((d) => (d ? { ...d, ...p } : d))

  const [error, setError] = useState('')

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!draft || !draft.title.trim()) return
    setError('')
    const mentor = mentors.find((m) => m.id === draft.mentorId)
    const res = await saveService({
      ...draft,
      title: draft.title.trim(),
      mentorName: mentor?.name,
    })
    if (!res.ok) {
      setError(res.error ?? 'Could not save this service.')
      return
    }
    setDraft(null)
    onChange()
  }

  return (
    <div className="flex flex-col gap-space-md">
      <div className="flex items-center justify-between">
        <SectionHeader icon="handshake" title={`Services (${services.length})`} />
        <button type="button" onClick={() => setDraft(emptyService())} className="flex h-9 items-center gap-1.5 rounded-lg bg-primary-container px-3 font-label-sm text-label-sm font-bold text-on-primary">
          <span className="material-symbols-outlined text-[18px]">add</span>
          Add
        </button>
      </div>

      {draft && (
        <form onSubmit={save} className="flex flex-col gap-space-md rounded-lg border border-line bg-surface-container-lowest p-space-lg">
          <div className="flex items-center justify-between">
            <h3 className="font-label-md text-label-md font-bold text-primary">
              {services.some((s) => s.id === draft.id) ? 'Edit service' : 'New service'}
            </h3>
            <button type="button" onClick={() => setDraft(null)} aria-label="Close" className="text-on-surface-variant">
              <span className="material-symbols-outlined text-[20px]">close</span>
            </button>
          </div>
          <AdminField label="Title" value={draft.title} onChange={(v) => patch({ title: v })} required />
          <AdminField label="Description" value={draft.description} onChange={(v) => patch({ description: v })} textarea />
          <div className="grid grid-cols-2 gap-2">
            <AdminField label="Price label" value={draft.price} onChange={(v) => patch({ price: v })} placeholder="$45" />
            <AdminField label="Price unit" value={draft.priceUnit} onChange={(v) => patch({ priceUnit: v })} placeholder="per draft" />
            <AdminField label="CTA label" value={draft.cta} onChange={(v) => patch({ cta: v })} />
            <SelectField
              label="Category"
              value={draft.category}
              onChange={(v) => patch({ category: v as Service['category'] })}
              options={[
                { value: 'writing', label: 'Essay & Writing' },
                { value: 'audit', label: 'App Review' },
                { value: 'mentorship', label: '1-on-1 Mentorship' },
                { value: 'intl', label: "Financial & Int'l" },
              ]}
            />
          </div>
          <SelectField
            label="Assigned mentor"
            value={draft.mentorId ?? ''}
            onChange={(v) => patch({ mentorId: v || undefined })}
            options={[{ value: '', label: 'Unassigned' }, ...mentors.map((m) => ({ value: m.id, label: m.name }))]}
          />
          <Toggle label="Published to students" checked={draft.published !== false} onChange={(v) => patch({ published: v })} size="sm" />
          {error && (
            <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
              {error}
            </p>
          )}
          <button type="submit" className="flex h-10 items-center justify-center gap-2 rounded-md bg-primary-container font-label-md text-label-md font-bold text-on-primary">
            <span className="material-symbols-outlined text-[18px]">publish</span>
            Save service
          </button>
        </form>
      )}

      <div className="flex flex-col gap-2">
        {services.map((s) => (
          <div key={s.id} className="flex items-start justify-between gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <div className="min-w-0 flex-1">
              <div className="flex flex-wrap items-center gap-1.5">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{s.title}</p>
                <span className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
                  s.published === false ? 'bg-surface-container-high text-on-surface-variant' : 'bg-secondary-container text-on-secondary-container'
                }`}>
                  {s.published === false ? 'Draft' : 'Published'}
                </span>
              </div>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                {s.price} {s.priceUnit} • {s.category} • {s.mentorName ?? 'Unassigned'}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1">
              <IconButton icon="edit" label="Edit" onClick={() => { setError(''); setDraft({ ...s }) }} />
              <IconButton icon={s.published === false ? 'visibility' : 'visibility_off'} label="Toggle publish" onClick={async () => { const res = await saveService({ ...s, published: s.published === false }); if (!res.ok) window.alert(res.error ?? 'Could not update service.'); onChange() }} />
              <IconButton icon="delete" label="Delete" danger onClick={async () => { if (!window.confirm(`Delete service "${s.title}"?`)) return; const res = await deleteService(s.id); if (!res.ok) window.alert(res.error ?? 'Could not delete service.'); onChange() }} />
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

/* -------------------------------- Bookings ------------------------------- */

function BookingsAdmin({
  bookings,
  mentors,
  onChange,
}: {
  bookings: Booking[]
  mentors: AuthUser[]
  onChange: () => void
}) {
  return (
    <div className="flex flex-col gap-space-md">
      <SectionHeader icon="calendar_month" title={`Service bookings (${bookings.length})`} />
      {bookings.length === 0 && <Empty text="No service requests yet. Students can request services from the Services page." />}
      {bookings.map((booking) => (
        <div key={booking.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <p className="truncate font-label-md text-label-md font-bold text-on-surface">{booking.serviceTitle}</p>
              <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                {booking.studentName} • {booking.date} at {booking.time}
              </p>
            </div>
            <span className={`shrink-0 rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold capitalize ${
              booking.status === 'confirmed'
                ? 'bg-secondary-container text-on-secondary-container'
                : booking.status === 'cancelled'
                  ? 'bg-error-container text-on-error-container'
                  : 'bg-tertiary-fixed text-on-tertiary-fixed'
            }`}>
              {booking.status}
            </span>
          </div>
          {booking.notes && (
            <p className="rounded-lg bg-surface-container-low p-2 font-body-sm text-body-sm text-on-surface-variant">“{booking.notes}”</p>
          )}
          <div className="grid grid-cols-2 gap-2">
            <SelectField
              label="Assign mentor"
              value={booking.mentorId ?? ''}
              onChange={(v) => {
                const mentor = mentors.find((m) => m.id === v)
                updateBooking(booking.id, { mentorId: v || undefined, mentorName: mentor?.name })
                onChange()
              }}
              options={[{ value: '', label: 'Unassigned' }, ...mentors.map((m) => ({ value: m.id, label: m.name }))]}
            />
            <SelectField
              label="Status"
              value={booking.status}
              onChange={(v) => {
                updateBooking(booking.id, { status: v as BookingStatus })
                onChange()
              }}
              options={[
                { value: 'requested', label: 'Requested' },
                { value: 'confirmed', label: 'Confirmed' },
                { value: 'completed', label: 'Completed' },
                { value: 'cancelled', label: 'Cancelled' },
              ]}
            />
          </div>
          <button type="button" onClick={() => { if (!window.confirm('Delete this booking request?')) return; deleteBooking(booking.id); onChange() }} className="flex w-max items-center gap-1 font-label-xs text-label-xs text-error">
            <span className="material-symbols-outlined text-[14px]">delete</span>
            Delete request
          </button>
        </div>
      ))}
    </div>
  )
}

/* -------------------------------- Students ------------------------------- */

function StudentsAdmin({ students }: { students: AuthUser[] }) {
  const [profiles, setProfiles] = useState<Record<string, Profile | null>>({})
  const [expanded, setExpanded] = useState<string | null>(null)
  const sprints = useMemo(() => getSprints(), [])

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      const entries = await Promise.all(
        students.map(async (s) => [s.id, await getProfile(s.id)] as const),
      )
      if (!cancelled) setProfiles(Object.fromEntries(entries))
    })()
    return () => { cancelled = true }
  }, [students])

  return (
    <div className="flex flex-col gap-space-md">
      <SectionHeader icon="group" title={`Students (${students.length})`} />
      {students.length === 0 && (
        <Empty text="No students yet. Students appear here after they sign up." />
      )}
      {students.map((s) => {
        const p = profiles[s.id]
        const joined = sprints.filter((sp) => sp.enrolledUsers.includes(s.id))
        const open = expanded === s.id
        return (
          <div key={s.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
            <button type="button" onClick={() => setExpanded(open ? null : s.id)} className="flex items-center gap-3 text-left">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary-container">
                <span className="material-symbols-outlined text-[18px] text-on-primary" style={{ fontVariationSettings: "'FILL' 1" }}>person</span>
              </div>
              <div className="min-w-0 flex-1">
                <p className="truncate font-label-md text-label-md font-bold text-on-surface">{s.name}</p>
                <p className="truncate font-label-xs text-label-xs text-on-surface-variant">
                  {s.email} • {p?.intendedMajor || 'Undecided'} • GPA {p?.gpa ?? '—'}
                </p>
              </div>
              <span className="material-symbols-outlined text-[18px] text-on-surface-variant">{open ? 'expand_less' : 'expand_more'}</span>
            </button>

            {open && (
              <div className="flex flex-col gap-2 rounded-lg bg-surface-container-low p-2.5">
                <InfoRow label="Education" value={p?.educationLevel ?? '—'} />
                <InfoRow label="Location" value={p?.location || '—'} />
                <InfoRow label="Countries" value={[p?.countryOfOrigin, p?.countryOfResidence].filter(Boolean).join(' → ') || '—'} />
                <InfoRow label="Nationality" value={p?.nationality || '—'} />
                <InfoRow label="Birth year / gender" value={[p?.birthYear ? String(p.birthYear) : null, p?.gender || null].filter(Boolean).join(', ') || '—'} />
                <InfoRow label="Interests" value={(p?.interests ?? []).join(', ') || '—'} />
                <InfoRow label="Schools" value={(p?.schools ?? []).map((x) => x.name).filter(Boolean).join(', ') || '—'} />
                <InfoRow label="Activities" value={String(p?.activities?.length ?? 0)} />
                <InfoRow label="Sprint registrations" value={joined.map((x) => x.title).join(', ') || 'None'} />
                {p?.bio && (
                  <p className="rounded-lg bg-surface-container-lowest p-2 font-body-sm text-body-sm text-on-surface-variant">{p.bio}</p>
                )}
              </div>
            )}
          </div>
        )
      })}
    </div>
  )
}

/* ----------------------------- Winning samples --------------------------- */

function SamplesAdmin() {
  const [samples, setSamples] = useState<WinningSample[]>([])
  const [error, setError] = useState('')

  const load = () => {
    getWinningSamples(true).then(setSamples).catch(() => setSamples([]))
  }
  useEffect(() => {
    load()
  }, [])

  const toggle = async (s: WinningSample) => {
    setError('')
    const res = await setSamplePublished(s.id, !s.published)
    if (!res.ok) {
      setError(res.error ?? 'Could not update this sample.')
      return
    }
    load()
  }

  const remove = async (s: WinningSample) => {
    if (!window.confirm(`Delete sample "${s.title}"? This cannot be undone.`)) return
    setError('')
    const res = await deleteWinningSample(s.id)
    if (!res.ok) {
      setError(res.error ?? 'Could not delete this sample.')
      return
    }
    load()
  }

  return (
    <div className="flex flex-col gap-space-md">
      <SectionHeader icon="workspace_premium" title={`Winning samples (${samples.length})`} />
      <p className="font-body-sm text-body-sm text-on-surface-variant">
        Essays shared by students who were selected. Review each sample before publishing it to the
        Resource Hub — unpublished samples are only visible here and to the student who shared them.
      </p>
      {error && (
        <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 font-body-sm text-body-sm text-on-error-container">
          {error}
        </p>
      )}
      {samples.length === 0 && <Empty text="No winning samples yet. Students can share their essay when they report a selected outcome in a sprint." />}
      {samples.map((s) => (
        <div key={s.id} className="flex flex-col gap-2 rounded-lg border border-line bg-surface-container-lowest p-space-md">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="font-label-md text-label-md font-bold text-on-surface">{s.title}</p>
              <p className="font-label-xs text-label-xs text-on-surface-variant">
                {[s.opportunityTitle, s.field, s.year ? String(s.year) : null].filter(Boolean).join(' • ') || 'No details'}
              </p>
            </div>
            <span className={`shrink-0 rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
              s.published ? 'bg-secondary-container text-on-secondary-container' : 'bg-tertiary-container text-on-tertiary-container'
            }`}>
              {s.published ? 'Published' : 'Needs review'}
            </span>
          </div>
          <p className="max-h-32 overflow-hidden whitespace-pre-line rounded-md bg-surface-container-low p-2.5 font-body-sm text-body-sm text-on-surface-variant">
            {s.content}
          </p>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => toggle(s)}
              className="flex h-8 items-center rounded-md bg-primary-container px-3 font-label-xs text-label-xs font-bold text-on-primary hover:opacity-95"
            >
              {s.published ? 'Unpublish' : 'Publish to Resource Hub'}
            </button>
            <button
              type="button"
              onClick={() => remove(s)}
              className="flex h-8 items-center rounded-md border border-line px-3 font-label-xs text-label-xs font-semibold text-error hover:bg-error-container"
            >
              Delete
            </button>
          </div>
        </div>
      ))}
    </div>
  )
}

/* --------------------------------- Shared -------------------------------- */

function AdminField({
  label,
  value,
  onChange,
  type = 'text',
  step,
  required = false,
  placeholder,
  textarea = false,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  type?: string
  step?: string
  required?: boolean
  placeholder?: string
  textarea?: boolean
}) {
  return (
    <div className="flex flex-col gap-1">
      <label className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
        {label}{required && <span className="text-error"> *</span>}
      </label>
      {textarea ? (
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          rows={3}
          placeholder={placeholder}
          className="w-full resize-none rounded-md border border-line bg-surface-container-low p-3 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
        />
      ) : (
        <input
          type={type}
          step={step}
          required={required}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="h-11 w-full rounded-md border border-line bg-white px-3 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
        />
      )}
    </div>
  )
}

async function imageFileToDataUrl(file: File): Promise<string> {
  const raw = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(reader.error ?? new Error('Could not read image'))
    reader.readAsDataURL(file)
  })
  try {
    const img = await new Promise<HTMLImageElement>((resolve, reject) => {
      const el = new Image()
      el.onload = () => resolve(el)
      el.onerror = () => reject(new Error('Could not load image'))
      el.src = raw
    })
    const maxDim = 1200
    const scale = Math.min(1, maxDim / Math.max(img.width || 1, img.height || 1))
    const width = Math.max(1, Math.round((img.width || 1) * scale))
    const height = Math.max(1, Math.round((img.height || 1) * scale))
    const canvas = document.createElement('canvas')
    canvas.width = width
    canvas.height = height
    const ctx = canvas.getContext('2d')
    if (!ctx) return raw
    ctx.drawImage(img, 0, 0, width, height)
    return canvas.toDataURL('image/jpeg', 0.8)
  } catch {
    return raw
  }
}

function ImageField({
  label,
  value,
  onChange,
  help,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  help?: string
}) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const preview = safeImageSrc(value)
  const isUpload = value.trim().startsWith('data:')

  const handleFile = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setError('')
    if (!file.type.startsWith('image/')) {
      setError('Choose an image file.')
      return
    }
    if (file.size > 8 * 1024 * 1024) {
      setError('Choose an image under 8 MB.')
      return
    }
    setBusy(true)
    try {
      onChange(await imageFileToDataUrl(file))
    } catch {
      setError('Could not read that image. Try another file.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex flex-col gap-2">
      <label className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
        {label}
      </label>
      {preview ? (
        <div className="overflow-hidden rounded-md border border-line bg-surface-container-low">
          <img src={preview} alt="" className="h-36 w-full object-cover" />
        </div>
      ) : (
        <div className="flex h-20 items-center justify-center gap-2 rounded-md border border-dashed border-line bg-surface-container-lowest font-label-xs text-label-xs text-on-surface-variant">
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">image</span>
          {value.trim() ? 'No preview — check the image URL' : 'No picture added yet'}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <label className="flex h-8 cursor-pointer items-center gap-1.5 rounded-md border border-line bg-white px-2.5 font-label-xs text-label-xs font-semibold text-on-surface hover:border-outline-variant">
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">upload</span>
          {busy ? 'Reading…' : preview ? 'Replace image' : 'Upload image'}
          <input
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            className="hidden"
            onChange={handleFile}
            disabled={busy}
          />
        </label>
        {value.trim() !== '' && (
          <button
            type="button"
            onClick={() => {
              setError('')
              onChange('')
            }}
            className="flex h-8 items-center rounded-md border border-line px-2.5 font-label-xs text-label-xs font-semibold text-error hover:bg-error-container"
          >
            Remove
          </button>
        )}
        <input
          type="url"
          value={isUpload ? '' : value}
          onChange={(e) => {
            setError('')
            onChange(e.target.value)
          }}
          placeholder={isUpload ? 'Uploaded image (paste a URL to replace)' : 'or paste an image URL (https://...)'}
          className="h-8 min-w-[200px] flex-1 rounded-md border border-line bg-white px-2.5 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
        />
      </div>
      {help && <p className="font-label-xs text-label-xs text-on-surface-variant">{help}</p>}
      {error && <p className="font-label-xs text-label-xs text-error">{error}</p>}
    </div>
  )
}

function SelectField({
  label,
  value,
  onChange,
  options,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  options: { value: string; label: string }[]
}) {
  return (
    <div className="flex flex-col gap-1">
      <label className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">{label}</label>
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="h-11 w-full rounded-md border border-line bg-white px-3 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
      >
        {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
      </select>
    </div>
  )
}

function IconButton({
  icon,
  label,
  onClick,
  danger = false,
}: {
  icon: string
  label: string
  onClick: () => void
  danger?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      className={`flex h-8 w-8 items-center justify-center rounded-lg text-on-surface-variant transition-colors ${
        danger ? 'hover:bg-error-container hover:text-error' : 'hover:bg-surface-container hover:text-primary'
      }`}
    >
      <span className="material-symbols-outlined text-[17px]">{icon}</span>
    </button>
  )
}

function Empty({ text }: { text: string }) {
  return (
    <div className="rounded-md border border-line bg-surface-container-low p-space-md text-center">
      <p className="font-body-sm text-body-sm text-on-surface-variant">{text}</p>
    </div>
  )
}

function InfoRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-start justify-between gap-3">
      <span className="shrink-0 font-label-xs text-label-xs text-on-surface-variant">{label}</span>
      <span className="text-right font-label-xs text-label-xs font-semibold text-on-surface">{value}</span>
    </div>
  )
}

function splitList(value: string): string[] {
  return value.split(',').map((s) => s.trim()).filter(Boolean)
}
function splitLines(value: string): string[] {
  return value.split('\n').map((s) => s.trim()).filter(Boolean)
}
