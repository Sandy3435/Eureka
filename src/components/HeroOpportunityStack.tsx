import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import EurekaMark from './EurekaMark'

type HeroOpportunity = {
  id: string
  category: string
  shortTitle: string
  title: string
  value: string
  reminder: string
  sprint: string
}

const HERO_OPPORTUNITIES: HeroOpportunity[] = [
  {
    id: 'mit-climate',
    category: 'Competition',
    shortTitle: 'MIT Climate',
    title: 'MIT Climate & Energy Prize',
    value: '$100K prize, 0% equity',
    reminder: '3 days left',
    sprint: 'Pitch & Story Lab',
  },
  {
    id: 'commonwealth-youth',
    category: 'Award',
    shortTitle: 'Commonwealth',
    title: 'Commonwealth Youth Awards',
    value: '£3,000 grant and global recognition',
    reminder: '12 days left',
    sprint: 'Impact Essay Lab',
  },
  {
    id: 'st-gallen',
    category: 'Conference',
    shortTitle: 'St. Gallen',
    title: 'St. Gallen Symposium',
    value: 'Fully funded summit in Switzerland',
    reminder: '8 days left',
    sprint: 'Policy Paper Lab',
  },
]

const ROTATE_INTERVAL_MS = 4800

/**
 * Interactive fanned deck of flagship opportunities for the landing hero.
 * Auto-rotates calmly, pauses on hover/focus, lets visitors click peeking
 * cards directly, and respects prefers-reduced-motion.
 */
