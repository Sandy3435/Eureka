import { useRef, useState } from 'react'
import type { Opportunity } from '../data/mockData'
import {
  prepareLogoPicture,
  prepareOpportunityPicture,
  removeStoredAdminMedia,
  storePreparedMedia,
} from '../lib/mediaStorage'
import OpportunityImage from './OpportunityImage'
import OrganizerLogo from './OrganizerLogo'

const SOURCE_LABELS: Record<string, string> = {
  og_image: 'Official hero (OG / Twitter image)',
  json_ld: 'Official hero (JSON-LD)',
  content_img: 'Official hero (page image)',
  logo_card: 'Official logo card',
  stock: 'Free stock photo',
  monogram: 'Monogram card',
  admin_upload: 'Admin upload',
  official: 'Official website',
  listing: 'Listing image',
}

const LOGO_LABELS: Record<string, string> = {
  apple_touch_icon: 'Site icon (apple-touch-icon)',
  manifest_icon: 'Site icon (manifest.json)',
  icon: 'Site icon (favicon / icon)',
  favicon: 'Site favicon',
  google_s2: 'Verified favicon endpoint (Google)',
  duckduckgo: 'Verified favicon endpoint (DuckDuckGo)',
  monogram: '2-letter monogram badge',
  svg_logo: 'Legacy SVG logo',
  json_ld_logo: 'Legacy JSON-LD logo',
  header_logo: 'Legacy header logo',
  admin_upload: 'Admin upload',
  official: 'Official website',
  listing: 'Listing site',
}

function isDataUrl(value?: string | null): boolean {
  return Boolean(value && value.trim().toLowerCase().startsWith('data:'))
}

function formatBytes(value?: number | null): string {
  if (!value || !Number.isFinite(value)) return ''
  if (value >= 1024 * 1024) return `${(value / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(value / 1024))} KB`
}

