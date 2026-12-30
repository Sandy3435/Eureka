import { Link } from 'react-router-dom'
import Logo from './Logo'

/**
 * Compact public footer: brand, tagline and Work With Us on the left; contact,
 * socials and legal links anchored to the right.
 */
export default function PublicFooter() {
  return (
    <footer className="bg-[#14161c] text-white">
      <div className="mx-auto max-w-[1200px] px-5 py-9 xl:px-[clamp(12px,2.67vw,32px)] xl:py-[clamp(28px,3.2vw,44px)]">
        <div className="flex flex-col gap-8 lg:flex-row lg:items-start lg:justify-between lg:gap-10">
          {/* Left: brand, tagline, Work With Us */}
          <div className="min-w-0 max-w-[360px]">
            <Link
              to="/"
              aria-label="Eureka home"
              className="inline-flex rounded-md transition-opacity hover:opacity-80"
            >
              <Logo size="lg" withWordmark tone="light" />
            </Link>
            <p className="mt-3 text-[15px] font-medium leading-[1.45] tracking-[-0.015em] text-white/85 xl:text-[clamp(13px,1.25vw,17px)]">
              Guided pathways to winning applications.
            </p>
            <button
              type="button"
              aria-disabled="true"
              title="Work With Us — coming soon"
              className="mt-5 inline-flex h-10 cursor-default items-center gap-2 rounded-full bg-[#0061EF] px-5 text-[11px] font-semibold uppercase tracking-[0.14em] text-white shadow-[0_14px_30px_-16px_rgba(0,97,239,0.85)] transition-colors hover:bg-[#0052cc]"
            >
              Work with us
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                arrow_forward
              </span>
            </button>
          </div>

          {/* Right: contact, socials, legal */}
          <div className="flex min-w-0 flex-col gap-4 lg:items-end lg:text-right">
            <div className="flex flex-col gap-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-6 sm:gap-y-2 lg:justify-end">
              <a
                href="mailto:eurekaglobalopps@gmail.com"
                className="break-all text-[13px] font-medium text-white/80 transition-colors hover:text-white xl:text-[clamp(12px,1vw,14px)]"
              >
                eurekaglobalopps@gmail.com
              </a>

              <div className="flex items-center gap-4">
                <a
                  href="https://www.tiktok.com/@eurekaglobalopp?_r=1&_t=ZN-9CE8WgV9mf0"
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[13px] font-medium text-white/80 transition-colors hover:text-white xl:text-[clamp(12px,1vw,14px)]"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="currentColor"
                    aria-hidden="true"
                    className="h-4 w-4 shrink-0"
                  >
                    <path d="M16.6 5.82A4.28 4.28 0 0 1 15.54 3h-3.09v12.4a2.59 2.59 0 1 1-2.59-2.59c.27 0 .53.04.78.12V9.78a5.7 5.7 0 0 0-.78-.05 5.7 5.7 0 1 0 5.7 5.7V9.01a7.35 7.35 0 0 0 4.3 1.38V7.3a4.3 4.3 0 0 1-3.26-1.48Z" />
                  </svg>
                  TikTok
                </a>
                <a
                  href="https://www.instagram.com/eurekaglobalopps?cnvx=MWRhNWtyOG90MnAzaQ=="
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 text-[13px] font-medium text-white/80 transition-colors hover:text-white xl:text-[clamp(12px,1vw,14px)]"
                >
                  <svg
                    viewBox="0 0 24 24"
                    fill="none"
                    stroke="currentColor"
                    strokeWidth="2"
                    aria-hidden="true"
                    className="h-4 w-4 shrink-0"
                  >
                    <rect x="3" y="3" width="18" height="18" rx="5" />
                    <circle cx="12" cy="12" r="4" />
                    <circle cx="17.5" cy="6.5" r="1" fill="currentColor" stroke="none" />
                  </svg>
                  Instagram
                </a>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-white/55 lg:justify-end xl:text-[clamp(11px,0.85vw,12.5px)]">
              <span>© 2026 Eureka. All rights reserved.</span>
              <span aria-hidden="true" className="text-white/30">
                ·
              </span>
              <a
                href="#privacy-policy"
                className="font-medium text-white/80 transition-colors hover:text-white"
              >
                Privacy Policy
              </a>
              <span aria-hidden="true" className="text-white/30">
                ·
              </span>
              <a
                href="#terms-of-use"
                className="font-medium text-white/80 transition-colors hover:text-white"
              >
                Terms of Use
              </a>
            </div>
          </div>
        </div>
      </div>
    </footer>
  )
}
