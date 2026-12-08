import { useEffect, useState } from 'react'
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

export default function Sidebar({ open, onClose }: SidebarProps) {
  const { user } = useAuth()
  const role = user?.role ?? 'student'

  const studentItems = [
    { to: '/', label: 'Home', icon: 'dashboard' },
    { to: '/sprints', label: 'Sprints', icon: 'school' },
    { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
    { to: '/services', label: 'Services', icon: 'handshake' },
    { to: '/courses', label: 'Resource Hub', icon: 'library_books' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
  ]
  const mentorItems = [
    { to: '/mentor', label: 'Mentor Dashboard', icon: 'school' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
    { to: '/sprints', label: 'My Sprints', icon: 'groups' },
    { to: '/services', label: 'Bookings', icon: 'calendar_month' },
  ]
  const adminItems = [
    { to: '/admin', label: 'Admin Dashboard', icon: 'admin_panel_settings' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
    { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
    { to: '/courses', label: 'Resource Hub', icon: 'library_books' },
    { to: '/sprints', label: 'Sprints', icon: 'school' },
    { to: '/services', label: 'Services', icon: 'handshake' },
  ]
  const navItems =
    role === 'admin' ? adminItems : role === 'mentor' ? mentorItems : studentItems

  return (
    <>
      {/* Mobile / tablet drawer */}
      <div
        className={`fixed inset-0 z-50 md:hidden ${open ? '' : 'pointer-events-none'}`}
        role="dialog"
        aria-modal="true"
        aria-label="Main navigation"
      >
        {/* Backdrop */}
        <div
          className={`absolute inset-0 bg-primary/30 backdrop-blur-sm transition-opacity duration-300 ${
            open ? 'opacity-100' : 'opacity-0'
          }`}
          onClick={onClose}
        />

        {/* Drawer panel */}
        <aside
          className={`absolute inset-y-0 left-0 flex w-[264px] max-w-[85vw] flex-col justify-between border-r border-line bg-surface-container-lowest transition-transform duration-300 ease-out ${
            open ? 'translate-x-0' : '-translate-x-full'
          }`}
        >
          <SidebarContent navItems={navItems} onNavigate={onClose} showClose />
        </aside>
      </div>

      {/* Persistent desktop rail — collapsed until hover/focus */}
      <DesktopRail navItems={navItems} />
    </>
  )
}

function DesktopRail({ navItems }: { navItems: NavItem[] }) {
  const { user } = useAuth()
  const [expanded, setExpanded] = useState(false)
  const initial = (user?.name ?? 'E').slice(0, 1).toUpperCase()
  const unread = useUnreadCount()

  return (
    <aside
      onMouseEnter={() => setExpanded(true)}
      onMouseLeave={() => setExpanded(false)}
      onFocusCapture={() => setExpanded(true)}
      className="fixed bottom-4 left-4 top-8 z-50 hidden w-[72px] flex-col md:flex"
    >
      {/* Logo sits on the page, above the rail — static, no wordmark */}
      <div className="mb-7 flex h-8 w-[72px] shrink-0 items-center justify-center">
        <Logo size="sm" />
      </div>

      {/* Main navigation rail */}
      <nav
        aria-label="Main"
        className={`flex shrink-0 flex-col gap-1.5 overflow-hidden rounded-xl border border-line bg-surface-container-lowest p-2.5 transition-[width] duration-150 ease-out ${
          expanded ? 'w-[240px]' : 'w-[72px]'
        }`}
      >
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            title={item.label}
            onClick={() => setExpanded(false)}
            className={({ isActive }) =>
              `relative flex h-9 shrink-0 items-center gap-2.5 rounded-md px-2.5 text-[13px] font-medium transition-colors duration-150 ${
                expanded ? 'justify-start' : 'justify-center'
              } ${
                isActive
                  ? 'bg-primary-fixed text-on-primary-fixed-variant'
                  : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
              }`
            }
          >
            <span
              className="material-symbols-outlined shrink-0 text-[20px]"
              aria-hidden="true"
              style={{ fontVariationSettings: "'FILL' 0" }}
            >
              {item.icon}
            </span>
            <span
              className={`overflow-hidden whitespace-nowrap transition-[max-width,opacity] duration-150 ${
                expanded ? 'max-w-[150px] opacity-100' : 'max-w-0 opacity-0'
              }`}
            >
              {item.label}
            </span>
            {item.to === '/notifications' && unread > 0 && (
              <span
                className={`h-1.5 w-1.5 shrink-0 rounded-full bg-primary-container ${
                  expanded ? 'ml-auto' : 'absolute right-2 top-2'
                }`}
                aria-label={`${unread} unread notifications`}
              />
            )}
          </NavLink>
        ))}
      </nav>

      {/* Account tile — fixed size, clickable, does not expand */}
      <Link
        to="/profile"
        onClick={() => setExpanded(false)}
        aria-label="Open profile"
        title="Profile"
        className="mt-7 flex h-11 w-[72px] shrink-0 items-center justify-center rounded-xl border border-line bg-surface-container-lowest transition-colors hover:border-outline-variant hover:bg-surface-container-low"
      >
        <span className="flex h-7 w-7 items-center justify-center rounded-full bg-primary-fixed text-[11px] font-medium text-on-primary-fixed-variant">
          {initial}
        </span>
      </Link>
    </aside>
  )
}

interface NavItem {
  to: string
  label: string
  icon: string
}

function SidebarContent({
  navItems,
  onNavigate,
  showClose = false,
}: {
  navItems: NavItem[]
  onNavigate?: () => void
  showClose?: boolean
}) {
  const { user, logout } = useAuth()
  const unread = useUnreadCount()

  return (
    <>
      <div className="flex flex-col overflow-y-auto px-2.5 py-3">
        <div className="flex items-center justify-between px-1.5 pb-3">
          <Logo size="sm" withWordmark />
          {showClose && (
            <button
              type="button"
              onClick={onNavigate}
              aria-label="Close navigation menu"
              className="flex h-7 w-7 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low"
            >
              <span className="material-symbols-outlined text-[18px]" aria-hidden="true">close</span>
            </button>
          )}
        </div>

        <nav className="flex flex-col gap-0.5">
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              onClick={onNavigate}
              className={({ isActive }) =>
                `flex items-center gap-2.5 rounded-md px-2.5 py-2 text-[13px] font-medium transition-colors duration-150 ${
                  isActive
                    ? 'bg-primary-fixed text-on-primary-fixed-variant'
                    : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
                }`
              }
            >
              <span
                className="material-symbols-outlined text-[19px]"
                aria-hidden="true"
                style={
                  item.to === '/sprints'
                    ? { fontVariationSettings: "'FILL' 1" }
                    : { fontVariationSettings: "'FILL' 0" }
                }
              >
                {item.icon}
              </span>
              <span>{item.label}</span>
              {item.to === '/notifications' && unread > 0 && (
                <span
                  className="ml-auto h-1.5 w-1.5 rounded-full bg-primary-container"
                  aria-label={`${unread} unread notifications`}
                />
              )}
            </NavLink>
          ))}
        </nav>
      </div>

      {/* Footer */}
      <div className="border-t border-line p-2.5">
        <div className="flex items-center justify-between gap-2">
          <Link
            to="/profile"
            onClick={onNavigate}
            className="flex min-w-0 items-center gap-2"
            aria-label="Open profile"
          >
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-[11px] font-medium text-on-primary-fixed-variant">
              {(user?.name ?? 'E').slice(0, 1).toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="truncate text-[12px] font-medium text-on-surface">
                {user?.name ?? 'Guest'}
              </p>
              <p className="truncate text-[11px] capitalize text-on-surface-variant">
                {user?.role ?? 'visitor'}
              </p>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => {
              logout()
              onNavigate?.()
            }}
            aria-label="Sign out"
            className="flex h-7 w-7 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[17px]" aria-hidden="true">logout</span>
          </button>
        </div>
      </div>
    </>
  )
}
