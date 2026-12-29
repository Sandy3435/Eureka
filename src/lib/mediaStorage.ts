import { isSupabaseConfigured, supabase } from './supabase'

export const MEDIA_BUCKET = 'opportunity-media'
export const CARD_WIDTH = 1200
export const CARD_HEIGHT = 675
export const CARD_ASPECT = CARD_WIDTH / CARD_HEIGHT

export interface PreparedMedia {
  blob: Blob
  dataUrl: string
  width: number
  height: number
  format: 'webp' | 'png' | 'jpeg'
  bytes: number
  hash: string
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image()
    img.onload = () => resolve(img)
    img.onerror = () => reject(new Error('Could not read that image'))
    img.src = src
  })
}

function readAsDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(reader.error ?? new Error('Could not read image'))
    reader.readAsDataURL(blob)
  })
}

async function sha256Hex(blob: Blob): Promise<string> {
  try {
    if (typeof crypto === 'undefined' || !crypto.subtle) return ''
    const buf = await blob.arrayBuffer()
    const digest = await crypto.subtle.digest('SHA-256', buf)
    return Array.from(new Uint8Array(digest))
      .map((b) => b.toString(16).padStart(2, '0'))
      .join('')
  } catch {
    return ''
  }
}

function canvasToBlob(canvas: HTMLCanvasElement, type: string, quality: number): Promise<Blob | null> {
  return new Promise((resolve) => {
    try {
      canvas.toBlob((blob) => resolve(blob), type, quality)
    } catch {
      resolve(null)
    }
  })
}

/**
 * Crop/scale an admin-uploaded opportunity picture to the exact 16:9 card
 * frame (1200×675 WebP, never upscaled beyond the source) so every card fits
 * perfectly without stretching or CLS.
 */
export async function prepareOpportunityPicture(file: File): Promise<PreparedMedia> {
  if (!file.type.startsWith('image/')) throw new Error('Choose an image file.')
  if (file.size > 12 * 1024 * 1024) throw new Error('Choose an image under 12 MB.')
  const objectUrl = URL.createObjectURL(file)
  try {
    const img = await loadImage(objectUrl)
    const sw = img.naturalWidth || img.width || 1
    const sh = img.naturalHeight || img.height || 1
    // Smart-ish centre crop: keep the upper-middle band (faces/headlines sit
    // above centre on most flyers and hero photos).
    const srcRatio = sw / sh
    let cropW = sw
    let cropH = sh
    let sx = 0
    let sy = 0
    if (srcRatio > CARD_ASPECT) {
      cropW = Math.round(sh * CARD_ASPECT)
      sx = Math.round((sw - cropW) / 2)
    } else if (srcRatio < CARD_ASPECT) {
      cropH = Math.round(sw / CARD_ASPECT)
      sy = Math.round((sh - cropH) * 0.42)
    }
    // Never upscale: cap output width at source crop width (max 1200).
    const outW = Math.max(1, Math.min(CARD_WIDTH, cropW))
    const outH = Math.max(1, Math.round(outW / CARD_ASPECT))
    const canvas = document.createElement('canvas')
    canvas.width = outW
    canvas.height = outH
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas is unavailable in this browser')
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(img, sx, sy, cropW, cropH, 0, 0, outW, outH)
    let blob = await canvasToBlob(canvas, 'image/webp', 0.85)
    let format: PreparedMedia['format'] = 'webp'
    if (!blob || blob.type !== 'image/webp') {
      blob = await canvasToBlob(canvas, 'image/jpeg', 0.86)
      format = 'jpeg'
    }
    if (!blob) throw new Error('Could not compress that image')
    const [dataUrl, hash] = await Promise.all([readAsDataUrl(blob), sha256Hex(blob)])
    return { blob, dataUrl, width: outW, height: outH, format, bytes: blob.size, hash }
  } finally {
    URL.revokeObjectURL(objectUrl)
  }
}

/**
 * Prepare an admin-uploaded organiser logo: preserve transparency, downscale
 * only (max 512px), encode as PNG so it stays crisp and works on any canvas.
 */
