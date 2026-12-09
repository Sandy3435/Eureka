import Logo from './Logo'

interface HeaderProps {
  onOpenSidebar: () => void
}

export default function Header({ onOpenSidebar }: HeaderProps) {
  return (
    <header className="fixed inset-x-0 top-0 z-40 border-b border-line bg-surface/90 pt-safe backdrop-blur-xl md:hidden">
      <div className="mx-auto flex h-14 max-w-[1120px] items-center gap-3 px-4 md:px-8">
        <button
          type="button"
          aria-label="Open navigation menu"
          onClick={onOpenSidebar}
          className="flex h-10 w-10 items-center justify-center rounded-xl text-on-surface-variant transition-colors hover:bg-surface-container-low hover:text-on-surface"
        >
          <span className="material-symbols-outlined text-[21px]" aria-hidden="true">menu</span>
        </button>
        <Logo size="sm" />
      </div>
    </header>
  )
}
