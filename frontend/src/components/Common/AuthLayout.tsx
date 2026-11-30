import { Appearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import { Footer } from "./Footer"

interface AuthLayoutProps {
  children: React.ReactNode
}

/** Medio campo FIBA (28 × 15 m, a escala) en trazo fino: la cancha como fondo de la marca. */
function HalfCourt({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 150 140"
      fill="none"
      aria-hidden
      className={className}
      strokeWidth="0.6"
      stroke="currentColor"
    >
      {/* Líneas laterales, de fondo y central */}
      <rect x="0" y="0" width="150" height="140" />
      {/* Círculo central (r 1,80 m) */}
      <circle cx="75" cy="140" r="18" />
      {/* Zona restringida (4,90 × 5,80 m) */}
      <rect x="50.5" y="0" width="49" height="58" />
      {/* Círculo de tiro libre */}
      <circle cx="75" cy="58" r="18" />
      {/* Línea de tres (6,75 m) */}
      <path d="M9 0v29.9A67.5 67.5 0 0 0 141 29.9V0" />
      {/* Semicírculo sin carga y aro */}
      <path d="M62.5 15.75a12.5 12.5 0 0 0 25 0" />
      <circle cx="75" cy="15.75" r="2.25" />
      <path d="M66 12h18" />
    </svg>
  )
}

export function AuthLayout({ children }: AuthLayoutProps) {
  return (
    <div className="grid min-h-svh lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)]">
      <aside className="relative hidden overflow-hidden bg-ink text-ink-foreground lg:flex lg:flex-col lg:justify-between lg:p-12">
        <HalfCourt className="pointer-events-none absolute -right-24 -bottom-10 w-[130%] max-w-none text-ink-line" />
        <Logo variant="full" asLink={false} className="relative" />
        <div className="relative max-w-md">
          <p className="type-display text-[clamp(3rem,5.2vw,5.25rem)] text-balance">
            Cada partido, <span className="text-flare">jugada por jugada</span>
          </p>
          <p className="mt-6 max-w-sm text-base text-ink-muted text-pretty">
            Fixture, tabla de posiciones, planillas y líderes de tus torneos,
            cargados desde la cancha.
          </p>
        </div>
      </aside>
      <div className="flex flex-col gap-4 p-6 md:p-10">
        <div className="flex items-center justify-between lg:justify-end">
          <Logo variant="full" className="lg:hidden" />
          <Appearance />
        </div>
        <div className="flex flex-1 items-center justify-center">
          <div className="w-full max-w-sm">{children}</div>
        </div>
        <Footer />
      </div>
    </div>
  )
}