function formatCheckedAt(value?: string | null): string {
  if (!value) return ''
  const d = new Date(value)
  if (Number.isNaN(d.getTime())) return ''
  return d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

interface OpportunityMediaEditorProps {
  opp: Opportunity
  onChange: (patch: Partial<Opportunity>) => void
}

/**
 * Admin picture + logo editor for an opportunity. Always previews a real
 * 16:9 picture (stored image or deterministic fallback card), supports
 * uploading/replacing/deleting the card picture and organiser logo, and shows
 * where the picture came from.
 */
export default function OpportunityMediaEditor({ opp, onChange }: OpportunityMediaEditorProps) {
  const [busy, setBusy] = useState<'' | 'picture' | 'logo'>('')
  const [error, setError] = useState('')
  const [note, setNote] = useState('')
  const pictureInput = useRef<HTMLInputElement>(null)
  const logoInput = useRef<HTMLInputElement>(null)

  const hasPicture = Boolean((opp.imageUrl ?? '').trim())
  const pictureSource = (opp.imageSource ?? '').trim()
  const logoSource = (opp.logoSource ?? '').trim()
  const status = (opp.imageStatus ?? '').trim()
  const sourceLabel = SOURCE_LABELS[pictureSource] ?? (pictureSource || 'No stored picture yet')
  const logoLabel = LOGO_LABELS[logoSource] ?? (logoSource || 'No logo yet')
  const dimensions =
    opp.imageWidth && opp.imageHeight ? `${opp.imageWidth} × ${opp.imageHeight}` : ''
  const checkedAt = formatCheckedAt(opp.imageCheckedAt)
  const sizeLabel = formatBytes(opp.imageBytes)

  const uploadPicture = async (file: File) => {
    setError('')
    setNote('')
    setBusy('picture')
    try {
      const previous = opp.imageUrl
      const prepared = await prepareOpportunityPicture(file)
      const stored = await storePreparedMedia(prepared, 'image')
      if (previous && previous !== stored.url) void removeStoredAdminMedia(previous)
      const title = opp.title.trim()
      onChange({
        imageUrl: stored.url,
        imageAlt:
          (opp.imageAlt ?? '').trim() ||
          (title ? `${title} picture` : `${opp.organizer?.trim() || 'Opportunity'} picture`),
        imageSource: 'admin_upload',
        imageAttribution: '',
        imageStatus: 'ready',
        imageCheckedAt: new Date().toISOString(),
        imageHash: prepared.hash,
        imageWidth: prepared.width,
        imageHeight: prepared.height,
        imageBytes: prepared.bytes,
        imageFormat: prepared.format,
        imageVariants: {},
        imageOriginalUrl: '',
      })
      setNote(
        stored.storedInBucket
          ? `Picture optimized to ${prepared.width}×${prepared.height} ${prepared.format.toUpperCase()} (${formatBytes(prepared.bytes)}) and uploaded.`
          : `Picture optimized to ${prepared.width}×${prepared.height} ${prepared.format.toUpperCase()} (${formatBytes(prepared.bytes)}). Storage upload was unavailable, so it is embedded in the record.`,
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not process that picture.')
    } finally {
      setBusy('')
      if (pictureInput.current) pictureInput.current.value = ''
    }
  }

  const deletePicture = () => {
    setError('')
    setNote('')
    const previous = opp.imageUrl
    if (previous) void removeStoredAdminMedia(previous)
    onChange({
      imageUrl: '',
      imageAlt: '',
      imageSource: '',
      imageAttribution: '',
      imageStatus: 'removed',
      imageCheckedAt: new Date().toISOString(),
      imageHash: '',
      imageWidth: null,
      imageHeight: null,
      imageBytes: null,
      imageFormat: '',
      imageVariants: {},
      imageOriginalUrl: '',
    })
    setNote('Picture removed. The card now shows the deterministic monogram fallback until a new picture is uploaded.')
  }

  const setPictureUrl = (value: string) => {
    setError('')
    setNote('')
    const trimmed = value.trim()
    const currentIsData = isDataUrl(opp.imageUrl)
    if (!trimmed) {
      if (currentIsData) return // don't wipe an uploaded image while its URL input is empty
      onChange({
        imageUrl: '',
        imageAlt: '',
        imageSource: '',
        imageAttribution: '',
        imageStatus: 'removed',
        imageCheckedAt: new Date().toISOString(),
        imageHash: '',
        imageWidth: null,
        imageHeight: null,
        imageBytes: null,
        imageFormat: '',
        imageVariants: {},
        imageOriginalUrl: '',
      })
      return
    }
    if (!/^https?:\/\//i.test(trimmed)) {
      setError('Picture URL must start with http:// or https://')
      return
    }
    onChange({
      imageUrl: trimmed,
      imageSource: 'admin_upload',
      imageStatus: 'ready',
      imageAttribution: '',
      imageCheckedAt: new Date().toISOString(),
      imageHash: '',
      imageWidth: null,
      imageHeight: null,
      imageBytes: null,
      imageFormat: '',
      imageVariants: {},
      imageOriginalUrl: '',
    })
  }

  const uploadLogo = async (file: File) => {
    setError('')
    setNote('')
    setBusy('logo')
    try {
      const prepared = await prepareLogoPicture(file)
      const stored = await storePreparedMedia(prepared, 'logo')
      onChange({
        organizerLogoUrl: stored.url,
        logoSource: 'admin_upload',
      })
      setNote(
        stored.storedInBucket
          ? 'Logo uploaded. With transparent PNGs the card background adapts automatically.'
          : 'Logo stored inline (storage upload unavailable).',
      )
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not process that logo.')
    } finally {
      setBusy('')
      if (logoInput.current) logoInput.current.value = ''
    }
  }

  const deleteLogo = () => {
    setError('')
    setNote('')
    const previous = opp.organizerLogoUrl
    if (previous) void removeStoredAdminMedia(previous)
    onChange({ organizerLogoUrl: '', logoSource: '' })
    setNote('Organiser logo removed. The initials chip will be shown instead.')
  }

  const setLogoUrl = (value: string) => {
    setError('')
    setNote('')
    const trimmed = value.trim()
    if (!trimmed) {
      if (isDataUrl(opp.organizerLogoUrl)) return
      onChange({ organizerLogoUrl: '', logoSource: '' })
      return
    }
    if (!/^https?:\/\//i.test(trimmed)) {
      setError('Logo URL must start with http:// or https://')
      return
    }
    onChange({ organizerLogoUrl: trimmed, logoSource: 'admin_upload' })
  }

  return (
    <div className="rounded-lg border border-line bg-surface-container-low p-space-md">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-label-xs text-label-xs font-bold uppercase tracking-wider text-on-surface-variant">
            Opportunity picture &amp; organiser logo
          </p>
          <p className="mt-1 font-label-xs text-label-xs text-on-surface-variant">
            16:9 card frame. Scraped pictures come from the official website; upload or paste a URL to override.
          </p>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 font-label-xs text-[10px] font-bold ${
            status === 'ready'
              ? 'bg-secondary-container text-on-secondary-container'
              : status === 'fallback'
                ? 'bg-tertiary-container text-on-tertiary-container'
                : status === 'removed'
                  ? 'bg-surface-container text-on-surface-variant'
                  : 'bg-primary-fixed text-on-primary-fixed-variant'
          }`}
        >
          {status === 'ready'
            ? 'Verified picture'
            : status === 'fallback'
              ? 'Generated fallback'
              : status === 'removed'
                ? 'Removed — using monogram'
                : status === 'failed'
                  ? 'Picture failed'
                  : hasPicture
                    ? 'Picture stored'
                    : 'Fallback preview'}
        </span>
      </div>

      <div className="mt-3 grid gap-4 md:grid-cols-[minmax(0,1.55fr)_minmax(0,1fr)]">
        {/* Picture card */}
        <div className="flex flex-col gap-2">
          <div className="overflow-hidden rounded-xl border border-line bg-surface-container-lowest shadow-[0_8px_24px_-20px_rgba(23,37,84,0.35)]">
            <div className="aspect-[16/9] w-full">
              <OpportunityImage
                opp={opp}
                variant="card"
                priority
                sizes="(min-width: 1024px) 520px, 100vw"
                className="h-full w-full"
              />
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={pictureInput}
              id={`opp-picture-upload-${opp.id}`}
              type="file"
              accept="image/png,image/jpeg,image/webp,image/gif"
              className="hidden"
              disabled={busy !== ''}
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) void uploadPicture(file)
              }}
            />
            <button
              type="button"
              disabled={busy !== ''}
              onClick={() => pictureInput.current?.click()}
              className="flex h-8 items-center gap-1.5 rounded-md bg-primary-container px-3 font-label-xs text-label-xs font-bold text-on-primary transition-opacity hover:opacity-95 disabled:opacity-50"
            >
              <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                {busy === 'picture' ? 'hourglass_top' : 'upload'}
              </span>
              {busy === 'picture' ? 'Optimizing…' : hasPicture ? 'Replace picture' : 'Upload picture'}
            </button>
            {hasPicture && (
              <button
                type="button"
                disabled={busy !== ''}
                onClick={deletePicture}
                className="flex h-8 items-center gap-1.5 rounded-md border border-line px-2.5 font-label-xs text-label-xs font-semibold text-error transition-colors hover:bg-error-container disabled:opacity-50"
              >
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  delete
                </span>
                Delete picture
              </button>
            )}
          </div>
          <label className="flex flex-col gap-1">
            <span className="font-label-xs text-[10px] font-bold uppercase tracking-wider text-on-surface-variant">
              Or paste an official image URL
            </span>
            <input
              type="url"
              value={isDataUrl(opp.imageUrl) ? '' : (opp.imageUrl ?? '')}
              onChange={(e) => setPictureUrl(e.target.value)}
              placeholder={
                isDataUrl(opp.imageUrl)
                  ? 'Uploaded picture stored in this record (paste a URL to replace)'
                  : 'https://official-site.org/images/hero.jpg'
              }
              className="h-9 w-full rounded-md border border-line bg-white px-2.5 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
            />
          </label>
        </div>

        {/* Logo + metadata */}
        <div className="flex flex-col gap-3">
          <div className="flex items-center gap-3 rounded-lg border border-line bg-surface-container-lowest p-3">
            <OrganizerLogo opp={opp} size="lg" />
            <div className="min-w-0">
              <p className="truncate font-label-sm text-label-sm font-bold text-on-surface">
                {opp.organizer?.trim() || 'Organisation logo'}
              </p>
              <p className="truncate font-label-xs text-[10px] text-on-surface-variant">{logoLabel}</p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <input
              ref={logoInput}
              id={`opp-logo-upload-${opp.id}`}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              disabled={busy !== ''}
              onChange={(e) => {
                const file = e.target.files?.[0]
                if (file) void uploadLogo(file)
              }}
            />
            <button
              type="button"
              disabled={busy !== ''}
              onClick={() => logoInput.current?.click()}
              className="flex h-8 items-center gap-1.5 rounded-md border border-line bg-white px-2.5 font-label-xs text-label-xs font-semibold text-on-surface hover:border-outline-variant disabled:opacity-50"
            >
              <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                {busy === 'logo' ? 'hourglass_top' : 'add_photo_alternate'}
              </span>
              {busy === 'logo' ? 'Reading…' : opp.organizerLogoUrl ? 'Replace logo' : 'Upload logo'}
            </button>
            {Boolean((opp.organizerLogoUrl ?? '').trim()) && (
              <button
                type="button"
                disabled={busy !== ''}
                onClick={deleteLogo}
                className="flex h-8 items-center gap-1.5 rounded-md border border-line px-2.5 font-label-xs text-label-xs font-semibold text-error hover:bg-error-container disabled:opacity-50"
              >
                Remove logo
              </button>
            )}
          </div>
          <input
            type="url"
            value={isDataUrl(opp.organizerLogoUrl) ? '' : (opp.organizerLogoUrl ?? '')}
            onChange={(e) => setLogoUrl(e.target.value)}
            placeholder={
              isDataUrl(opp.organizerLogoUrl)
                ? 'Uploaded logo stored inline'
                : 'https://official-site.org/logo.svg'
            }
            className="h-9 w-full rounded-md border border-line bg-white px-2.5 font-body-sm text-body-sm text-on-surface focus:outline-none focus:ring-2 focus:ring-secondary/40"
          />

          <dl className="grid grid-cols-2 gap-x-3 gap-y-1.5 rounded-lg border border-line bg-surface-container-lowest p-3 font-label-xs text-[10px]">
            <div className="col-span-2 min-w-0">
              <dt className="font-bold uppercase tracking-wider text-on-surface-variant">Source</dt>
              <dd className="mt-0.5 truncate text-on-surface">{sourceLabel}</dd>
            </div>
            {opp.imageAttribution && (
              <div className="col-span-2 min-w-0">
                <dt className="font-bold uppercase tracking-wider text-on-surface-variant">Attribution</dt>
                <dd className="mt-0.5 text-on-surface">{opp.imageAttribution}</dd>
              </div>
            )}
            {(dimensions || opp.imageFormat) && (
              <div>
                <dt className="font-bold uppercase tracking-wider text-on-surface-variant">Frame</dt>
                <dd className="mt-0.5 text-on-surface">
                  {[dimensions, opp.imageFormat?.toUpperCase(), sizeLabel].filter(Boolean).join(' · ')}
                </dd>
              </div>
            )}
            {(checkedAt || opp.imageHash) && (
              <div>
                <dt className="font-bold uppercase tracking-wider text-on-surface-variant">Checked</dt>
                <dd className="mt-0.5 text-on-surface">{checkedAt || '—'}</dd>
              </div>
            )}
          </dl>
        </div>
      </div>

      {note && (
        <p className="mt-3 rounded-md border border-secondary/20 bg-secondary-container/60 px-3 py-2 font-label-xs text-label-xs text-on-secondary-container">
          {note}
        </p>
      )}
      {error && (
        <p className="mt-3 rounded-md border border-error/15 bg-error-container px-3 py-2 font-label-xs text-label-xs text-on-error-container">
          {error}
        </p>
      )}
    </div>
  )
}
