import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { COUNTRY_OPTIONS } from '../lib/countries'
import { safeNextPath } from '../lib/navigation'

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

const FIELD_CLASS =
  'h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed'

export default function OnboardingPage() {
  const { profile, updateProfile } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const nextPath = safeNextPath(searchParams.get('next'), '/')

  const [educationLevel, setEducationLevel] = useState(profile?.educationLevel ?? '')
  const [countryOfResidence, setCountryOfResidence] = useState(profile?.countryOfResidence ?? '')
  const [countryOfOrigin, setCountryOfOrigin] = useState(profile?.countryOfOrigin ?? '')
  const [nationality, setNationality] = useState(profile?.nationality ?? '')
  const [intendedMajor, setIntendedMajor] = useState(profile?.intendedMajor ?? '')
  const [customMajor, setCustomMajor] = useState(
    profile?.intendedMajor && !FIELDS.includes(profile.intendedMajor) ? profile.intendedMajor : '',
  )
  const [interests, setInterests] = useState<string[]>(profile?.interests ?? [])
  const [birthYear, setBirthYear] = useState(profile?.birthYear?.toString() ?? '')
  const [gender, setGender] = useState(profile?.gender ?? '')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  if (!profile) {
    return (
      <div className="mx-auto w-full max-w-[640px] py-10 text-center">
        <p className="text-[13px] text-on-surface-variant">Loading your profile…</p>
      </div>
    )
  }

  const toggleInterest = (i: string) =>
    setInterests((prev) => (prev.includes(i) ? prev.filter((x) => x !== i) : [...prev, i]))

  const save = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    const field = intendedMajor === 'Other' ? customMajor.trim() : intendedMajor
    if (!educationLevel) return setError('Choose your current stage.')
    if (!countryOfResidence) return setError('Choose the country where you currently live.')
    if (!nationality) return setError('Choose your nationality.')
    if (!field) return setError('Choose or type your field of interest.')
    if (interests.length === 0) return setError('Pick at least one interest so we can rank opportunities.')
    if (birthYear) {
      const y = Number(birthYear)
      const current = new Date().getFullYear()
      if (!Number.isInteger(y) || y < 1940 || y > current) return setError('Enter a valid birth year.')
    }
    setBusy(true)
    const res = await updateProfile({
      ...profile,
      educationLevel,
      countryOfResidence,
      countryOfOrigin: countryOfOrigin || countryOfResidence,
      nationality,
      intendedMajor: field,
      interests,
      birthYear: birthYear ? Number(birthYear) : null,
      gender,
    })
    setBusy(false)
    if (!res.ok) {
      setError(res.error ?? 'Could not save your profile. Please try again.')
      return
    }
    navigate(nextPath, { replace: true })
  }

  return (
    <div className="mx-auto flex w-full max-w-[700px] flex-col gap-6 pb-12">
      <header className="pt-2">
        <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-primary-container">
          Set up your profile
        </p>
        <h1 className="mt-2 text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">
          Let&apos;s check what you&apos;re eligible for.
        </h1>
        <p className="mt-2 max-w-[56ch] text-[13px] leading-6 text-on-surface-variant">
          We use these answers to check opportunities against each provider&apos;s stated rules.
          Nothing here is shared with other students, and you can edit it any time.
        </p>
      </header>

      <form onSubmit={save} className="flex flex-col gap-6">
        <section className="flex flex-col gap-4 border-t border-line pt-5">
          <h2 className="text-[16px] font-bold text-on-surface">Study & stage</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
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
            {intendedMajor === 'Other' && (
              <div className="flex flex-col gap-1.5 sm:col-span-2">
                <label className="text-[12px] font-medium text-on-surface">Specify your field</label>
                <input
                  value={customMajor}
                  onChange={(e) => setCustomMajor(e.target.value)}
                  placeholder="e.g. Public health, Architecture, Agriculture"
                  className={FIELD_CLASS}
                />
              </div>
            )}
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Birth year (optional)</label>
              <input
                type="number"
                value={birthYear}
                onChange={(e) => setBirthYear(e.target.value)}
                placeholder="2004"
                className={FIELD_CLASS}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Gender (optional)</label>
              <select value={gender} onChange={(e) => setGender(e.target.value)} className={FIELD_CLASS}>
                <option value="">Prefer not to say</option>
                <option value="female">Female</option>
                <option value="male">Male</option>
              </select>
            </div>
          </div>
        </section>

        <section className="flex flex-col gap-4 border-t border-line pt-5">
          <h2 className="text-[16px] font-bold text-on-surface">Where you&apos;re applying from</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Country of residence</label>
              <select
                value={countryOfResidence}
                onChange={(e) => {
                  setCountryOfResidence(e.target.value)
                  if (!countryOfOrigin) setCountryOfOrigin(e.target.value)
                }}
                className={FIELD_CLASS}
              >
                <option value="">Select a country</option>
                {COUNTRY_OPTIONS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Country of origin</label>
              <select
                value={countryOfOrigin}
                onChange={(e) => setCountryOfOrigin(e.target.value)}
                className={FIELD_CLASS}
              >
                <option value="">Select a country</option>
                {COUNTRY_OPTIONS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
            <div className="flex flex-col gap-1.5">
              <label className="text-[12px] font-medium text-on-surface">Nationality</label>
              <select
                value={nationality}
                onChange={(e) => setNationality(e.target.value)}
                className={FIELD_CLASS}
              >
                <option value="">Select a country</option>
                {COUNTRY_OPTIONS.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>
          </div>
        </section>

        <section className="flex flex-col gap-3 border-t border-line pt-5">
          <div>
            <h2 className="text-[16px] font-bold text-on-surface">What are you interested in?</h2>
            <p className="mt-1 text-[12px] text-on-surface-variant">Pick as many as apply.</p>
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

        {error && (
          <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">
            {error}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-4 border-t border-line pt-5">
          <button
            type="submit"
            disabled={busy}
            className="flex h-11 items-center justify-center gap-1.5 rounded-md bg-primary-container px-5 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 disabled:opacity-60"
          >
            {busy ? 'Saving…' : 'Save & see my opportunities'}
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
          </button>
          <button
            type="button"
            onClick={() => navigate(nextPath, { replace: true })}
            className="text-[12px] font-medium text-on-surface-variant hover:text-on-surface"
          >
            I&apos;ll do this later
          </button>
        </div>
      </form>
    </div>
  )
}
