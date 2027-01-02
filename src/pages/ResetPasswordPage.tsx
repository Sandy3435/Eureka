import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { isSupabaseConfigured, supabase } from '../lib/supabase'
import AuthSplitLayout from '../components/AuthSplitLayout'

const fieldClass =
  'h-11 w-full rounded-lg border border-outline-variant bg-white px-3.5 text-[14px] text-on-surface transition-[border-color,box-shadow] placeholder:text-on-surface-variant/55 focus:border-primary-container focus:outline-none focus:ring-4 focus:ring-primary-container/12'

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

  const content = (
    <>
      <div>
        <h1 className="text-[30px] font-semibold leading-[1.15] tracking-[-0.03em] text-on-surface">
          Choose a new password
        </h1>
        <p className="mt-2 text-[14px] leading-6 text-on-surface-variant">
          Use the link from your reset email, then set a password you will remember.
        </p>
      </div>

      <div className="mt-8">
        {!isSupabaseConfigured ? (
          <p className="rounded-lg border border-error/15 bg-error-container px-3.5 py-2.5 text-[13px] leading-5 text-on-error-container">
            Password reset needs Supabase. Local demo accounts do not have email recovery.
          </p>
        ) : !ready ? (
          <div className="flex h-24 items-center justify-center">
            <span className="material-symbols-outlined animate-spin text-[26px] text-primary-container">
              progress_activity
            </span>
          </div>
        ) : !hasSession && !user ? (
          <div className="flex flex-col gap-4">
            <p className="rounded-lg border border-tertiary/20 bg-tertiary-container px-3.5 py-2.5 text-[13px] leading-5 text-on-tertiary-container">
              This page needs a valid reset link. Open the link from your email, or request a
              new one from the sign-in page.
            </p>
            <Link
              to="/login"
              className="w-fit rounded-sm text-[13px] font-medium text-primary-container hover:text-[#004EC4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2"
            >
              Back to sign in
            </Link>
          </div>
        ) : (
          <form onSubmit={submit} className="flex flex-col gap-5">
            <div className="flex flex-col gap-1.5">
              <label htmlFor="new-password" className="text-[13px] font-medium text-on-surface">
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
                placeholder="Min. 6 characters"
                className={fieldClass}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <label htmlFor="confirm-password" className="text-[13px] font-medium text-on-surface">
                Confirm new password
              </label>
              <input
                id="confirm-password"
                type="password"
                required
                autoComplete="new-password"
                value={confirm}
                onChange={(e) => setConfirm(e.target.value)}
                placeholder="Repeat password"
                className={fieldClass}
              />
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
              {submitting ? 'Updating…' : 'Update password'}
            </button>
          </form>
        )}
      </div>
    </>
  )

  if (user) {
    return (
      <div className="mx-auto flex min-h-[calc(100dvh-8rem)] w-full max-w-[400px] flex-col justify-center pb-12">
        {content}
      </div>
    )
  }

  return (
    <AuthSplitLayout
      statementTitle={
        <>
          Back in
          <br />
          a moment.
        </>
      }
      statementBody="Set a new password and get right back to your saved opportunities and application sprints."
    >
      {content}
    </AuthSplitLayout>
  )
}
