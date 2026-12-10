import type { CSSProperties } from 'react'

/* ------------------------------------------------------------------ */
/* The Eureka tile field                                               */
/* A collection of small, animated illustrations that frame the        */
/* statement band. Everything shares one palette and one line weight.  */
/* ------------------------------------------------------------------ */

type IconName =
  | 'cap'
  | 'book'
  | 'globe'
  | 'rocket'
  | 'mail'
  | 'trophy'
  | 'compass'
  | 'laptop'
  | 'network'
  | 'bulb'
  | 'pencil'
  | 'calendar'
  | 'plane'
  | 'growth'
  | 'medal'
  | 'briefcase'

type TileVariant = 'paper' | 'mist' | 'warm' | 'ink'

export type TileSpec = {
  icon: IconName
  x: number
  y: number
  size: number
  rotate: number
  variant: TileVariant
  delay: number
  duration: number
}

const leftTiles: TileSpec[] = [
  { icon: 'cap', x: 4, y: 2, size: 36, rotate: -6, variant: 'paper', delay: -0.4, duration: 9.5 },
  { icon: 'globe', x: 52, y: 9, size: 30, rotate: 5, variant: 'ink', delay: -2.2, duration: 8.2 },
  { icon: 'book', x: 8, y: 21, size: 38, rotate: 3, variant: 'mist', delay: -4.1, duration: 10.4 },
  { icon: 'plane', x: 50, y: 29, size: 32, rotate: -4, variant: 'paper', delay: -1.3, duration: 8.8 },
  { icon: 'bulb', x: 2, y: 43, size: 34, rotate: 6, variant: 'warm', delay: -3.4, duration: 9.8 },
  { icon: 'laptop', x: 44, y: 51, size: 40, rotate: -3, variant: 'paper', delay: -5.2, duration: 10.8 },
  { icon: 'network', x: 10, y: 67, size: 36, rotate: 4, variant: 'ink', delay: -2.8, duration: 9.2 },
  { icon: 'trophy', x: 50, y: 74, size: 30, rotate: -6, variant: 'paper', delay: -0.9, duration: 8.5 },
]

const rightTiles: TileSpec[] = [
  { icon: 'compass', x: 60, y: 3, size: 36, rotate: 6, variant: 'ink', delay: -1.7, duration: 9.1 },
  { icon: 'rocket', x: 18, y: 10, size: 30, rotate: -5, variant: 'paper', delay: -3.6, duration: 8.6 },
  { icon: 'calendar', x: 54, y: 22, size: 38, rotate: -3, variant: 'paper', delay: -0.6, duration: 10.1 },
  { icon: 'medal', x: 18, y: 30, size: 32, rotate: 4, variant: 'mist', delay: -4.8, duration: 9.4 },
  { icon: 'pencil', x: 64, y: 44, size: 34, rotate: -6, variant: 'paper', delay: -2.5, duration: 8.9 },
  { icon: 'briefcase', x: 16, y: 52, size: 40, rotate: 3, variant: 'warm', delay: -1.1, duration: 10.6 },
  { icon: 'growth', x: 54, y: 68, size: 36, rotate: -4, variant: 'paper', delay: -3.9, duration: 9.6 },
  { icon: 'mail', x: 20, y: 75, size: 30, rotate: 6, variant: 'ink', delay: -5.5, duration: 8.3 },
]

// Interleaved order for the compact grid below the statement.
const gridTiles: TileSpec[] = [
  leftTiles[0],
  rightTiles[0],
  leftTiles[1],
  rightTiles[1],
  leftTiles[2],
  rightTiles[2],
  leftTiles[3],
  rightTiles[3],
  leftTiles[4],
  rightTiles[4],
  leftTiles[5],
  rightTiles[5],
  leftTiles[6],
  rightTiles[6],
  leftTiles[7],
  rightTiles[7],
]

const tileVariants: Record<TileVariant, string> = {
  paper:
    'border-white/80 bg-white/90 shadow-[0_18px_38px_-26px_rgba(27,42,107,0.4)]',
  mist: 'border-[#dbe5ff] bg-[#edf3ff]/95 shadow-[0_18px_38px_-26px_rgba(27,42,107,0.38)]',
  warm: 'border-[#ffe6cc] bg-[#fff7ed]/95 shadow-[0_18px_38px_-26px_rgba(120,72,20,0.32)]',
  ink: 'border-[#3b5af0] bg-[#3b5af0] shadow-[0_18px_38px_-24px_rgba(59,90,240,0.65)]',
}

