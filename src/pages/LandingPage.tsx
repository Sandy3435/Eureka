import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import AuthPromptModal from '../components/AuthPromptModal'
import OpportunityCard from '../components/OpportunityCard'
import PublicFooter from '../components/PublicFooter'
import PublicHeader from '../components/PublicHeader'
import { StatementChipGrid, TileField } from '../components/LandingTileField'
import { getCataloguePreview, getPublishedOpportunities, peekPublishedOpportunities } from '../lib/store'
import { clearPendingSave, queuePendingSave } from '../lib/pendingAction'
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
    <section id="home" className="relative overflow-hidden">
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

function OpportunitySkeleton() {
  return (
    <div className="w-[300px] shrink-0 animate-pulse overflow-hidden rounded-2xl border border-line bg-white sm:w-[340px] xl:w-[380px]">
      <div className="aspect-[16/9] w-full bg-surface-container-low" />
      <div className="space-y-2.5 px-5 pb-5 pt-10">
        <div className="h-3.5 w-1/3 rounded bg-black/[0.06]" />
        <div className="h-5 w-11/12 rounded bg-black/[0.06]" />
        <div className="h-5 w-2/3 rounded bg-black/[0.06]" />
        <div className="h-4 w-1/2 rounded bg-black/[0.05]" />
      </div>
    </div>
  )
}

