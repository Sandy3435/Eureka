interface EurekaMarkProps {
  className?: string
  /** Optional accessible label when rendered standalone without adjacent text. */
  label?: string
}

/**
 * Exact geometric vector of the Eureka brand mark: two diagonally overlapping
 * 2x2 squares with their shared center 1x1 cell knocked out.
 */
export default function EurekaMark({ className = 'h-8 w-8', label }: EurekaMarkProps) {
  return (
    <svg
      viewBox="0 0 3 3"
      fill="currentColor"
      className={className}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      shapeRendering="geometricPrecision"
    >
      <path d="M0 0H2V1H1V2H0Z" />
      <path d="M2 1H3V3H1V2H2Z" />
    </svg>
  )
}
