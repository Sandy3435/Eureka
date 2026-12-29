import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import Logo from '../components/Logo'
import { postAuthPath, withNext } from '../lib/navigation'

export default function LoginPage() {
  const { user, login, requestPasswordReset } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const next = postAuthPath('login', searchParams.get('next'))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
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
    <div className="mx-auto flex min-h-[calc(100dvh-5rem)] w-full max-w-[360px] flex-col justify-center pb-16">
      <div className="mb-8">
        <Link to="/" aria-label="Eureka home" className="w-fit">
          <Logo size="md" withWordmark />
        </Link>
        <h1 className="mt-7 text-[28px] font-bold tracking-[-0.03em] text-on-surface">
          Welcome back
        </h1>
        <p className="mt-1 text-[13px] leading-6 text-on-surface-variant">
          Sign in to continue your applications.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="email" className="text-[12px] font-medium text-on-surface">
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
            className="h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
          />
        </div>

        <div className="flex flex-col gap-1.5">
          <label htmlFor="password" className="text-[12px] font-medium text-on-surface">
            Password
          </label>
          <input
            id="password"
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="••••••••"
            className="h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
          />
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleForgot}
            disabled={resetBusy}
            className="-mt-1 text-[12px] font-medium text-primary-container transition-colors hover:text-primary disabled:opacity-60"
          >
            {resetBusy ? 'Sending…' : 'Forgot password?'}
          </button>
        </div>

        {error && (
          <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">
            {error}
          </p>
        )}
        {notice && (
          <p className="rounded-md border border-secondary/20 bg-secondary-container px-3 py-2 text-[12px] text-on-secondary-container">
            {notice}
          </p>
        )}

        <button
          type="submit"
          disabled={submitting}
          className="mt-1 flex h-10 w-full items-center justify-center rounded-md bg-primary-container text-[13px] font-medium text-white transition-opacity hover:opacity-95 disabled:opacity-60"
        >
          {submitting ? 'Signing in…' : 'Sign in'}
        </button>
      </form>

      <p className="mt-5 text-[12px] text-on-surface-variant">
        New here?{' '}
        <Link
          to={withNext('/signup', next !== '/' ? next : undefined)}
          className="font-medium text-primary-container hover:text-primary"
        >
          Create an account
        </Link>
      </p>

      <p className="mt-10 text-[11px] leading-5 text-on-surface-variant/80">
        Admin and mentor roles need an access code. You can enter it during sign-up or later
        from your profile.
      </p>
    </div>
  )
}
