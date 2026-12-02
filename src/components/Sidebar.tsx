import { NavLink } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import Logo from './Logo'

interface SidebarProps {
  open: boolean
  onClose: () => void
}

export default function Sidebar({ open, onClose }: SidebarProps) {
  const { user } = useAuth()
  const role = user?.role ?? 'student'

  const studentItems = [
    { to: '/', label: 'Home', icon: 'dashboard' },
    { to: '/profile', label: 'Profile', icon: 'person' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
    { to: '/courses', label: 'Courses', icon: 'auto_stories' },
    { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
    { to: '/sprints', label: 'Sprints', icon: 'school' },
    { to: '/services', label: 'Services', icon: 'handshake' },
  ]
  const mentorItems = [
    { to: '/mentor', label: 'Mentor Dashboard', icon: 'school' },
    { to: '/profile', label: 'Profile', icon: 'person' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
    { to: '/sprints', label: 'My Sprints', icon: 'groups' },
    { to: '/services', label: 'Bookings', icon: 'calendar_month' },
  ]
  const adminItems = [
    { to: '/admin', label: 'Admin Dashboard', icon: 'admin_panel_settings' },
    { to: '/notifications', label: 'Notifications', icon: 'notifications' },
    { to: '/opportunities', label: 'Opportunities', icon: 'explore' },
    { to: '/courses', label: 'Courses', icon: 'auto_stories' },
    { to: '/sprints', label: 'Sprints', icon: 'school' },
    { to: '/services', label: 'Services', icon: 'handshake' },
    { to: '/profile', label: 'My Profile', icon: 'person' },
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
  const { user, logout } = useAuth()

  return (
    <aside className="group/sidebar fixed bottom-4 left-4 top-[72px] z-50 hidden w-[72px] flex-col md:flex">
      {/* Logo sits on the page, above the rail — static, no wordmark */}
      <div className="mb-4 flex h-8 w-[72px] shrink-0 items-center justify-center">
        <Logo size="sm" />
      </div>

      {/* Main navigation rail */}
      <nav
        aria-label="Main"
        className="flex w-[72px] shrink-0 flex-col gap-1.5 overflow-hidden rounded-xl border border-line bg-surface-container-lowest p-2.5 shadow-sm transition-[width] duration-150 ease-out group-hover/sidebar:w-[240px] group-focus-within/sidebar:w-[240px]"
      >
        {navItems.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            title={item.label}
            className={({ isActive }) =>
              `flex h-9 shrink-0 items-center justify-center gap-2.5 rounded-md px-2.5 text-[13px] font-medium transition-colors duration-150 group-hover/sidebar:justify-start group-focus-within/sidebar:justify-start ${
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
            <span className="max-w-0 overflow-hidden whitespace-nowrap opacity-0 transition-[max-width,opacity] duration-150 group-hover/sidebar:max-w-[150px] group-hover/sidebar:opacity-100 group-focus-within/sidebar:max-w-[150px] group-focus-within/sidebar:opacity-100">
              {item.label}
            </span>
          </NavLink>
        ))}
      </nav>

      {/* Account bubble, deliberately separate from the navigation */}
      <div className="mt-4 flex w-[72px] shrink-0 items-center justify-center rounded-xl border border-line bg-surface-container-lowest p-2.5 shadow-sm transition-[width] duration-150 ease-out group-hover/sidebar:w-[240px] group-hover/sidebar:justify-start group-focus-within/sidebar:w-[240px] group-focus-within/sidebar:justify-start">
        <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary-fixed text-[11px] font-medium text-on-primary-fixed-variant">
          {(user?.name ?? 'E').slice(0, 1).toUpperCase()}
        </div>
        <div className="min-w-0 max-w-0 overflow-hidden opacity-0 transition-[max-width,opacity] duration-150 group-hover/sidebar:max-w-[110px] group-hover/sidebar:opacity-100 group-focus-within/sidebar:max-w-[110px] group-focus-within/sidebar:opacity-100">
          <p className="truncate text-[12px] font-medium text-on-surface">{user?.name ?? 'Guest'}</p>
          <p className="truncate text-[11px] capitalize text-on-surface-variant">{user?.role ?? 'visitor'}</p>
        </div>
        <button
          type="button"
          onClick={logout}
          aria-label="Sign out"
          className="ml-auto flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-on-surface-variant opacity-0 transition-opacity duration-150 hover:bg-surface-container-low hover:text-on-surface group-hover/sidebar:opacity-100 group-focus-within/sidebar:opacity-100"
        >
          <span className="material-symbols-outlined text-[17px]" aria-hidden="true">logout</span>
        </button>
      </div>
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
            </NavLink>
          ))}
        </nav>
      </div>

      {/* Footer */}
      <div className="border-t border-line p-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 items-center gap-2">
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
          </div>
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
