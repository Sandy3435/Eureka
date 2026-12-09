import { useEffect, useRef, useState } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getUnreadCount, NOTIFICATIONS_EVENT } from '../lib/platformStore'
import Logo from './Logo'

function useUnreadCount(): number {
  const { user } = useAuth()
  const [count, setCount] = useState(() => (user ? getUnreadCount(user.id) : 0))
  useEffect(() => {
    const update = () => setCount(user ? getUnreadCount(user.id) : 0)
    update()
    window.addEventListener(NOTIFICATIONS_EVENT, update)
    return () => window.removeEventListener(NOTIFICATIONS_EVENT, update)
  }, [user])
  return count
}

interface SidebarProps {
  open: boolean
  onClose: () => void
}

interface NavItem {
  to: string
  label: string
  icon: string
  /** Match the route exactly — needed for the Home item on "/". */
  end?: boolean
}

interface NavGroup {
  label?: string
  items: NavItem[]
}

function navGroupsForRole(role: string): NavGroup[] {
  if (role === 'admin') {
    return [
      {
        items: [
          { to: '/admin', label: 'Admin Dashboard', icon: 'admin_panel_settings' },
        ],
      },
      {
        label: 'Explore',
        items: [
          { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
          { to: '/sprints', label: 'Sprints', icon: 'school' },
          { to: '/services', label: 'Services', icon: 'handshake' },
          { to: '/courses', label: 'Resource Hub', icon: 'library_books' },
        ],
      },
    ]
  }

  if (role === 'mentor') {
    return [
      {
        items: [{ to: '/mentor', label: 'Mentor Dashboard', icon: 'school' }],
      },
      {
        label: 'Explore',
        items: [
          { to: '/sprints', label: 'My Sprints', icon: 'groups' },
          { to: '/services', label: 'Bookings', icon: 'calendar_month' },
        ],
      },
    ]
  }

  return [
    { items: [{ to: '/', label: 'Home', icon: 'dashboard', end: true }] },
    {
      label: 'Explore',
      items: [
        { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
        { to: '/sprints', label: 'Sprints', icon: 'school' },
        { to: '/services', label: 'Services', icon: 'handshake' },
        { to: '/courses', label: 'Resource Hub', icon: 'library_books' },
      ],
    },
  ]
}

const NOTIFICATIONS_ITEM: NavItem = {
  to: '/notifications',
  label: 'Notifications',
  icon: 'notifications',
}

export default function Sidebar({ open, onClose }: SidebarProps) {
  const { user } = useAuth()
  const role = user?.role ?? 'student'
  const groups = navGroupsForRole(role)
  const drawerRef = useRef<HTMLElement>(null)
  const onCloseRef = useRef(onClose)

  useEffect(() => {
    onCloseRef.current = onClose
  })

  /* Drawer behaviour: lock page scroll, trap focus, close on Escape. */
  useEffect(() => {
    if (!open) return
    const panel = drawerRef.current
    if (!panel) return

    const previouslyFocused = document.activeElement as HTMLElement | null
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    const focusables = () =>
      Array.from(
        panel.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
        ),
      ).filter((el) => el.getClientRects().length > 0)

    focusables()[0]?.focus()

    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onCloseRef.current()
        return
      }
      if (e.key !== 'Tab') return
      const items = focusables()
      if (!items.length) return
      const first = items[0]
      const last = items[items.length - 1]
      if (e.shiftKey && document.activeElement === first) {
        e.preventDefault()
        last.focus()
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault()
        first.focus()
      }
    }

    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = previousOverflow
      previouslyFocused?.focus?.()
    }
  }, [open])

  return (
    <>
      {/* Mobile / tablet drawer */}
      <div
        className={`fixed inset-0 z-50 md:hidden ${open ? '' : 'pointer-events-none'}`}
        role="dialog"
        aria-modal="true"
        aria-label="Main navigation"
        aria-hidden={!open}
        inert={!open}
      >
        <div
          className={`absolute inset-0 bg-primary/30 backdrop-blur-sm transition-opacity duration-300 ${
            open ? 'opacity-100' : 'opacity-0'
          }`}
          onClick={onClose}
        />

        <aside
          ref={drawerRef}
          className={`absolute inset-y-0 left-0 flex w-[286px] max-w-[86vw] flex-col overflow-hidden border-r border-line bg-surface-container-lowest transition-transform duration-300 ease-out ${
            open ? 'translate-x-0' : '-translate-x-full'
          }`}
        >
          <SidebarBody
            groups={groups}
            role={role}
            onNavigate={onClose}
            showClose
            touch
          />
        </aside>
      </div>

      {/* Persistent desktop sidebar */}
      <DesktopSidebar groups={groups} role={role} />
    </>
  )
}

function DesktopSidebar({ groups, role }: { groups: NavGroup[]; role: string }) {
  return (
    <aside className="fixed bottom-3 left-3 top-3 z-40 hidden w-[264px] flex-col overflow-hidden rounded-2xl border border-line bg-surface-container-lowest shadow-md md:flex">
      <div className="flex shrink-0 items-center justify-between px-5 pb-4 pt-5">
        <Link
          to="/"
          aria-label="Eureka home"
          className="rounded-md transition-opacity hover:opacity-80"
        >
          <Logo size="md" withWordmark />
        </Link>
        <RoleChip role={role} />
      </div>

      <div className="shrink-0 border-t border-line" />

      <SidebarNav groups={groups} />

      <SidebarFooter />
    </aside>
  )
}

