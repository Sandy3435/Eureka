import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Logo from '../components/Logo'
import { getPublishedOpportunities } from '../lib/store'
import { daysUntil, shortDeadline } from '../lib/format'
import type { Opportunity } from '../data/mockData'

/* ------------------------------------------------------------------ */
/* Small shared pieces                                                 */
/* ------------------------------------------------------------------ */

function Arrow({ className = '' }: { className?: string }) {
  return (
    <span
      className={`material-symbols-outlined text-[17px] transition-transform duration-200 group-hover/cta:translate-x-0.5 ${className}`}
      aria-hidden="true"
    >
      arrow_forward
    </span>
  )
}

function PrimaryCta({
  to,
  children,
  className = '',
  gradient = false,
}: {
  to: string
  children: React.ReactNode
  className?: string
  gradient?: boolean
}) {
  return (
    <Link
      to={to}
      className={`group/cta inline-flex h-12 items-center gap-2 rounded-full px-6 text-[13px] font-semibold text-white shadow-[0_14px_30px_-14px_rgba(20,22,28,0.65)] transition-transform duration-200 hover:-translate-y-0.5 ${
        gradient
          ? 'bg-gradient-to-r from-[#3b5af0] via-[#5460f2] to-[#8b5cf6]'
          : 'bg-[#14161c]'
      } ${className}`}
    >
      {children}
      <Arrow />
    </Link>
  )
}

