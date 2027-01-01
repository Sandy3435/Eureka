// Dynamic sitemap for Eureka's public opportunity pages (Vercel serverless).
// Uses the public anon key only; RLS exposes published rows.
const esc = (s) =>
  String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

export default async function handler(_req, res) {
  const site = (process.env.SITE_URL || '').replace(/\/$/, '')
  const vercelHost = process.env.VERCEL_PROJECT_PRODUCTION_URL || process.env.VERCEL_URL || ''
  const origin = (site || (vercelHost ? `https://${vercelHost}` : '')).replace(/\/$/, '')

  const supabaseUrl = (process.env.SUPABASE_URL || process.env.VITE_SUPABASE_URL || '').replace(/\/$/, '')
  const key = process.env.SUPABASE_ANON_KEY || process.env.VITE_SUPABASE_ANON_KEY || ''

  let rows = []
  if (supabaseUrl && key) {
    try {
      const today = new Date().toISOString().slice(0, 10)
      const orFilter = encodeURIComponent(
        `(deadline_date.gte.${today},and(deadline_date.is.null,deadline_status.eq.rolling))`,
      )
      const r = await fetch(
        `${supabaseUrl}/rest/v1/opportunities?select=id,created_at&published=eq.true&or=${orFilter}&order=created_at.desc&limit=2000`,
        { headers: { apikey: key, Authorization: `Bearer ${key}` } },
      )
      if (r.ok) rows = await r.json()
    } catch {
      rows = []
    }
  }

  const urls = [
    `<url><loc>${esc(origin)}/</loc><changefreq>weekly</changefreq><priority>1.0</priority></url>`,
    `<url><loc>${esc(origin)}/opportunities</loc><changefreq>daily</changefreq><priority>0.9</priority></url>`,
    ...rows.map((row) => {
      const lastmod = row.created_at ? String(row.created_at).slice(0, 10) : ''
      return `<url><loc>${esc(origin)}/opportunities/${esc(row.id)}</loc>${lastmod ? `<lastmod>${esc(lastmod)}</lastmod>` : ''}<changefreq>daily</changefreq><priority>0.8</priority></url>`
    }),
  ]

  res.setHeader('Content-Type', 'application/xml; charset=utf-8')
  res.setHeader('Cache-Control', 'public, s-maxage=1800, stale-while-revalidate=86400')
  res.status(200).send(
    `<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n${urls.join('\n')}\n</urlset>\n`,
  )
}
