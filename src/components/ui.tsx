import { useState } from 'react'
import type { ReactNode } from 'react'

/* ---------------------------------- Avatar --------------------------------- */

const avatarTones: Record<string, string> = {
  pine: 'bg-primary-fixed text-on-primary-fixed-variant',
  sage: 'bg-secondary-container text-on-secondary-container',
  amber: 'bg-tertiary-fixed text-on-tertiary-fixed',
  slate: 'bg-surface-container text-on-surface-variant',
}

const avatarSizes: Record<string, string> = {
  xs: 'h-5 w-5 text-[10px]',
  sm: 'h-6 w-6 text-[11px]',
  md: 'h-8 w-8 text-label-xs',
  lg: 'h-9 w-9 text-label-sm',
}

export function Avatar({
  name,
  tone = 'pine',
  size = 'md',
}: {
  name: string
  tone?: keyof typeof avatarTones
  size?: keyof typeof avatarSizes
}) {
  const initials = name
    .replace(/^u\//, '')
    .split(/[\s_]+/)
    .map((part) => part[0])
    .filter(Boolean)
    .slice(0, 2)
    .join('')
    .toUpperCase()

  return (
    <div
      className={`flex shrink-0 items-center justify-center rounded-full font-medium ${avatarTones[tone]} ${avatarSizes[size]}`}
      aria-hidden="true"
    >
      {initials || name.slice(0, 1).toUpperCase()}
    </div>
  )
}

/* ----------------------------- Eligibility badge --------------------------- */

const VERDICT_STYLES: Record<string, string> = {
  eligible: 'bg-secondary-container text-on-secondary-container',
  check: 'bg-tertiary-container text-on-tertiary-container',
  not_eligible: 'bg-surface-container-high text-on-surface-variant',
}

const VERDICT_ICONS: Record<string, string> = {
  eligible: 'check_circle',
  check: 'help',
  not_eligible: 'block',
}

export function EligibilityBadge({
  verdict,
  label,
}: {
  verdict: string
  label: string
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium ${
        VERDICT_STYLES[verdict] ?? VERDICT_STYLES.check
      }`}
    >
      <span className="material-symbols-outlined text-[12px]" aria-hidden="true">
        {VERDICT_ICONS[verdict] ?? 'help'}
      </span>
      {label}
    </span>
  )
}

export function ReasonChips({
  reasons,
  limit = 3,
}: {
  reasons: { label: string; state: 'pass' | 'fail' | 'unknown' }[]
  limit?: number
}) {
  const tone = (state: string) =>
    state === 'pass'
      ? 'text-secondary'
      : state === 'fail'
        ? 'text-error'
        : 'text-tertiary'
  const icon = (state: string) =>
    state === 'pass' ? 'check' : state === 'fail' ? 'close' : 'info'
  return (
    <ul className="flex flex-col gap-1">
      {reasons.slice(0, limit).map((r) => (
        <li key={r.label} className="flex items-start gap-1.5 text-[11px] leading-4 text-on-surface-variant">
          <span className={`material-symbols-outlined mt-px text-[13px] ${tone(r.state)}`} aria-hidden="true">
            {icon(r.state)}
          </span>
          <span>{r.label}</span>
        </li>
      ))}
    </ul>
  )
}

/* ------------------------------ Section header ----------------------------- */

export function SectionHeader({
  icon,
  title,
  action,
}: {
  icon?: string
  title: string
  action?: ReactNode
}) {
  return (
    <div className="flex items-baseline justify-between gap-4">
      <div className="flex items-center gap-2">
        {icon && (
          <span
            className="material-symbols-outlined text-[18px] text-on-surface-variant/70"
            aria-hidden="true"
            style={{ fontVariationSettings: "'FILL' 0" }}
          >
            {icon}
          </span>
        )}
        <h3 className="text-[20px] font-bold tracking-[-0.02em] text-on-surface">{title}</h3>
      </div>
      {action}
    </div>
  )
}

export function SeeAllLink({ label, onClick }: { label: string; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="flex items-center gap-0.5 text-[12px] font-semibold text-primary-container transition-colors hover:text-primary"
    >
      {label}
      <span className="material-symbols-outlined text-[15px]" aria-hidden="true">chevron_right</span>
    </button>
  )
}

/* ------------------------------ Progress bar ------------------------------- */

export function ProgressBar({
  value,
  className = '',
}: {
  value: number
  className?: string
}) {
  return (
    <div
      className={`h-1.5 w-full overflow-hidden rounded-full bg-surface-container ${className}`}
      role="progressbar"
      aria-valuenow={value}
      aria-valuemin={0}
      aria-valuemax={100}
    >
      <div
        className="h-full rounded-full bg-primary-container transition-all duration-500 ease-out"
        style={{ width: `${value}%` }}
      />
    </div>
  )
}

/* ------------------------------ Progress ring ------------------------------ */

export function ProgressRing({ value }: { value: number }) {
  return (
    <div className="relative flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-surface-container-low text-primary-container">
      <svg className="h-10 w-10 -rotate-90" viewBox="0 0 36 36">
        <path
          className="stroke-current text-surface-container-highest"
          d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
          fill="none"
          strokeWidth="3"
        />
        <path
          className="stroke-current text-primary-container"
          d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
          fill="none"
          strokeDasharray={`${value}, 100`}
          strokeLinecap="round"
          strokeWidth="3.2"
        />
      </svg>
      <span className="absolute text-[10px] font-bold text-primary">{value}%</span>
    </div>
  )
}

/* -------------------------------- Vote widget ------------------------------ */

export function VoteWidget({ initial }: { initial: number }) {
  const [score, setScore] = useState(initial)
  const [state, setState] = useState<0 | 1 | -1>(0)

  const toggleUp = () => {
    if (state === 1) {
      setState(0)
      setScore((s) => s - 1)
    } else {
      setScore((s) => s + (state === -1 ? 2 : 1))
      setState(1)
    }
  }

  const toggleDown = () => {
    if (state === -1) {
      setState(0)
      setScore((s) => s + 1)
    } else {
      setScore((s) => s - (state === 1 ? 2 : 1))
      setState(-1)
    }
  }

  return (
    <div className="flex min-w-[42px] select-none flex-col items-center justify-center rounded-xl bg-surface-container-low px-2 py-1.5 text-primary">
      <button
        type="button"
        aria-label="Upvote"
        onClick={toggleUp}
        className={`p-0.5 transition-all active:scale-125 ${
          state === 1
            ? 'font-bold text-primary'
            : 'text-on-surface-variant hover:text-primary'
        }`}
      >
        <span className="material-symbols-outlined text-[20px] leading-none">
          keyboard_arrow_up
        </span>
      </button>
      <span
        key={score}
        className="my-0.5 font-label-sm text-label-sm font-bold text-primary"
      >
        {score}
      </span>
      <button
        type="button"
        aria-label="Downvote"
        onClick={toggleDown}
        className={`p-0.5 transition-all active:scale-125 ${
          state === -1
            ? 'font-bold text-error'
            : 'text-on-surface-variant hover:text-error'
        }`}
      >
        <span className="material-symbols-outlined text-[20px] leading-none">
          keyboard_arrow_down
        </span>
      </button>
    </div>
  )
}

/* --------------------------------- Chips ----------------------------------- */

export function FilterChip({
  active,
  onClick,
  children,
}: {
  active: boolean
  onClick: () => void
  children: ReactNode
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`shrink-0 rounded-full px-3.5 py-1.5 font-label-xs text-label-xs font-bold transition-all ${
        active
          ? 'bg-primary-container text-on-primary'
          : 'bg-surface-container-lowest text-on-surface-variant hover:bg-surface-container'
      }`}
    >
      {children}
    </button>
  )
}

/* --------------------------------- Toggle ---------------------------------- */

const toggleSizes = {
  sm: {
    row: 'gap-2 rounded-lg px-1 py-1.5',
    label: 'font-label-xs text-label-xs',
    track: 'h-5 w-9',
    knob: 'h-4 w-4',
    knobOn: 'translate-x-4',
  },
  md: {
    row: 'gap-3 rounded-lg px-1 py-2',
    label: 'font-body-sm text-body-sm',
    track: 'h-6 w-11',
    knob: 'h-5 w-5',
    knobOn: 'translate-x-5',
  },
} as const

export function Toggle({
  label,
  checked,
  onChange,
  size = 'md',
}: {
  label: string
  checked: boolean
  onChange: (v: boolean) => void
  size?: 'sm' | 'md'
}) {
  const s = toggleSizes[size]
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className={`flex w-full items-center justify-between ${s.row} text-left`}
    >
      <span className={`${s.label} text-on-surface`}>{label}</span>
      <span
        className={`relative ${s.track} shrink-0 rounded-full transition-colors ${
          checked ? 'bg-primary-container' : 'bg-surface-container-highest'
        }`}
      >
        <span
          className={`absolute top-0.5 ${s.knob} rounded-full bg-white shadow-sm transition-transform ${
            checked ? s.knobOn : 'translate-x-0.5'
          }`}
        />
      </span>
    </button>
  )
}
