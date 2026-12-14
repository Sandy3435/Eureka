/* ------------------------------------------------------------------ */
/* The Eureka statement chips                                          */
/* Small, floating label chips frame the statement band, each with a   */
/* colourful sticker illustration and one plain-language promise.      */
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

type TileVariant = 'paper' | 'mist' | 'warm' | 'lilac'

export type TileSpec = {
  icon: IconName
  label: string
  width: number
  rotate: number
  variant: TileVariant
  delay: number
  duration: number
}

const leftTiles: TileSpec[] = [
  { icon: 'cap', label: 'Scholarships', width: 88, rotate: -2.5, variant: 'paper', delay: -0.4, duration: 9.5 },
  { icon: 'trophy', label: 'Fully funded', width: 100, rotate: 1.6, variant: 'warm', delay: -2.6, duration: 10.4 },
  { icon: 'calendar', label: 'Deadlines tracked', width: 94, rotate: -1.4, variant: 'mist', delay: -4.2, duration: 8.6 },
  { icon: 'plane', label: 'Conferences', width: 90, rotate: 2.2, variant: 'lilac', delay: -1.4, duration: 9.2 },
]

const rightTiles: TileSpec[] = [
  { icon: 'globe', label: 'Official links', width: 88, rotate: 2.4, variant: 'paper', delay: -1.8, duration: 9.1 },
  { icon: 'bulb', label: 'Fellowships', width: 100, rotate: -1.8, variant: 'lilac', delay: -3.4, duration: 10.2 },
  { icon: 'briefcase', label: 'Internships', width: 92, rotate: 1.2, variant: 'mist', delay: -0.8, duration: 8.8 },
  { icon: 'rocket', label: 'Apply with confidence', width: 100, rotate: -2.1, variant: 'warm', delay: -5.1, duration: 9.8 },
]

const chipVariants: Record<TileVariant, string> = {
  paper: 'border-white/90 bg-white/90',
  mist: 'border-white/90 bg-[#f7fffc]/92',
  warm: 'border-white/90 bg-[#fffdf4]/92',
  lilac: 'border-white/90 bg-[#fcf8ff]/92',
}

const iconBadgeVariants: Record<TileVariant, string> = {
  paper: 'bg-[#eef2ff]',
  mist: 'bg-[#e4fbf2]',
  warm: 'bg-[#fff2c9]',
  lilac: 'bg-[#f1e8ff]',
}

type Palette = {
  line: string
  soft: string
  mist: string
  paper: string
  accent: string
}

const iconPalettes: Record<TileVariant, Palette> = {
  paper: {
    line: '#1b2a6b',
    soft: '#dbe6ff',
    mist: '#eef3ff',
    paper: '#ffffff',
    accent: '#804db0',
  },
  mist: {
    line: '#1b2a6b',
    soft: '#c8f2e1',
    mist: '#e9fdf6',
    paper: '#ffffff',
    accent: '#3b5af0',
  },
  warm: {
    line: '#1b2a6b',
    soft: '#ffe49a',
    mist: '#fff6d8',
    paper: '#ffffff',
    accent: '#804db0',
  },
  lilac: {
    line: '#503784',
    soft: '#e4d6ff',
    mist: '#f4ebff',
    paper: '#ffffff',
    accent: '#fbc71f',
  },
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

function TileIllustration({ name, variant }: { name: IconName; variant: TileVariant }) {
  return (
    <svg
      viewBox="0 0 64 64"
      width="64"
      height="64"
      fill="none"
      className="h-full w-full"
      aria-hidden="true"
    >
      <Glyph name={name} p={iconPalettes[variant]} />
    </svg>
  )
}

function FeatureChip({ spec }: { spec: TileSpec }) {
  return (
    <div
      className={`tile-float flex items-center gap-[clamp(4px,0.55vw,8px)] rounded-[8px] border px-[clamp(4px,0.55vw,8px)] py-[clamp(3px,0.45vw,6px)] shadow-[0_14px_32px_-20px_rgba(27,42,107,0.36)] backdrop-blur-sm ${chipVariants[spec.variant]}`}
      style={{
        width: `${spec.width}%`,
        rotate: `${spec.rotate}deg`,
        animationDelay: `${spec.delay}s`,
        animationDuration: `${spec.duration}s`,
      }}
    >
      <span
        className={`flex shrink-0 items-center justify-center rounded-[clamp(4px,0.5vw,7px)] p-[clamp(2px,0.28vw,4px)] ${iconBadgeVariants[spec.variant]}`}
      >
        <span className="block h-[clamp(18px,2.35vw,32px)] w-[clamp(18px,2.35vw,32px)]">
          <TileIllustration name={spec.icon} variant={spec.variant} />
        </span>
      </span>
      <span className="min-w-0 text-[clamp(7.5px,1.15vw,12px)] font-medium leading-[1.15] tracking-[-0.01em] text-[#1a1d26]">
        {spec.label}
      </span>
    </div>
  )
}

export function TileField({ side }: { side: 'left' | 'right' }) {
  const tiles = side === 'left' ? leftTiles : rightTiles
  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-y-0 z-10 block w-[25%] max-w-[260px] ${
        side === 'left' ? 'left-[1.5%]' : 'right-[1.5%]'
      }`}
    >
      <div
        className={`flex h-full w-full flex-col justify-center gap-[clamp(6px,1.2vw,16px)] ${
          side === 'left' ? 'items-start' : 'items-end'
        }`}
      >
        {tiles.map((spec) => (
          <FeatureChip key={spec.label} spec={spec} />
        ))}
      </div>
    </div>
  )
}
