import { useEffect, useMemo, useState } from 'react'
import { Link, Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { evaluateMatch } from '../lib/matching'
import { shortDeadline } from '../lib/format'
import { getPublishedOpportunities } from '../lib/store'
import { COUNTRY_OPTIONS } from '../lib/countries'
import type { AcademicInstitution, Activity, Profile } from '../lib/auth'
import type { Opportunity } from '../data/mockData'
import { EligibilityBadge, ReasonChips } from '../components/ui'

const FIELDS = [
  'Undecided',
  'Computer Science',
  'Engineering',
  'Biology / Pre-Med',
  'Medicine / Health',
  'Chemistry',
  'Mathematics / Physics',
  'Environmental Science',
  'Agriculture',
  'Business / Economics',
  'Law',
  'Education',
  'Social Sciences / Psychology',
  'Humanities / English',
  'Arts / Design',
  'Other',
]

const INTERESTS = [
  'STEM Research',
  'Writing & Journalism',
  'Community Development',
  'Entrepreneurship',
  'Climate & Environment',
  'Health',
  'Education',
  'Leadership',
  'Technology',
  'Agriculture',
  'Arts & Music',
  'Debate & Public Speaking',
  'Social Justice',
]

const EDUCATION_LEVELS = [
  'High school',
  'Undergraduate',
  'Masters',
  'PhD',
  'Gap year',
  'Early career',
  'Other',
]

const BIO_EXAMPLE =
  'Example: I am a secondary school student in Nairobi interested in public health and data science. I am looking for fully funded short courses and fellowships across Africa and abroad, and I want to build a career in health policy.'

const FIELD_CLASS =
  'h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed'

function newId(prefix: string): string {
  return `${prefix}_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`
}

function emptySchool(type: AcademicInstitution['type'] = 'high_school'): AcademicInstitution {
  return {
    id: newId('school'),
    name: '',
    type,
    country: '',
    startYear: '',
    endYear: '',
    gpa: '',
    gpaScale: '4.0',
    status: 'In progress',
  }
}

function emptyActivity(): Activity {
  return {
    id: newId('activity'),
    title: '',
    organization: '',
    role: '',
    description: '',
    hoursPerWeek: '',
    weeksPerYear: '',
    gradeLevels: '',
  }
}

export default function ProfilePage() {
  const { user, profile, updateProfile, redeemCode, logout } = useAuth()

  const initialField = profile?.intendedMajor ?? ''
  const initialKnown = FIELDS.includes(initialField) && initialField !== 'Other'
  const initialCustom = Boolean(initialField) && !initialKnown && initialField !== 'Other'

  const [firstName, setFirstName] = useState(profile?.firstName ?? '')
  const [lastName, setLastName] = useState(profile?.lastName ?? '')
  const [bio, setBio] = useState(profile?.bio ?? '')
  const [gpa, setGpa] = useState(profile?.gpa?.toString() ?? '')
  const [intendedMajor, setIntendedMajor] = useState(initialKnown ? initialField : initialField ? 'Other' : '')
  const [interestOther, setInterestOther] = useState(initialCustom ? initialField : '')
  const [graduationYear, setGraduationYear] = useState(profile?.graduationYear?.toString() ?? '')
  const [interests, setInterests] = useState<string[]>(profile?.interests ?? [])
  const [location, setLocation] = useState(profile?.location ?? '')
  const [schools, setSchools] = useState<AcademicInstitution[]>(profile?.schools ?? [])
  const [activities, setActivities] = useState<Activity[]>(profile?.activities ?? [])
  const [countryOfOrigin, setCountryOfOrigin] = useState(profile?.countryOfOrigin ?? '')
  const [countryOfResidence, setCountryOfResidence] = useState(profile?.countryOfResidence ?? '')
  const [nationality, setNationality] = useState(profile?.nationality ?? '')
  const [educationLevel, setEducationLevel] = useState(profile?.educationLevel ?? '')
  const [birthYear, setBirthYear] = useState(profile?.birthYear?.toString() ?? '')
  const [gender, setGender] = useState(profile?.gender ?? '')
  const [editingBio, setEditingBio] = useState(false)
  const [saved, setSaved] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [opps, setOpps] = useState<Opportunity[]>([])
  const [reportMsg, setReportMsg] = useState('')
  const [accessCode, setAccessCode] = useState('')
  const [codeMsg, setCodeMsg] = useState('')
  const [codeBusy, setCodeBusy] = useState(false)

  useEffect(() => {
    if (!profile) return
    const field = profile.intendedMajor ?? ''
    const known = FIELDS.includes(field) && field !== 'Other'
    const custom = Boolean(field) && !known && field !== 'Other'
    setFirstName(profile.firstName)
    setLastName(profile.lastName)
    setBio(profile.bio)
    setGpa(profile.gpa?.toString() ?? '')
    setIntendedMajor(known ? field : field ? 'Other' : '')
    setInterestOther(custom ? field : '')
    setGraduationYear(profile.graduationYear?.toString() ?? '')
    setInterests(profile.interests)
    setLocation(profile.location)
    setSchools(profile.schools ?? [])
    setActivities(profile.activities ?? [])
    setCountryOfOrigin(profile.countryOfOrigin ?? '')
    setCountryOfResidence(profile.countryOfResidence ?? '')
    setNationality(profile.nationality ?? '')
    setEducationLevel(profile.educationLevel ?? '')
    setBirthYear(profile.birthYear?.toString() ?? '')
    setGender(profile.gender ?? '')
  }, [profile])

  useEffect(() => {
    getPublishedOpportunities().then(setOpps)
  }, [])

  const fieldOfInterest = intendedMajor === 'Other' ? interestOther.trim() : intendedMajor

  const draftProfile: Profile | null = useMemo(() => {
    if (!profile || !user) return null
    return {
      ...profile,
      userId: user.id,
      firstName,
      lastName,
      bio,
      gpa: gpa ? Number(gpa) : null,
      intendedMajor: fieldOfInterest,
      graduationYear: graduationYear ? Number(graduationYear) : null,
      interests,
      location,
      schools,
      activities,
      countryOfOrigin,
      countryOfResidence,
      nationality,
      educationLevel,
      birthYear: birthYear ? Number(birthYear) : null,
      gender,
    }
  }, [
    profile, user, firstName, lastName, bio, gpa, fieldOfInterest, graduationYear,
    interests, location, schools, activities, countryOfOrigin, countryOfResidence,
    nationality, educationLevel, birthYear, gender,
  ])

  if (!user || !profile) {
    return <Navigate to="/login" replace />
  }

  const toggleInterest = (i: string) => {
    setInterests((prev) => (prev.includes(i) ? prev.filter((x) => x !== i) : [...prev, i]))
  }

  const updateSchool = (id: string, patch: Partial<AcademicInstitution>) => {
    setSchools((prev) => prev.map((s) => (s.id === id ? { ...s, ...patch } : s)))
  }
  const updateActivity = (id: string, patch: Partial<Activity>) => {
    setActivities((prev) => prev.map((a) => (a.id === id ? { ...a, ...patch } : a)))
  }

  const handleReportUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    const text = await file.text()
    const rows = text.split(/\r?\n/).map((line) => line.trim()).filter(Boolean)
    if (rows.length === 0) {
      setReportMsg('That file is empty.')
      return
    }
    const isCsv = file.name.toLowerCase().endsWith('.csv')
    const body = isCsv ? rows.slice(1) : rows
    const parsed: Activity[] = body.map((line) => {
      const cells = isCsv ? line.split(',').map((c) => c.trim().replace(/^"|"$/g, '')) : [line]
      return {
        id: newId('activity'),
        title: cells[0] ?? '',
        organization: cells[1] ?? '',
        role: cells[2] ?? '',
        description: cells[3] ?? '',
        hoursPerWeek: '',
        weeksPerYear: '',
        gradeLevels: cells[4] ?? '',
      }
    })
    const available = Math.max(0, 15 - activities.length)
    const accepted = parsed.filter((a) => a.title).slice(0, available)
    if (accepted.length === 0) {
      setReportMsg('No importable activities found. Check the columns and the 15-activity limit.')
      return
    }
    setActivities((prev) => [...prev, ...accepted])
    setReportMsg(`Imported ${accepted.length} ${accepted.length === 1 ? 'activity' : 'activities'}. Remember to save.`)
  }

  const handleSave = async () => {
    setSaveError('')
    if (intendedMajor === 'Other' && !interestOther.trim()) {
      setSaveError('Type your field of interest before saving.')
      return
    }
    if (gpa) {
      const value = Number(gpa)
      if (!Number.isFinite(value) || value < 0 || value > 100) {
        setSaveError('Enter an average grade (0–100) or GPA (0–5), or leave it blank.')
        return
      }
    }
    if (graduationYear) {
      const year = Number(graduationYear)
      if (!Number.isInteger(year) || year < 1950 || year > 2100) {
        setSaveError('Enter a valid graduation year (1950–2100).')
        return
      }
    }
    if (birthYear) {
      const year = Number(birthYear)
      const current = new Date().getFullYear()
      if (!Number.isInteger(year) || year < 1940 || year > current) {
        setSaveError('Enter a valid birth year.')
        return
      }
    }
    if (!draftProfile) return
    const res = await updateProfile(draftProfile)
    if (!res.ok) {
      setSaveError(res.error ?? 'Could not save your profile. Please try again.')
      return
    }
    setSaved(true)
    window.setTimeout(() => setSaved(false), 2000)
  }

  const handleRedeem = async () => {
    if (!accessCode.trim() || codeBusy) return
    setCodeBusy(true)
    setCodeMsg('')
    const res = await redeemCode(accessCode)
    setCodeBusy(false)
    if (!res.ok) {
      setCodeMsg(res.error)
      return
    }
    setAccessCode('')
    setCodeMsg(`Access granted: ${res.role}. Your navigation has been updated.`)
  }

  const matched = draftProfile
    ? opps
        .map((opp) => ({
          opp,
          result: evaluateMatch(draftProfile, opp.eligibility, {
            fullRide: opp.fullRide,
            daysLeft: opp.daysLeft,
          }),
        }))
        .filter(({ result }) => result.verdict !== 'not_eligible')
        .sort((a, b) => b.result.score - a.result.score)
        .slice(0, 4)
    : []

  const completionFields = [
    firstName,
    lastName,
    fieldOfInterest,
    educationLevel,
    countryOfResidence,
    nationality,
    interests.length > 0,
    gpa,
    location,
    schools.length > 0 || activities.length > 0,
  ]
  const completion = Math.round(
    (completionFields.filter(Boolean).length / completionFields.length) * 100,
  )
  const initials =
    `${firstName?.charAt(0) ?? ''}${lastName?.charAt(0) ?? ''}`.toUpperCase() ||
    user.name.slice(0, 1).toUpperCase()

  return (
    <div className="mx-auto flex w-full max-w-[860px] flex-col gap-8 pb-12">
      {/* Identity — open header, not a card */}
      <header className="flex items-start justify-between gap-4 border-b border-line pb-6">
        <div className="flex min-w-0 items-center gap-4">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-[18px] font-semibold text-on-primary-fixed-variant">
            {initials}
          </div>
          <div className="min-w-0">
            <h1 className="text-[28px] font-bold leading-9 tracking-[-0.03em] text-on-surface">
              {[firstName, lastName].filter(Boolean).join(' ') || user.name}
            </h1>
            <p className="mt-0.5 truncate text-[12px] text-on-surface-variant">{user.email}</p>
          </div>
        </div>
        <button
          type="button"
          onClick={logout}
          className="flex h-9 shrink-0 items-center gap-1.5 rounded-md border border-line bg-white px-3 text-[12px] font-semibold text-on-surface-variant transition-colors hover:border-outline-variant hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[15px]" aria-hidden="true">logout</span>
          Sign out
        </button>
      </header>

      {/* Completion */}
      <section className="flex flex-col gap-3 border border-surface-container-highest bg-surface-container-lowest p-5">
        <div className="flex items-baseline justify-between text-[12px]">
          <span className="font-semibold text-on-surface">Profile completion</span>
          <span className="font-bold text-primary-container tabular-nums">{completion}%</span>
        </div>
        <div className="h-2 w-full overflow-hidden rounded-full bg-surface-container-highest">
          <div
            className="h-full rounded-full bg-primary-container transition-all"
            style={{ width: `${completion}%` }}
          />
        </div>
        <p className="text-[11px] text-on-surface-variant">
          The more we know, the better we can match you to opportunities that fit.
        </p>
      </section>

      {/* Basic information */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">Basic information</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="First name" value={firstName} onChange={setFirstName} />
          <Field label="Last name" value={lastName} onChange={setLastName} />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Current stage</label>
            <select
              value={educationLevel}
              onChange={(e) => setEducationLevel(e.target.value)}
              className={FIELD_CLASS}
            >
              <option value="">Select your stage</option>
              {EDUCATION_LEVELS.map((level) => (
                <option key={level} value={level}>{level}</option>
              ))}
            </select>
          </div>
          <Field label="Birth year (optional)" value={birthYear} onChange={setBirthYear} type="number" placeholder="2004" />
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Gender (optional)</label>
            <select value={gender} onChange={(e) => setGender(e.target.value)} className={FIELD_CLASS}>
              <option value="">Prefer not to say</option>
              <option value="female">Female</option>
              <option value="male">Male</option>
            </select>
          </div>
        </div>
        <div className="flex flex-col gap-1.5">
          <label className="text-[12px] font-medium text-on-surface">About you (optional)</label>
          {editingBio || !bio ? (
            <textarea
              autoFocus={editingBio}
              value={bio}
              onChange={(e) => setBio(e.target.value)}
              onBlur={() => {
                if (bio.trim()) setEditingBio(false)
              }}
              rows={3}
              placeholder={BIO_EXAMPLE}
              className="w-full resize-none rounded-md border border-line bg-white p-3 text-[13px] leading-6 text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
            />
          ) : (
            <button
              type="button"
              onClick={() => setEditingBio(true)}
              className="flex w-full items-center justify-between gap-3 rounded-md border border-line bg-white px-3 py-2.5 text-left text-[13px] leading-6 text-on-surface transition-colors hover:border-outline-variant"
              title="Click to edit"
            >
              <span className="line-clamp-1">{bio}</span>
              <span className="material-symbols-outlined shrink-0 text-[14px] text-on-surface-variant/60" aria-hidden="true">
                edit
              </span>
            </button>
          )}
          <p className="text-[11px] leading-5 text-on-surface-variant">
            Two or three sentences about your background, interests and what you are working towards.
          </p>
        </div>
      </section>

      {/* Study & interests */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">Study & interests</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Field of interest</label>
            <select
              value={intendedMajor}
              onChange={(e) => setIntendedMajor(e.target.value)}
              className={FIELD_CLASS}
            >
              <option value="">Select a field</option>
              {FIELDS.map((f) => (
                <option key={f} value={f}>{f}</option>
              ))}
            </select>
          </div>
          <Field label="Graduation year (optional)" value={graduationYear} onChange={setGraduationYear} type="number" />
        </div>
        {intendedMajor === 'Other' && (
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Specify your field</label>
            <input
              value={interestOther}
              onChange={(e) => setInterestOther(e.target.value)}
              placeholder="e.g. Public health, Architecture, Agriculture"
              className={FIELD_CLASS}
            />
          </div>
        )}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Field label="Average grade % or GPA (optional)" value={gpa} onChange={setGpa} type="number" step="0.01" />
          <Field label="City / location (optional)" value={location} onChange={setLocation} placeholder="Nairobi, Kenya" />
        </div>
        <div className="flex flex-wrap gap-2">
          {INTERESTS.map((i) => (
            <button
              key={i}
              type="button"
              onClick={() => toggleInterest(i)}
              className={`rounded-full border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                interests.includes(i)
                  ? 'border-primary-container/20 bg-primary-fixed text-on-primary-fixed-variant'
                  : 'border-line text-on-surface-variant hover:border-outline-variant hover:text-on-surface'
              }`}
            >
              {i}
            </button>
          ))}
        </div>
      </section>

      {/* Institutions */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">
            Schools & institutions <span className="font-normal text-on-surface-variant">({schools.length}/4)</span>
          </h2>
          {schools.length < 4 && (
            <button
              type="button"
              onClick={() => setSchools((prev) => [...prev, emptySchool(prev.length === 0 ? 'high_school' : 'college')])}
              className="text-[12px] font-medium text-primary-container hover:text-primary"
            >
              Add school
            </button>
          )}
        </div>
        {schools.length === 0 && (
          <p className="text-[13px] text-on-surface-variant">
            Add the schools or universities you have attended.
          </p>
        )}
        {schools.map((school, index) => (
          <div key={school.id} className="flex flex-col gap-3 border border-line bg-surface-container-lowest p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium text-on-surface-variant">Institution {index + 1}</span>
              <button
                type="button"
                onClick={() => setSchools((prev) => prev.filter((s) => s.id !== school.id))}
                className="text-on-surface-variant/60 transition-colors hover:text-error"
                aria-label="Remove institution"
              >
                <span className="material-symbols-outlined text-[17px]" aria-hidden="true">delete</span>
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Name" value={school.name} onChange={(v) => updateSchool(school.id, { name: v })} />
              <SelectField
                label="Level"
                value={school.type}
                onChange={(v) => updateSchool(school.id, { type: v as AcademicInstitution['type'] })}
                options={[
                  { value: 'high_school', label: 'Secondary school' },
                  { value: 'college', label: 'University / college' },
                ]}
              />
              <Field label="Country" value={school.country} onChange={(v) => updateSchool(school.id, { country: v })} />
              <Field label="Status" value={school.status} onChange={(v) => updateSchool(school.id, { status: v })} />
              <Field label="Start year" value={school.startYear} onChange={(v) => updateSchool(school.id, { startYear: v })} type="number" />
              <Field label="End year" value={school.endYear} onChange={(v) => updateSchool(school.id, { endYear: v })} type="number" />
            </div>
          </div>
        ))}
      </section>

      {/* Activities */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">
            Activities & leadership <span className="font-normal text-on-surface-variant">({activities.length}/15)</span>
          </h2>
          {activities.length < 15 && (
            <button
              type="button"
              onClick={() => setActivities((prev) => [...prev, emptyActivity()])}
              className="text-[12px] font-medium text-primary-container hover:text-primary"
            >
              Add activity
            </button>
          )}
        </div>
        <p className="text-[12px] text-on-surface-variant">
          Clubs, jobs, research, volunteering, family responsibilities — anything that shows what you do.
        </p>
        <div className="flex flex-wrap items-center gap-3">
          <label className="flex w-max cursor-pointer items-center gap-1.5 rounded-md border border-line bg-white px-3 py-2 text-[12px] font-medium text-on-surface transition-colors hover:border-outline-variant">
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">upload_file</span>
            Import from CSV
            <input type="file" accept=".csv,.txt" className="hidden" onChange={handleReportUpload} />
          </label>
          <span className="text-[11px] text-on-surface-variant">Title, Organisation, Role, Description, Years</span>
        </div>
        {reportMsg && (
          <p className={`text-[11px] ${reportMsg.startsWith('Imported') ? 'text-secondary' : 'text-error'}`}>
            {reportMsg}
          </p>
        )}
        {activities.length === 0 && (
          <p className="text-[13px] text-on-surface-variant">No activities added yet.</p>
        )}
        {activities.map((activity, index) => (
          <div key={activity.id} className="flex flex-col gap-3 border border-line bg-surface-container-lowest p-4">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-medium text-on-surface-variant">Activity {index + 1}</span>
              <button
                type="button"
                onClick={() => setActivities((prev) => prev.filter((a) => a.id !== activity.id))}
                className="text-on-surface-variant/60 transition-colors hover:text-error"
                aria-label="Remove activity"
              >
                <span className="material-symbols-outlined text-[17px]" aria-hidden="true">delete</span>
              </button>
            </div>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <Field label="Title" value={activity.title} onChange={(v) => updateActivity(activity.id, { title: v })} />
              <Field label="Organisation" value={activity.organization} onChange={(v) => updateActivity(activity.id, { organization: v })} />
              <Field label="Role" value={activity.role} onChange={(v) => updateActivity(activity.id, { role: v })} />
              <Field label="Years involved" value={activity.gradeLevels} onChange={(v) => updateActivity(activity.id, { gradeLevels: v })} placeholder="2024–2026" />
            </div>
            <Field label="Description" value={activity.description} onChange={(v) => updateActivity(activity.id, { description: v })} textarea />
          </div>
        ))}
      </section>

      {/* Background */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">Where you are applying from</h2>
        <p className="text-[12px] text-on-surface-variant">
          Used to check which opportunities you are eligible for. Choose the country names as they appear on your ID.
        </p>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <CountryField label="Country of residence" value={countryOfResidence} onChange={setCountryOfResidence} />
          <CountryField label="Country of origin" value={countryOfOrigin} onChange={setCountryOfOrigin} />
          <CountryField label="Nationality" value={nationality} onChange={setNationality} />
        </div>
      </section>

      {/* Access code — mentor/admin accounts are issued a private code. */}
      {user.role === 'student' && (
        <section className="flex flex-col gap-3 border-t border-line pt-6">
          <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">
            Have an access code?
          </h2>
          <p className="text-[12px] leading-5 text-on-surface-variant">
            Mentor and administrator codes are issued privately by the Eureka team. Enter
            yours to unlock the mentor dashboard.
          </p>
          <div className="flex flex-col gap-2 sm:flex-row">
            <input
              value={accessCode}
              onChange={(e) => setAccessCode(e.target.value)}
              placeholder="Access code"
              autoComplete="off"
              className={FIELD_CLASS}
            />
            <button
              type="button"
              onClick={handleRedeem}
              disabled={codeBusy || !accessCode.trim()}
              className="flex h-10 shrink-0 items-center justify-center rounded-md border border-line bg-white px-4 text-[12px] font-semibold text-on-surface transition-colors hover:border-outline-variant disabled:opacity-50"
            >
              {codeBusy ? 'Checking…' : 'Redeem'}
            </button>
          </div>
        </section>
      )}

      {codeMsg && (
        <p
          className={`border px-3 py-2 text-[12px] ${
            codeMsg.startsWith('Access granted')
              ? 'border-secondary/20 bg-secondary-container text-on-secondary-container'
              : 'border-error/15 bg-error-container text-on-error-container'
          }`}
        >
          {codeMsg}
        </p>
      )}

      {/* Save */}
      {saveError && (
        <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">
          {saveError}
        </p>
      )}
      <button
        type="button"
        onClick={handleSave}
        className="flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container text-[13px] font-medium text-white transition-opacity hover:opacity-95"
      >
        <span className="material-symbols-outlined text-[16px]" aria-hidden="true">save</span>
        {saved ? 'Saved' : 'Save profile'}
      </button>

      {/* Matches */}
      <section className="flex flex-col gap-4 border-t border-line pt-6">
        <div>
          <h2 className="text-[18px] font-bold tracking-[-0.01em] text-on-surface">Strong fit for you</h2>
          <p className="mt-1 text-[12px] text-on-surface-variant">
            Based on the requirements stated by providers. Always confirm on the official page.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {matched.map(({ opp, result }) => (
            <Link
              key={opp.id}
              to={`/opportunities/${opp.id}`}
              className="flex flex-col gap-2 border border-line bg-surface-container-lowest p-4 transition-colors hover:border-outline-variant"
            >
              <div className="flex items-center justify-between gap-2">
                <EligibilityBadge verdict={result.verdict} label={result.label} />
                <span className="max-w-[45%] truncate text-[11px] text-tertiary">
                  {shortDeadline(opp.deadline)}
                </span>
              </div>
              <p className="text-[15px] font-semibold leading-5 text-on-surface">{opp.title}</p>
              <p className="line-clamp-1 text-[11px] text-on-surface-variant">{opp.award}</p>
              <ReasonChips reasons={result.reasons} limit={2} />
            </Link>
          ))}
          {matched.length === 0 && (
            <p className="text-[13px] text-on-surface-variant">
              Complete your stage, country and field above to check which opportunities fit you.
            </p>
          )}
        </div>
      </section>
    </div>
  )
}

function Field({
  label,
  value,
  onChange,
  type = 'text',
  step,
  placeholder,
  textarea = false,
}: {
  label: string
  value: string
  onChange: (v: string) => void
  type?: string
  step?: string
  placeholder?: string
  textarea?: boolean
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-[12px] font-medium text-on-surface">{label}</label>
      {textarea ? (
        <textarea
          value={value}
          onChange={(e) => onChange(e.target.value)}
          rows={2}
          placeholder={placeholder}
          className="w-full resize-none rounded-md border border-line bg-white p-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
        />
      ) : (
        <input
          type={type}
          step={step}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className={FIELD_CLASS}
        />
      )}
    </div>
  )
}

function CountryField({
  label,
  value,
  onChange,
}: {
  label: string
  value: string
  onChange: (v: string) => void
}) {
  return (
    <div className="flex flex-col gap-1.5">
      <label className="text-[12px] font-medium text-on-surface">{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={FIELD_CLASS}>
        <option value="">Select a country</option>
        {COUNTRY_OPTIONS.map((country) => (
          <option key={country} value={country}>{country}</option>
        ))}
      </select>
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
    <div className="flex flex-col gap-1.5">
      <label className="text-[12px] font-medium text-on-surface">{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={FIELD_CLASS}>
        {options.map((option) => (
          <option key={option.value} value={option.value}>{option.label}</option>
        ))}
      </select>
    </div>
  )
}
