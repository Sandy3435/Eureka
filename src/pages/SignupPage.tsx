import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import AuthSplitLayout from '../components/AuthSplitLayout'
import { postAuthPath, safeNextPath, withNext } from '../lib/navigation'

const fieldClass =
  'h-11 w-full rounded-lg border border-outline-variant bg-white px-3.5 text-[14px] text-on-surface transition-[border-color,box-shadow] placeholder:text-on-surface-variant/55 focus:border-primary-container focus:outline-none focus:ring-4 focus:ring-primary-container/12'

export default function SignupPage() {
  const { user, signup } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const next = safeNextPath(searchParams.get('next'), '')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [adminCode, setAdminCode] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const onboardingPath = postAuthPath('signup', next)

  if (user) return <Navigate to={postAuthPath('signup', next)} replace />

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setNotice('')
    if (password !== confirm) {
      setError('Passwords do not match.')
      return
    }
    setSubmitting(true)
    const res = await signup({ name, email, password, adminCode })
    setSubmitting(false)
    if (!res.ok) {
      setError(res.error ?? 'Signup failed.')
      return
    }
    if (res.needsConfirmation) {
      setNotice('Account created. Check your email to confirm it, then sign in.')
      return
    }
    if (res.warning) {
      window.alert(res.warning)
    }
    navigate(onboardingPath, { replace: true })
  }

  return (
    <AuthSplitLayout
      statementTitle={
        <>
          Less searching.
          <br />
          Better applications.
        </>
      }
      statementBody="Save opportunities matched to your profile, track every deadline, and build stronger submissions with Eureka Sprints."
    >
      <div>
        <h1 className="text-[30px] font-semibold leading-[1.15] tracking-[-0.03em] text-on-surface">
          Create your account
        </h1>
        <p className="mt-2 text-[14px] leading-6 text-on-surface-variant">
          Start saving opportunities and tracking deadlines.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="mt-7 flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="name" className="text-[13px] font-medium text-on-surface">
            Full name
          </label>
          <input
            id="name"
            type="text"
            required
            autoComplete="name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Maya Chen"
            className={fieldClass}
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="email" className="text-[13px] font-medium text-on-surface">
            Email
          </label>
          <input
            id="email"
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="you@example.com"
            className={fieldClass}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-[13px] font-medium text-on-surface">
              Password
            </label>
            <div className="relative">
              <input
                id="password"
                type={showPassword ? 'text' : 'password'}
                required
                minLength={6}
                autoComplete="new-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min. 6 characters"
                className={`${fieldClass} pr-10`}
              />
              <button
                type="button"
                onClick={() => setShowPassword((prev) => !prev)}
                aria-label={showPassword ? 'Hide passwords' : 'Show passwords'}
                aria-pressed={showPassword}
                className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-lg text-on-surface-variant transition-colors hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary-container"
              >
                <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
                  {showPassword ? 'visibility_off' : 'visibility'}
                </span>
              </button>
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="confirm" className="text-[13px] font-medium text-on-surface">
              Confirm password
            </label>
            <input
              id="confirm"
              type={showPassword ? 'text' : 'password'}
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="Repeat password"
              className={fieldClass}
            />
          </div>
        </div>

        <details className="group">
          <summary className="w-fit cursor-pointer list-none rounded-sm text-[13px] font-medium text-primary-container transition-colors hover:text-[#004EC4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2">
            I have an access code
          </summary>
          <div className="mt-2.5 flex flex-col gap-1.5">
            <label htmlFor="code" className="text-[13px] font-medium text-on-surface">
              Access code
            </label>
            <input
              id="code"
              type="text"
              value={adminCode}
              onChange={(e) => setAdminCode(e.target.value)}
              placeholder="Admin or mentor code"
              className={fieldClass}
            />
            <p className="text-[12px] text-on-surface-variant">
              Used to create an admin or mentor account.
            </p>
          </div>
        </details>

        {error && (
          <p
            role="alert"
            className="rounded-lg border border-error/15 bg-error-container px-3.5 py-2.5 text-[13px] leading-5 text-on-error-container"
          >
            {error}
          </p>
        )}
        {notice && (
          <p
            role="status"
            className="rounded-lg border border-secondary/20 bg-secondary-container px-3.5 py-2.5 text-[13px] leading-5 text-on-secondary-container"
          >
            {notice}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="mt-1 flex h-11 w-full items-center justify-center rounded-lg bg-primary-container text-[14px] font-medium text-white transition-[background-color,transform] hover:bg-[#0052CC] active:translate-y-px focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2 disabled:opacity-60"
        >
          {submitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>

      <p className="mt-6 text-[13px] text-on-surface-variant">
        Already have an account?{' '}
        <Link
          to={withNext('/login', next || undefined)}
          className="rounded-sm font-medium text-primary-container hover:text-[#004EC4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2"
        >
          Sign in
        </Link>
      </p>
    </AuthSplitLayout>
  )
}
