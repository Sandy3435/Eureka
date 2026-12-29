import { useState } from 'react'
import { Link, Navigate, useNavigate, useSearchParams } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import Logo from '../components/Logo'
import { postAuthPath, safeNextPath, withNext } from '../lib/navigation'

const fieldClass =
  'h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed'

export default function SignupPage() {
  const { user, signup } = useAuth()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const next = safeNextPath(searchParams.get('next'), '')
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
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
      // The account exists and is signed in; surface the warning briefly.
      window.alert(res.warning)
    }
    navigate(onboardingPath, { replace: true })
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-5rem)] w-full max-w-[400px] flex-col justify-center pb-16">
      <div className="mb-8">
        <Link to="/" aria-label="Eureka home" className="w-fit">
          <Logo size="md" withWordmark />
        </Link>
        <h1 className="mt-7 text-[28px] font-bold tracking-[-0.03em] text-on-surface">
          Create your account
        </h1>
        <p className="mt-1 text-[13px] leading-6 text-on-surface-variant">
          Start matching opportunities and tracking applications.
        </p>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div className="flex flex-col gap-1.5">
          <label htmlFor="name" className="text-[12px] font-medium text-on-surface">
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
            className={fieldClass}
          />
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="password" className="text-[12px] font-medium text-on-surface">
              Password
            </label>
            <input
              id="password"
              type="password"
              required
              minLength={6}
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
              className={fieldClass}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label htmlFor="confirm" className="text-[12px] font-medium text-on-surface">
              Confirm password
            </label>
            <input
              id="confirm"
              type="password"
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="••••••••"
              className={fieldClass}
            />
          </div>
        </div>

        <details className="group">
          <summary className="cursor-pointer list-none text-[12px] font-medium text-primary-container hover:text-primary">
            I have an access code
          </summary>
          <div className="mt-2 flex flex-col gap-1.5">
            <label htmlFor="code" className="text-[12px] font-medium text-on-surface">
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
            <p className="text-[11px] text-on-surface-variant">
              Used to create an admin or mentor account.
            </p>
          </div>
        </details>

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
          {submitting ? 'Creating account…' : 'Create account'}
        </button>
      </form>

      <p className="mt-5 text-[12px] text-on-surface-variant">
        Already have an account?{' '}
        <Link
          to={withNext('/login', next || undefined)}
          className="font-medium text-primary-container hover:text-primary"
        >
          Sign in
        </Link>
      </p>
    </div>
  )
}
