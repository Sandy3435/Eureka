import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import {
  getNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from '../lib/platformStore'
import type { AppNotification } from '../lib/platformStore'

const typeIcons: Record<AppNotification['type'], string> = {
  opportunity: 'explore',
  sprint: 'school',
  community: 'forum',
  deadline: 'schedule',
  booking: 'event_available',
  system: 'info',
}

const typeTones: Record<AppNotification['type'], string> = {
  opportunity: 'bg-primary-fixed text-primary-container',
  sprint: 'bg-primary-fixed text-primary-container',
  community: 'bg-primary-fixed text-primary-container',
  deadline: 'bg-tertiary-container text-tertiary',
  booking: 'bg-secondary-container text-secondary',
  system: 'bg-surface-container text-on-surface-variant',
}

export default function NotificationsPage() {
  const { user } = useAuth()
  const navigate = useNavigate()
  const [notifs, setNotifs] = useState<AppNotification[]>([])

  const load = (userId: string) =>
    setNotifs(
      getNotifications(userId)
        .filter((n) => n.type !== 'community')
        .sort((a, b) => new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()),
    )

  useEffect(() => {
    if (user) load(user.id)
  }, [user])

  if (!user) return null

  const unread = notifs.filter((n) => !n.read).length

  const handleMarkAll = () => {
    markAllNotificationsRead(user.id)
    load(user.id)
  }

  const handleClick = (n: AppNotification) => {
    markNotificationRead(n.id)
    load(user.id)
    // Only internal routes are allowed; never navigate to a stored absolute URL.
    if (n.link?.startsWith('/') && !n.link.startsWith('//')) navigate(n.link)
  }

  return (
    <div className="mx-auto flex w-full max-w-[820px] flex-col gap-8 pb-10">
      <header className="flex flex-col gap-4 pt-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">
              Notifications
            </h1>
            {unread > 0 && (
              <span className="rounded-full bg-primary-container px-2.5 py-1 text-[11px] font-bold text-white tabular-nums">
                {unread} new
              </span>
            )}
          </div>
          <p className="mt-1.5 max-w-[56ch] text-[13px] leading-6 text-on-surface-variant">
            Updates on opportunities, sprints and bookings.
          </p>
        </div>
        {unread > 0 && (
          <button
            type="button"
            onClick={handleMarkAll}
            className="flex w-max items-center gap-1 text-[12px] font-semibold text-primary-container transition-colors hover:text-primary"
          >
            Mark all read
            <span className="material-symbols-outlined text-[15px]" aria-hidden="true">done_all</span>
          </button>
        )}
      </header>

      {notifs.length === 0 ? (
        <div className="flex flex-col items-center justify-center gap-3 border border-line bg-surface-container-lowest px-6 py-14 text-center">
          <span className="flex h-14 w-14 items-center justify-center rounded-xl bg-primary-fixed text-primary-container">
            <span className="material-symbols-outlined text-[26px]" aria-hidden="true">
              notifications_off
            </span>
          </span>
          <p className="text-[18px] font-bold text-on-surface">You're all caught up</p>
          <p className="max-w-[42ch] text-[13px] leading-6 text-on-surface-variant">
            New matches, sprint reminders and booking updates will appear here.
          </p>
        </div>
      ) : (
        <div className="overflow-hidden border border-line bg-surface-container-lowest">
          {notifs.map((n) => (
            <button
              key={n.id}
              type="button"
              onClick={() => handleClick(n)}
              className={`flex w-full items-start gap-3 border-b border-line px-4 py-4 text-left transition-colors last:border-0 sm:px-5 ${
                n.read
                  ? 'bg-surface-container-lowest hover:bg-surface-container-low/70'
                  : 'bg-primary-fixed/50 hover:bg-primary-fixed'
              }`}
            >
              <span
                className={`flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${typeTones[n.type]}`}
              >
                <span className="material-symbols-outlined text-[19px]" aria-hidden="true">
                  {typeIcons[n.type]}
                </span>
              </span>
              <span className="min-w-0 flex-1">
                <span className="flex items-start justify-between gap-3">
                  <span
                    className={`text-[14px] leading-5 text-on-surface ${
                      n.read ? 'font-medium' : 'font-bold'
                    }`}
                  >
                    {n.title}
                  </span>
                  {!n.read && (
                    <span
                      className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-primary-container"
                      aria-label="Unread"
                    />
                  )}
                </span>
                <span className="mt-0.5 block text-[12px] leading-5 text-on-surface-variant">
                  {n.body}
                </span>
                <span className="mt-1.5 block text-[11px] text-on-surface-variant/70">
                  {new Date(n.createdAt).toLocaleString()}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
