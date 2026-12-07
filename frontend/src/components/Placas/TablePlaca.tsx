import type {
  SponsorPublic,
  StandingRowPublic,
  StandingsPublic,
  StandingZonePublic,
} from "@/client"
import { FitText } from "./FitText"
import { PLACA_COLORS, PLACA_FORMATS, type PlacaFormat } from "./formats"
import type { PlacaImage } from "./images"
import { PLACA_HOST, PlacaCanvas, PlacaCrest } from "./PlacaCanvas"
import SharePlacaButton from "./SharePlacaButton"

/** Los colores de las zonas (`zone-1..3` de DESIGN.md). Van de borde y en la leyenda,
 * nunca de fondo bajo texto blanco (la regla del texto blanco). De la cuarta zona en
 * adelante, que casi no pasa, un blanco suave: la leyenda dice cuál es cada una. */
const ZONE_COLORS = [
  "oklch(0.55 0.15 152)",
  "oklch(0.55 0.13 250)",
  "oklch(0.68 0.14 75)",
]
const zoneColor = (index: number) =>
  ZONE_COLORS[index] ?? "rgba(255, 255, 255, 0.6)"

/** "1°", "1° y 2°", "1° a 4°" o "1°, 3° y 5°". */
export const zonePositions = (positions: number[]) => {
  const all = positions.map((p) => `${p}°`)
  const consecutive = positions.every(
    (p, i) => i === 0 || p === positions[i - 1] + 1,
  )
  if (all.length === 1) return all[0]
  if (consecutive && all.length > 2) return `${all[0]} a ${all[all.length - 1]}`
  return `${all.slice(0, -1).join(", ")} y ${all[all.length - 1]}`
}

/** "Fase regular", o "Fase final · Zona A" si el cuadro no se llama como su fase. */
export const groupTitle = (stageName: string, groupName: string) =>
  stageName === groupName ? groupName : `${stageName} · ${groupName}`

/** "Después de la Fecha 5": solo si la fecha está completa (lo dice la API). */
const afterRound = (standings: StandingsPublic) =>
  standings.last_round ? `Después de la ${standings.last_round}` : null

/** Lo que mide cada fila según el formato y la cantidad de equipos: hasta 12 entran en
 * los dos formatos sin cortar nombres. Con más, las filas se achican para que entre la
 * tabla entera (una tabla con equipos de menos engaña), con un mínimo que se sigue
 * leyendo en el celular; si ni así entra, `PlacaCanvas` achica todo el contenido. */
const rowHeight = (format: PlacaFormat, count: number, zoneLines: number) => {
  const post = format === "post"
  // El encabezado (torneo, cuadro, fecha), los títulos de las columnas y la leyenda.
  const header = post ? 196 : 230
  const legend = zoneLines > 0 ? 28 + zoneLines * 46 : 0
  const available =
    PLACA_FORMATS[format].content.height - header - 56 - legend - 24
  const max = post ? 84 : 100
  return Math.max(34, Math.min(max, Math.floor(available / Math.max(count, 1))))
}

const STATS: Array<[keyof StandingRowPublic, string]> = [
  ["played", "PJ"],
  ["won", "PG"],
  ["lost", "PP"],
]

interface TablePlacaProps {
  format: PlacaFormat
  tournamentName: string
  stageName: string
  groupName: string
  standings: StandingsPublic
  sponsor: SponsorPublic | null | undefined
  image: PlacaImage
}

/** La placa de la tabla de posiciones (E11.7): la tabla es la protagonista. Arriba el
 * torneo, el cuadro y "después de la Fecha N"; cada fila con el puesto, el escudo (o la
 * sigla sobre su color), el nombre (o la sigla si no entra), PJ, PG, PP y los puntos;
 * las zonas de clasificación con un borde de color y su leyenda; la banda del sponsor y
 * el pie. */
