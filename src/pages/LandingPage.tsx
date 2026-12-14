import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Logo from '../components/Logo'
import { TileField } from '../components/LandingTileField'
import { getPublishedOpportunities } from '../lib/store'
import { daysUntil, shortDeadline } from '../lib/format'
import type { Opportunity } from '../data/mockData'

/* ------------------------------------------------------------------ */
/* Small shared pieces                                                 */
/* ------------------------------------------------------------------ */

function Arrow({
  className = 'text-[clamp(11px,1.15vw,17px)]',
}: {
  className?: string
}) {
  return (
    <span
      className={`material-symbols-outlined transition-transform duration-200 group-hover/cta:translate-x-0.5 ${className}`}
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
      className={`group/cta inline-flex h-[clamp(30px,3.35vw,48px)] items-center gap-[clamp(4px,0.55vw,8px)] rounded-full px-[clamp(10px,1.7vw,24px)] text-[clamp(9.5px,0.92vw,13px)] font-semibold text-white shadow-[0_14px_30px_-14px_rgba(20,22,28,0.65)] transition-transform duration-200 hover:-translate-y-0.5 ${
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
    <p className="text-[clamp(8px,0.92vw,11px)] font-semibold uppercase tracking-[0.2em] text-[#71767f]">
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
      <h2 className="mt-[clamp(8px,1.1vw,16px)] text-[clamp(20px,3.33vw,40px)] font-bold leading-[1.08] tracking-[-0.035em] text-[#14161c] text-balance">
        {title}
      </h2>
      {body && (
        <p className="mt-[clamp(8px,1.1vw,16px)] max-w-[54ch] text-[clamp(10px,1.25vw,15px)] leading-[1.7] text-[#5d626d] text-pretty">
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
    { href: '#how-eureka-works', label: 'How Eureka Works' },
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
          ? 'border-transparent bg-transparent px-[clamp(6px,1vw,12px)] py-[clamp(3px,0.55vw,8px)]'
          : 'border-black/[0.06] bg-white/85 px-0 py-0 backdrop-blur-xl'
      }`}
    >
      <div
        className={`mx-auto flex max-w-[1200px] items-center justify-between gap-[clamp(4px,1vw,16px)] transition-all duration-200 ease-out motion-reduce:transition-none ${
          scrolled
            ? 'h-[clamp(36px,3.9vw,56px)] rounded-full border border-black/[0.08] bg-white/80 px-[clamp(6px,1.4vw,20px)] shadow-[0_20px_44px_-28px_rgba(20,22,28,0.45)] backdrop-blur-xl'
            : 'h-[clamp(42px,5vw,72px)] rounded-none border border-transparent px-[clamp(6px,2.4vw,32px)]'
        }`}
      >
        <Link
          to="/"
          aria-label="Eureka home"
          className="shrink-0 rounded-md transition-opacity hover:opacity-80 [&>div]:gap-[clamp(2px,0.65vw,10px)] [&_img]:h-[clamp(18px,2.2vw,32px)] [&_img]:w-[clamp(18px,2.2vw,32px)] [&_span]:text-[clamp(10.5px,1.25vw,18px)]"
        >
          <Logo size="md" withWordmark />
        </Link>

        <nav
          aria-label="Landing"
          className="flex min-w-0 items-center gap-[clamp(0px,0.25vw,4px)]"
        >
          {links.map((link) => (
            <a
              key={link.href}
              href={link.href}
              className="whitespace-nowrap rounded-full px-[clamp(2px,0.95vw,14px)] py-[clamp(2px,0.6vw,8px)] text-[clamp(7.5px,1.083vw,13px)] font-medium text-[#4d525d] transition-colors hover:bg-black/[0.05] hover:text-[#14161c]"
            >
              {link.label}
            </a>
          ))}
        </nav>

        <div className="flex shrink-0 items-center gap-[clamp(3px,0.9vw,16px)]">
          <Link
            to="/signup"
            className="group/cta inline-flex h-[clamp(28px,3.2vw,44px)] items-center gap-[clamp(2px,0.45vw,6px)] whitespace-nowrap rounded-full bg-[#14161c] px-[clamp(6px,1.5vw,20px)] text-[clamp(7.5px,1.083vw,13px)] font-semibold text-white transition-transform duration-200 hover:-translate-y-0.5"
          >
            Get started
            <Arrow className="text-[clamp(9px,1.15vw,16px)]" />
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
    className: 'left-[1%] top-[1%] h-[26%] w-[40%]',
    focus: 'object-center',
    z: 10,
    delay: -0.4,
    duration: 7.5,
  },
  {
    src: '/landing/students-planning.webp',
    className: 'left-[6%] top-[29%] h-[46%] w-[55%]',
    focus: 'object-[55%_50%]',
    z: 30,
    delay: -2.3,
    duration: 8.5,
  },
  {
    src: '/landing/student-portrait.webp',
    className: 'left-[68%] top-[3%] h-[25%] w-[25%]',
    focus: 'object-center',
    z: 40,
    delay: -3.8,
    duration: 6.8,
  },
  {
    src: '/landing/students-classroom.webp',
    className: 'left-[63%] top-[51%] h-[29%] w-[35%]',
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
  kind: 'solid' | 'outline'
  z: number
}

const heroPixels: HeroPixel[] = [
  // The Eureka mark, rebuilt at the centre: a solid blue tile and an
  // outlined tile set into its corner.
  { left: 50, top: 14, size: 8, kind: 'solid', z: 24 },
  { left: 54, top: 18, size: 8, kind: 'outline', z: 25 },

  // Trail rising toward the portrait.
  { left: 60, top: 7, size: 4, kind: 'solid', z: 35 },
  { left: 54, top: 2.5, size: 5, kind: 'outline', z: 35 },
  { left: 63, top: 31, size: 3, kind: 'outline', z: 35 },

  // Pixels between the portrait and the classroom tile.
  { left: 73, top: 35, size: 6, kind: 'outline', z: 35 },
  { left: 83, top: 42, size: 2.5, kind: 'solid', z: 35 },
  { left: 88, top: 32, size: 2, kind: 'solid', z: 35 },

  // Left margin.
  { left: 2, top: 48, size: 3, kind: 'outline', z: 35 },

  // Trail falling below the large tile.
  { left: 14, top: 84, size: 5, kind: 'outline', z: 35 },
  { left: 8, top: 90, size: 3, kind: 'solid', z: 35 },
  { left: 30, top: 88, size: 2.5, kind: 'solid', z: 35 },

  // Bottom right.
  { left: 71, top: 91, size: 2.5, kind: 'solid', z: 35 },
  { left: 82, top: 86, size: 4, kind: 'outline', z: 35 },
]

const pixelStyles: Record<HeroPixel['kind'], string> = {
  solid: 'bg-[#3b5af0]',
  outline: 'border-[1.5px] border-[#3b5af0]',
}

function HeroCollage() {
  return (
    <div className="relative ml-auto aspect-square w-full max-w-[520px]">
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
      <div className="relative mx-auto grid w-full max-w-[1440px] grid-cols-[1.26fr_0.74fr] items-center gap-[clamp(8px,3.89vw,56px)] px-[clamp(12px,2.78vw,40px)] pb-[clamp(28px,7.78vw,112px)] pt-[clamp(20px,5.55vw,80px)]">
        <div className="min-w-0">
          <h1 className="text-[clamp(18px,5.55vw,80px)] font-bold leading-[1.06] tracking-[-0.04em] text-[#14161c] text-balance">
            The clearest path to{' '}
            <span className="inline-block whitespace-nowrap bg-gradient-to-r from-[#3b5af0] via-[#5460f2] to-[#8b5cf6] bg-clip-text pb-1 text-transparent">
              global opportunities.
            </span>
          </h1>

          <div
            aria-hidden="true"
            className="mt-[clamp(10px,1.67vw,24px)] flex items-center gap-[clamp(4px,0.55vw,8px)]"
          >
            <span className="h-[clamp(3px,0.35vw,5px)] w-[clamp(18px,2.2vw,32px)] rounded-full bg-[#3b5af0]" />
            <span className="h-[clamp(3px,0.35vw,5px)] w-[clamp(10px,1.1vw,16px)] rounded-full bg-gradient-to-r from-[#5460f2] to-[#8b5cf6]" />
          </div>

          <p className="mt-[clamp(10px,1.95vw,28px)] max-w-[48ch] text-[clamp(10px,1.15vw,16.5px)] leading-[1.7] text-[#565b66] text-pretty">
            Eureka enables young people to identify high-value opportunities, develop
            the skills to pursue them, and turn ambition into meaningful experiences.
          </p>

          <div className="mt-[clamp(14px,2.5vw,36px)] flex flex-wrap items-center gap-x-[clamp(8px,1.67vw,24px)] gap-y-[clamp(6px,0.8vw,12px)]">
            <PrimaryCta to="/signup" gradient>
              Find your opportunity
            </PrimaryCta>
            <a
              href="#how-it-works"
              className="whitespace-nowrap text-[clamp(9.5px,0.92vw,13px)] font-medium text-[#4d525d] underline decoration-black/15 underline-offset-4 transition-colors hover:text-[#14161c]"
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
/* How Eureka Works                                                    */
/* ------------------------------------------------------------------ */

function HowEurekaWorks() {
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
    <section id="how-eureka-works" className="scroll-mt-24">
      <div className="mx-auto max-w-[1200px] px-[clamp(12px,2.67vw,32px)] py-[clamp(40px,7.5vw,112px)]">
        <SectionIntro
          eyebrow="How Eureka Works"
          title={
            <>
              Less searching.
              <br />
              Better applications.
            </>
          }
          body="A catalogue built on the boring things that matter: correct deadlines, official links and funding that is actually available."
        />

        <div className="mt-[clamp(20px,3.2vw,48px)] grid grid-cols-3 gap-[clamp(6px,1.1vw,16px)]">
          {features.map((feature) => (
            <article
              key={feature.title}
              className="min-w-0 rounded-[clamp(8px,1.4vw,20px)] border border-black/[0.06] bg-white p-[clamp(8px,2.3vw,28px)] transition-colors hover:border-black/[0.12]"
            >
              <span className="flex h-[clamp(22px,3.67vw,44px)] w-[clamp(22px,3.67vw,44px)] items-center justify-center rounded-[clamp(6px,1vw,12px)] bg-[#eef2ff] text-[#3b5af0]">
                <span
                  className="material-symbols-outlined text-[clamp(11px,1.75vw,21px)]"
                  aria-hidden="true"
                >
                  {feature.icon}
                </span>
              </span>
              <h3 className="mt-[clamp(8px,1.7vw,24px)] text-[clamp(10.5px,1.42vw,17px)] font-bold leading-[1.35] tracking-[-0.015em] text-[#14161c]">
                {feature.title}
              </h3>
              <p className="mt-[clamp(4px,0.55vw,8px)] text-[clamp(8.5px,1.083vw,13px)] leading-[1.55] text-[#5d626d]">
                {feature.body}
              </p>
            </article>
          ))}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Statement band (floating chips + hand-drawn accent)                 */
/* ------------------------------------------------------------------ */

function StatementBand() {
  return (
    <section className="relative overflow-hidden border-y border-[#e3eaf5] bg-[linear-gradient(68deg,#e7faf5_0%,#e0ecfd_48%,#fefafc_100%)]">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_-30%,rgba(255,255,255,0.9)_0%,rgba(255,255,255,0)_60%)]"
      />

      <div className="relative mx-auto flex min-h-[clamp(300px,34vw,470px)] max-w-[1440px] items-center justify-center px-[clamp(12px,2.22vw,32px)] py-[clamp(24px,4.44vw,64px)]">
        <TileField side="left" />
        <TileField side="right" />

        <div className="relative z-30 mx-auto w-[48%] max-w-[700px] text-center">
          <svg
            aria-hidden="true"
            viewBox="0 0 48 40"
            fill="none"
            className="absolute w-[clamp(18px,2.6vw,34px)] rotate-[-8deg] text-[#3b5af0]"
            style={{ left: '-5%', top: '-24%' }}
          >
            <path
              d="M8 34C2 25 4 15 12 9M20 36c-5-9-3-19 5-24M33 38c-4-8-2-17 5-21"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
          </svg>

          <h2 className="text-[clamp(15px,3.35vw,50px)] font-bold leading-[1.06] tracking-[-0.045em] text-[#14161c] text-balance">
            Discover what’s possible.
            <span className="mt-[0.08em] block">
              Understand how to{' '}
              <span className="relative inline-block">
                get there.
                <svg
                  aria-hidden="true"
                  viewBox="0 0 220 18"
                  preserveAspectRatio="none"
                  fill="none"
                  className="absolute -bottom-[0.18em] left-0 h-[clamp(6px,0.9vw,13px)] w-full overflow-visible"
                >
                  <path
                    d="M4 12C42 4 92 4 132 8c32 3 58 4 84 0"
                    stroke="#3b5af0"
                    strokeWidth="5"
                    strokeLinecap="round"
                  />
                  <path
                    d="M16 15c38-4 78-4 112-1"
                    stroke="#b06cf5"
                    strokeWidth="2"
                    strokeLinecap="round"
                    opacity=".55"
                  />
                </svg>
              </span>
            </span>
          </h2>

          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            className="absolute w-[clamp(9px,1.3vw,18px)] text-[#b06cf5]"
            style={{ right: '-2%', bottom: '4%' }}
          >
            <path
              d="M12 1.5c.7 5.2 2.3 6.8 7.5 7.5-5.2.7-6.8 2.3-7.5 7.5-.7-5.2-2.3-6.8-7.5-7.5 5.2-.7 6.8-2.3 7.5-7.5Z"
              fill="currentColor"
            />
          </svg>
          <span
            aria-hidden="true"
            className="absolute right-[8%] top-[2%] h-[clamp(3px,0.55vw,7px)] w-[clamp(3px,0.55vw,7px)] rounded-full bg-[#fbc71f]"
          />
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
      <div className="mx-auto max-w-[1200px] px-[clamp(12px,2.67vw,32px)] py-[clamp(40px,7.5vw,112px)]">
        <div className="flex items-end justify-between gap-[clamp(8px,2.5vw,32px)]">
          <SectionIntro
            eyebrow="How it works"
            title="From profile to application in three steps."
          />
          <a
            href="#opportunities"
            className="inline-flex shrink-0 items-center gap-[clamp(2px,0.4vw,6px)] whitespace-nowrap text-[clamp(9px,0.92vw,13px)] font-semibold text-[#3b5af0] underline-offset-4 hover:underline"
          >
            See what’s open now
            <span
              className="material-symbols-outlined text-[clamp(10px,1.15vw,16px)]"
              aria-hidden="true"
            >
              arrow_downward
            </span>
          </a>
        </div>

        <ol className="mt-[clamp(20px,3.7vw,56px)] grid grid-cols-3 divide-x divide-black/[0.07]">
          {steps.map((step) => (
            <li
              key={step.number}
              className="min-w-0 px-[clamp(8px,2.2vw,32px)] first:pl-0 last:pr-0"
            >
              <span className="text-[clamp(8px,0.76vw,12px)] font-bold tracking-[0.18em] text-[#3b5af0]">
                STEP {step.number}
              </span>
              <h3 className="mt-[clamp(6px,1.1vw,16px)] text-[clamp(11px,1.67vw,20px)] font-bold leading-[1.35] tracking-[-0.02em] text-[#14161c]">
                {step.title}
              </h3>
              <p className="mt-[clamp(4px,0.55vw,8px)] max-w-[34ch] text-[clamp(8.5px,1.125vw,13.5px)] leading-[1.55] text-[#5d626d]">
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
    <div className="animate-pulse rounded-[clamp(8px,1.33vw,16px)] border border-black/[0.06] bg-white p-[clamp(8px,2vw,24px)]">
      <div className="h-[clamp(10px,1.67vw,20px)] w-[30%] rounded-full bg-black/[0.06]" />
      <div className="mt-[clamp(8px,1.67vw,20px)] h-[clamp(12px,2vw,24px)] w-3/4 rounded bg-black/[0.06]" />
      <div className="mt-[clamp(4px,1vw,12px)] h-[clamp(8px,1.33vw,16px)] w-1/2 rounded bg-black/[0.05]" />
      <div className="mt-[clamp(16px,3.33vw,40px)] h-[clamp(8px,1.33vw,16px)] w-2/5 rounded bg-black/[0.05]" />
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
      <div className="mx-auto max-w-[1200px] px-[clamp(12px,2.67vw,32px)] py-[clamp(40px,7.5vw,112px)]">
        <div className="flex items-end justify-between gap-[clamp(8px,2.5vw,32px)]">
          <SectionIntro
            eyebrow="Live catalogue"
            title="Open right now."
            body="A sample of what is published and still open. Create an account to see the full, ranked catalogue."
          />
          <Link
            to="/login"
            className="inline-flex shrink-0 items-center gap-[clamp(2px,0.4vw,6px)] whitespace-nowrap text-[clamp(9px,0.92vw,13px)] font-semibold text-[#3b5af0] underline-offset-4 hover:underline"
          >
            Browse all
            <span
              className="material-symbols-outlined text-[clamp(10px,1.15vw,16px)]"
              aria-hidden="true"
            >
              arrow_forward
            </span>
          </Link>
        </div>

        <div className="mt-[clamp(16px,2.8vw,40px)] grid grid-cols-3 gap-[clamp(6px,1.1vw,16px)]">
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
                  className="group flex min-w-0 flex-col justify-between rounded-[clamp(8px,1.33vw,16px)] border border-black/[0.07] bg-white p-[clamp(8px,2vw,24px)] transition-all duration-200 hover:-translate-y-0.5 hover:border-black/[0.14] hover:shadow-[0_18px_40px_-28px_rgba(20,22,28,0.35)]"
                >
                  <div className="min-w-0">
                    <div className="flex items-center justify-between gap-[clamp(3px,0.67vw,8px)]">
                      <span className="rounded-full bg-[#eef2ff] px-[clamp(4px,0.83vw,10px)] py-[clamp(2px,0.33vw,4px)] text-[clamp(7.5px,0.875vw,10.5px)] font-semibold uppercase tracking-[0.08em] text-[#3b5af0]">
                        {opp.category ?? 'Opportunity'}
                      </span>
                      {opp.fullRide && (
                        <span className="shrink-0 text-[clamp(7.5px,0.875vw,10.5px)] font-medium text-[#127a47]">
                          Fully funded
                        </span>
                      )}
                    </div>
                    <h3 className="mt-[clamp(8px,1.33vw,16px)] text-[clamp(10.5px,1.5vw,18px)] font-bold leading-[1.35] tracking-[-0.015em] text-[#14161c]">
                      {opp.title}
                    </h3>
                    <p className="mt-[clamp(4px,0.67vw,8px)] line-clamp-2 text-[clamp(8.5px,1.04vw,12.5px)] leading-[1.55] text-[#5d626d]">
                      {opp.award}
                    </p>
                  </div>

                  <div className="mt-[clamp(10px,2vw,24px)] flex items-center justify-between gap-[clamp(4px,1vw,12px)] border-t border-black/[0.06] pt-[clamp(6px,1.33vw,16px)]">
                    <span
                      className={`min-w-0 text-[clamp(8px,0.96vw,11.5px)] font-medium tabular-nums ${
                        urgent ? 'text-[#8a4b08]' : 'text-[#6b7280]'
                      }`}
                    >
                      {deadlineLabel(opp)}
                    </span>
                    <span className="material-symbols-outlined shrink-0 text-[clamp(10px,1.33vw,16px)] text-[#3b5af0] transition-transform group-hover:translate-x-0.5">
                      arrow_forward
                    </span>
                  </div>
                </Link>
              )
            })
          ) : (
            <div className="col-span-3 rounded-[clamp(8px,1.33vw,16px)] border border-dashed border-black/[0.12] bg-white/60 p-[clamp(14px,2.67vw,32px)]">
              <p className="text-[clamp(11px,1.25vw,15px)] font-semibold text-[#14161c]">
                The next batch is on its way.
              </p>
              <p className="mt-[clamp(3px,0.33vw,4px)] max-w-[60ch] text-[clamp(9px,1.083vw,13px)] leading-[1.6] text-[#5d626d]">
                The catalogue is refreshed twice a day. Create a free account and you
                will see every published opportunity the moment it goes live.
              </p>
              <PrimaryCta to="/signup" className="mt-[clamp(10px,1.67vw,20px)]">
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
      <div className="mx-auto grid max-w-[1200px] grid-cols-[0.8fr_1.2fr] gap-[clamp(14px,4vw,48px)] px-[clamp(12px,2.67vw,32px)] py-[clamp(40px,7.5vw,112px)]">
        <SectionIntro
          eyebrow="FAQ"
          title="Good questions, straight answers."
          body="Everything you need to know before you create an account."
        />

        <div className="min-w-0 border-t border-black/[0.08]">
          {items.map((item) => (
            <details key={item.q} className="group border-b border-black/[0.08]">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-[clamp(6px,2vw,24px)] py-[clamp(8px,1.67vw,20px)] text-[clamp(10px,1.25vw,15px)] font-semibold leading-[1.35] text-[#14161c] [&::-webkit-details-marker]:hidden">
                {item.q}
                <span
                  className="material-symbols-outlined shrink-0 text-[clamp(12px,1.67vw,20px)] text-[#8c8f98] transition-transform duration-200 group-open:rotate-45"
                  aria-hidden="true"
                >
                  add
                </span>
              </summary>
              <p className="max-w-[62ch] pb-[clamp(8px,1.67vw,20px)] text-[clamp(8.5px,1.125vw,13.5px)] leading-[1.55] text-[#5d626d]">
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
      <div className="mx-auto grid max-w-[1200px] grid-cols-[1.6fr_1fr_1fr] gap-[clamp(10px,2.5vw,40px)] px-[clamp(12px,2.67vw,32px)] py-[clamp(24px,4.5vw,64px)]">
        <div className="min-w-0">
          <div className="[&>div]:gap-[clamp(3px,0.6vw,10px)] [&_img]:h-[clamp(18px,2.2vw,32px)] [&_img]:w-[clamp(18px,2.2vw,32px)] [&_span]:text-[clamp(11px,1.25vw,18px)]">
            <Logo size="md" withWordmark tone="light" />
          </div>
          <p className="mt-[clamp(8px,1.1vw,16px)] max-w-[34ch] text-[clamp(8.5px,1.04vw,12.5px)] leading-[1.55] text-white/65">
            Verified scholarships, fellowships, internships and conferences for
            students — with deadlines you can trust.
          </p>
        </div>

        <div className="min-w-0">
          <p className="text-[clamp(8px,0.92vw,11px)] font-semibold uppercase tracking-[0.16em] text-white/50">
            Explore
          </p>
          <ul className="mt-[clamp(8px,1.1vw,16px)] space-y-[clamp(4px,0.7vw,10px)] text-[clamp(9px,1.083vw,13px)] leading-[1.4] text-white/75">
            <li>
              <a href="#how-eureka-works" className="transition-colors hover:text-white">
                How Eureka Works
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

        <div className="min-w-0">
          <p className="text-[clamp(8px,0.92vw,11px)] font-semibold uppercase tracking-[0.16em] text-white/50">
            Account
          </p>
          <ul className="mt-[clamp(8px,1.1vw,16px)] space-y-[clamp(4px,0.7vw,10px)] text-[clamp(9px,1.083vw,13px)] leading-[1.4] text-white/75">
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
        <div className="mx-auto flex max-w-[1200px] items-center justify-between gap-[clamp(8px,2vw,24px)] px-[clamp(12px,2.67vw,32px)] py-[clamp(10px,1.67vw,24px)] text-[clamp(8px,0.96vw,11.5px)] leading-[1.45] text-white/45">
          <p>© 2026 Eureka. Built for students, everywhere.</p>
          <p className="text-right">
            Opportunities are user-verified; always confirm with the provider.
          </p>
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
    <div className="min-h-dvh overflow-x-clip bg-white text-[#14161c] antialiased">
      <LandingNav />
      <main id="main-content">
        <Hero />
        <StatementBand />
        <HowEurekaWorks />
        <HowItWorks />
        <ClosingSoon />
        <Faq />
      </main>
      <LandingFooter />
    </div>
  )
}