function SidebarBody({
  groups,
  role,
  onNavigate,
  showClose = false,
  touch = false,
}: {
  groups: NavGroup[]
  role: string
  onNavigate?: () => void
  showClose?: boolean
  touch?: boolean
}) {
  return (
    <>
      <div className="flex shrink-0 items-center justify-between px-4 pb-4 pt-4">
        <div className="flex items-center gap-2">
          <Link
            to="/"
            aria-label="Eureka home"
            onClick={onNavigate}
            className="rounded-md transition-opacity hover:opacity-80"
          >
            <Logo size="md" withWordmark />
          </Link>
          <RoleChip role={role} />
        </div>
        {showClose && (
          <button
            type="button"
            onClick={onNavigate}
            aria-label="Close navigation menu"
            className="flex h-9 w-9 items-center justify-center rounded-lg text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              close
            </span>
          </button>
        )}
      </div>

      <div className="shrink-0 border-t border-line" />

      <SidebarNav groups={groups} onNavigate={onNavigate} touch={touch} />

      <SidebarFooter onNavigate={onNavigate} touch={touch} />
    </>
  )
}

function RoleChip({ role }: { role: string }) {
  if (role === 'student') return null
  return (
    <span className="rounded-md bg-primary-fixed px-1.5 py-1 text-[10px] font-semibold capitalize leading-none text-on-primary-fixed-variant">
      {role}
    </span>
  )
}

function SidebarNav({
  groups,
  onNavigate,
  touch = false,
}: {
  groups: NavGroup[]
  onNavigate?: () => void
  touch?: boolean
}) {
  return (
    <nav
      aria-label="Main"
      className="flex min-h-0 flex-1 flex-col gap-7 overflow-y-auto px-3 py-4"
    >
      {groups.map((group, index) => (
        <div key={group.label ?? `group-${index}`} className="flex flex-col gap-0.5">
          {group.label && (
            <p className="px-2.5 pb-1 text-[11px] font-medium text-on-surface-variant/80">
              {group.label}
            </p>
          )}
          {group.items.map((item) => (
            <SidebarLink key={item.to} item={item} onNavigate={onNavigate} touch={touch} />
          ))}
        </div>
      ))}
    </nav>
  )
}

function SidebarLink({
  item,
  onNavigate,
  touch = false,
  unread = 0,
}: {
  item: NavItem
  onNavigate?: () => void
  touch?: boolean
  unread?: number
}) {
  const showDot = unread > 0

  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onNavigate}
      className={({ isActive }) =>
        `group flex ${touch ? 'h-11' : 'h-10'} shrink-0 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-fixed-dim ${
          isActive
            ? 'bg-primary-fixed text-on-primary-fixed-variant'
            : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
        }`
      }
    >
      {({ isActive }) => (
        <>
          <span
            className="material-symbols-outlined shrink-0 text-[19px]"
            aria-hidden="true"
            style={{ fontVariationSettings: isActive ? "'FILL' 1" : "'FILL' 0" }}
          >
            {item.icon}
          </span>
          <span className="truncate">{item.label}</span>
          {showDot && (
            <span
              className="ml-auto h-1.5 w-1.5 shrink-0 rounded-full bg-primary-container"
              aria-label={`${unread} unread notifications`}
            />
          )}
        </>
      )}
    </NavLink>
  )
}

function SidebarFooter({
  onNavigate,
  touch = false,
}: {
  onNavigate?: () => void
  touch?: boolean
}) {
  const { user, logout } = useAuth()
  const unread = useUnreadCount()

  return (
    <div className="shrink-0 border-t border-line p-3">
      <SidebarLink
        item={NOTIFICATIONS_ITEM}
        onNavigate={onNavigate}
        touch={touch}
        unread={unread}
      />

      <div className="mt-1 flex items-center gap-1">
        <Link
          to="/profile"
          onClick={onNavigate}
          aria-label="Open profile"
          className={`flex min-w-0 flex-1 items-center gap-2.5 rounded-lg px-2.5 transition-colors hover:bg-surface-container-low ${
            touch ? 'h-12' : 'h-11'
          }`}
        >
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-[11px] font-semibold text-on-primary-fixed-variant">
            {(user?.name ?? 'E').slice(0, 1).toUpperCase()}
          </span>
          <span className="min-w-0">
            <span className="block truncate text-[12px] font-medium leading-4 text-on-surface">
              {user?.name ?? 'Guest'}
            </span>
            <span className="block truncate text-[11px] capitalize leading-4 text-on-surface-variant">
              {user?.role ?? 'visitor'}
            </span>
          </span>
        </Link>

        <button
          type="button"
          onClick={() => {
            logout()
            onNavigate?.()
          }}
          aria-label="Sign out"
          title="Sign out"
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[18px]" aria-hidden="true">
            logout
          </span>
        </button>
      </div>
    </div>
  )
}