export function TablePlaca({
  format,
  tournamentName,
  stageName,
  groupName,
  standings,
  sponsor,
  image,
}: TablePlacaProps) {
  const post = format === "post"
  const rows = standings.rows
  const zones = standings.zones ?? []
  const zoneOf = new Map<number, number>()
  zones.forEach((zone, index) => {
    for (const p of zone.positions) zoneOf.set(p, index)
  })
  // La leyenda va de a dos zonas por línea.
  const zoneLines = Math.ceil(zones.length / 2)
  const row = rowHeight(format, rows.length, zoneLines)
  // Con pocos equipos las filas crecen, pero la letra tiene un tope: lo que sobra va
  // al ancho del nombre.
  const text = Math.min(42, Math.round(row * 0.5))
  const crest = Math.min(80, Math.round(row * 0.74))
  const stat = Math.round(text * 1.5)
  // Con pocos equipos la fila tiene lugar para el nombre en dos líneas.
  const name = Math.round(text * 1.04)
  const nameLines = row >= name * 0.95 * 2 + 8 ? 2 : 1
  const columns = `${Math.round(text * 1.3)}px ${crest}px minmax(0, 1fr) repeat(3, ${stat}px) ${Math.round(text * 1.8)}px`
  const chip = afterRound(standings)
  const label = {
    fontSize: Math.max(20, Math.round(text * 0.62)),
    fontWeight: 700,
    letterSpacing: "0.14em",
    textTransform: "uppercase" as const,
    color: PLACA_COLORS.soft,
  }
  const number = {
    fontVariantNumeric: "tabular-nums lining-nums",
    textAlign: "right" as const,
  }

  return (
    <PlacaCanvas
      format={format}
      background={`linear-gradient(180deg, ${PLACA_COLORS.ink} 0%, ${PLACA_COLORS.inkDeep} 100%)`}
      sponsor={
        sponsor ? { name: sponsor.name, logo: image(sponsor.logo_url) } : null
      }
      link={`Mirá la tabla en ${PLACA_HOST}`}
    >
      <div style={{ display: "flex", flexDirection: "column" }}>
        <div style={{ textAlign: "center" }}>
          <FitText
            text={tournamentName}
            size={post ? 36 : 40}
            minSize={28}
            lines={2}
            lineHeight={1.05}
            style={{
              fontStretch: "72%",
              fontWeight: 800,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
            }}
          />
          <div style={{ marginTop: 10 }}>
            <FitText
              text={`Tabla de posiciones · ${groupTitle(stageName, groupName)}`}
              size={28}
              minSize={22}
              lineHeight={1.2}
              style={{
                fontWeight: 600,
                letterSpacing: "0.08em",
                textTransform: "uppercase",
                color: PLACA_COLORS.soft,
              }}
            />
          </div>
          {chip && (
            <div
              style={{
                display: "inline-block",
                marginTop: post ? 18 : 24,
                background: PLACA_COLORS.white,
                color: PLACA_COLORS.ink,
                fontWeight: 800,
                fontSize: post ? 28 : 32,
                letterSpacing: "0.14em",
                textTransform: "uppercase",
                lineHeight: 1,
                padding: "12px 26px",
                borderRadius: 10,
              }}
            >
              {chip}
            </div>
          )}
        </div>

        <div style={{ marginTop: post ? 28 : 40 }}>
          <div
            style={{
              display: "grid",
              gridTemplateColumns: columns,
              columnGap: 16,
              alignItems: "end",
              height: 44,
              paddingBottom: 10,
              borderBottom: `3px solid ${PLACA_COLORS.line}`,
              ...label,
            }}
          >
            <span style={{ textAlign: "right" }}>#</span>
            <span />
            <span>Equipo</span>
            {STATS.map(([, short]) => (
              <span key={short} style={{ textAlign: "right" }}>
                {short}
              </span>
            ))}
            <span style={{ textAlign: "right", color: PLACA_COLORS.flare }}>
              Pts
            </span>
          </div>
          {rows.map((r, index) => {
            const zone = zoneOf.get(r.position)
            return (
              <div
                key={r.slot_id}
                data-zone={zone}
                style={{
                  display: "grid",
                  gridTemplateColumns: columns,
                  columnGap: 16,
                  alignItems: "center",
                  height: row,
                  borderLeft: `8px solid ${zone === undefined ? "transparent" : zoneColor(zone)}`,
                  paddingRight: 8,
                  marginLeft: -8,
                  background:
                    index % 2 === 0 ? "rgba(255, 255, 255, 0.05)" : undefined,
                }}
              >
                <span
                  style={{
                    ...number,
                    fontSize: text,
                    fontWeight: 800,
                    fontStretch: "68%",
                  }}
                >
                  {r.position}
                </span>
                {r.team ? (
                  <PlacaCrest
                    name={r.team.name}
                    shortName={r.team.short_name}
                    brand={r.team.brand}
                    image={image(r.team.brand?.crest_url)}
                    size={crest}
                  />
                ) : (
                  <div
                    style={{
                      width: crest,
                      height: crest,
                      borderRadius: "50%",
                      border: `3px dashed ${PLACA_COLORS.line}`,
                    }}
                  />
                )}
                <div style={{ minWidth: 0 }}>
                  <FitText
                    text={r.team?.name ?? r.label}
                    fallback={r.team?.short_name}
                    size={name}
                    // Poco margen para achicar: antes que una letra mucho más chica
                    // que la de las otras filas, la sigla.
                    minSize={Math.round(text * 0.88)}
                    lines={nameLines}
                    lineHeight={0.95}
                    style={{
                      fontStretch: "68%",
                      fontWeight: 800,
                      letterSpacing: "0.02em",
                      textTransform: "uppercase",
                      whiteSpace: nameLines > 1 ? undefined : "nowrap",
                    }}
                  />
                </div>
                {STATS.map(([key]) => (
                  <span
                    key={key}
                    style={{
                      ...number,
                      fontSize: text,
                      fontWeight: 600,
                      color: PLACA_COLORS.soft,
                    }}
                  >
                    {r[key] as number}
                  </span>
                ))}
                <span
                  style={{
                    ...number,
                    fontSize: Math.round(text * 1.12),
                    fontWeight: 900,
                    fontStretch: "68%",
                  }}
                >
                  {r.points}
                </span>
              </div>
            )
          })}
        </div>

        {zones.length > 0 && (
          <div
            style={{
              marginTop: 28,
              display: "grid",
              gridTemplateColumns: "1fr 1fr",
              columnGap: 32,
              rowGap: 14,
            }}
          >
            {zones.map((zone, index) => (
              <div
                key={zone.group_id}
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: 14,
                  minWidth: 0,
                }}
              >
                <span
                  style={{
                    width: 28,
                    height: 28,
                    flexShrink: 0,
                    borderRadius: 6,
                    background: zoneColor(index),
                  }}
                />
                <div style={{ minWidth: 0, flex: 1 }}>
                  <FitText
                    text={zoneText(zone)}
                    size={28}
                    minSize={20}
                    lineHeight={1.15}
                    style={{ fontWeight: 600, whiteSpace: "nowrap" }}
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </PlacaCanvas>
  )
}

/** "1° a 4° · Copa de Oro". */
const zoneText = (zone: StandingZonePublic) =>
  `${zonePositions(zone.positions)} · ${zone.name}`

/** El texto alternativo de la placa de la tabla: la tabla entera, en palabras. */
const tableAlt = (
  tournamentName: string,
  stageName: string,
  groupName: string,
  standings: StandingsPublic,
  format: PlacaFormat,
) =>
  [
    `Placa de la tabla en formato ${format === "story" ? "historia" : "post"}`,
    [tournamentName, groupTitle(stageName, groupName), afterRound(standings)]
      .filter(Boolean)
      .join(", "),
    standings.rows
      .map(
        (r) =>
          `${r.position}° ${r.team?.name ?? r.label}, ${r.points} puntos (${r.won} G, ${r.lost} P)`,
      )
      .join("; "),
    (standings.zones ?? []).length > 0
      ? `Zonas: ${(standings.zones ?? []).map(zoneText).join("; ")}`
      : null,
  ]
    .filter(Boolean)
    .join(". ")

interface TablePlacaButtonProps {
  tournamentName: string
  stageName: string
  groupName: string
  standings: StandingsPublic
  sponsor: SponsorPublic | null | undefined
}

/** El botón "Compartir placa de la tabla" de la tabla pública de un cuadro. */
export function TablePlacaButton({
  tournamentName,
  stageName,
  groupName,
  standings,
  sponsor,
}: TablePlacaButtonProps) {
  return (
    <SharePlacaButton
      label={`Compartir placa de la tabla de ${groupName}`}
      title="Placa de la tabla"
      fileName={["tabla", groupTitle(stageName, groupName)]}
      alt={(format) =>
        tableAlt(tournamentName, stageName, groupName, standings, format)
      }
      images={[
        ...standings.rows.map((r) => r.team?.brand?.crest_url),
        sponsor?.logo_url,
      ]}
      render={(format, image) => (
        <TablePlaca
          format={format}
          tournamentName={tournamentName}
          stageName={stageName}
          groupName={groupName}
          standings={standings}
          sponsor={sponsor}
          image={image}
        />
      )}
    />
  )
}

export default TablePlaca
