import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import EurekaMark from './EurekaMark'

interface AuthSplitLayoutProps {
  children: ReactNode
  statementTitle: ReactNode
  statementBody: string
  footerNote?: ReactNode
}

/**
 * Full-bleed asymmetric auth layout pairing a calm white form canvas with an
 * angled Eureka Blue brand plane framed by the real interlocking-L Eureka mark.
 */
export default function AuthSplitLayout({
  children,
  statementTitle,
  statementBody,
  footerNote,
}: AuthSplitLayoutProps) {
  return (
    <div className="relative flex min-h-dvh w-full flex-col overflow-x-clip bg-white text-on-surface lg:flex-row">
      {/* Left column: quiet white form canvas */}
      <div className="relative z-10 flex w-full flex-1 flex-col justify-between px-6 py-7 sm:px-10 md:px-14 lg:w-[49%] lg:flex-none lg:px-14 lg:py-10 xl:w-[45%] xl:px-20">
        <div className="flex items-center justify-between gap-4">
          <Link
            to="/"
            aria-label="Eureka home"
            className="inline-flex w-fit items-center gap-2.5 rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-4"
          >
            <EurekaMark className="h-7 w-7 text-primary-container" />
            <span className="text-[19px] font-semibold tracking-[-0.03em] text-primary">
              Eureka
            </span>
          </Link>

          <Link
            to="/opportunities"
            className="inline-flex items-center gap-1.5 text-[13px] font-medium text-on-surface-variant transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-4 lg:hidden"
          >
            Browse
          </Link>
        </div>

        <main className="mx-auto my-8 w-full max-w-[380px] lg:my-0 lg:py-10">{children}</main>

        <footer className="flex flex-col gap-2 text-[12px] leading-5 text-on-surface-variant">
          <Link
            to="/opportunities"
            className="hidden w-fit shrink-0 items-center gap-1.5 whitespace-nowrap font-medium text-on-surface-variant transition-colors hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary-container focus-visible:ring-offset-4 lg:inline-flex"
          >
            <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
              arrow_back
            </span>
            Explore opportunities
          </Link>
          {footerNote && <p className="text-[12px] leading-5 text-on-surface-variant/85">{footerNote}</p>}
        </footer>
      </div>

      {/* Right column: angled Eureka Blue brand plane with monumental logo geometry */}
      <aside
        aria-label="Eureka"
        className="auth-diagonal-panel relative flex min-h-[210px] w-full flex-col justify-between overflow-hidden bg-primary-container px-6 py-8 text-white sm:px-10 md:px-14 lg:min-h-dvh lg:w-[51%] lg:flex-none lg:py-14 lg:pl-[13%] lg:pr-12 xl:w-[55%] xl:pl-[14%] xl:pr-20"
      >
        {/* Architectural Eureka mark — true interlocking-L vector geometry, not random tiles */}
        <EurekaMark
          className="auth-mark-settle pointer-events-none absolute -right-12 -top-12 h-[220px] w-[220px] text-[#004EC4] sm:h-[260px] sm:w-[260px] lg:-right-20 lg:-top-16 lg:h-[520px] lg:w-[520px] xl:-right-24 xl:-top-20 xl:h-[600px] xl:w-[600px]"
        />
        <EurekaMark
          className="pointer-events-none absolute -bottom-10 -left-6 hidden h-[150px] w-[150px] text-white/[0.11] lg:block xl:bottom-8 xl:left-[10%] xl:h-[176px] xl:w-[176px]"
        />

        {/* Quiet vertical spacer for balanced desktop rhythm */}
        <div className="hidden lg:block" aria-hidden="true" />

        <div className="relative z-10 max-w-[440px]">
          <h2 className="text-[28px] font-semibold leading-[1.08] tracking-[-0.035em] text-white text-balance sm:text-[36px] lg:text-[clamp(36px,3.8vw,54px)]">
            {statementTitle}
          </h2>
          <p className="mt-3 max-w-[38ch] text-[14px] leading-6 text-white/90 text-pretty sm:text-[15px] lg:mt-6 lg:text-[16px] lg:leading-7">
            {statementBody}
          </p>
        </div>

        <div className="relative z-10 mt-6 flex items-center gap-2.5 lg:mt-0">
          <EurekaMark className="h-5 w-5 text-white/90" />
          <span className="text-[13px] font-medium tracking-[-0.01em] text-white/85">
            Vetted daily. Built for ambitious applicants.
          </span>
        </div>
      </aside>
    </div>
  )
}