export default function HeroOpportunityStack() {
  const [activeIndex, setActiveIndex] = useState(0)
  const [paused, setPaused] = useState(false)
  const [savedIds, setSavedIds] = useState<string[]>(['mit-climate'])
  const [reducedMotion, setReducedMotion] = useState(false)

  useEffect(() => {
    const query = window.matchMedia('(prefers-reduced-motion: reduce)')
    const sync = () => setReducedMotion(query.matches)
    sync()
    query.addEventListener('change', sync)
    return () => query.removeEventListener('change', sync)
  }, [])

  useEffect(() => {
    if (paused || reducedMotion) return
    const timer = window.setInterval(() => {
      setActiveIndex((current) => (current + 1) % HERO_OPPORTUNITIES.length)
    }, ROTATE_INTERVAL_MS)
    return () => window.clearInterval(timer)
  }, [paused, reducedMotion])

  const active = HERO_OPPORTUNITIES[activeIndex]

  const toggleSave = (id: string) => {
    setSavedIds((current) =>
      current.includes(id) ? current.filter((item) => item !== id) : [...current, id],
    )
  }

  return (
    <div
      className="relative mx-auto w-full max-w-[350px] pt-20 sm:max-w-[460px] sm:pt-24 xl:ml-auto xl:mr-0 xl:max-w-[490px]"
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      onFocusCapture={() => setPaused(true)}
      onBlurCapture={() => setPaused(false)}
    >
      {/* Subtle architectural Eureka mark anchoring the deck */}
      <EurekaMark className="pointer-events-none absolute -right-3 top-4 h-[170px] w-[170px] text-[#0061EF]/[0.055] sm:-right-8 sm:top-2 sm:h-[250px] sm:w-[250px]" />

      <div className="hero-stack-deck relative h-[306px] sm:h-[322px]">
        {HERO_OPPORTUNITIES.map((item, index) => {
          const slot = (index - activeIndex + HERO_OPPORTUNITIES.length) % HERO_OPPORTUNITIES.length
          const isActive = slot === 0
          const isSaved = savedIds.includes(item.id)

          if (!isActive) {
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveIndex(index)}
                aria-label={`Preview ${item.title}`}
                className={`hero-stack-card hero-stack-slot-${slot} absolute left-1/2 top-0 flex h-[268px] w-[300px] -ml-[150px] cursor-pointer flex-col justify-between rounded-[22px] border border-[#E2E6ED] bg-white px-4 pb-5 pt-4 text-left shadow-[0_20px_44px_-24px_rgba(20,22,28,0.22)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-4 sm:h-[282px] sm:w-[368px] sm:-ml-[184px] sm:px-5 sm:pb-6 sm:pt-4 xl:w-[392px] xl:-ml-[196px]`}
              >
                <div className={slot === 1 ? 'max-w-[155px] pl-1 sm:max-w-[190px] sm:pl-3' : 'max-w-[115px] sm:max-w-[145px]'}>
                  <span className="block truncate text-[11px] font-medium text-[#6B7280]">{item.category}</span>
                  <h3 className="mt-0.5 text-[13.5px] font-semibold leading-[1.15] tracking-[-0.02em] text-[#1A1D26] sm:text-[16px]">
                    {item.shortTitle}
                  </h3>
                </div>
                <p className="text-[12px] font-medium text-[#6B7280]">{item.value}</p>
              </button>
            )
          }

          return (
            <article
              key={item.id}
              aria-label={item.title}
              className="hero-stack-card hero-stack-slot-0 absolute left-1/2 top-0 flex h-[270px] w-[300px] -ml-[150px] flex-col justify-between rounded-[22px] bg-[#0061EF] p-5 text-white shadow-[0_32px_68px_-22px_rgba(0,97,239,0.48),0_14px_26px_-14px_rgba(20,22,28,0.2)] sm:h-[284px] sm:w-[368px] sm:-ml-[184px] sm:p-6 xl:w-[392px] xl:-ml-[196px]"
            >
              {/* Floating deadline reminder pill */}
              <div
                key={`pill-${active.id}`}
                className="hero-pill-enter absolute -right-2 -top-4 z-40 inline-flex items-center gap-1.5 rounded-full bg-[#FCD34D] px-3.5 py-1.5 text-[12px] font-semibold text-[#3B2400] shadow-[0_12px_26px_-10px_rgba(138,75,8,0.48)] ring-2 ring-white sm:-right-4"
              >
                <span
                  className="hero-bell-ring material-symbols-outlined text-[15px]"
                  aria-hidden="true"
                >
                  notifications_active
                </span>
                <span className="whitespace-nowrap">{item.reminder}</span>
              </div>

              {/* Subtle interlocking-L watermark inside the active blue card */}
              <EurekaMark className="pointer-events-none absolute -bottom-8 -right-8 h-[144px] w-[144px] text-white/[0.08]" />

              <div className="relative z-10">
                <div className="flex items-center gap-2 text-[12px] font-medium text-white/80">
                  <EurekaMark className="h-3.5 w-3.5 text-white/90" />
                  <span>{item.category}</span>
                </div>

                <h3 className="mt-3 text-[21px] font-semibold leading-[1.15] tracking-[-0.03em] text-white sm:text-[25px]">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-[13px] font-medium text-white/85 sm:text-[14px]">
                  {item.value}
                </p>
              </div>

              <div className="relative z-10 flex flex-col gap-3.5">
                {/* Short skill-focused mentorship sprint band */}
                <div className="flex items-center gap-2 rounded-xl bg-white/[0.15] px-3 py-2 text-[12px] font-medium text-white backdrop-blur-[2px] sm:text-[12.5px]">
                  <span className="material-symbols-outlined text-[15px] text-white/90" aria-hidden="true">
                    school
                  </span>
                  <span className="truncate">Sprint: {item.sprint}</span>
                </div>

                {/* Action row */}
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    onClick={() => toggleSave(item.id)}
                    aria-pressed={isSaved}
                    className={`inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full border px-3 text-[12px] font-medium transition-[background-color,border-color,transform] active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0061EF] sm:px-4 sm:text-[12.5px] ${
                      isSaved
                        ? 'border-white/45 bg-white/20 text-white'
                        : 'border-white/30 bg-transparent text-white/95 hover:bg-white/12'
                    }`}
                  >
                    <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                      {isSaved ? 'bookmark' : 'bookmark_add'}
                    </span>
                    <span>{isSaved ? 'Saved' : 'Save'}</span>
                  </button>

                  <Link
                    to="/signup"
                    className="group/btn inline-flex h-10 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-white px-3.5 text-[12px] font-semibold text-[#1A1D26] shadow-[0_8px_18px_-10px_rgba(20,22,28,0.45)] transition-transform duration-200 hover:-translate-y-0.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-white focus-visible:ring-offset-2 focus-visible:ring-offset-[#0061EF] sm:px-5 sm:text-[13px]"
                  >
                    <span>Join a Sprint</span>
                    <span
                      className="material-symbols-outlined text-[15px] transition-transform duration-200 group-hover/btn:translate-x-0.5"
                      aria-hidden="true"
                    >
                      arrow_forward
                    </span>
                  </Link>
                </div>
              </div>
            </article>
          )
        })}
      </div>

      {/* Quiet deck indicator dots */}
      <div
        className="mt-6 flex items-center justify-center gap-2"
        role="tablist"
        aria-label="Featured opportunity preview"
      >
        {HERO_OPPORTUNITIES.map((item, index) => {
          const selected = index === activeIndex
          return (
            <button
              key={item.id}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-label={`Show ${item.title}`}
              onClick={() => setActiveIndex(index)}
              className={`h-1.5 rounded-full transition-all duration-300 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-2 ${
                selected
                  ? 'w-7 bg-[#0061EF]'
                  : 'w-2 bg-[#CBD2DC] hover:bg-[#94A3B8]'
              }`}
            />
          )
        })}
      </div>
    </div>
  )
}
