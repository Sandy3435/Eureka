import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { isSupabaseConfigured, supabase } from '../lib/supabase'
import Logo from '../components/Logo'

const fieldClass =
  'h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed'

export default function ResetPasswordPage() {
  const { user, updatePassword } = useAuth()
  const navigate = useNavigate()
  const [ready, setReady] = useState(!isSupabaseConfigured)
  const [hasSession, setHasSession] = useState(false)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!isSupabaseConfigured) return
    let cancelled = false
    supabase.auth.getSession().then(({ data }) => {
      if (cancelled) return
      setHasSession(Boolean(data.session))
      setReady(true)
    })
    return () => {
      cancelled = true
    }
  }, [])

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setNotice('')
    if (password.length < 6) {
      setError('Password must be at least 6 characters.')
      return
    }
    if (password !== confirm) {
      setError('Passwords do not match.')
      return
    }
    setSubmitting(true)
    const res = await updatePassword(password)
    setSubmitting(false)
    if (!res.ok) {
      setError(res.error ?? 'Could not update your password.')
      return
    }
    setPassword('')
    setConfirm('')
    setNotice('Password updated. Taking you to your home page…')
    window.setTimeout(() => navigate('/'), 900)
  }

  return (
    <div className="mx-auto flex min-h-[calc(100dvh-5rem)] w-full max-w-[400px] flex-col justify-center pb-16">
      <div className="mb-8">
        <Link to="/" aria-label="Eureka home" className="w-fit">
          <Logo size="md" withWordmark />
        </Link>
        <h1 className="mt-7 text-[28px] font-bold tracking-[-0.03em] text-on-surface">
          Choose a new password
        </h1>
        <p className="mt-1 text-[13px] leading-6 text-on-surface-variant">
          Use the link from your reset email, then set a password you will remember.
        </p>
      </div>

      {!isSupabaseConfigured ? (
        <p className="rounded-md border border-error/15 bg-error-container px-3 py-2 text-[12px] text-on-error-container">
          Password reset needs Supabase. Local demo accounts do not have email recovery.
        </p>
      ) : !ready ? (
        <div className="flex h-24 items-center justify-center">
          <span className="material-symbols-outlined animate-spin text-[26px] text-primary">
            progress_activity
          </span>
        </div>
      ) : !hasSession && !user ? (
        <div className="flex flex-col gap-3">
          <p className="rounded-md border border-tertiary/20 bg-tertiary-container px-3 py-2 text-[12px] text-on-tertiary-container">
            This page needs a valid reset link. Open the link from your email, or request a
            new one from the sign-in page.
          </p>
          <Link
            to="/login"
            className="text-[12px] font-medium text-primary-container hover:text-primary"
          >
            Back to sign in
          </Link>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="new-password" className="text-[12px] font-medium text-on-surface">
              New password
            </label>
            <input
              id="new-password"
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
            <label htmlFor="confirm-password" className="text-[12px] font-medium text-on-surface">
              Confirm new password
            </label>
            <input
              id="confirm-password"
              type="password"
              required
              autoComplete="new-password"
              value={confirm}
              onChange={(e) => setConfirm(e.target.value)}
              placeholder="••••••••"
              className={fieldClass}
            />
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
            {submitting ? 'Updating…' : 'Update password'}
          </button>
        </form>
      )}
    </div>
  )
}
