import { Link } from 'react-router-dom'
import Logo from './Logo'

/** Minimal marketing header for signed-out public discovery pages. */
export default function PublicHeader() {
  return (
    <header className="sticky top-0 z-30 border-b border-black/[0.06] bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1120px] items-center justify-between gap-4 px-4 md:px-8">
        <Link to="/" className="flex items-center" aria-label="Eureka home">
          <Logo size="md" withWordmark />
        </Link>
        <nav className="hidden items-center gap-6 text-[13px] font-medium text-on-surface-variant sm:flex" aria-label="Public">
          <Link to="/opportunities" className="transition-colors hover:text-on-surface">
            Discover
          </Link>
          <Link to="/#how-it-works" className="transition-colors hover:text-on-surface">
            How it works
          </Link>
          <Link to="/#faq" className="transition-colors hover:text-on-surface">
            FAQ
          </Link>
        </nav>
        <div className="flex items-center gap-2">
          <Link
            to="/login"
            className="flex h-9 items-center rounded-md px-3 text-[13px] font-semibold text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            Sign in
          </Link>
          <Link
            to="/signup"
            className="flex h-9 items-center rounded-md bg-primary-container px-4 text-[13px] font-semibold text-white transition-opacity hover:opacity-95"
          >
            Join free
          </Link>
        </div>
      </div>
    </header>
  )
}
