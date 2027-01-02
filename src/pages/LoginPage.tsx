import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import AuthSplitLayout from '../components/AuthSplitLayout'
import { postAuthPath, withNext } from '../lib/navigation'

const fieldClass =
  'h-11 w-full rounded-lg border border-outline-variant bg-white px-3.5 text-[14px] text-on-surface transition-[border-color,box-shadow] placeholder:text-on-surface-variant/55 focus:border-primary-container focus:outline-none focus:ring-4 focus:ring-primary-container/12'

export default function LoginPage() {
  const { user, login, requestPasswordReset } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const next = postAuthPath('login', searchParams.get('next'))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [resetBusy, setResetBusy] = useState(false)

  if (user) return <Navigate to={next} replace />

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setNotice('')
    setSubmitting(true)
    const res = await login(email, password)
    setSubmitting(false)
    if (res.ok) navigate(next, { replace: true })
    else setError(res.error ?? 'Login failed.')
  }

  const handleForgot = async () => {
    setError('')
    setNotice('')
    if (!email.trim()) {
      setError('Enter your email above, then choose “Forgot password?” again.')
      return
    }
    setResetBusy(true)
    const res = await requestPasswordReset(email)
    setResetBusy(false)
    if (!res.ok) {
      setError(res.error ?? 'Could not send the reset email.')
      return
    }
    setNotice('Check your inbox for a password reset link. It expires after a short time.')
  }

  return (
    <AuthSplitLayout
      statementTitle={
        <>
          Right call.
          <br />
          Right guidance.
        </>
      }
      statementBody="Track vetted scholarships, fellowships, and grants — and join focused Eureka Sprints when you are ready to submit."
      footerNote="Admin or mentor? Use your access code during sign-up or from your profile."
    >
      <div>
        <h1 className="text-[30px] font-semibold leading-[1.15] tracking-[-0.03em] text-on-surface">
          Welcome back
        </h1>
        <p className="mt-2 text-[14px] leading-6 text-on-surface-variant">
          Sign in to continue your applications.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="mt-8 flex flex-col gap-5">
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

        <div className="flex flex-col gap-1.5">
          <div className="flex items-center justify-between gap-3">
            <label htmlFor="password" className="text-[13px] font-medium text-on-surface">
              Password
            </label>
            <button
              type="button"
              onClick={handleForgot}
              disabled={resetBusy}
              className="rounded-sm text-[12px] font-medium text-primary-container transition-colors hover:text-[#004EC4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2 disabled:opacity-60"
            >
              {resetBusy ? 'Sending…' : 'Forgot password?'}
            </button>
          </div>
          <div className="relative">
            <input
              id="password"
              type={showPassword ? 'text' : 'password'}
              required
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              className={`${fieldClass} pr-11`}
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              aria-pressed={showPassword}
              className="absolute inset-y-0 right-0 flex w-11 items-center justify-center rounded-r-lg text-on-surface-variant transition-colors hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary-container"
            >
              <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                {showPassword ? 'visibility_off' : 'visibility'}
              </span>
            </button>
          </div>
        </div>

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
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      <p className="mt-6 text-[13px] text-on-surface-variant">
        New here?{' '}
        <Link
          to={withNext('/signup', next !== '/' ? next : undefined)}
          className="rounded-sm font-medium text-primary-container hover:text-[#004EC4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2"
        >
          Create an account
        </Link>
      </p>
    </AuthSplitLayout>
  )
}