function ClosingSoon() {
  const [opps, setOpps] = useState<Opportunity[] | null>(() => peekPublishedOpportunities())
  const [authPrompt, setAuthPrompt] = useState<Opportunity | null>(null)

  const openSavePrompt = (opp: Opportunity) => {
    queuePendingSave(opp.id)
    setAuthPrompt(opp)
  }

  useEffect(() => {
    let alive = true
    getCataloguePreview(20)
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

  const scrollRef = useRef<HTMLDivElement>(null)
  const scrollPosRef = useRef(0)
  const lastWrittenScrollRef = useRef(0)
  const pauseUntilRef = useRef(0)
  const draggingRef = useRef(false)
  const dragStartRef = useRef({ x: 0, scrollLeft: 0, moved: false })

  const marqueeOpps = useMemo(() => {
    return (opps ?? [])
      .slice()
      .sort((a, b) =>
        (a.deadlineDate ?? '9999-12-31').localeCompare(b.deadlineDate ?? '9999-12-31'),
      )
      .slice(0, 20)
  }, [opps])

  const wrapScrollPos = (el: HTMLDivElement, pos: number): number => {
    const half = el.scrollWidth / 2
    if (half <= 0) return pos
    if (pos >= half) return pos - half
    if (pos < 0) return pos + half
    return pos
  }

  useEffect(() => {
    const el = scrollRef.current
    if (!el || marqueeOpps.length === 0) return
    scrollPosRef.current = el.scrollLeft
    lastWrittenScrollRef.current = el.scrollLeft

    const stopDrag = () => {
      if (draggingRef.current) {
        draggingRef.current = false
        pauseUntilRef.current = performance.now() + 900
      }
    }
    window.addEventListener('pointerup', stopDrag)
    window.addEventListener('pointercancel', stopDrag)

    let rafId = 0
    let last = performance.now()
    const pxPerSec = 90

    const tick = (now: number) => {
      const dt = Math.min(0.05, Math.max(0, (now - last) / 1000))
      last = now
      const actual = el.scrollLeft
      // If the browser's actual scrollLeft diverged from what we last wrote,
      // the user scrolled or flung it: sync immediately and wait before resuming.
      if (Math.abs(actual - lastWrittenScrollRef.current) > 2) {
        scrollPosRef.current = actual
        lastWrittenScrollRef.current = actual
        pauseUntilRef.current = now + 900
        rafId = window.requestAnimationFrame(tick)
        return
      }
      if (!draggingRef.current && now >= pauseUntilRef.current) {
        const next = wrapScrollPos(el, scrollPosRef.current + pxPerSec * dt)
        scrollPosRef.current = next
        el.scrollLeft = Math.round(next)
        lastWrittenScrollRef.current = el.scrollLeft
      } else {
        scrollPosRef.current = actual
        lastWrittenScrollRef.current = actual
      }
      rafId = window.requestAnimationFrame(tick)
    }
    rafId = window.requestAnimationFrame(tick)
    return () => {
      window.cancelAnimationFrame(rafId)
      window.removeEventListener('pointerup', stopDrag)
      window.removeEventListener('pointercancel', stopDrag)
    }
  }, [marqueeOpps.length])

  const scrollByCard = (direction: -1 | 1) => {
    const el = scrollRef.current
    if (!el) return
    pauseUntilRef.current = performance.now() + 1400
    const amount = Math.max(320, Math.round(el.clientWidth * 0.65))
    el.scrollBy({ left: direction * amount, behavior: 'smooth' })
  }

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
        <div
          className="group/scroll relative mt-8 pb-16 xl:mt-[clamp(16px,2.8vw,40px)] xl:pb-[clamp(40px,7.5vw,112px)]"
          onMouseLeave={() => {
            draggingRef.current = false
          }}
        >
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-0 z-10 w-8 bg-gradient-to-r from-[#f6f8ff] to-transparent xl:w-[clamp(28px,5vw,72px)]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 right-0 z-10 w-8 bg-gradient-to-l from-[#f6f8ff] to-transparent xl:w-[clamp(28px,5vw,72px)]"
          />
          <button
            type="button"
            onClick={() => scrollByCard(-1)}
            aria-label="Scroll opportunities left"
            className="absolute left-3 top-[42%] z-20 hidden h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-line bg-surface-container-lowest/95 text-primary shadow-md backdrop-blur-sm transition-opacity hover:bg-surface-container-lowest md:flex md:opacity-0 md:group-hover/scroll:opacity-100 focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              chevron_left
            </span>
          </button>
          <button
            type="button"
            onClick={() => scrollByCard(1)}
            aria-label="Scroll opportunities right"
            className="absolute right-3 top-[42%] z-20 hidden h-10 w-10 -translate-y-1/2 items-center justify-center rounded-full border border-line bg-surface-container-lowest/95 text-primary shadow-md backdrop-blur-sm transition-opacity hover:bg-surface-container-lowest md:flex md:opacity-0 md:group-hover/scroll:opacity-100 focus-visible:opacity-100 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">
              chevron_right
            </span>
          </button>
          <div
            ref={scrollRef}
            onDragStart={(e) => e.preventDefault()}
            onScroll={(e) => {
              const el = e.currentTarget
              if (Math.abs(el.scrollLeft - lastWrittenScrollRef.current) <= 2) return
              scrollPosRef.current = el.scrollLeft
              lastWrittenScrollRef.current = el.scrollLeft
              pauseUntilRef.current = performance.now() + 900
            }}
            onWheel={(e) => {
              if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
                pauseUntilRef.current = performance.now() + 900
              }
            }}
            onTouchStart={() => {
              draggingRef.current = true
            }}
            onTouchEnd={() => {
              draggingRef.current = false
              pauseUntilRef.current = performance.now() + 900
            }}
            onPointerDown={(e) => {
              if (e.pointerType !== 'mouse' || e.button !== 0) return
              draggingRef.current = true
              dragStartRef.current = {
                x: e.clientX,
                scrollLeft: e.currentTarget.scrollLeft,
                moved: false,
              }
            }}
            onPointerMove={(e) => {
              if (!draggingRef.current || e.pointerType !== 'mouse') return
              const dx = e.clientX - dragStartRef.current.x
              if (!dragStartRef.current.moved && Math.abs(dx) > 6) {
                dragStartRef.current.moved = true
                try {
                  e.currentTarget.setPointerCapture(e.pointerId)
                } catch {
                  // Ignore if pointer capture is unavailable.
                }
              }
              if (!dragStartRef.current.moved) return
              const next = wrapScrollPos(e.currentTarget, dragStartRef.current.scrollLeft - dx)
              e.currentTarget.scrollLeft = next
              scrollPosRef.current = e.currentTarget.scrollLeft
              lastWrittenScrollRef.current = e.currentTarget.scrollLeft
            }}
            onPointerUp={(e) => {
              draggingRef.current = false
              try {
                if (e.currentTarget.hasPointerCapture(e.pointerId)) {
                  e.currentTarget.releasePointerCapture(e.pointerId)
                }
              } catch {
                // Ignore.
              }
              pauseUntilRef.current = performance.now() + 900
            }}
            onPointerCancel={() => {
              draggingRef.current = false
              pauseUntilRef.current = performance.now() + 900
            }}
            onLostPointerCapture={() => {
              draggingRef.current = false
            }}
            onClickCapture={(e) => {
              if (dragStartRef.current.moved) {
                e.preventDefault()
                e.stopPropagation()
                dragStartRef.current.moved = false
              }
            }}
            className="no-scrollbar flex w-full cursor-grab select-none gap-0 overflow-x-auto pb-2 active:cursor-grabbing"
          >
            {[0, 1].map((copy) => (
              <div
                key={copy}
                aria-hidden={copy === 1 || undefined}
                className="flex shrink-0 gap-4 pr-4 xl:gap-6 xl:pr-6"
              >
                {marqueeOpps.map((opp) => (
                  <div
                    key={`${copy}-${opp.id}`}
                    inert={copy === 1 ? true : undefined}
                    className="w-[300px] shrink-0 sm:w-[340px] xl:w-[380px]"
                  >
                    <OpportunityCard opp={opp} onSave={openSavePrompt} />
                  </div>
                ))}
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

      <AuthPromptModal
        open={authPrompt !== null}
        onClose={() => {
          clearPendingSave()
          setAuthPrompt(null)
        }}
        variant="save"
        opportunityTitle={authPrompt?.title}
        opportunityId={authPrompt?.id}
        nextPath="/opportunities?filter=saved"
      />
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
/* Page                                                                */
/* ------------------------------------------------------------------ */

export default function LandingPage() {
  const location = useLocation()

  /* Deep links from other pages (e.g. /#how-it-works) scroll after mount. */
  useEffect(() => {
    const id = location.hash.replace(/^#/, '')
    if (!id) return
    const frame = window.requestAnimationFrame(() => {
      const el = document.getElementById(id)
      if (!el) return
      const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
      el.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
    })
    return () => window.cancelAnimationFrame(frame)
  }, [location.hash, location.key])

  /* Warm the full directory in the background after the hero/marquee settle so
     clicking "Find your opportunity" opens instantly from the query cache. */
  useEffect(() => {
    const prefetch = () => {
      void getPublishedOpportunities().catch(() => undefined)
    }
    const idle = window as unknown as {
      requestIdleCallback?: (cb: () => void, opts?: { timeout: number }) => number
      cancelIdleCallback?: (id: number) => void
    }
    if (typeof idle.requestIdleCallback === 'function') {
      const id = idle.requestIdleCallback(prefetch, { timeout: 2500 })
      return () => idle.cancelIdleCallback?.(id)
    }
    const id = window.setTimeout(prefetch, 1500)
    return () => window.clearTimeout(id)
  }, [])

  return (
    <div className="min-h-dvh overflow-x-clip bg-white text-[#14161c] antialiased">
      <PublicHeader />
      <main id="main-content" className="relative isolate">
        <Hero />
        <StatementBand />
        <ClosingSoon />
        <HowItWorks />
        <Faq />
      </main>
      <PublicFooter />
    </div>
  )
}
