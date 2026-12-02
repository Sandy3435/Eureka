import { useEffect, useMemo, useState } from 'react'
import { serviceCategories } from '../data/mockData'
import { getPublishedServices } from '../lib/store'
import { createBooking, getStudentBookings } from '../lib/platformStore'
import { useAuth } from '../context/AuthContext'
import type { Service, ServiceCategory } from '../data/mockData'
import type { Booking } from '../lib/platformStore'

const categoryLabels: Record<ServiceCategory, string> = {
  writing: 'Essay & writing',
  audit: 'Application review',
  mentorship: '1-on-1 mentorship',
  intl: 'Financial & international',
}

const FIELD_CLASS =
  'h-10 w-full rounded-md border border-line bg-white px-3 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed'

export default function ServicesPage() {
  const { user } = useAuth()
  const [category, setCategory] = useState<ServiceCategory | 'all'>('all')
  const [query, setQuery] = useState('')
  const [services, setServices] = useState<Service[]>([])
  const [bookings, setBookings] = useState<Booking[]>([])
  const [selected, setSelected] = useState<Service | null>(null)

  const reload = () => {
    getPublishedServices().then(setServices)
    if (user) setBookings(getStudentBookings(user.id))
  }

  useEffect(() => {
    reload()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user])

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase()
    return services.filter((svc) => {
      const matchesCategory = category === 'all' || svc.category === category
      const matchesQuery =
        !q || svc.title.toLowerCase().includes(q) || svc.description.toLowerCase().includes(q)
      return matchesCategory && matchesQuery
    })
  }, [category, query, services])

  return (
    <div className="mx-auto flex w-full max-w-[1120px] flex-col gap-8 pb-10">
      <header className="flex flex-col gap-5 pt-2">
        <div>
          <h1 className="text-[30px] font-bold leading-9 tracking-[-0.03em] text-on-surface">Services</h1>
          <p className="mt-1.5 max-w-[62ch] text-[13px] leading-6 text-on-surface-variant">
            Work directly with a mentor on one specific part of your application.
          </p>
        </div>

        <div className="flex flex-col gap-1 rounded-2xl bg-midnight px-4 py-3.5 text-white sm:flex-row sm:items-center sm:justify-between">
          <p className="flex items-center gap-2 text-[12px] font-semibold">
            <span className="material-symbols-outlined text-[16px] text-midnight-muted" aria-hidden="true">
              verified
            </span>
            Every service is included in this version.
          </p>
          <p className="pl-6 text-[11px] text-white/65 sm:pl-0">No payment is collected.</p>
        </div>

        <div className="relative max-w-xl">
          <span
            className="pointer-events-none absolute inset-y-0 left-3.5 flex items-center text-on-surface-variant/70"
            aria-hidden="true"
          >
            <span className="material-symbols-outlined text-[19px]">search</span>
          </span>
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search services and topics"
            className="h-11 w-full rounded-xl border border-line bg-surface-container-lowest pl-10 pr-4 text-[13px] text-on-surface transition-colors placeholder:text-on-surface-variant/60 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
          />
        </div>

        <div className="no-scrollbar -mx-1 flex items-center gap-1 overflow-x-auto px-1">
          {serviceCategories.map((cat) => (
            <button
              key={cat.id}
              type="button"
              onClick={() => setCategory(cat.id)}
              className={`shrink-0 rounded-full px-3 py-1.5 text-[12px] font-semibold transition-colors ${
                category === cat.id
                  ? 'bg-midnight-soft text-midnight'
                  : 'text-on-surface-variant hover:bg-surface-container-low hover:text-on-surface'
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>
      </header>

      {bookings.length > 0 && (
        <section className="overflow-hidden rounded-2xl border border-line bg-surface-container-lowest">
          <p className="bg-midnight px-4 py-3 text-[12px] font-semibold text-white">
            My requests
          </p>
          {bookings.map((booking) => (
            <div
              key={booking.id}
              className="flex items-center justify-between gap-3 border-b border-line px-4 py-3 last:border-0"
            >
              <div className="min-w-0">
                <p className="truncate text-[13px] font-medium text-on-surface">{booking.serviceTitle}</p>
                <p className="mt-0.5 text-[11px] text-on-surface-variant">
                  {booking.date} · {booking.time}
                  {booking.mentorName ? ` · ${booking.mentorName}` : ' · Mentor to be assigned'}
                </p>
              </div>
              <span
                className={`flex shrink-0 items-center gap-1.5 text-[11px] font-medium capitalize ${
                  booking.status === 'confirmed'
                    ? 'text-secondary'
                    : booking.status === 'cancelled'
                      ? 'text-error'
                      : 'text-tertiary'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    booking.status === 'confirmed'
                      ? 'bg-secondary'
                      : booking.status === 'cancelled'
                        ? 'bg-error'
                        : 'bg-tertiary'
                  }`}
                  aria-hidden="true"
                />
                {booking.status}
              </span>
            </div>
          ))}
        </section>
      )}

      <section className="flex flex-col gap-4">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="text-[20px] font-bold tracking-[-0.02em] text-on-surface">
            Mentor services
          </h2>
          <span className="text-[11px] text-on-surface-variant tabular-nums">
            {visible.length} {visible.length === 1 ? 'service' : 'services'}
          </span>
        </div>

        {visible.length === 0 ? (
          <div className="rounded-2xl border border-line bg-surface-container-lowest px-5 py-10 text-center">
            <p className="text-[15px] font-semibold text-on-surface">No services match “{query}”</p>
            <p className="mt-1 text-[12px] text-on-surface-variant">
              Try a different search term or category.
            </p>
            <button
              type="button"
              onClick={() => { setQuery(''); setCategory('all') }}
              className="mt-3 text-[12px] font-medium text-primary-container hover:text-primary"
            >
              Reset filters
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            {visible.map((svc) => (
              <article
                key={svc.id}
                className="group flex flex-col rounded-2xl border border-line bg-surface-container-lowest p-5 transition-colors hover:border-outline-variant"
              >
                <div className="flex items-start justify-between gap-4">
                  <p className="text-[11px] font-semibold text-on-surface-variant">
                    {categoryLabels[svc.category]}
                  </p>
                  <p className="shrink-0 text-[15px] font-bold text-on-surface tabular-nums">
                    {svc.price}
                    <span className="ml-1 text-[11px] font-normal text-on-surface-variant">
                      {svc.priceUnit}
                    </span>
                  </p>
                </div>

                <h3 className="mt-2 text-[18px] font-bold leading-6 tracking-[-0.02em] text-on-surface">
                  {svc.title}
                </h3>
                <p className="mt-1.5 text-[12px] leading-5 text-on-surface-variant">
                  {svc.description}
                </p>

                {svc.features && svc.features.length > 0 && (
                  <ul className="mt-4 flex flex-col gap-1.5 border-t border-line pt-3">
                    {svc.features.map((feature) => (
                      <li key={feature.label} className="flex items-center gap-2 text-[12px] text-on-surface">
                        <span
                          className="material-symbols-outlined text-[14px] text-primary-container"
                          aria-hidden="true"
                        >
                          check
                        </span>
                        {feature.label}
                      </li>
                    ))}
                  </ul>
                )}

                <div className="mt-auto flex items-center justify-between gap-3 pt-5">
                  <span className="truncate text-[11px] text-on-surface-variant">
                    {svc.mentorName ? `Mentor: ${svc.mentorName}` : 'Mentor assigned after request'}
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelected(svc)}
                    className="flex shrink-0 items-center gap-0.5 text-[12px] font-semibold text-primary-container transition-colors hover:text-primary"
                  >
                    Request
                    <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                      arrow_forward
                    </span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        )}
      </section>

      {selected && user && (
        <BookingModal
          service={selected}
          onClose={() => setSelected(null)}
          onBooked={() => {
            setSelected(null)
            reload()
          }}
        />
      )}
    </div>
  )
}

function BookingModal({
  service,
  onClose,
  onBooked,
}: {
  service: Service
  onClose: () => void
  onBooked: () => void
}) {
  const { user } = useAuth()
  const [date, setDate] = useState('')
  const [time, setTime] = useState('')
  const [notes, setNotes] = useState('')
  const [error, setError] = useState('')

  const submit = () => {
    if (!user) return
    if (!date || !time) {
      setError('Choose a preferred date and time.')
      return
    }
    createBooking({
      serviceId: service.id,
      serviceTitle: service.title,
      studentId: user.id,
      studentName: user.name,
      mentorId: service.mentorId,
      mentorName: service.mentorName,
      date,
      time,
      notes: notes.trim(),
    })
    onBooked()
  }

  return (
    <div
      className="fixed inset-0 z-[60] flex items-end justify-center p-0 md:items-center md:p-6"
      role="dialog"
      aria-modal="true"
    >
      <button
        type="button"
        className="absolute inset-0 bg-on-surface/40"
        onClick={onClose}
        aria-label="Close dialog"
      />
      <div className="relative flex max-h-[92dvh] w-full max-w-md flex-col gap-4 overflow-y-auto rounded-t-3xl border border-line bg-surface-container-lowest p-5 shadow-xl md:rounded-3xl md:p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h3 className="text-[20px] font-bold text-on-surface">Request a booking</h3>
            <p className="mt-0.5 text-[12px] text-on-surface-variant">
              {service.title} · {service.price}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[19px]" aria-hidden="true">close</span>
          </button>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Preferred date</label>
            <input
              type="date"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className={FIELD_CLASS}
            />
          </div>
          <div className="flex flex-col gap-1.5">
            <label className="text-[12px] font-medium text-on-surface">Preferred time</label>
            <input
              type="time"
              value={time}
              onChange={(e) => setTime(e.target.value)}
              className={FIELD_CLASS}
            />
          </div>
        </div>

        <div className="flex flex-col gap-1.5">
          <label className="text-[12px] font-medium text-on-surface">What do you need help with?</label>
          <textarea
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
            rows={3}
            placeholder="Share context so your mentor can prepare…"
            className="w-full resize-none rounded-md border border-line bg-white p-3 text-[13px] leading-6 text-on-surface transition-colors placeholder:text-on-surface-variant/50 focus:border-primary-container focus:outline-none focus:ring-2 focus:ring-primary-fixed"
          />
        </div>

        {error && <p className="text-[12px] text-error">{error}</p>}

        <button
          type="button"
          onClick={submit}
          className="flex h-10 w-full items-center justify-center gap-1.5 rounded-xl bg-primary-container text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
        >
          Submit request
          <span className="material-symbols-outlined text-[16px]" aria-hidden="true">arrow_forward</span>
        </button>
      </div>
    </div>
  )
}
