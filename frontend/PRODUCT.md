# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Público**: jugadores, familias, entrenadores e hinchas que siguen un torneo. Entran desde el celular (un link
  compartido por WhatsApp) para ver el resultado, la tabla, la planilla del partido y los líderes. Es la primera
  superficie que tiene que lucir: es la que se comparte y la que vende la app.
- **Planillero** (mesa de control): carga el partido jugada por jugada desde la cancha, también sin conexión. Puede
  hacerlo con tablet en la mesa, con el celular en la mano o con una notebook; tiene que andar bien en los tres.
- **Administrador de la organización**: arma temporadas, torneos, categorías, fases, equipos, personas e invitaciones.
  Trabaja sobre todo en la compu.
- **Administrador de la plataforma**: gestiona organizaciones y planes.

## Product Purpose

Seguimiento y estadísticas de torneos de básquet amateur y formativo, multi-organización. Cada organización (liga,
asociación, club) es dueña de sus datos; la mesa de control carga los partidos y el público consulta resultados,
planillas, tablas y líderes, en vivo cuando el partido se carga jugada por jugada. Éxito: que la organización deje la
planilla de papel y que el público siga sus partidos como sigue la NBA o la EuroLeague.

## Positioning

Datos de nivel profesional (planilla FIBA, jugada a jugada, valoración, líderes) para torneos que hoy no tienen nada de
eso, con carga sin conexión desde la cancha. Referencia local: basquetone.com.ar (ver
`docs/research/2026-11-referencias.md`), que no tiene página de jugador ni categorías ni temporadas navegables.

## Operating Context

- Público: celular, luz de día o de gimnasio, apurado, entre partidos. Llega por un link compartido.
- Planillero: estadio o club, durante el partido real, con tiempo de reacción de segundos; conexión intermitente.
- Administración: escritorio, tareas de carga y configuración antes de cada fecha.

## Capabilities and Constraints

- Vocabulario del dominio en `../GLOSSARY.md`; la interfaz usa esos términos, en español rioplatense.
- Reglas de juego y de clasificación FIBA salvo que el reglamento del torneo diga otra cosa (ADR 0008).
- Rutas bajo `/orgs/{org_slug}`; funciones según el plan de la organización.
- Las fotos de menores no se muestran en público.
- Responsive obligatorio: celular, tablet y escritorio.
- Construido hasta ahora: organizaciones, invitaciones y miembros (etapa 1); personas en curso (etapa 2). Torneos,
  fixture, tabla, planilla, líderes y la mesa en vivo están en el plan (`../docs/plan-de-implementacion.md`).

## Brand Commitments

Ninguno fijo: nombre y logo son provisorios y la identidad se define con el rediseño. Referencias que eligió el
usuario: Sofascore para lo público, EuroLeague para la identidad, Linear para la administración y la mesa del
planillero (patrones, no marcas: no se copian logos ni identidad de nadie).

## Evidence on Hand

Sin organizaciones reales cargadas, sin testimonios ni métricas. Los datos de ejemplo se marcan como tales; no se
inventan clientes, cifras ni logos de ligas reales.

## Product Principles

1. El dato primero: el resultado y el número que el visitante vino a buscar se leen antes que cualquier adorno.
2. Profesional para el amateur: un torneo de barrio se ve con la seriedad de una liga profesional.
3. Funciona en la cancha: rápido, legible con mala luz y mala conexión, a un toque.
4. La organización es dueña: su torneo, sus equipos y sus datos, nunca los de otra.

## Accessibility & Inclusion

Contraste legible a pleno sol y en gimnasio; objetivos táctiles de al menos 44 px en la mesa del planillero; público
de todas las edades (familias, abuelos). WCAG 2.2 AA como piso.
