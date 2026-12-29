import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import Logo from './Logo'

const NAV_LINKS = [
  { label: 'Opportunities', to: '/opportunities' },
  { label: 'How it works', to: '/#how-it-works' },
  { label: 'FAQ', to: '/#faq' },
]

/** Marketing header for signed-out public discovery pages. */
export default function PublicHeader() {
  const location = useLocation()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const onOpportunities =
    location.pathname === '/opportunities' || location.pathname.startsWith('/opportunities/')

  useEffect(() => {
    if (!menuOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setMenuOpen(false)
      menuButtonRef.current?.focus()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [menuOpen])

  const desktopLinkClass = (active: boolean) =>
    `relative inline-flex h-16 items-center text-[13px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-[-4px] focus-visible:outline-primary-container ${
      active
        ? 'font-medium text-on-surface after:absolute after:inset-x-0 after:bottom-[18px] after:h-[2px] after:rounded-full after:bg-primary-container'
        : 'font-medium text-on-surface-variant hover:text-on-surface'
    }`

  const mobileLinkClass = (active: boolean) =>
    `flex h-11 items-center rounded-md px-3 text-[14px] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container ${
      active
        ? 'bg-primary-fixed font-medium text-primary-container'
        : 'font-medium text-on-surface hover:bg-surface-container-low'
    }`

  return (
    <header className="sticky top-0 z-30 border-b border-line bg-surface-container-lowest/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1120px] items-center justify-between gap-4 px-4 md:px-8">
        <Link
          to="/"
          className="flex shrink-0 items-center rounded-md focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-primary-container"
          aria-label="Eureka home"
        >
          <Logo size="md" withWordmark />
        </Link>

        <nav className="hidden items-center gap-7 md:flex" aria-label="Public">
          {NAV_LINKS.map((item) => {
            const active = item.to === '/opportunities' && onOpportunities
            return (
              <Link
                key={item.to}
                to={item.to}
                aria-current={active ? 'page' : undefined}
                className={desktopLinkClass(active)}
              >
                {item.label}
              </Link>
            )
          })}
        </nav>

        <div className="hidden items-center gap-1.5 md:flex">
          <Link
            to="/login"
            className="flex h-9 items-center rounded-md px-3 text-[13px] font-medium text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            Sign in
          </Link>
          <Link
            to="/signup"
            className="flex h-9 items-center rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            Join free
          </Link>
        </div>

        <div className="flex items-center gap-1.5 md:hidden">
          <Link
            to="/signup"
            className="flex h-9 items-center rounded-md bg-primary-container px-3.5 text-[13px] font-semibold text-white transition-opacity hover:opacity-95 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            Join free
          </Link>
          <button
            ref={menuButtonRef}
            type="button"
            onClick={() => setMenuOpen((prev) => !prev)}
            aria-label={menuOpen ? 'Close menu' : 'Open menu'}
            aria-expanded={menuOpen}
            aria-controls="public-mobile-menu"
            className="flex h-11 w-11 items-center justify-center rounded-md text-on-surface transition-colors hover:bg-surface-container-low focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary-container"
          >
            <span className="material-symbols-outlined text-[22px]" aria-hidden="true">
              {menuOpen ? 'close' : 'menu'}
            </span>
          </button>
        </div>
      </div>

      {menuOpen && (
        <div id="public-mobile-menu" className="border-t border-line bg-surface-container-lowest md:hidden">
          <nav className="mx-auto max-w-[1120px] px-4 py-3" aria-label="Public mobile">
            <div className="flex flex-col gap-0.5">
              {NAV_LINKS.map((item) => {
                const active = item.to === '/opportunities' && onOpportunities
                return (
                  <Link
                    key={item.to}
                    to={item.to}
                    onClick={() => setMenuOpen(false)}
                    aria-current={active ? 'page' : undefined}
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
            </div>
          </nav>
        </div>
      )}
    </header>
  )
}
