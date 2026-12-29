import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import Logo from '../components/Logo'
import { StatementChipGrid, TileField } from '../components/LandingTileField'
import { getPublishedOpportunities } from '../lib/store'
import { daysUntil, shortDeadline } from '../lib/format'
import type { Opportunity } from '../data/mockData'

/* ------------------------------------------------------------------ */
/* Small shared pieces                                                 */
/* ------------------------------------------------------------------ */

function Arrow({
  className = 'text-[16px] xl:text-[clamp(11px,1.15vw,17px)]',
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
      className={`group/cta inline-flex h-12 items-center gap-2 rounded-full px-6 text-[13px] font-semibold text-white shadow-[0_14px_30px_-14px_rgba(20,22,28,0.65)] transition-transform duration-200 hover:-translate-y-0.5 xl:h-[clamp(30px,3.35vw,48px)] xl:gap-[clamp(4px,0.55vw,8px)] xl:px-[clamp(10px,1.7vw,24px)] xl:text-[clamp(9.5px,0.92vw,13px)] ${
        gradient
          ? 'bg-gradient-to-r from-[#0061EF] via-[#2F80FF] to-[#5FA8FF]'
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
    <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[#71767f] xl:text-[clamp(8px,0.92vw,11px)] xl:tracking-[0.2em]">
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
      <h2 className="mt-3 text-[clamp(28px,7.6vw,36px)] font-bold leading-[1.1] tracking-[-0.035em] text-[#14161c] text-balance xl:mt-[clamp(8px,1.1vw,16px)] xl:text-[clamp(20px,3.33vw,40px)] xl:leading-[1.08]">
        {title}
      </h2>
      {body && (
        <p className="mt-3 max-w-[54ch] text-[15px] leading-7 text-[#5d626d] text-pretty xl:mt-[clamp(8px,1.1vw,16px)] xl:text-[clamp(10px,1.25vw,15px)] xl:leading-[1.7]">
          {body}
        </p>
      )}
    </div>
  )
}

function HandUnderline({ className = '' }: { className?: string }) {
  return (
    <svg
      aria-hidden="true"
      viewBox="0 0 220 18"
      preserveAspectRatio="none"
      fill="none"
      className={`absolute left-0 w-full overflow-visible ${className}`}
    >
      <path
        d="M4 12C42 4 92 4 132 8c32 3 58 4 84 0"
        stroke="#0061EF"
        strokeWidth="5"
        strokeLinecap="round"
      />
      <path
        d="M16 15c38-4 78-4 112-1"
        stroke="#0061EF"
        strokeWidth="2"
        strokeLinecap="round"
        opacity=".55"
      />
    </svg>
  )
}

/* ------------------------------------------------------------------ */
/* Header                                                              */
/* ------------------------------------------------------------------ */

function LandingNav() {
  const links: { label: string; href?: string; to?: string }[] = [
    { href: '#how-it-works', label: 'How It Works' },
    { to: '/opportunities', label: 'Opportunities' },
    { href: '#faq', label: 'FAQ' },
  ]

  const [scrolled, setScrolled] = useState(
    () => typeof window !== 'undefined' && window.scrollY > 8,
  )
  const [menuOpen, setMenuOpen] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  useEffect(() => {
    if (!menuOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMenuOpen(false)
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [menuOpen])

  return (
    <header
      className={`sticky top-0 z-40 border-b transition-[background-color,border-color,padding] duration-200 ease-out ${
        scrolled
          ? 'border-transparent bg-transparent px-3 py-2 xl:px-[clamp(6px,1vw,12px)] xl:py-[clamp(3px,0.55vw,8px)]'
          : 'border-black/[0.06] bg-white/90 px-0 py-0 backdrop-blur-xl'
      }`}
    >
      <div
        className={`mx-auto flex max-w-[1200px] items-center justify-between gap-3 transition-all duration-200 ease-out xl:gap-[clamp(4px,1vw,16px)] ${
          scrolled
            ? 'h-14 rounded-full border border-black/[0.08] bg-white/95 px-4 shadow-[0_20px_44px_-28px_rgba(20,22,28,0.45)] backdrop-blur-xl xl:h-[clamp(36px,3.9vw,56px)] xl:px-[clamp(6px,1.4vw,20px)]'
            : 'h-16 rounded-none border border-transparent px-4 xl:h-[clamp(42px,5vw,72px)] xl:px-[clamp(6px,2.4vw,32px)]'
        }`}
      >
        <Link
          to="/"
          aria-label="Eureka home"
          className="shrink-0 rounded-md transition-opacity hover:opacity-80 xl:[&>div]:gap-[clamp(2px,0.65vw,10px)] xl:[&_img]:h-[clamp(18px,2.2vw,32px)] xl:[&_img]:w-[clamp(18px,2.2vw,32px)] xl:[&_span]:text-[clamp(10.5px,1.25vw,18px)]"
        >
          <Logo size="md" withWordmark />
        </Link>

        <nav
          aria-label="Landing"
          className="hidden min-w-0 items-center gap-[clamp(0px,0.25vw,4px)] xl:flex"
        >
          {links.map((link) =>
            link.to ? (
              <Link
                key={link.label}
                to={link.to}
                className="whitespace-nowrap rounded-full px-[clamp(8px,0.95vw,14px)] py-2 text-[clamp(11px,1.083vw,13px)] font-medium text-[#4d525d] transition-colors hover:bg-black/[0.05] hover:text-[#14161c]"
              >
                {link.label}
              </Link>
            ) : (
              <a
                key={link.label}
                href={link.href}
                className="whitespace-nowrap rounded-full px-[clamp(8px,0.95vw,14px)] py-2 text-[clamp(11px,1.083vw,13px)] font-medium text-[#4d525d] transition-colors hover:bg-black/[0.05] hover:text-[#14161c]"
              >
                {link.label}
              </a>
            ),
          )}
        </nav>

        <div className="flex shrink-0 items-center gap-2 xl:gap-[clamp(3px,0.9vw,16px)]">
          <Link
            to="/signup"
            className="group/cta inline-flex h-11 items-center gap-1.5 whitespace-nowrap rounded-full bg-[#14161c] px-4 text-[13px] font-semibold text-white transition-transform duration-200 hover:-translate-y-0.5 xl:h-[clamp(30px,3.2vw,44px)] xl:gap-[clamp(2px,0.45vw,6px)] xl:px-[clamp(6px,1.5vw,20px)] xl:text-[clamp(10px,1.083vw,13px)]"
          >
            Get started
            <Arrow className="text-[16px] xl:text-[clamp(9px,1.15vw,16px)]" />
          </Link>
          <button
            type="button"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
            aria-controls="landing-mobile-menu"
            onClick={() => setMenuOpen((open) => !open)}
            className="flex h-11 w-11 shrink-0 items-center justify-center rounded-full border border-black/[0.08] bg-white text-[#14161c] transition-colors active:bg-black/[0.04] xl:hidden"
          >
            <span className="material-symbols-outlined text-[24px]" aria-hidden="true">
              {menuOpen ? 'close' : 'menu'}
            </span>
          </button>
        </div>
      </div>

      {menuOpen && (
        <div
          id="landing-mobile-menu"
          className="absolute inset-x-3 top-full z-50 mt-2 rounded-2xl border border-black/[0.08] bg-white p-2 shadow-[0_24px_60px_-24px_rgba(20,22,28,0.35)] xl:hidden"
        >
          <nav aria-label="Mobile landing" className="flex flex-col">
            {links.map((link) =>
              link.to ? (
                <Link
                  key={link.label}
                  to={link.to}
                  onClick={() => setMenuOpen(false)}
                  className="flex h-12 items-center rounded-xl px-4 text-[15px] font-medium text-[#14161c] transition-colors hover:bg-[#f4f7ff] active:bg-[#eef4ff]"
                >
                  {link.label}
                </Link>
              ) : (
                <a
                  key={link.label}
                  href={link.href}
                  onClick={() => setMenuOpen(false)}
                  className="flex h-12 items-center rounded-xl px-4 text-[15px] font-medium text-[#14161c] transition-colors hover:bg-[#f4f7ff] active:bg-[#eef4ff]"
                >
                  {link.label}
                </a>
              ),
            )}
          </nav>
        </div>
      )}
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
    src: '/landing/stage-speaker.webp',
    className: 'left-[6%] top-[29%] h-[46%] w-[55%]',
    focus: 'object-[55%_42%]',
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
    src: '/landing/competition-winners.webp',
    className: 'left-[63%] top-[51%] h-[29%] w-[35%]',
    focus: 'object-[50%_40%]',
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
  solid: 'bg-[#0061EF]',
  outline: 'border-[1.5px] border-[#0061EF]',
}

function HeroCollage() {
  return (
    <div className="relative mx-auto aspect-square w-full max-w-[400px] xl:ml-auto xl:max-w-[520px]">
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
            className="absolute inset-0 bg-gradient-to-tr from-[#1b2a78]/18 via-[#0061EF]/6 to-[#5FA8FF]/10 mix-blend-multiply"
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
      <div className="relative mx-auto grid w-full max-w-[1440px] grid-cols-1 items-center gap-10 px-5 pb-14 pt-10 xl:grid-cols-[1.26fr_0.74fr] xl:gap-[clamp(8px,3.89vw,56px)] xl:px-[clamp(12px,2.78vw,40px)] xl:pb-[clamp(28px,7.78vw,112px)] xl:pt-[clamp(20px,5.55vw,80px)]">
        <div className="min-w-0">
          <h1 className="text-[clamp(30px,8.6vw,44px)] font-bold leading-[1.06] tracking-[-0.04em] text-[#14161c] text-balance xl:text-[clamp(18px,5.55vw,80px)]">
            The clearest path to{' '}
            <span className="inline-block bg-gradient-to-r from-[#0061EF] via-[#2F80FF] to-[#5FA8FF] bg-clip-text pb-1 text-transparent xl:whitespace-nowrap">
              global opportunities.
            </span>
          </h1>

          <div
            aria-hidden="true"
            className="mt-5 flex items-center gap-2 xl:mt-[clamp(10px,1.67vw,24px)] xl:gap-[clamp(4px,0.55vw,8px)]"
          >
            <span className="h-1 w-8 rounded-full bg-[#0061EF] xl:h-[clamp(3px,0.35vw,5px)] xl:w-[clamp(18px,2.2vw,32px)]" />
            <span className="h-1 w-4 rounded-full bg-gradient-to-r from-[#2F80FF] to-[#5FA8FF] xl:h-[clamp(3px,0.35vw,5px)] xl:w-[clamp(10px,1.1vw,16px)]" />
          </div>

          <p className="mt-5 max-w-[48ch] text-[16px] leading-7 text-[#565b66] text-pretty xl:mt-[clamp(10px,1.95vw,28px)] xl:text-[clamp(10px,1.15vw,16.5px)] xl:leading-[1.7]">
            Eureka enables young people to identify high-value opportunities, develop
            the skills to pursue them, and turn ambition into meaningful experiences.
          </p>

          <div className="mt-7 flex flex-wrap items-center gap-x-5 gap-y-3 xl:mt-[clamp(14px,2.5vw,36px)] xl:gap-x-[clamp(8px,1.67vw,24px)] xl:gap-y-[clamp(6px,0.8vw,12px)]">
            <PrimaryCta to="/opportunities" gradient>
              Find your opportunity
            </PrimaryCta>
            <a
              href="#how-it-works"
              className="whitespace-nowrap text-[13px] font-medium text-[#4d525d] underline decoration-black/15 underline-offset-4 transition-colors hover:text-[#14161c] xl:text-[clamp(9.5px,0.92vw,13px)]"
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
/* How it works                                                        */
/* ------------------------------------------------------------------ */

function HowItWorks() {
  const [openStep, setOpenStep] = useState<number | null>(null)
  const steps = [
    {
      icon: 'person',
      title: 'Create Your Profile',
      body: 'Set up your account in minutes by sharing your background, skills, and goals so we understand what you are looking for.',
    },
    {
      icon: 'explore',
      title: 'Discover Tailored Opportunities',
      body: 'Browse a curated list of opportunities matched specifically to your profile and interests.',
    },
    {
      icon: 'groups',
      title: 'Apply to a Free Sprint',
      body: 'Apply to a free, structured sprint built around the opportunity you want to pursue. Selected students get a workspace with milestones and a mentor.',
    },
    {
      icon: 'school',
      title: 'Get Mentored & Build Skills',
      body: 'Work through eligibility checks, essay deliverables and submission milestones with a mentor, then share your outcome so we can keep improving.',
    },
    {
      icon: 'rocket_launch',
      title: 'Submit Competitive Applications',
      body: 'Put everything together and submit polished, high-impact applications with confidence.',
    },
  ]

  return (
    <section id="how-it-works" className="scroll-mt-24">
      <div className="mx-auto max-w-[1440px] px-5 py-16 xl:px-[clamp(12px,2.78vw,40px)] xl:py-[clamp(40px,7.5vw,112px)]">
        <SectionIntro eyebrow="How It Works" title="Five steps from profile to application." />

        <ul className="mt-8 flex flex-col gap-3 xl:mt-[clamp(20px,3.2vw,48px)] xl:flex-row xl:gap-[clamp(8px,1.3vw,20px)]">
          {steps.map((step, index) => {
            const isOpen = openStep === index
            return (
              <li
                key={step.title}
                tabIndex={0}
                onPointerEnter={(event) => {
                  if (event.pointerType !== 'touch') setOpenStep(index)
                }}
                onPointerLeave={(event) => {
                  if (event.pointerType !== 'touch') setOpenStep(null)
                }}
                onPointerDown={(event) => {
                  if (event.pointerType === 'touch') {
                    setOpenStep((current) => (current === index ? null : index))
                  }
                }}
                onFocus={(event) => {
                  if (event.currentTarget.matches(':focus-visible')) setOpenStep(index)
                }}
                onBlur={() => setOpenStep((current) => (current === index ? null : current))}
                onKeyDown={(event) => {
                  if (event.key === 'Enter' || event.key === ' ') {
                    event.preventDefault()
                    setOpenStep((current) => (current === index ? null : index))
                  }
                }}
                className={`flex min-w-0 flex-col rounded-2xl border border-[#0061EF] p-5 transition-[flex-grow,background-color,border-color,color,box-shadow] duration-200 ease-out focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0061EF] xl:h-[clamp(156px,19vw,215px)] xl:flex-1 xl:basis-0 xl:rounded-[clamp(10px,1.2vw,18px)] xl:p-[clamp(12px,1.4vw,20px)] ${
                  isOpen
                    ? 'bg-white text-[#14161c] shadow-[0_18px_40px_-28px_rgba(0,97,239,0.45)] xl:grow-[1.8]'
                    : 'bg-[#0061EF] text-white'
                }`}
              >
                <div className="flex items-start justify-between gap-3 xl:gap-[clamp(6px,0.8vw,12px)]">
                  <span
                    className={`flex h-10 w-10 items-center justify-center rounded-xl transition-colors xl:h-[clamp(28px,3vw,42px)] xl:w-[clamp(28px,3vw,42px)] xl:rounded-[clamp(6px,0.8vw,12px)] ${
                      isOpen ? 'bg-[#eef4ff] text-[#0061EF]' : 'bg-white/15 text-white'
                    }`}
                  >
                    <span
                      className="material-symbols-outlined text-[20px] xl:text-[clamp(14px,1.55vw,22px)]"
                      aria-hidden="true"
                    >
                      {step.icon}
                    </span>
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span
                      className={`text-[14px] font-bold tracking-[-0.02em] transition-colors xl:text-[clamp(11px,1.25vw,19px)] ${
                        isOpen ? 'text-[#0061EF]/45' : 'text-white/45'
                      }`}
                    >
                      Step {index + 1}
                    </span>
                    <span
                      className={`material-symbols-outlined text-[18px] transition-colors xl:hidden ${
                        isOpen ? 'text-[#0061EF]' : 'text-white/55'
                      }`}
                      aria-hidden="true"
                    >
                      {isOpen ? 'expand_less' : 'expand_more'}
                    </span>
                  </span>
                </div>
                <h3 className="mt-3 text-[18px] font-bold leading-[1.3] tracking-[-0.02em] xl:mt-[clamp(10px,1.2vw,16px)] xl:h-[2.5em] xl:overflow-hidden xl:text-[clamp(12px,1.1vw,17px)] xl:leading-[1.25]">
                  {step.title}
                </h3>
                <p
                  className={`text-[14px] leading-[1.55] transition-[opacity,color] duration-200 ease-out xl:mt-[clamp(4px,0.55vw,8px)] xl:block xl:h-[clamp(44px,4vw,60px)] xl:overflow-hidden xl:text-[clamp(8.5px,0.88vw,12px)] xl:leading-[1.5] ${
                    isOpen
                      ? 'mt-3 block text-[#5d626d] opacity-100'
                      : 'hidden text-white/85 opacity-0 xl:text-white/85'
                  }`}
                >
                  {step.body}
                </p>
              </li>
            )
          })}
        </ul>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* Statement band (floating chips + hand-drawn accent)                 */
/* ------------------------------------------------------------------ */

function StatementBand() {
  return (
    <section className="relative overflow-hidden border-y border-[#dbe5fb] bg-[linear-gradient(68deg,#f8fbff_0%,#e6eeff_38%,#d9e5ff_70%,#eef4ff_100%)]">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_50%_-30%,rgba(255,255,255,0.9)_0%,rgba(255,255,255,0)_60%)]"
      />

      <div className="relative mx-auto flex max-w-[1440px] flex-col items-center justify-center px-5 py-12 xl:min-h-[clamp(300px,34vw,470px)] xl:px-[clamp(12px,2.22vw,32px)] xl:py-[clamp(24px,4.44vw,64px)]">
        <TileField side="left" />
        <TileField side="right" />

        <div className="@container relative z-30 mx-auto w-full max-w-[560px] text-center xl:w-[48%] xl:max-w-[700px]">
          <svg
            aria-hidden="true"
            viewBox="0 0 48 40"
            fill="none"
            className="absolute -top-5 left-1 w-7 rotate-[-8deg] text-[#0061EF] xl:w-8 xl:left-[-5%] xl:top-[-24%] xl:w-[clamp(18px,2.6vw,34px)]"
          >
            <path
              d="M8 34C2 25 4 15 12 9M20 36c-5-9-3-19 5-24M33 38c-4-8-2-17 5-21"
              stroke="currentColor"
              strokeWidth="2.4"
              strokeLinecap="round"
            />
          </svg>

          <h2 className="text-[clamp(17px,7.1cqw,50px)] font-bold leading-[1.06] tracking-[-0.045em] text-[#14161c]">
            <span className="block whitespace-nowrap">Discover what’s possible.</span>
            <span className="mt-[0.08em] block whitespace-nowrap">
              Understand how to{' '}
              <span className="relative inline-block">
                get there.
                <HandUnderline className="-bottom-[0.18em] h-2.5 xl:h-[clamp(6px,0.9vw,13px)]" />
              </span>
            </span>
          </h2>

          <svg
            aria-hidden="true"
            viewBox="0 0 24 24"
            fill="none"
            className="absolute -bottom-2 right-0 w-3 text-[#0061EF] xl:right-[-2%] xl:bottom-[4%] xl:w-[clamp(9px,1.3vw,18px)]"
          >
            <path
              d="M12 1.5c.7 5.2 2.3 6.8 7.5 7.5-5.2.7-6.8 2.3-7.5 7.5-.7-5.2-2.3-6.8-7.5-7.5 5.2-.7 6.8-2.3 7.5-7.5Z"
              fill="currentColor"
            />
          </svg>
          <span
            aria-hidden="true"
            className="absolute -top-2 right-2 h-1.5 w-1.5 rounded-full bg-[#f59e0b] xl:right-[8%] xl:top-[2%] xl:h-[clamp(3px,0.55vw,7px)] xl:w-[clamp(3px,0.55vw,7px)]"
          />
        </div>

        <StatementChipGrid />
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
    <div className="h-[190px] w-[280px] shrink-0 animate-pulse rounded-2xl border border-black/[0.06] bg-white p-4 xl:h-[clamp(170px,15vw,200px)] xl:w-[clamp(240px,23vw,310px)] xl:rounded-[clamp(8px,1.33vw,16px)] xl:p-[clamp(12px,1.5vw,20px)]">
      <div className="h-[16px] w-[32%] rounded-full bg-black/[0.06] xl:h-[clamp(10px,1.33vw,16px)]" />
      <div className="mt-3 h-[20px] w-3/4 rounded bg-black/[0.06] xl:mt-[clamp(8px,1vw,14px)] xl:h-[clamp(12px,1.67vw,20px)]" />
      <div className="mt-2 h-[14px] w-1/2 rounded bg-black/[0.05] xl:mt-[clamp(4px,0.67vw,8px)] xl:h-[clamp(8px,1.11vw,14px)]" />
      <div className="mt-9 h-[14px] w-2/5 rounded bg-black/[0.05] xl:mt-[clamp(20px,2.67vw,36px)] xl:h-[clamp(8px,1.11vw,14px)]" />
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

  const marqueeOpps = useMemo(() => {
    return (opps ?? [])
      .slice()
      .sort((a, b) =>
        (a.deadlineDate ?? '9999-12-31').localeCompare(b.deadlineDate ?? '9999-12-31'),
      )
      .slice(0, 20)
  }, [opps])

  return (
    <section id="opportunities" className="scroll-mt-24 border-y border-black/[0.05] bg-[#f6f8ff]">
      <div className="mx-auto max-w-[1200px] px-5 pt-16 xl:px-[clamp(12px,2.67vw,32px)] xl:pt-[clamp(40px,7.5vw,112px)]">
        <div className="flex items-end justify-between gap-4 xl:gap-[clamp(8px,2.5vw,32px)]">
          <SectionIntro eyebrow="Live catalogue" title="Open right now." />
          <Link
            to="/opportunities"
            className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap pb-1 text-[13px] font-semibold text-[#0061EF] underline-offset-4 hover:underline xl:gap-[clamp(2px,0.4vw,6px)] xl:pb-0 xl:text-[clamp(9px,0.92vw,13px)]"
          >
            Browse all
            <span
              className="material-symbols-outlined text-[16px] xl:text-[clamp(10px,1.15vw,16px)]"
              aria-hidden="true"
            >
              arrow_forward
            </span>
          </Link>
        </div>
      </div>

      {opps === null ? (
        <div className="mx-auto mt-8 flex max-w-[1200px] gap-3 overflow-hidden px-5 pb-16 xl:mt-[clamp(16px,2.8vw,40px)] xl:gap-[clamp(10px,1.2vw,16px)] xl:px-[clamp(12px,2.67vw,32px)] xl:pb-[clamp(40px,7.5vw,112px)]">
          <OpportunitySkeleton />
          <OpportunitySkeleton />
          <OpportunitySkeleton />
          <OpportunitySkeleton />
        </div>
      ) : marqueeOpps.length > 0 ? (
        <div className="catalogue-marquee relative mt-8 overflow-hidden pb-16 xl:mt-[clamp(16px,2.8vw,40px)] xl:pb-[clamp(40px,7.5vw,112px)]">
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-0 z-10 w-8 bg-gradient-to-r from-[#f6f8ff] to-transparent xl:w-[clamp(28px,5vw,72px)]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 z-10 w-8 bg-gradient-to-l from-[#f6f8ff] to-transparent xl:w-[clamp(28px,5vw,72px)]"
          />
          <div className="catalogue-marquee-track flex w-max">
            {[0, 1].map((copy) => (
              <div
                key={copy}
                aria-hidden={copy === 1 || undefined}
                className="flex shrink-0 gap-3 pr-3 xl:gap-[clamp(10px,1.2vw,16px)] xl:pr-[clamp(10px,1.2vw,16px)]"
              >
                {marqueeOpps.map((opp) => {
                  const days = daysUntil(opp.deadlineDate)
                  const urgent = days !== null && days <= 21
                  return (
                    <Link
                      key={`${copy}-${opp.id}`}
                      to={`/opportunities/${opp.id}`}
                      tabIndex={copy === 1 ? -1 : undefined}
                      className="group flex h-[190px] w-[280px] shrink-0 flex-col justify-between rounded-2xl border border-black/[0.07] bg-white p-4 transition-[transform,box-shadow,border-color] duration-200 hover:-translate-y-0.5 hover:border-black/[0.14] hover:shadow-[0_18px_40px_-28px_rgba(20,22,28,0.35)] xl:h-[clamp(170px,15vw,200px)] xl:w-[clamp(240px,23vw,310px)] xl:rounded-[clamp(8px,1.33vw,16px)] xl:p-[clamp(12px,1.5vw,20px)]"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center justify-between gap-2 xl:gap-[clamp(3px,0.67vw,8px)]">
                          <span className="rounded-full bg-[#eef2ff] px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#0061EF] xl:px-[clamp(5px,0.7vw,9px)] xl:py-[clamp(2px,0.25vw,4px)] xl:text-[clamp(8px,0.76vw,10.5px)]">
                            {opp.category ?? 'Opportunity'}
                          </span>
                          {opp.fullRide && (
                            <span className="shrink-0 text-[10px] font-medium text-[#127a47] xl:text-[clamp(8px,0.76vw,10.5px)]">
                              Fully funded
                            </span>
                          )}
                        </div>
                        <h3 className="mt-3 line-clamp-2 text-[15px] font-bold leading-[1.35] tracking-[-0.015em] text-[#14161c] xl:mt-[clamp(8px,1vw,14px)] xl:text-[clamp(12px,1.15vw,17px)]">
                          {opp.title}
                        </h3>
                        <p className="mt-1.5 line-clamp-2 text-[12px] leading-[1.55] text-[#5d626d] xl:mt-[clamp(4px,0.55vw,8px)] xl:text-[clamp(9px,0.88vw,12px)]">
                          {opp.award}
                        </p>
                      </div>

                      <div className="flex items-center justify-between gap-2 border-t border-black/[0.06] pt-2.5 xl:gap-[clamp(4px,1vw,12px)] xl:pt-[clamp(6px,1vw,12px)]">
                        <span
                          className={`min-w-0 truncate text-[11px] font-medium tabular-nums xl:text-[clamp(8.5px,0.82vw,11px)] ${
                            urgent ? 'text-[#8a4b08]' : 'text-[#6b7280]'
                          }`}
                        >
                          {deadlineLabel(opp)}
                        </span>
                        <span className="material-symbols-outlined shrink-0 text-[16px] text-[#0061EF] transition-transform group-hover:translate-x-0.5 xl:text-[clamp(11px,1.15vw,15px)]">
                          arrow_forward
                        </span>
                      </div>
                    </Link>
                  )
                })}
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="mx-auto max-w-[1200px] px-5 pb-16 xl:px-[clamp(12px,2.67vw,32px)] xl:pb-[clamp(40px,7.5vw,112px)]">
          <div className="mt-8 rounded-2xl border border-dashed border-black/[0.12] bg-white/60 p-6 xl:mt-[clamp(16px,2.8vw,40px)] xl:rounded-[clamp(8px,1.33vw,16px)] xl:p-[clamp(14px,2.67vw,32px)]">
            <p className="text-[16px] font-semibold text-[#14161c] xl:text-[clamp(11px,1.25vw,15px)]">
              The next batch is on its way.
            </p>
            <p className="mt-2 max-w-[60ch] text-[14px] leading-[1.6] text-[#5d626d] xl:mt-[clamp(3px,0.33vw,4px)] xl:text-[clamp(9px,1.083vw,13px)]">
              The catalogue is refreshed twice a day. Create a free account and you
              will see every published opportunity the moment it goes live.
            </p>
            <PrimaryCta to="/signup" className="mt-4 xl:mt-[clamp(10px,1.67vw,20px)]">
              Create an account
            </PrimaryCta>
          </div>
        </div>
      )}
    </section>
  )
}

/* ------------------------------------------------------------------ */
/* FAQ                                                                 */
/* ------------------------------------------------------------------ */

function Faq() {
  const items = [
    {
      q: 'What is Eureka?',
      a: 'Eureka is a platform built to bridge the opportunity gap for underserved and low-income students. Beyond listing personalized opportunities, we provide the step-by-step guidance needed to actually win them; helping you navigate application requirements, build relevant skills, get feedback on your materials, and submit competitive applications.',
    },
    {
      q: 'Who is Eureka for?',
      a: 'Eureka is for any student seeking capacity-building opportunities who needs clear, structured guidance to successfully navigate the application process.',
    },
    {
      q: 'Is Eureka free to use?',
      a: 'Yes. Discovering tailored opportunities and joining our guided application sprints are completely free. For students looking for deeper, individualized support, such as dedicated one-on-one mentorship, we also offer optional paid services.',
    },
    {
      q: 'Where do the opportunities on Eureka come from?',
      a: 'We source opportunities from official providers, scholarship hubs, and reputable aggregators across the internet. Every listing is screened against the official page for open status, eligibility and hidden costs before it appears, and we show you which eligibility rules the provider states. Always confirm final details on the official page.',
    },
    {
      q: 'What kinds of opportunities does Eureka focus on?',
      a: 'We prioritize short-term, high-impact opportunities, such as fellowships, workshops, youth forums, and exchange programs. Our goal is to help you gain exposure, recognize your potential, and build the foundational skills needed for larger future milestones. We also offer limited support for select scholarship applications.',
    },
    {
      q: 'What happens if I complete a sprint and still get rejected?',
      a: 'Using Eureka removes barriers and strengthens your application, though it cannot guarantee acceptance. If you aren’t selected, share your outcome with us and apply to join another sprint. Because opportunities are competitive, we actively encourage you to apply to multiple programs to maximize your chances of success.',
    },
    {
      q: 'Does Eureka help with visa applications?',
      a: 'Yes, in a limited capacity. Visa guidance is offered as the final stage of a sprint exclusively for students who have been accepted into an opportunity through our program and require travel documentation. It is not offered as a standalone sprint.',
    },
  ]

  return (
    <section id="faq" className="scroll-mt-24 border-t border-black/[0.06]">
      <div className="mx-auto grid max-w-[1200px] grid-cols-1 gap-8 px-5 py-16 xl:grid-cols-[0.8fr_1.2fr] xl:gap-[clamp(14px,4vw,48px)] xl:px-[clamp(12px,2.67vw,32px)] xl:py-[clamp(40px,7.5vw,112px)]">
        <SectionIntro
          eyebrow="FAQ"
          title={
            <>
              Frequently Asked{' '}
              <span className="relative inline-block">
                Questions
                <HandUnderline className="-bottom-[0.18em] h-2.5 xl:h-[clamp(6px,0.9vw,13px)]" />
              </span>
            </>
          }
        />

        <div className="min-w-0 border-t border-black/[0.08]">
          {items.map((item) => (
            <details key={item.q} className="group border-b border-black/[0.08]">
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-5 text-[15px] font-semibold leading-[1.4] text-[#14161c] [&::-webkit-details-marker]:hidden xl:gap-[clamp(6px,2vw,24px)] xl:py-[clamp(8px,1.67vw,20px)] xl:text-[clamp(10px,1.25vw,15px)] xl:leading-[1.35]">
                <span>{item.q}</span>
                <span
                  className="material-symbols-outlined shrink-0 text-[20px] text-[#8c8f98] transition-transform duration-200 group-open:rotate-45 xl:text-[clamp(12px,1.67vw,20px)]"
                  aria-hidden="true"
                >
                  add
                </span>
              </summary>
              <p className="max-w-[62ch] pb-5 text-[14px] leading-6 text-[#5d626d] xl:pb-[clamp(8px,1.67vw,20px)] xl:text-[clamp(8.5px,1.125vw,13.5px)] xl:leading-[1.55]">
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
    <footer className="bg-[#14161c] text-white">
      <div className="mx-auto max-w-[1200px] px-5 pb-8 pt-12 xl:px-[clamp(12px,2.67vw,32px)] xl:pb-[clamp(24px,3.5vw,48px)] xl:pt-[clamp(40px,6vw,88px)]">
        <div className="[&>div]:gap-2 [&_img]:h-10 [&_img]:w-10 [&_span]:text-[22px] xl:[&>div]:gap-[clamp(6px,0.7vw,10px)] xl:[&_img]:h-[clamp(34px,3.2vw,44px)] xl:[&_img]:w-[clamp(34px,3.2vw,44px)] xl:[&_span]:text-[clamp(18px,1.7vw,24px)]">
          <Logo size="lg" withWordmark tone="light" />
        </div>

        <p className="mt-4 max-w-[26ch] text-[18px] font-medium leading-[1.45] tracking-[-0.015em] text-white/85 xl:mt-[clamp(14px,1.8vw,24px)] xl:text-[clamp(15px,1.5vw,21px)]">
          Guided pathways to winning applications.
        </p>

        <div className="mt-10 grid grid-cols-1 gap-7 sm:grid-cols-3 xl:mt-[clamp(32px,4.5vw,64px)] xl:gap-[clamp(24px,4vw,64px)]">
          <div className="min-w-0">
            <p className="text-[15px] font-bold text-white xl:text-[clamp(13px,1.15vw,16px)]">Contact</p>
            <ul className="mt-3 space-y-2.5 text-[14px] font-medium leading-[1.5] text-white/80 xl:mt-[clamp(10px,1.2vw,16px)] xl:space-y-[clamp(8px,0.9vw,12px)] xl:text-[clamp(11px,1.05vw,15px)]">
              <li>
                <a
                  href="mailto:eurekaglobalopps@gmail.com"
                  className="break-all transition-colors hover:text-white"
                >
                  eurekaglobalopps@gmail.com
                </a>
              </li>
            </ul>
          </div>

          <div className="min-w-0">
            <p className="text-[15px] font-bold text-white xl:text-[clamp(13px,1.15vw,16px)]">Socials</p>
            <ul className="mt-3 space-y-2.5 text-[14px] font-medium leading-[1.5] text-white/80 xl:mt-[clamp(10px,1.2vw,16px)] xl:space-y-[clamp(8px,0.9vw,12px)] xl:text-[clamp(11px,1.05vw,15px)]">
              <li>
                <a
                  href="https://www.tiktok.com/@eurekaglobalopp?_r=1&_t=ZN-9CE8WgV9mf0"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-[clamp(5px,0.5vw,8px)] transition-colors hover:text-white"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="currentColor"
                    aria-hidden="true"
                    className="h-[1.1em] w-[1.1em] shrink-0"
                  >
                    <path d="M16.6 5.82A4.28 4.28 0 0 1 15.54 3h-3.09v12.4a2.59 2.59 0 1 1-2.59-2.59c.27 0 .53.04.78.12V9.78a5.7 5.7 0 0 0-.78-.05 5.7 5.7 0 1 0 5.7 5.7V9.01a7.35 7.35 0 0 0 4.3 1.38V7.3a4.3 4.3 0 0 1-3.26-1.48Z" />
                  </svg>
                  TikTok
                </a>
              </li>
              <li>
                <a
                  href="https://www.instagram.com/eurekaglobalopps?cnvx=MWRhNWtyOG90MnAzaQ=="
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-[clamp(5px,0.5vw,8px)] transition-colors hover:text-white"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    aria-hidden="true"
                    className="h-[1.1em] w-[1.1em] shrink-0"
                  >
                    <rect x="3" y="3" width="18" height="18" rx="5" />
                    <circle cx="12" cy="12" r="4" />
                    <circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
                  </svg>
                  Instagram
                </a>
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-10 xl:mt-[clamp(36px,5vw,72px)]">
          <p className="text-[12px] text-white/50 xl:text-[clamp(10px,0.85vw,12px)]">
            © 2026 Eureka. All rights reserved.
          </p>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[13px] font-medium text-white/85 xl:mt-[clamp(10px,1.2vw,16px)] xl:gap-x-[clamp(10px,1.2vw,16px)] xl:text-[clamp(11px,0.95vw,13.5px)]">
            <a href="#privacy-policy" className="transition-colors hover:text-white">
              Privacy Policy
            </a>
            <span aria-hidden="true" className="text-white/35">
              ·
            </span>
            <a href="#terms-of-use" className="transition-colors hover:text-white">
              Terms of Use
            </a>
          </div>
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
      <main id="main-content" className="relative isolate">
        <Hero />
        <StatementBand />
        <HowItWorks />
        <ClosingSoon />
        <Faq />
      </main>
      <LandingFooter />
    </div>
  )
}
