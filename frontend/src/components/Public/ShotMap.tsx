import type { PublicShot } from "@/client"

/** El mapa de tiros (E10.6): media cancha, con cada tiro en su posición (x e y de 0 a
 * 1). Los tiros sin posición no llegan acá, así que nunca rompen el mapa. */
const ShotMap = ({ shots, label }: { shots: PublicShot[]; label: string }) => {
  if (shots.length === 0) return null
  const made = shots.filter((s) => s.made).length
  return (
    <section
      aria-label={`Mapa de tiros de ${label}`}
      className="flex flex-col gap-2"
    >
      <h2 className="text-lg font-semibold">Mapa de tiros</h2>
      <p className="text-sm text-muted-foreground">
        {made} de {shots.length} convertidos
      </p>
      <svg
        viewBox="0 0 100 94"
        role="img"
        aria-label={`${shots.length} tiros`}
        className="w-full max-w-md rounded-lg border bg-card"
      >
        {/* La cancha: la línea de fondo arriba, el aro, la llave y el triple. */}
        <g fill="none" stroke="currentColor" strokeOpacity={0.3}>
          <rect x={1} y={1} width={98} height={92} />
          <rect x={33} y={1} width={34} height={38} />
          <circle cx={50} cy={10} r={1.5} />
          <path d="M 6 1 L 6 28 A 44 44 0 0 0 94 28 L 94 1" />
        </g>
        {shots.map((s, i) => (
          <circle
            key={i}
            cx={s.x * 100}
            cy={s.y * 94}
            r={1.8}
            className={s.made ? "fill-primary" : "fill-none stroke-destructive"}
            strokeWidth={0.6}
          >
            <title>
              {s.points === 3 ? "Triple" : "Doble"}{" "}
              {s.made ? "convertido" : "errado"}
            </title>
          </circle>
        ))}
      </svg>
    </section>
  )
}

export default ShotMap