function Eyebrow({ children }: { children: React.ReactNode }) {
  return (
    <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-[#71767f]">
      {children}
    </p>
  )
}

function SectionIntro({
  eyebrow,
  title,
  body,
  align = 'left',
}: {
  eyebrow: string
  title: React.ReactNode
  body?: string
  align?: 'left' | 'center'
}) {
  return (
    <div className={align === 'center' ? 'mx-auto max-w-[640px] text-center' : 'max-w-[640px]'}>
      <Eyebrow>{eyebrow}</Eyebrow>
      <h2 className="mt-4 text-[32px] font-bold leading-[1.08] tracking-[-0.035em] text-[#14161c] text-balance sm:text-[40px]">
        {title}
      </h2>
      {body && (
        <p className="mt-4 max-w-[54ch] text-[15px] leading-7 text-[#5d626d] text-pretty">
          {body}
        </p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Header                                                              */
/* ------------------------------------------------------------------ */

function LandingNav() {
  const links = [
    { href: '#why', label: 'Why Eureka' },
    { href: '#how-it-works', label: 'How it works' },
    { href: '#opportunities', label: 'Opportunities' },
    { href: '#faq', label: 'FAQ' },
  ]

  const [scrolled, setScrolled] = useState(
    () => typeof window !== 'undefined' && window.scrollY > 8,
  )

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  return (
    <header
      className={`sticky top-0 z-40 border-b transition-[background-color,border-color,padding] duration-200 ease-out motion-reduce:transition-none ${
        scrolled
          ? 'border-transparent bg-transparent px-3 py-2'
          : 'border-black/[0.06] bg-white/85 px-0 py-0 backdrop-blur-xl'
      }`}
    >
      <div
        className={`mx-auto flex max-w-[1200px] items-center justify-between gap-4 transition-all duration-200 ease-out motion-reduce:transition-none ${
          scrolled
            ? 'h-14 rounded-full border border-black/[0.08] bg-white/80 px-4 shadow-[0_20px_44px_-28px_rgba(20,22,28,0.45)] backdrop-blur-xl sm:px-5'
            : 'h-[72px] rounded-none border border-transparent px-5 lg:px-8'
        }`}
      >
        <Link
          to="/"
          aria-label="Eureka home"
          className="rounded-md transition-opacity hover:opacity-80"
        >
          <Logo size="md" withWordmark />
        </Link>

        <nav aria-label="Landing" className="hidden items-center gap-1 md:flex">
          {links.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="rounded-full px-3.5 py-2 text-[13px] font-medium text-[#4d525d] transition-colors hover:bg-black/[0.05] hover:text-[#14161c]"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="flex items-center gap-1.5 sm:gap-3">
          <Link
            to="/signup"
            className="group/cta inline-flex h-10 items-center gap-1.5 rounded-full bg-[#14161c] px-4 text-[12.5px] font-semibold text-white transition-transform duration-200 hover:-translate-y-0.5 sm:h-11 sm:px-5 sm:text-[13px]"
          >
            Get started
            <Arrow className="text-[15px] sm:text-[17px]" />
          </Link>
        </div>
      </div>
    </header>
  )
}

/* ------------------------------------------------------------------ */
/* Hero                                                                */
/* ------------------------------------------------------------------ */

const heroPhotos = [
  {
    src: '/landing/students-collaborating.webp',
    className: 'left-[2%] top-[6%] h-[40%] w-[56%]',
    focus: 'object-center',
    z: 10,
    delay: -0.4,
    duration: 7.5,
  },
  {
    src: '/landing/students-planning.webp',
    className: 'left-[17%] top-[33%] h-[37%] w-[44%]',
    focus: 'object-[55%_50%]',
    z: 30,
    delay: -2.3,
    duration: 8.5,
  },
  {
    src: '/landing/student-portrait.webp',
    className: 'left-[64%] top-[7%] h-[26%] w-[26%]',
    focus: 'object-center',
    z: 40,
    delay: -3.8,
    duration: 6.8,
  },
  {
    src: '/landing/students-classroom.webp',
    className: 'left-[50%] top-[44%] h-[35%] w-[48%]',
    focus: 'object-center',
    z: 20,
    delay: -1.4,
    duration: 8,
  },
]

type HeroPixel = {
  left: number
  top: number
  size: number
  kind: 'solid' | 'outline' | 'frame'
  z: number
}

const heroPixels: HeroPixel[] = [
  // Logo cluster: a solid block with a white frame cut into it.
  { left: 46.5, top: 26, size: 12, kind: 'solid', z: 25 },
  { left: 51.5, top: 31, size: 6, kind: 'frame', z: 35 },

  // Trail rising to the small portrait.
  { left: 59, top: 18, size: 5, kind: 'solid', z: 25 },
  { left: 56, top: 9, size: 5.5, kind: 'outline', z: 25 },
  { left: 64, top: 25, size: 3.5, kind: 'outline', z: 25 },
  { left: 68, top: 34, size: 2.5, kind: 'solid', z: 25 },
  { left: 73, top: 38, size: 6, kind: 'outline', z: 25 },
  { left: 82, top: 41, size: 2, kind: 'solid', z: 35 },

  // Trail falling to the lower left.
  { left: 39, top: 71, size: 5, kind: 'outline', z: 35 },
  { left: 31, top: 76, size: 3, kind: 'solid', z: 35 },
  { left: 9, top: 55, size: 2.5, kind: 'outline', z: 35 },
  { left: 6.5, top: 61, size: 3.5, kind: 'solid', z: 35 },
  { left: 46, top: 83, size: 2.5, kind: 'solid', z: 35 },
  { left: 52, top: 87, size: 4, kind: 'outline', z: 35 },

  // Edges.
  { left: 90, top: 60, size: 4, kind: 'outline', z: 35 },
  { left: 88, top: 84, size: 4.5, kind: 'outline', z: 35 },
  { left: 68, top: 90, size: 2.5, kind: 'solid', z: 35 },
]

const pixelStyles: Record<HeroPixel['kind'], string> = {
  solid: 'bg-[#3b5af0]',
  outline: 'border-[1.5px] border-[#3b5af0]',
  frame: 'border-[2.5px] border-white',
}

function HeroCollage() {
  return (
    <div className="relative mx-auto aspect-square w-full max-w-[520px] min-[960px]:mx-0 min-[960px]:ml-auto">
      {heroPhotos.map((photo) => (
        <figure
          key={photo.src}
          className={`hero-float absolute overflow-hidden rounded-[4px] shadow-[0_28px_60px_-32px_rgba(20,22,28,0.45)] ring-1 ring-black/[0.04] ${photo.className}`}
          style={{
            zIndex: photo.z,
            animationDelay: `${photo.delay}s`,
            animationDuration: `${photo.duration}s`,
          }}
        >
          <img
            src={photo.src}
            alt=""
            className={`h-full w-full object-cover ${photo.focus}`}
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-gradient-to-tr from-[#1b2a78]/18 via-[#3b5af0]/6 to-[#8b5cf6]/10 mix-blend-multiply"
          />
        </figure>
      ))}

      {heroPixels.map((pixel, index) => (
        <span
          key={index}
          aria-hidden="true"
          className={`absolute aspect-square rounded-[1px] ${pixelStyles[pixel.kind]}`}
          style={{
            left: `${pixel.left}%`,
            top: `${pixel.top}%`,
            width: `${pixel.size}%`,
            zIndex: pixel.z,
          }}
        />
      ))}
    </div>
  )
}

function Hero() {
  return (
    <section className="relative overflow-hidden">
      <div className="relative mx-auto grid w-full max-w-[1440px] items-center gap-14 px-5 pb-20 pt-12 sm:px-6 sm:pt-14 min-[960px]:grid-cols-[1.26fr_0.74fr] min-[960px]:gap-10 min-[960px]:px-6 min-[960px]:pb-24 min-[960px]:pt-16 lg:gap-14 lg:px-10 lg:pb-28 lg:pt-20">
        <div className="@container">
          <h1 className="text-[clamp(34px,9.8cqw,80px)] font-bold leading-[1.06] tracking-[-0.04em] text-[#14161c] text-balance max-[359px]:text-[29px]">
            The clearest path to{' '}
            <span className="inline-block bg-gradient-to-r from-[#3b5af0] via-[#5460f2] to-[#8b5cf6] bg-clip-text pb-1 text-transparent">
              global opportunities.
            </span>
          </h1>

          <div aria-hidden="true" className="mt-6 flex items-center gap-2">
            <span className="h-[5px] w-8 rounded-full bg-[#3b5af0]" />
            <span className="h-[5px] w-4 rounded-full bg-gradient-to-r from-[#5460f2] to-[#8b5cf6]" />
          </div>

          <p className="mt-7 max-w-[48ch] text-[15.5px] leading-7 text-[#565b66] text-pretty sm:text-[16.5px]">
            Eureka enables young people to identify high-value opportunities, develop
            the skills to pursue them, and turn ambition into meaningful experiences.
          </p>

          <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3">
            <PrimaryCta to="/signup" gradient>
              Find your opportunity
            </PrimaryCta>
            <a
              href="#how-it-works"
              className="text-[13px] font-medium text-[#4d525d] underline decoration-black/15 underline-offset-4 transition-colors hover:text-[#14161c]"
            >
              See how it works
            </a>
          </div>
        </div>

        <HeroCollage />
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Why Eureka                                                          */
/* ------------------------------------------------------------------ */

function WhyEureka() {
  const features = [
    {
      icon: 'verified_user',
      title: 'Vetted before you see it',
      body: 'Every listing is schema-checked, its application link tested, and aggregator traps rejected. High-confidence, fully-funded rows publish; the rest wait for review.',
    },
    {
      icon: 'tune',
      title: 'Ranked for your profile',
      body: 'Study level, country, funding need and interests shape a match score, so the opportunities you can actually win rise to the top instead of a generic feed.',
    },
    {
      icon: 'event_available',
      title: 'Deadlines that stay honest',
      body: 'Dates are stored in a machine-readable format, countdowns are recomputed on every read, and expired listings drop out of the catalogue twice a day.',
    },
  ]

  return (
    <section id="why" className="scroll-mt-24">
      <div className="mx-auto max-w-[1200px] px-5 py-20 lg:px-8 lg:py-28">
        <SectionIntro
          eyebrow="Why Eureka"
          title={
            <>
              Less searching.
              <br />
              Better applications.
            </>
          }
          body="A catalogue built on the boring things that matter: correct deadlines, official links and funding that is actually available."
        />

        <div className="mt-12 grid gap-4 md:grid-cols-3">
          {features.map((feature) => (
            <article
              key={feature.title}
              className="rounded-[20px] border border-black/[0.06] bg-white p-6 transition-colors hover:border-black/[0.12] lg:p-7"
            >
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-[#eef2ff] text-[#3b5af0]">
                <span className="material-symbols-outlined text-[21px]" aria-hidden="true">
                  {feature.icon}
                </span>
              </span>
              <h3 className="mt-6 text-[17px] font-bold leading-6 tracking-[-0.015em] text-[#14161c]">
                {feature.title}
              </h3>
              <p className="mt-2 text-[13px] leading-6 text-[#5d626d]">{feature.body}</p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Statement band (soft gradient + photo tiles)                        */
/* ------------------------------------------------------------------ */

const bandTiles = [
  { src: '/landing/students-collaborating.webp', className: 'left-[1%] top-[14%] -rotate-6' },
  { src: '/landing/students-planning.webp', className: 'left-[4%] bottom-[12%] rotate-3' },
  { src: '/landing/student-portrait.webp', className: 'right-[1%] top-[13%] rotate-6' },
  { src: '/landing/students-classroom.webp', className: 'right-[4%] bottom-[10%] -rotate-3' },
]

function BandDoodles() {
  return (
    <div aria-hidden="true" className="pointer-events-none absolute inset-0 hidden sm:block">
      <svg
        className="absolute left-[15%] top-10 h-7 w-7 text-[#6d5bf0]/70"
        viewBox="0 0 24 24"
        fill="currentColor"
      >
        <path d="M12 1.5c.7 5.2 2.3 6.8 7.5 7.5-5.2.7-6.8 2.3-7.5 7.5-.7-5.2-2.3-6.8-7.5-7.5 5.2-.7 6.8-2.3 7.5-7.5Z" />
      </svg>
      <svg
        className="absolute right-[16%] top-9 h-9 w-9 text-[#6d5bf0]/45"
        viewBox="0 0 32 32"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      >
        <path d="M22 7c4.5 2.2 5.6 7.4 1.4 10.5-4.2 3.1-9.8.4-8.8-4.1.9-4.2 7.6-3.4 8.4 1 .9 5-3.4 9.5-9.3 8.3-5-1-7.6-6.4-5.4-11" />
      </svg>
      <span className="absolute left-[8%] top-1/2 h-1.5 w-1.5 rounded-full bg-[#6d5bf0]/40" />
      <span className="absolute right-[9%] top-[38%] h-2 w-2 rounded-full border border-[#6d5bf0]/40" />
    </div>
  )
}

function StatementBand() {
  return (
    <section className="relative overflow-hidden bg-[linear-gradient(100deg,#e2f4ea_0%,#e1edfb_32%,#eae2fb_64%,#fbe6ec_100%)]">
      <BandDoodles />

      <div className="relative mx-auto max-w-[1200px] px-5 py-20 text-center min-[960px]:py-24 lg:px-8">
        {bandTiles.map((tile) => (
          <span
            key={tile.src}
            aria-hidden="true"
            className={`absolute hidden w-24 rounded-xl bg-white p-2 shadow-[0_18px_34px_-22px_rgba(20,22,28,0.45)] min-[960px]:block xl:w-28 ${tile.className}`}
          >
            <img
              src={tile.src}
              alt=""
              className="h-20 w-full rounded-lg object-cover xl:h-24"
              loading="lazy"
            />
          </span>
        ))}

        <h2 className="mx-auto max-w-[680px] text-[34px] font-bold leading-[1.06] tracking-[-0.04em] text-[#14161c] text-balance sm:text-[44px] min-[960px]:text-[52px]">
          Less hunting.
          <br />
          <span className="relative inline-block">
            More applying.
            <svg
              aria-hidden="true"
              viewBox="0 0 320 14"
              className="absolute -bottom-2 left-0 w-full"
              fill="none"
              preserveAspectRatio="none"
            >
              <path
                d="M4 9c62-5 156-7 312-3"
                stroke="url(#statement-underline)"
                strokeWidth="4"
                strokeLinecap="round"
              />
              <defs>
                <linearGradient id="statement-underline" x1="0" y1="0" x2="1" y2="0">
                  <stop stopColor="#3b5af0" />
                  <stop offset="1" stopColor="#8b5cf6" />
                </linearGradient>
              </defs>
            </svg>
          </span>
        </h2>

        <p className="mx-auto mt-8 max-w-[44ch] text-[14.5px] leading-7 text-[#4b5563] text-pretty">
          Verified funding, ranked for you, with deadlines that stay honest.
        </p>

        {/* Compact tile row on small screens */}
        <div className="mt-10 flex justify-center gap-2.5 min-[960px]:hidden">
          {bandTiles.map((tile, index) => (
            <span
              key={tile.src}
              aria-hidden="true"
              className={`w-16 rounded-lg bg-white p-1.5 shadow-[0_12px_24px_-18px_rgba(20,22,28,0.4)] ${
                index % 2 === 0 ? '-rotate-3' : 'rotate-3'
              }`}
            >
              <img
                src={tile.src}
                alt=""
                className="h-14 w-full rounded object-cover"
                loading="lazy"
              />
            </span>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* How it works                                                        */
/* ------------------------------------------------------------------ */

function HowItWorks() {
  const steps = [
    {
      number: '01',
      title: 'Build your profile',
      body: 'Study level, countries, interests and funding need. Four short sections, no essay, no fee.',
    },
    {
      number: '02',
      title: 'Get your matches',
      body: 'Fully-funded opportunities first, ranked against what you can actually qualify for.',
    },
    {
      number: '03',
      title: 'Apply with a plan',
      body: 'Save what fits, track each deadline, and use the resource hub and sprints when you want help.',
    },
  ]

  return (
    <section id="how-it-works" className="scroll-mt-24 bg-white">
      <div className="mx-auto max-w-[1200px] px-5 py-20 lg:px-8 lg:py-28">
        <div className="flex flex-col justify-between gap-6 min-[960px]:flex-row min-[960px]:items-end">
          <SectionIntro
            eyebrow="How it works"
            title="From profile to application in three steps."
          />
          <a
            href="#opportunities"
            className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[#3b5af0] underline-offset-4 hover:underline"
          >
            See what’s open now
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              arrow_downward
            </span>
          </a>
        </div>

        <ol className="mt-14 grid gap-10 md:grid-cols-3 md:gap-0 md:divide-x md:divide-black/[0.07]">
          {steps.map((step) => (
            <li key={step.number} className="md:px-8 md:first:pl-0 md:last:pr-0">
              <span className="text-[12px] font-bold tracking-[0.18em] text-[#3b5af0]">
                STEP {step.number}
              </span>
              <h3 className="mt-4 text-[20px] font-bold leading-7 tracking-[-0.02em] text-[#14161c]">
                {step.title}
              </h3>
              <p className="mt-2 max-w-[34ch] text-[13.5px] leading-6 text-[#5d626d]">
                {step.body}
              </p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Closing soon (live catalogue)                                       */
/* ------------------------------------------------------------------ */

function deadlineLabel(opp: Opportunity): string {
  if (opp.deadlineDate) {
    const days = daysUntil(opp.deadlineDate)
    const base = shortDeadline(opp.deadline) || shortDeadline(opp.deadlineDate) || 'Deadline'
    if (days === null) return base
    if (days < 0) return base
    if (days === 0) return `${base} · closes today`
    return `${base} · ${days} ${days === 1 ? 'day' : 'days'} left`
  }
  if (opp.deadline && /rolling|ongoing|varies/i.test(opp.deadline)) return 'Rolling deadline'
  return 'Deadline varies'
}

function OpportunitySkeleton() {
  return (
    <div className="animate-pulse rounded-[16px] border border-black/[0.06] bg-white p-6">
      <div className="h-5 w-20 rounded-full bg-black/[0.06]" />
      <div className="mt-5 h-6 w-3/4 rounded bg-black/[0.06]" />
      <div className="mt-3 h-4 w-1/2 rounded bg-black/[0.05]" />
      <div className="mt-10 h-4 w-2/5 rounded bg-black/[0.05]" />
    </div>
  )
}

function ClosingSoon() {
  const [opps, setOpps] = useState<Opportunity[] | null>(null)

  useEffect(() => {
    let alive = true
    getPublishedOpportunities()
      .then((list) => {
        if (alive) setOpps(list)
      })
      .catch(() => {
        if (alive) setOpps([])
      })
    return () => {
      alive = false
    }
  }, [])

  const closing = useMemo(() => {
    return (opps ?? [])
      .slice()
      .sort((a, b) =>
        (a.deadlineDate ?? '9999-12-31').localeCompare(b.deadlineDate ?? '9999-12-31'),
      )
      .slice(0, 3)
  }, [opps])

  return (
    <section id="opportunities" className="scroll-mt-24 border-y border-black/[0.05] bg-[#f6f8ff]">
      <div className="mx-auto max-w-[1200px] px-5 py-20 lg:px-8 lg:py-28">
        <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-end">
          <SectionIntro
            eyebrow="Live catalogue"
            title="Open right now."
            body="A sample of what is published and still open. Create an account to see the full, ranked catalogue."
          />
          <Link
            to="/login"
            className="inline-flex shrink-0 items-center gap-1.5 text-[13px] font-semibold text-[#3b5af0] underline-offset-4 hover:underline"
          >
            Browse all
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              arrow_forward
            </span>
          </Link>
        </div>

        <div className="mt-10 grid gap-4 md:grid-cols-3">
          {opps === null ? (
            <>
              <OpportunitySkeleton />
              <OpportunitySkeleton />
              <OpportunitySkeleton />
            </>
          ) : closing.length > 0 ? (
            closing.map((opp) => {
              const days = daysUntil(opp.deadlineDate)
              const urgent = days !== null && days <= 21
              return (
                <Link
                  key={opp.id}
                  to="/login"
                  className="group flex flex-col justify-between rounded-[16px] border border-black/[0.07] bg-white p-6 transition-all duration-200 hover:-translate-y-0.5 hover:border-black/[0.14] hover:shadow-[0_18px_40px_-28px_rgba(20,22,28,0.35)]"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="rounded-full bg-[#eef2ff] px-2.5 py-1 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#3b5af0]">
                        {opp.category ?? 'Opportunity'}
                      </span>
                      {opp.fullRide && (
                        <span className="text-[10.5px] font-medium text-[#127a47]">
                          Fully funded
                        </span>
                      )}
                    </div>
                    <h3 className="mt-4 text-[18px] font-bold leading-6 tracking-[-0.015em] text-[#14161c]">
                      {opp.title}
                    </h3>
                    <p className="mt-2 line-clamp-2 text-[12.5px] leading-5 text-[#5d626d]">
                      {opp.award}
                    </p>
                  </div>

                  <div className="mt-6 flex items-center justify-between gap-3 border-t border-black/[0.06] pt-4">
                    <span
                      className={`text-[11.5px] font-medium tabular-nums ${
                        urgent ? 'text-[#8a4b08]' : 'text-[#6b7280]'
                      }`}
                    >
                      {deadlineLabel(opp)}
                    </span>
                    <span className="material-symbols-outlined text-[16px] text-[#3b5af0] transition-transform group-hover:translate-x-0.5">
                      arrow_forward
                    </span>
                  </div>
                </Link>
              )
            })
          ) : (
            <div className="rounded-[16px] border border-dashed border-black/[0.12] bg-white/60 p-8 md:col-span-3">
              <p className="text-[15px] font-semibold text-[#14161c]">
                The next batch is on its way.
              </p>
              <p className="mt-1 max-w-[60ch] text-[13px] leading-6 text-[#5d626d]">
                The catalogue is refreshed twice a day. Create a free account and you
                will see every published opportunity the moment it goes live.
              </p>
              <PrimaryCta to="/signup" className="mt-5 h-10 px-5 text-[12.5px]">
                Create an account
              </PrimaryCta>
            </div>
          )}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* FAQ                                                                 */
/* ------------------------------------------------------------------ */

function Faq() {
  const items = [
    {
      q: 'Is Eureka free to use?',
      a: 'Yes. The opportunity catalogue and application tracker are free for students. Mentor services and sprints are optional and arranged directly with mentors; the platform takes no payment in this version.',
    },
    {
      q: 'Where do the opportunities come from?',
      a: 'Official provider pages, sitemaps, partner feeds and links the team adds by hand. Each listing is vetted, schema-validated and link-checked, and only fully-funded, high-confidence, still-open opportunities publish automatically.',
    },
    {
      q: 'How accurate are the deadlines?',
      a: 'Every listing stores an ISO deadline date, countdowns are recalculated whenever the page loads, and expired opportunities are removed twice a day. Always confirm the final date with the provider before you submit.',
    },
    {
      q: 'Who is it for?',
      a: 'African and international students — high school, undergraduate, master’s and recent graduates — looking for scholarships, fellowships, internships and conferences. You do not need a perfect profile to start.',
    },
    {
      q: 'What happens after I create an account?',
      a: 'You build a short profile, get a ranked catalogue, and can save opportunities, track deadlines and join sprints or live sessions. You can edit your profile at any time; matches update as you do.',
    },
  ]

  return (
    <section id="faq" className="scroll-mt-24 border-t border-black/[0.06]">
      <div className="mx-auto grid max-w-[1200px] gap-12 px-5 py-20 min-[960px]:grid-cols-[0.8fr_1.2fr] lg:px-8 lg:py-28">
        <SectionIntro
          eyebrow="FAQ"
          title="Good questions, straight answers."
          body="Everything you need to know before you create an account."
        />

        <div className="border-t border-black/[0.08]">
          {items.map((item) => (
            <details key={item.q} className="group border-b border-black/[0.08]">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-6 py-5 text-[15px] font-semibold text-[#14161c] [&::-webkit-details-marker]:hidden">
                {item.q}
                <span
                  className="material-symbols-outlined shrink-0 text-[20px] text-[#8c8f98] transition-transform duration-200 group-open:rotate-45"
                  aria-hidden="true"
                >
                  add
                </span>
              </summary>
              <p className="max-w-[62ch] pb-5 text-[13.5px] leading-6 text-[#5d626d]">
                {item.a}
              </p>
            </details>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Footer                                                              */
/* ------------------------------------------------------------------ */

function LandingFooter() {
  return (
    <footer className="bg-[#0b0b0b] text-white">
      <div className="mx-auto grid max-w-[1200px] gap-10 px-5 py-16 min-[640px]:grid-cols-2 min-[960px]:grid-cols-[1.6fr_1fr_1fr] lg:px-8">
        <div>
          <Logo size="md" withWordmark tone="light" />
          <p className="mt-4 max-w-[34ch] text-[12.5px] leading-6 text-white/65">
            Verified scholarships, fellowships, internships and conferences for
            students — with deadlines you can trust.
          </p>
        </div>

        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-white/50">
            Explore
          </p>
          <ul className="mt-4 space-y-2.5 text-[13px] text-white/75">
            <li>
              <a href="#why" className="transition-colors hover:text-white">
                Why Eureka
              </a>
            </li>
            <li>
              <a href="#how-it-works" className="transition-colors hover:text-white">
                How it works
              </a>
            </li>
            <li>
              <a href="#opportunities" className="transition-colors hover:text-white">
                Open right now
              </a>
            </li>
            <li>
              <a href="#faq" className="transition-colors hover:text-white">
                FAQ
              </a>
            </li>
          </ul>
        </div>

        <div>
          <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-white/50">
            Account
          </p>
          <ul className="mt-4 space-y-2.5 text-[13px] text-white/75">
            <li>
              <Link to="/signup" className="transition-colors hover:text-white">
                Create an account
              </Link>
            </li>
            <li>
              <Link to="/login" className="transition-colors hover:text-white">
                Sign in
              </Link>
            </li>
            <li>
              <Link to="/login" className="transition-colors hover:text-white">
                Reset password
              </Link>
            </li>
          </ul>
        </div>
      </div>

      <div className="border-t border-white/10">
        <div className="mx-auto flex max-w-[1200px] flex-col gap-2 px-5 py-6 text-[11.5px] text-white/45 sm:flex-row sm:items-center sm:justify-between lg:px-8">
          <p>© 2026 Eureka. Built for students, everywhere.</p>
          <p>Opportunities are user-verified; always confirm with the provider.</p>
        </div>
      </div>
    </footer>
  )
}

/* ------------------------------------------------------------------ */
/* Page                                                                */
/* ------------------------------------------------------------------ */

export default function LandingPage() {
  return (
    <div className="min-h-dvh bg-white text-[#14161c] antialiased">
      <LandingNav />
      <main id="main-content">
        <Hero />
        <WhyEureka />
        <StatementBand />
        <HowItWorks />
        <ClosingSoon />
        <Faq />
      </main>
      <LandingFooter />
    </div>
  )
}