export async function prepareLogoPicture(file: File): Promise<PreparedMedia> {
  if (!file.type.startsWith('image/')) throw new Error('Choose an image file.')
  if (file.size > 8 * 1024 * 1024) throw new Error('Choose an image under 8 MB.')
  if (file.type === 'image/svg+xml') {
    // Raw SVG uploads are not accepted from the browser (script sanitisation is
    // done server-side by the scraper). Ask for PNG/WebP or an SVG URL instead.
    throw new Error('Upload a PNG/WebP logo (or paste an official SVG URL).')
  }
  const objectUrl = URL.createObjectURL(file)
  try {
    const img = await loadImage(objectUrl)
    const sw = img.naturalWidth || img.width || 1
    const sh = img.naturalHeight || img.height || 1
    const maxDim = 512
    const scale = Math.min(1, maxDim / Math.max(sw, sh))
    const outW = Math.max(1, Math.round(sw * scale))
    const outH = Math.max(1, Math.round(sh * scale))
    const canvas = document.createElement('canvas')
    canvas.width = outW
    canvas.height = outH
    const ctx = canvas.getContext('2d')
    if (!ctx) throw new Error('Canvas is unavailable in this browser')
    ctx.imageSmoothingEnabled = true
    ctx.imageSmoothingQuality = 'high'
    ctx.drawImage(img, 0, 0, outW, outH)
    let blob = await canvasToBlob(canvas, 'image/png', 1)
    if (!blob) {
      blob = await canvasToBlob(canvas, 'image/webp', 0.92)
    }
    if (!blob) throw new Error('Could not read that image')
    const [dataUrl, hash] = await Promise.all([readAsDataUrl(blob), sha256Hex(blob)])
    return {
      blob,
      dataUrl,
      width: outW,
      height: outH,
      format: blob.type === 'image/webp' ? 'webp' : 'png',
      bytes: blob.size,
      hash,
    }
  } finally {
    URL.revokeObjectURL(objectUrl)
  }
}

async function uploadToBucket(blob: Blob, kind: 'image' | 'logo', ext: string, contentType: string): Promise<string> {
  if (!isSupabaseConfigured) return ''
  const folder = kind === 'logo' ? 'admin/logos' : 'admin/opportunities'
  const id =
    typeof crypto !== 'undefined' && 'randomUUID' in crypto
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
  const path = `${folder}/${id}.${ext}`
  try {
    const { error } = await supabase.storage.from(MEDIA_BUCKET).upload(path, blob, {
      contentType,
      cacheControl: '31536000',
      upsert: true,
    })
    if (error) return ''
    const { data } = supabase.storage.from(MEDIA_BUCKET).getPublicUrl(path)
    return data?.publicUrl ?? ''
  } catch {
    return ''
  }
}

export interface StoredMedia {
  url: string
  storedInBucket: boolean
}

/** Upload prepared media to Supabase Storage, or fall back to a data URL. */
export async function storePreparedMedia(
  prepared: PreparedMedia,
  kind: 'image' | 'logo',
): Promise<StoredMedia> {
  const ext = prepared.format === 'jpeg' ? 'jpg' : prepared.format
  const mime = prepared.format === 'jpeg' ? 'image/jpeg' : `image/${prepared.format}`
  const uploaded = await uploadToBucket(prepared.blob, kind, ext, mime)
  if (uploaded) return { url: uploaded, storedInBucket: true }
  // Storage may be unconfigured or the bucket RLS policy may not be applied
  // yet; the compressed data URL still persists through the detail bridge.
  return { url: prepared.dataUrl, storedInBucket: false }
}

/** Best-effort cleanup when an admin deletes/replaces an uploaded object. */
export async function removeStoredAdminMedia(url?: string | null): Promise<void> {
  if (!url || !isSupabaseConfigured) return
  const marker = `/storage/v1/object/public/${MEDIA_BUCKET}/`
  const idx = url.indexOf(marker)
  if (idx < 0) return
  const path = decodeURIComponent(url.slice(idx + marker.length).split('?')[0])
  if (!path.startsWith('admin/')) return
  try {
    await supabase.storage.from(MEDIA_BUCKET).remove([path])
  } catch {
    // Leaving an orphaned admin upload is harmless; never block deletion on it.
  }
}
