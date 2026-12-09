interface LogoProps {
  size?: 'sm' | 'md' | 'lg'
  withWordmark?: boolean
  /** `light` renders a white wordmark for dark surfaces. */
  tone?: 'default' | 'light'
}

const sizes = {
  sm: { tile: 'h-7 w-7', text: 'text-base' },
  md: { tile: 'h-8 w-8', text: 'text-lg' },
  lg: { tile: 'h-11 w-11', text: 'text-xl' },
}

/**
 * Eureka mark — the real logo from `public/eureka-logo.png`, with an optional
 * wordmark. The mark is Eureka blue, so the wordmark is kept in ink navy to
 * keep the lockup balanced.
 */
export default function Logo({ size = 'md', withWordmark = false, tone = 'default' }: LogoProps) {
  const s = sizes[size]
  return (
    <div className="flex items-center gap-2.5">
      <img
        src="/eureka-logo.png"
        alt="Eureka"
        className={`${s.tile} shrink-0 object-contain`}
        draggable={false}
      />
      {withWordmark && (
        <span
          className={`${s.text} font-semibold tracking-tight ${
            tone === 'light' ? 'text-white' : 'text-primary'
          }`}
        >
          Eureka
        </span>
      )}
    </div>
  )
}