type Palette = {
  line: string
  soft: string
  mist: string
  paper: string
  accent: string
}

function getPalette(dark: boolean): Palette {
  return dark
    ? {
        line: '#ffffff',
        soft: 'rgba(255,255,255,0.26)',
        mist: 'rgba(255,255,255,0.12)',
        paper: 'rgba(255,255,255,0.16)',
        accent: '#ffb347',
      }
    : {
        line: '#3b5af0',
        soft: '#dbe6ff',
        mist: '#eef3ff',
        paper: '#ffffff',
        accent: '#f59e0b',
      }
}

function Glyph({ name, p }: { name: IconName; p: Palette }) {
  const stroke = {
    stroke: p.line,
    strokeWidth: 2.2,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
  }

  switch (name) {
    case 'cap':
      return (
        <>
          <path d="M32 13 56 25 32 37 8 25 32 13Z" fill={p.soft} {...stroke} />
          <path d="M18 30.5v10.5c0 5 6.3 8.5 14 8.5s14-3.5 14-8.5V30.5" {...stroke} />
          <g
            className="anim-swing"
            style={{ transformBox: 'view-box', transformOrigin: '53px 26px' }}
          >
            <path d="M53 25.5v13.5" stroke={p.line} strokeWidth="2" strokeLinecap="round" />
            <circle cx="53" cy="42.5" r="3.2" fill={p.accent} />
          </g>
          <path d="M12 46h6M46 50h4M9 52h3" stroke={p.accent} strokeWidth="2" strokeLinecap="round" />
        </>
      )

    case 'book':
      return (
        <>
          <path
            d="M11 17h16c2.8 0 5 2 5 4.8V50c0-2.8-2.2-4.8-5-4.8H11V17Z"
            fill={p.paper}
            {...stroke}
          />
          <path
            d="M53 17H37c-2.8 0-5 2-5 4.8V50c0-2.8 2.2-4.8 5-4.8h16V17Z"
            fill={p.soft}
            {...stroke}
          />
          <path
            d="M17 24h9M17 30h7M38 24h9M38 30h7"
            stroke={p.line}
            strokeWidth="1.8"
            strokeLinecap="round"
            opacity=".55"
          />
          <g className="anim-rise">
            <path d="M41 15v9l3.2-2.4L47.4 24v-9" fill={p.accent} />
          </g>
        </>
      )

    case 'globe':
      return (
        <>
          <circle cx="32" cy="32" r="19" fill={p.mist} {...stroke} />
          <ellipse
            cx="32"
            cy="32"
            rx="8.5"
            ry="19"
            stroke={p.line}
            strokeWidth="1.7"
            fill="none"
            opacity=".7"
          />
          <path
            d="M13 32h38M16 23h32M16 41h32"
            stroke={p.line}
            strokeWidth="1.6"
            opacity=".5"
          />
          <g
            className="anim-spin"
            style={{ transformBox: 'view-box', transformOrigin: '32px 32px' }}
          >
            <circle cx="32" cy="10" r="3.1" fill={p.accent} />
          </g>
          <circle cx="49" cy="18" r="1.6" fill={p.accent} opacity=".65" />
        </>
      )

    case 'rocket':
      return (
        <>
          <g className="anim-rise">
            <path
              d="M32 9c7.6 5.5 11.2 13.8 11.2 23.5L32 40l-11.2-7.5C20.8 22.8 24.4 14.5 32 9Z"
              fill={p.paper}
              {...stroke}
            />
            <circle cx="32" cy="25" r="4.6" fill={p.soft} stroke={p.line} strokeWidth="2" />
            <path
              d="M21 31.5C17 35.4 16 39.5 16 45l8.2-3.4M43 31.5c4 3.9 5 8 5 13.5l-8.2-3.4"
              fill={p.soft}
              {...stroke}
            />
          </g>
          <g className="anim-pulse">
            <path
              d="M27 43.5c1.4 5.2 3.2 7.7 5 10 1.8-2.3 3.6-4.8 5-10-3.4 2-6.6 2-10 0Z"
              fill={p.accent}
            />
          </g>
          <path
            d="M14 18h4M12 22h3M50 15h4"
            stroke={p.accent}
            strokeWidth="2"
            strokeLinecap="round"
            opacity=".8"
          />
        </>
      )

    case 'mail':
      return (
        <>
          <g className="anim-rise">
            <rect
              x="22"
              y="9"
              width="20"
              height="16"
              rx="2.5"
              fill={p.paper}
              stroke={p.line}
              strokeWidth="1.8"
            />
            <path d="M26 14h12M26 18h8" stroke={p.line} strokeWidth="1.5" opacity=".6" />
          </g>
          <rect x="11" y="22" width="42" height="28" rx="4" fill={p.soft} {...stroke} />
          <path d="m13.5 25 18.5 13.5L50.5 25" {...stroke} strokeWidth="2" />
          <circle className="anim-pulse" cx="50" cy="21" r="4" fill={p.accent} />
        </>
      )

    case 'trophy':
      return (
        <>
          <g className="anim-rise">
            <path
              d="M21 13h22v10c0 7-4.9 12-11 12s-11-5-11-12V13Z"
              fill={p.soft}
              {...stroke}
            />
            <path d="M21 17h-6c0 8 4 10 6 10M43 17h6c0 8-4 10-6 10" {...stroke} strokeWidth="2" />
            <path d="M32 35v7M25 46h14M23 52h18" {...stroke} />
            <path
              d="m32 18 1.5 3 3.3.5-2.4 2.3.6 3.3-3-1.6-3 1.6.6-3.3-2.4-2.3 3.3-.5L32 18Z"
              fill={p.accent}
            />
          </g>
          <g className="anim-pulse" style={{ animationDelay: '.4s' }}>
            <path d="M15 10v4M13 12h4" stroke={p.accent} strokeWidth="2" strokeLinecap="round" />
          </g>
          <g className="anim-pulse" style={{ animationDelay: '1.2s' }}>
            <path d="M49 8v4M47 10h4" stroke={p.accent} strokeWidth="2" strokeLinecap="round" />
          </g>
        </>
      )

    case 'compass':
      return (
        <>
          <circle cx="32" cy="32" r="20" fill={p.mist} {...stroke} />
          <path
            d="M32 13v4M32 47v4M13 32h4M47 32h4"
            stroke={p.line}
            strokeWidth="1.8"
            strokeLinecap="round"
          />
          <circle cx="32" cy="32" r="1.8" fill={p.line} />
          <g
            className="anim-swing"
            style={{ transformBox: 'view-box', transformOrigin: '32px 32px' }}
          >
            <path d="m32 32 6-15 2 4-8 11Z" fill={p.accent} />
            <path d="m32 32-6 15-2-4 8-11Z" fill={p.line} />
          </g>
          <path d="M24 32h3M37 32h3" stroke={p.accent} strokeWidth="1.5" opacity=".7" />
        </>
      )

    case 'laptop':
      return (
        <>
          <rect x="15" y="15" width="34" height="24" rx="3" fill={p.paper} {...stroke} />
          <path
            d="M10 45h44l-3.5-6h-37L10 45Z"
            fill={p.soft}
            stroke={p.line}
            strokeWidth="2"
            strokeLinejoin="round"
          />
          <g className="anim-blink">
            <path
              d="M21 22h13M21 27h8"
              stroke={p.line}
              strokeWidth="1.8"
              strokeLinecap="round"
              opacity=".7"
            />
          </g>
          <path
            d="M21 33h6"
            stroke={p.line}
            strokeWidth="1.8"
            strokeLinecap="round"
            opacity=".4"
          />
          <rect
            className="anim-blink"
            x="35"
            y="30"
            width="3.5"
            height="4.5"
            rx=".7"
            fill={p.accent}
            style={{ animationDelay: '.6s' }}
          />
        </>
      )

    case 'network':
      return (
        <>
          <path
            className="anim-march"
            d="M18 21 32 34 49 19M32 34l-8 16M32 34l14 13"
            stroke={p.line}
            strokeWidth="1.8"
            strokeDasharray="2.5 5"
            strokeLinecap="round"
            fill="none"
          />
          <circle cx="18" cy="21" r="4.6" fill={p.paper} stroke={p.line} strokeWidth="2" />
          <circle cx="49" cy="19" r="4.6" fill={p.paper} stroke={p.line} strokeWidth="2" />
          <circle cx="24" cy="50" r="4" fill={p.paper} stroke={p.line} strokeWidth="2" />
          <circle cx="46" cy="47" r="4" fill={p.accent} />
          <circle cx="32" cy="34" r="6" fill={p.soft} stroke={p.line} strokeWidth="2" />
          <g className="anim-pulse">
            <circle cx="32" cy="34" r="10" stroke={p.accent} strokeWidth="1.5" opacity=".55" />
          </g>
        </>
      )

    case 'bulb':
      return (
        <>
          <path
            d="M32 11c-8.3 0-14 6-14 13.4 0 5 2.7 8.7 6 11.5 1.7 1.5 2.6 3.1 2.6 5.6h10.8c0-2.5.9-4.1 2.6-5.6 3.3-2.8 6-6.5 6-11.5C46 17 40.3 11 32 11Z"
            fill={p.soft}
            {...stroke}
          />
          <path d="M27 46h10M28.5 51h7" stroke={p.line} strokeWidth="2" strokeLinecap="round" />
          <path
            d="M32 21v9M32 30l-3.6-3.6M32 30l3.6-3.6"
            stroke={p.accent}
            strokeWidth="2"
            strokeLinecap="round"
          />
          <g className="anim-pulse">
            <path
              d="M27 5.5v3M37 5.5v3M9 31h3M52 31h3M15.5 12.5l2 2M48.5 12.5l-2 2"
              stroke={p.accent}
              strokeWidth="2"
              strokeLinecap="round"
            />
          </g>
        </>
      )

    case 'pencil':
      return (
        <>
          <path
            className="anim-draw"
            pathLength={1}
            d="M10 53c6-4 10 2 16-2s10 2 16-2 8 1 12-2"
            stroke={p.accent}
            strokeWidth="2.2"
            strokeLinecap="round"
            fill="none"
          />
          <g className="anim-drift">
            <path
              d="m39 11 13 13-21 21-14 3 3-14 19-23Z"
              fill={p.paper}
              {...stroke}
            />
            <path d="m35 15 13 13" stroke={p.line} strokeWidth="2" />
            <path d="m19 34 11 11" stroke={p.line} strokeWidth="2" opacity=".45" />
            <path d="m17 48 2-13 11 11-13 2Z" fill={p.accent} />
          </g>
        </>
      )

    case 'calendar':
      return (
        <>
          <rect x="11" y="15" width="42" height="37" rx="5" fill={p.paper} {...stroke} />
          <path d="M11 25h42" stroke={p.line} strokeWidth="2" />
          <path d="M22 11v8M42 11v8" stroke={p.line} strokeWidth="2.2" strokeLinecap="round" />
          <path
            d="M20 32h2M28 32h2M36 32h2M20 40h2M28 40h2"
            stroke={p.line}
            strokeWidth="2"
            strokeLinecap="round"
            opacity=".4"
          />
          <circle className="anim-pulse" cx="40" cy="40" r="4" fill={p.accent} />
          <path
            d="m38 40 1.6 1.7 3-3.4"
            stroke="#fff"
            strokeWidth="1.6"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </>
      )

    case 'plane':
      return (
        <>
          <path
            className="anim-march"
            d="M8 47c8 4 14-3 22 1s12-2 20 2"
            stroke={p.accent}
            strokeWidth="2"
            strokeLinecap="round"
            strokeDasharray="4 6"
            fill="none"
          />
          <g className="anim-drift">
            <path
              d="M51 13 11 29l16 6 4 13 7-11 13 4V13Z"
              fill={p.paper}
              {...stroke}
            />
            <path d="m27 35 13-10" stroke={p.line} strokeWidth="2" opacity=".55" />
          </g>
          <circle cx="53" cy="10" r="2" fill={p.accent} />
        </>
      )

    case 'growth':
      return (
        <>
          <path d="M12 52h40" stroke={p.line} strokeWidth="2.2" strokeLinecap="round" />
          <rect x="15" y="36" width="9" height="16" rx="2" fill={p.soft} {...stroke} strokeWidth="2" />
          <rect x="28" y="29" width="9" height="23" rx="2" fill={p.soft} {...stroke} strokeWidth="2" />
          <rect x="41" y="20" width="9" height="32" rx="2" fill={p.accent} stroke={p.line} strokeWidth="2" />
          <path
            className="anim-draw"
            pathLength={1}
            d="M15 33c8-2 12-9 20-9 5 0 8-2 11-6m0 0-1 7m1-7-7-1"
            stroke={p.line}
            strokeWidth="2.2"
            strokeLinecap="round"
            strokeLinejoin="round"
            fill="none"
          />
        </>
      )

    case 'medal':
      return (
        <>
          <g
            className="anim-swing"
            style={{ transformBox: 'view-box', transformOrigin: '32px 12px' }}
          >
            <path d="M23 10 32 31 41 10" stroke={p.soft} strokeWidth="7" strokeLinecap="round" />
            <path
              d="M23 10 32 31 41 10"
              stroke={p.line}
              strokeWidth="1.6"
              strokeLinecap="round"
              opacity=".35"
            />
          </g>
          <circle cx="32" cy="40" r="14" fill={p.paper} {...stroke} />
          <circle cx="32" cy="40" r="9" fill={p.soft} stroke={p.line} strokeWidth="1.6" />
          <path
            d="m32 33.5 2 4.2 4.6.6-3.3 3.2.8 4.6L32 43.9l-4.1 2.2.8-4.6-3.3-3.2 4.6-.6 2-4.2Z"
            fill={p.accent}
          />
        </>
      )

    case 'briefcase':
      return (
        <>
          <rect x="10" y="21" width="44" height="30" rx="4" fill={p.soft} {...stroke} />
          <path
            d="M24 21v-4.5c0-1.8 1.4-3.2 3.2-3.2h9.6c1.8 0 3.2 1.4 3.2 3.2V21"
            {...stroke}
          />
          <path d="M10 32h44" stroke={p.line} strokeWidth="1.8" opacity=".5" />
          <rect className="anim-pulse" x="28" y="29" width="8" height="6" rx="1.5" fill={p.accent} />
        </>
      )
  }
}

