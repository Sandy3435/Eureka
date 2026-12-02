import { useEffect, useState } from 'react'
import type { LibraryResource } from '../data/resources'

export default function ResourcePreview({
  resource,
  onClose,
}: {
  resource: LibraryResource
  onClose: () => void
}) {
  const [notice, setNotice] = useState('')
  const paid = typeof resource.price === 'number'

  useEffect(() => {
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => {
      document.body.style.overflow = previousOverflow
      window.removeEventListener('keydown', onKey)
    }
  }, [onClose])

  return (
    <div
      className="fixed inset-0 z-[60] flex items-end justify-center md:items-center md:p-6"
      role="dialog"
      aria-modal="true"
      aria-label={`${resource.title} preview`}
    >
      <button
        type="button"
        className="absolute inset-0 bg-on-surface/40 backdrop-blur-[2px]"
        onClick={onClose}
        aria-label="Close resource preview"
      />

      <div className="relative flex max-h-[92dvh] w-full max-w-3xl flex-col overflow-y-auto rounded-t-xl border border-line bg-white shadow-xl md:rounded-xl">
        <div className="flex items-start justify-between gap-4 border-b border-line p-5 md:p-6">
          <div className="min-w-0">
            <p className="text-[11px] font-semibold text-on-surface-variant">
              {resource.category} · {resource.format} · {resource.pages}
            </p>
            <h2 className="mt-1.5 text-[24px] font-bold leading-8 tracking-[-0.02em] text-on-surface text-balance">
              {resource.title}
            </h2>
            <p className="mt-1.5 max-w-[58ch] text-[13px] leading-6 text-on-surface-variant">
              {resource.blurb}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close"
            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
          >
            <span className="material-symbols-outlined text-[20px]" aria-hidden="true">close</span>
          </button>
        </div>

        <div className="grid gap-5 p-5 md:grid-cols-[minmax(0,1fr)_240px] md:p-6">
          <div className="flex flex-col gap-4">
            <div className="relative overflow-hidden border border-line bg-surface-container-low p-4">
              <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-on-surface-variant">
                Preview
              </p>
              <h3 className="mt-2 text-[18px] font-bold text-on-surface">{resource.title}</h3>
              <div className="mt-2 space-y-2 text-[12px] leading-6 text-on-surface-variant">
                {resource.preview.map((paragraph) => (
                  <p key={paragraph}>{paragraph}</p>
                ))}
              </div>
              {paid && (
                <div className="pointer-events-none absolute inset-x-0 bottom-0 flex h-28 items-end justify-center bg-gradient-to-t from-surface-container-low via-surface-container-low/90 to-transparent pb-3">
                  <span className="flex items-center gap-1.5 rounded-full bg-on-surface px-3 py-1.5 text-[11px] font-semibold text-white">
                    <span className="material-symbols-outlined text-[14px]" aria-hidden="true">lock</span>
                    Full resource locked
                  </span>
                </div>
              )}
            </div>

            <div>
              <p className="text-[11px] font-semibold text-on-surface-variant">What is inside</p>
              <ul className="mt-2 flex flex-col gap-1.5">
                {resource.includes.map((item) => (
                  <li key={item} className="flex items-start gap-2 text-[12px] leading-5 text-on-surface">
                    <span className="material-symbols-outlined mt-0.5 text-[14px] text-primary-container" aria-hidden="true">
                      check
                    </span>
                    {item}
                  </li>
                ))}
              </ul>
            </div>
          </div>

          <aside className="flex h-max flex-col gap-3 border border-line bg-surface-container-low p-4">
            <span
              className={`w-max rounded-full px-2.5 py-1 text-[10px] font-bold ${
                paid ? 'bg-primary-fixed text-primary-container' : 'bg-secondary-container text-on-secondary-container'
              }`}
            >
              {paid ? 'Paid' : 'Free'}
            </span>
            <p className="text-[22px] font-bold leading-7 text-on-surface">
              {paid ? `$${resource.price}` : 'Free'}
            </p>
            <p className="text-[11px] leading-5 text-on-surface-variant">
              {paid
                ? 'One-time purchase. The preview stays free.'
                : 'Download the full template and keep it.'}
            </p>

            {paid ? (
              <>
                <button
                  type="button"
                  onClick={() =>
                    setNotice('Checkout is not enabled in this version yet. Keep this preview for now.')
                  }
                  className="flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container text-[12px] font-semibold text-white transition-opacity hover:opacity-95"
                >
                  Pay ${resource.price} to access
                  <span className="material-symbols-outlined text-[15px]" aria-hidden="true">
                    arrow_forward
                  </span>
                </button>
                {notice && (
                  <p className="border border-line bg-white px-3 py-2 text-[11px] leading-5 text-on-surface-variant">
                    {notice}
                  </p>
                )}
              </>
            ) : (
              <a
                href={resource.file}
                download
                className="flex h-10 w-full items-center justify-center gap-1.5 rounded-md bg-primary-container text-[12px] font-semibold text-white transition-opacity hover:opacity-95"
              >
                Download file
                <span className="material-symbols-outlined text-[16px]" aria-hidden="true">
                  download
                </span>
              </a>
            )}

            <p className="text-[10px] leading-4 text-on-surface-variant">
              Updated {resource.updated}
            </p>
          </aside>
        </div>
      </div>
    </div>
  )
}
