import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import Logo from './Logo'
import { getPublishedOpportunities } from '../lib/store'

type NavItem = {
  id: 'home' | 'opportunities' | 'how-it-works' | 'faq'
  label: string
  to: string
  hash?: string
}

const NAV_ITEMS: NavItem[] = [
  { id: 'home', label: 'Home', to: '/' },
  { id: 'opportunities', label: 'Opportunities', to: '/opportunities' },
  { id: 'how-it-works', label: 'How It Works', to: '/#how-it-works', hash: '#how-it-works' },
  { id: 'faq', label: 'FAQ', to: '/#faq', hash: '#faq' },
]

/** Section ids on the marketing homepage, in document order. */
const HOME_SECTIONS = ['home', 'opportunities', 'how-it-works', 'faq'] as const

function Arrow({ className = '' }: { className?: string }) {
  return (
    <span
      className={`material-symbols-outlined transition-transform duration-200 group-hover/cta:translate-x-0.5 ${className}`}
      aria-hidden="true"
    >
      arrow_forward
    </span>
  )
}

/**
 * Shared marketing navbar for the homepage and public discovery pages.
 * Keeps one scroll treatment and one section-aware active state everywhere.
 */
export default function PublicHeader() {
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const [scrolled, setScrolled] = useState(
    () => typeof window !== 'undefined' && window.scrollY > 8,
  )
  const [homeSection, setHomeSection] = useState<string>('home')
  const menuButtonRef = useRef<HTMLButtonElement>(null)

  const isHome = location.pathname === '/'
  const onOpportunities =
    location.pathname === '/opportunities' || location.pathname.startsWith('/opportunities/')

  /* Sticky compact treatment + scroll-spy for the homepage sections. */
  useEffect(() => {
    let frame = 0
    const update = () => {
      frame = 0
      setScrolled(window.scrollY > 8)

      if (location.pathname !== '/') return

      // Offset accounts for the floating navbar so the indicator changes as a
      // section reaches the top of the viewport, not when it barely enters it.
      const threshold = window.innerWidth >= 1280 ? 140 : 132
      let current = 'home'
      for (const id of HOME_SECTIONS) {
        const el = document.getElementById(id)
        if (!el) continue
        if (el.getBoundingClientRect().top <= threshold) current = id
      }
      if (
        document.getElementById('faq') &&
        window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 4
      ) {
        current = 'faq'
      }
      setHomeSection(current)
    }
    const onScroll = () => {
      if (frame) return
      frame = window.requestAnimationFrame(update)
    }

    update()
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('resize', onScroll)
    return () => {
      if (frame) window.cancelAnimationFrame(frame)
      window.removeEventListener('scroll', onScroll)
      window.removeEventListener('resize', onScroll)
    }
  }, [location.pathname, location.key])

  useEffect(() => {
    if (!menuOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      menuButtonRef.current?.focus()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [menuOpen])

  /*
   * Homepage links are smooth-scrolled in place; links from other pages use
   * the router and LandingPage scrolls to the hash once it mounts.
   */
  const handleNavClick = (
    event: React.MouseEvent<HTMLAnchorElement>,
    item: NavItem,
  ) => {
    setMenuOpen(false)
    if (!isHome) return

    const reduce = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    if (item.id === 'home') {
      event.preventDefault()
      window.scrollTo({ top: 0, behavior: reduce ? 'auto' : 'smooth' })
      window.history.replaceState(null, '', '/')
      return
    }
    if (item.hash) {
      const target = document.getElementById(item.hash.slice(1))
      if (!target) return
      event.preventDefault()
      target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
      window.history.replaceState(null, '', `/${item.hash}`)
    }
  }

  let activeId: NavItem['id'] | null = null
  if (isHome) {
    if (homeSection === 'home') activeId = 'home'
    else if (homeSection === 'how-it-works') activeId = 'how-it-works'
    else if (homeSection === 'faq') activeId = 'faq'
    // On the Live Catalog section no section link is underlined: it is not
    // the dedicated Opportunities page.
  } else if (onOpportunities) {
    activeId = 'opportunities'
  }

  const desktopLinkClass = (active: boolean) =>
    `whitespace-nowrap rounded-full px-[clamp(8px,0.95vw,14px)] py-2 text-[clamp(11px,1.083vw,13px)] font-medium transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#0061EF] ${
      active
        ? 'text-[#14161c]'
        : 'text-[#4d525d] hover:bg-black/[0.05] hover:text-[#14161c]'
    }`

  const mobileLinkClass = (active: boolean) =>
    `flex h-12 items-center rounded-xl px-4 text-[15px] font-medium transition-colors ${
      active
        ? 'bg-[#eef4ff] text-[#0061EF]'
        : 'text-[#14161c] hover:bg-[#f4f7ff] active:bg-[#eef4ff]'
    }`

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
          onClick={(event) => handleNavClick(event, NAV_ITEMS[0])}
          className="shrink-0 rounded-md transition-opacity hover:opacity-80 xl:[&>div]:gap-[clamp(2px,0.65vw,10px)] xl:[&_img]:h-[clamp(18px,2.2vw,32px)] xl:[&_img]:w-[clamp(18px,2.2vw,32px)] xl:[&_span]:text-[clamp(10.5px,1.25vw,18px)]"
        >
          <Logo size="md" withWordmark />
        </Link>

        <nav
          aria-label="Primary"
          className="hidden min-w-0 items-center gap-[clamp(0px,0.25vw,4px)] xl:flex"
        >
          {NAV_ITEMS.map((item) => {
            const active = activeId === item.id
            return (
              <Link
                key={item.id}
                to={item.to}
                onMouseEnter={
                  item.to === '/opportunities'
                    ? () => void getPublishedOpportunities().catch(() => undefined)
                    : undefined
                }
                onTouchStart={
                  item.to === '/opportunities'
                    ? () => void getPublishedOpportunities().catch(() => undefined)
                    : undefined
                }
                onClick={(event) => handleNavClick(event, item)}
                aria-current={
                  active ? (item.id === 'opportunities' && !isHome ? 'page' : 'location') : undefined
                }
                className={desktopLinkClass(active)}
              >
                <span
                  className={`relative ${
                    active
                      ? 'after:absolute after:-bottom-1 after:left-0 after:right-0 after:h-[2px] after:rounded-full after:bg-[#0061EF]'
                      : ''
                  }`}
                >
                  {item.label}
                </span>
              </Link>
            )
          })}
        </nav>

        <div className="flex shrink-0 items-center gap-2 xl:gap-[clamp(3px,0.9vw,16px)]">
          <Link
            to="/login"
            className="hidden h-11 items-center px-2 text-[13px] font-medium text-[#4d525d] transition-colors hover:text-[#14161c] xl:inline-flex xl:h-[clamp(30px,3.2vw,44px)] xl:px-[clamp(4px,0.8vw,12px)] xl:text-[clamp(10px,1.083vw,13px)]"
          >
            Sign in
          </Link>
          <Link
            to="/signup"
            className="group/cta inline-flex h-11 items-center gap-1.5 whitespace-nowrap rounded-full bg-[#14161c] px-4 text-[13px] font-semibold text-white transition-transform duration-200 hover:-translate-y-0.5 xl:h-[clamp(30px,3.2vw,44px)] xl:gap-[clamp(2px,0.45vw,6px)] xl:px-[clamp(6px,1.5vw,20px)] xl:text-[clamp(10px,1.083vw,13px)]"
          >
            Get started
            <Arrow className="text-[16px] xl:text-[clamp(9px,1.15vw,16px)]" />
          </Link>
          <button
            ref={menuButtonRef}
            type="button"
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
            aria-controls="public-mobile-menu"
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
          id="public-mobile-menu"
          className="absolute inset-x-3 top-full z-50 mt-2 rounded-2xl border border-black/[0.08] bg-white p-2 shadow-[0_24px_60px_-24px_rgba(20,22,28,0.35)] xl:hidden"
        >
          <nav aria-label="Mobile primary" className="flex flex-col">
            {NAV_ITEMS.map((item) => {
              const active = activeId === item.id
              return (
                <Link
                  key={item.id}
                  to={item.to}
                  onClick={(event) => handleNavClick(event, item)}
                  aria-current={
                    active ? (item.id === 'opportunities' && !isHome ? 'page' : 'location') : undefined
                  }
                  className={mobileLinkClass(active)}
                >
                  {item.label}
                </Link>
              )
            })}
            <Link
              to="/login"
              onClick={() => setMenuOpen(false)}
              className={mobileLinkClass(false)}
            >
              Sign in
            </Link>
          </nav>
        </div>
      )}
    </header>
  )
}