function TileIllustration({ name, dark }: { name: IconName; dark: boolean }) {
  return (
    <svg
      viewBox="0 0 64 64"
      width="64"
      height="64"
      fill="none"
      className="h-full w-full"
      aria-hidden="true"
    >
      <Glyph name={name} p={getPalette(dark)} />
    </svg>
  )
}

function Tile({
  spec,
  className = '',
  style,
}: {
  spec: TileSpec
  className?: string
  style?: CSSProperties
}) {
  return (
    <div
      className={`tile-float rounded-[20%] border ${tileVariants[spec.variant]} ${className}`}
      style={{
        rotate: `${spec.rotate}deg`,
        animationDelay: `${spec.delay}s`,
        animationDuration: `${spec.duration}s`,
        ...style,
      }}
    >
      <div className="h-full w-full p-[12%]">
        <TileIllustration name={spec.icon} dark={spec.variant === 'ink'} />
      </div>
    </div>
  )
}

export function TileField({ side }: { side: 'left' | 'right' }) {
  const tiles = side === 'left' ? leftTiles : rightTiles
  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-y-0 z-10 hidden w-[19%] max-w-[360px] min-[900px]:block xl:w-[23%] ${
        side === 'left' ? 'left-[1.5%]' : 'right-[1.5%]'
      }`}
    >
      <div className="relative h-full w-full">
        {tiles.map((spec) => (
          <Tile
            key={spec.icon}
            spec={spec}
            className="absolute aspect-square"
            style={{
              left: `${spec.x}%`,
              top: `${spec.y}%`,
              width: `${spec.size}%`,
            }}
          />
        ))}
      </div>
    </div>
  )
}

export function MobileTileGrid() {
  return (
    <div
      aria-hidden="true"
      className="relative z-10 mx-auto grid w-full max-w-[720px] grid-cols-4 gap-3 px-5 pb-16 sm:grid-cols-8 sm:gap-4 min-[900px]:hidden"
    >
      {gridTiles.map((spec) => (
        <Tile key={spec.icon} spec={spec} className="aspect-square w-full" />
      ))}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Decorative orange accents                                           */
/* ------------------------------------------------------------------ */

function ArcArrow({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 72 56" fill="none" className={className} style={style} aria-hidden="true">
      <path
        className="orn-draw"
        pathLength={1}
        d="M7 45C13 19 35 7 61 15"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <path
        d="M53 9l9 6-7 7"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function ZigArrow({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 56 56" fill="none" className={className} style={style} aria-hidden="true">
      <path
        className="orn-draw"
        pathLength={1}
        d="M7 6 23 22l-11 4 20 20"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M26 38l6 8 8-5"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

function Spiral({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 56 56" fill="none" className={className} style={style} aria-hidden="true">
      <path
        className="orn-draw"
        pathLength={1}
        d="M36 24c-9-4-18 3-14 11 3.6 7.2 16 5.4 19.6-3.6C45 21 36 11 26 14 14 17.6 9 30 17 39c8 9 24 7 30-4"
        stroke="currentColor"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
    </svg>
  )
}

function DottedArc({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 72 48" fill="none" className={className} style={style} aria-hidden="true">
      <path
        className="anim-march"
        d="M5 38C18 9 47 5 66 24"
        stroke="currentColor"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeDasharray="0.5 8"
      />
    </svg>
  )
}

function PlusSign({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 20 20" fill="none" className={className} style={style} aria-hidden="true">
      <path
        d="M10 2v16M2 10h16"
        stroke="currentColor"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  )
}

function Sparkle({ className, style }: { className?: string; style?: CSSProperties }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} style={style} aria-hidden="true">
      <path
        d="M12 1.5c.7 5.2 2.3 6.8 7.5 7.5-5.2.7-6.8 2.3-7.5 7.5-.7-5.2-2.3-6.8-7.5-7.5 5.2-.7 6.8-2.3 7.5-7.5Z"
        fill="currentColor"
      />
    </svg>
  )
}

export function BandOrnaments() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-20 hidden min-[900px]:block"
    >
      <ArcArrow
        className="orn-float absolute left-[26.5%] top-[6%] w-16 text-[#f59e0b]"
        style={{ animationDelay: '-0.6s' }}
      />
      <ZigArrow
        className="orn-float absolute right-[26.5%] top-[7%] w-12 text-[#fb923c]"
        style={{ animationDelay: '-3.2s', rotate: '-8deg' }}
      />
      <Spiral
        className="orn-float absolute bottom-[7%] left-[27%] w-12 text-[#f59e0b]"
        style={{ animationDelay: '-4.4s' }}
      />
      <DottedArc
        className="orn-float absolute bottom-[6%] right-[26%] w-16 text-[#f59e0b]"
        style={{ animationDelay: '-1.8s' }}
      />

      <PlusSign
        className="orn-spin absolute left-[24%] top-[40%] w-4 text-[#f59e0b]"
        style={{ animationDelay: '-6s' }}
      />
      <PlusSign
        className="orn-spin absolute right-[24.5%] top-[36%] w-3 text-[#fb923c]"
        style={{ animationDelay: '-13s' }}
      />

      <Sparkle
        className="anim-pulse absolute right-[29.5%] top-[15%] w-5 text-[#f59e0b]"
        style={{ animationDelay: '-1s' }}
      />
      <Sparkle
        className="anim-pulse absolute bottom-[17%] left-[30.5%] w-4 text-[#fb923c]"
        style={{ animationDelay: '-2.4s' }}
      />

      <span className="absolute left-[28%] top-[50%] h-1.5 w-1.5 rounded-full bg-[#f59e0b]/70" />
      <span className="absolute right-[28.5%] top-[54%] h-1 w-1 rounded-full bg-[#f59e0b]/60" />
      <span className="absolute bottom-[10%] left-[33%] h-2 w-2 rounded-full border border-[#f59e0b]/60" />
      <span className="absolute right-[32%] top-[26%] h-1.5 w-1.5 rounded-full bg-[#fb923c]/70" />
    </div>
  )
}

// A lighter sprinkle of doodles for the compact grid on phones and tablets.
export function MobileOrnaments() {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-x-0 bottom-0 z-10 h-24 min-[900px]:hidden"
    >
      <Spiral
        className="orn-float absolute bottom-4 left-[8%] w-9 text-[#f59e0b]"
        style={{ animationDelay: '-2.2s' }}
      />
      <DottedArc
        className="orn-float absolute bottom-6 right-[9%] w-12 text-[#f59e0b]"
        style={{ animationDelay: '-4.6s' }}
      />
      <Sparkle
        className="anim-pulse absolute bottom-10 right-[30%] w-4 text-[#fb923c]"
        style={{ animationDelay: '-1.4s' }}
      />
      <span className="absolute bottom-12 left-[32%] h-1.5 w-1.5 rounded-full bg-[#f59e0b]/70" />
    </div>
  )
}
