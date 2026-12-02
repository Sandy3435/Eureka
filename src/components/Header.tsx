import { Link } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getUnreadCount } from '../lib/platformStore'

interface HeaderProps {
  onOpenSidebar: () => void
}

export default function Header({ onOpenSidebar }: HeaderProps) {
  const { user, logout } = useAuth()
  const unread = user ? getUnreadCount(user.id) : 0

  return (
    <header className="fixed inset-x-0 top-0 z-40 border-b border-line bg-surface/90 pt-safe backdrop-blur-xl md:left-[88px]">
      <div className="mx-auto flex h-14 max-w-[1120px] items-center justify-between px-4 md:px-8">
        <button
          type="button"
          aria-label="Open navigation menu"
          onClick={onOpenSidebar}
          className="flex h-9 w-9 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface md:hidden"
        >
          <span className="material-symbols-outlined text-[20px]" aria-hidden="true">menu</span>
        </button>

        <div className="hidden md:block" />

        <div className="flex items-center gap-1">
          <Link
            to="/notifications"
            aria-label="Notifications"
            className="relative flex h-9 w-9 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
              notifications
            </span>
            {unread > 0 && (
              <span className="absolute right-1.5 top-1.5 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-primary-container px-1 text-[9px] font-medium text-white">
                {unread > 9 ? '9+' : unread}
              </span>
            )}
          </Link>
          <button
            type="button"
            onClick={logout}
            aria-label="Sign out"
            title="Sign out"
            className="flex h-9 w-9 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[18px]" aria-hidden="true">logout</span>
          </button>
        </div>
      </div>
    </header>
  )
}
