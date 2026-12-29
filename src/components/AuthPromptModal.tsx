import { useEffect, useId, useRef } from 'react'
import { Link } from 'react-router-dom'
import { withNext } from '../lib/navigation'

export type AuthPromptVariant = 'apply' | 'save'

interface AuthPromptModalProps {
  open: boolean
  onClose: () => void
  variant?: AuthPromptVariant
  opportunityTitle?: string
  opportunityId?: string
  /** Where to send the user after signing in / creating an account. */
  nextPath?: string
}

const CONTENT: Record<
  AuthPromptVariant,
  { icon: string; title: string; lead: string; bullets: string[] }
> = {
  apply: {
    icon: 'send',
    title: 'Apply for this opportunity',
    lead: 'Create a free Eureka account to apply, check your eligibility and get help with your application.',
    bullets: [
      'Check eligibility against your profile',
      'Save and track deadlines',
      'Get guidance and application support',
      'Apply with a checklist at hand',
    ],
  },
  save: {
    icon: 'bookmark',
    title: 'Save this opportunity',
    lead: 'Join students finding scholarships, fellowships and grants on Eureka. Create a free account to save opportunities and keep track of deadlines.',
    bullets: [
      'Save opportunities in one place',
      'Personalised eligibility matches',
      'Deadline reminders and tracking',
      'Application guidance and free sprints',
    ],
  },
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'

export default function AuthPromptModal({
  open,
  onClose,
  variant = 'apply',
  opportunityTitle,
  opportunityId,
  nextPath,
}: AuthPromptModalProps) {
  const titleId = useId()
  const cardRef = useRef<HTMLDivElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  })

  useEffect(() => {
    if (!open) return

    const previouslyFocused = document.activeElement as HTMLElement | null
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    closeButtonRef.current?.focus()

    const focusables = () => {
      const card = cardRef.current
      if (!card) return []
      return Array.from(card.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR)).filter(
        (el) => el.getClientRects().length > 0,
      )
    }

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        onCloseRef.current()
        return
      }
      if (event.key !== 'Tab') return
      const items = focusables()
      if (!items.length) return
      const first = items[0]
      const last = items[items.length - 1]
      const active = document.activeElement
      if (event.shiftKey) {
        if (active === first || !cardRef.current?.contains(active)) {
          event.preventDefault()
          last.focus()
        }
      } else if (active === last || !cardRef.current?.contains(active)) {
        event.preventDefault()
        first.focus()
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
      previouslyFocused?.focus?.()
    }
  }, [open])

  if (!open) return null

  const content = CONTENT[variant]

  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center font-sans">
      <div
        className="absolute inset-0 bg-primary/60"
        onClick={onClose}
        aria-hidden="true"
      />
      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        data-opportunity-id={opportunityId}
        className="relative max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-[400px] overflow-y-auto rounded-xl border border-line bg-surface-container-lowest p-5 shadow-md"
      >
        <button
          ref={closeButtonRef}
          type="button"
          onClick={onClose}
          aria-label="Close"
          className="absolute right-2 top-2 flex h-10 w-10 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
            close
          </span>
        </button>

        <div className="flex items-start gap-3 pr-9">
          <span
            className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary-fixed text-primary-container"
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-[20px]">{content.icon}</span>
          </span>
          <div className="min-w-0">
            <h2
              id={titleId}
              className="text-balance text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface"
            >
              {content.title}
            </h2>
            {variant === 'apply' && opportunityTitle && (
              <p className="mt-1 line-clamp-2 text-[12px] leading-5 text-on-surface-variant">
                {opportunityTitle}
              </p>
            )}
          </div>
        </div>

        <p className="mt-4 text-pretty text-[13px] leading-6 text-on-surface-variant">
          {content.lead}
        </p>

        <ul className="mt-4 flex flex-col gap-2.5">
          {content.bullets.map((bullet) => (
            <li key={bullet} className="flex items-start gap-2.5 text-[13px] leading-5 text-on-surface">
              <span
                className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-primary-container"
                aria-hidden="true"
              >
                <span className="material-symbols-outlined text-[13px]">check</span>
              </span>
              <span>{bullet}</span>
            </li>
          ))}
        </ul>

        <Link
          to={withNext('/signup', nextPath)}
          className="mt-5 flex h-10 w-full items-center justify-center rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        >
          Create free account
        </Link>
        <Link
          to={withNext('/login', nextPath)}
          className="mt-2 flex h-10 w-full items-center justify-center gap-1.5 rounded-md border border-line bg-surface-container-lowest px-4 text-[13px] font-semibold text-on-surface transition-colors hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
        >
          Log in instead
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
            arrow_forward
          </span>
        </Link>
        <p className="mt-3 text-center text-[11px] leading-4 text-on-surface-variant">
          Sign up takes less than 2 minutes
        </p>
      </div>
    </div>
  )
}
