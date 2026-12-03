---
name: Basyss
description: Estadísticas de torneos de básquet con la seriedad de una liga profesional.
colors:
  background: "oklch(0.968 0.006 262)"
  foreground: "oklch(0.2 0.03 265)"
  card: "oklch(1 0 0)"
  muted: "oklch(0.945 0.008 262)"
  muted-foreground: "oklch(0.49 0.022 262)"
  border: "oklch(0.9 0.01 262)"
  input: "oklch(0.87 0.012 262)"
  primary: "oklch(0.575 0.185 41)"
  primary-foreground: "oklch(0.99 0.004 60)"
  ink: "oklch(0.205 0.045 266)"
  ink-foreground: "oklch(0.975 0.005 262)"
  ink-muted: "oklch(0.74 0.03 262)"
  flare: "oklch(0.72 0.18 50)"
  live: "oklch(0.585 0.225 22)"
  win: "oklch(0.56 0.14 152)"
  loss: "oklch(0.56 0.2 27)"
  warning: "oklch(0.72 0.15 75)"
  zone-1: "oklch(0.55 0.15 152)"
  zone-2: "oklch(0.55 0.13 250)"
  zone-3: "oklch(0.68 0.14 75)"
  sidebar: "oklch(0.955 0.007 262)"
typography:
  display:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(2rem, 5vw, 5.25rem)"
    fontWeight: 800
    lineHeight: 0.95
    letterSpacing: "0.005em"
    fontVariation: "'wdth' 68"
  score:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "clamp(2.5rem, 9vw, 5rem)"
    fontWeight: 800
    lineHeight: 1
    fontFeature: "'tnum' 1, 'lnum' 1"
    fontVariation: "'wdth' 72"
  headline:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1.5rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
    lineHeight: 1.35
  body:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Archivo Variable, ui-sans-serif, system-ui, sans-serif"
    fontSize: "0.6875rem"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "0.06em"
rounded:
  sm: "4px"
  md: "6px"
  lg: "8px"
  xl: "12px"
spacing:
  "1": "4px"
  "2": "8px"
  "3": "12px"
  "4": "16px"
  "6": "24px"
  "8": "32px"
  "12": "48px"
  "16": "64px"
components:
  button-primary:
    backgroundColor: "{colors.primary}"
    textColor: "{colors.primary-foreground}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 16px"
  button-secondary:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    height: "36px"
    padding: "0 14px"
  button-console:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.lg}"
    height: "56px"
  input:
    backgroundColor: "{colors.card}"
    textColor: "{colors.foreground}"
    rounded: "{rounded.md}"
    height: "36px"
  chip-live:
    backgroundColor: "{colors.live}"
    textColor: "{colors.ink-foreground}"
    rounded: "{rounded.sm}"
    padding: "2px 6px"
  card:
    backgroundColor: "{colors.card}"
    rounded: "{rounded.xl}"
    padding: "16px"
  header-public:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ink-foreground}"
    height: "56px"
---

# Design System: Basyss

## Overview

**Creative North Star: "La noche de la final"**

Una liga europea vista desde el banco: banda de tinta casi negra, naranja de pelota, números condensados enormes, y
abajo, los datos ordenados con la paciencia de una planilla oficial. Tres referencias fijadas por el usuario, cada una
con su territorio:

- **EuroLeague → la identidad.** Tinta, naranja y la voz condensada en mayúsculas. Vive en la banda del encabezado
  público, en el marcador, en los títulos de torneo y en la pantalla de ingreso. Es lo que hace que un torneo de barrio
  se vea caro.
- **Sofascore → todo lo que ve el público.** Fondo gris azulado con paneles blancos, filas compactas de partidos,
  tablas densas y legibles, pestañas con desplazamiento en el celular, color solo donde hay un dato (en vivo, ganó,
  perdió, zona de la tabla).
- **Linear → administración y mesa del planillero.** Riel lateral gris, contenido limpio, densidad alta, tipografía
  chica y precisa, cero adorno. La marca aparece en los detalles: el foco naranja, los números tabulares, el logo.

Se toman patrones, no marcas: nada de logos, nombres ni piezas de identidad de esas empresas.

**Key Characteristics:**
- Una sola familia tipográfica (Archivo) con dos voces: condensada y pesada para la marca y los números; ancho
  normal para la interfaz.
- Tinta + naranja como identidad; neutros grises azulados tintados de la tinta, nunca grises puros.
- Plano por defecto: profundidad por capas de tono y bordes de 1 px; sombras solo en lo que flota.
- Números siempre tabulares; el número que el visitante vino a buscar es lo más grande de la pantalla.
- Modo claro por defecto (celular a pleno día, gimnasio, oficina); modo oscuro completo y equivalente.

## Colors

Tinta y naranja de marca sobre neutros fríos; los colores de estado aparecen solo cuando cargan un dato.

### Primary
- **Naranja cuero** (`primary`): la acción principal (Invitar, Guardar, Ingresar), el foco, la pestaña activa. En
  claro es oscuro a propósito para llevar texto blanco con contraste AA; en oscuro pasa a vivo con texto de tinta.
- **Naranja vivo** (`flare`): la palabra destacada sobre tinta, trazos, selección de texto. Nunca de fondo bajo texto
  blanco.

### Secondary
- **Tinta de final** (`ink`): la banda de identidad. Encabezado público, cabecera del partido con el marcador, panel de
  la pantalla de ingreso. Texto encima: `ink-foreground`; secundario: `ink-muted`; líneas: `ink-line`.

### Tertiary (estados con significado)
- **En vivo** (`live`): solo partidos en juego, siempre con el rótulo "EN VIVO" y el punto que late. Nunca solo color.
- **Ganó / Perdió** (`win` / `loss`): resultados (últimos 5, marcador del ganador), diferencias positivas y negativas.
- **Atención** (`warning`): pendientes, vencimientos, datos incompletos.
- **Zonas** (`zone-1..3`): a qué cuadro clasifica cada puesto de la tabla (por ejemplo Copa de Oro, Copa de Plata,
  Play-in), según lo que diga el torneo.
- **Destructivo** (`destructive`): borrar, anular, errores.

### Neutral
- **Gris cancha** (`background`): fondo general de lo público y de la administración.
- **Panel** (`card`): tablas, listas y formularios.
- **Tiza** (`muted`, `muted-foreground`): fondos secundarios y texto de apoyo (5:1 sobre blanco).
- **Línea** (`border`, `input`): separadores de 1 px y bordes de campos.
- **Riel** (`sidebar`): el lateral de la administración, un tono más oscuro que el fondo.

### Named Rules
**La regla de la tinta.** La tinta es una banda, no un fondo de página: encabezado público, cabecera del partido,
panel de ingreso. Si una pantalla operativa se llena de tinta, se perdió la regla. La única excepción es la portada
(`/`): su primera pantalla entera va en tinta, con el marcador gigante, y el resto de la página vuelve a lo claro.

**La regla del dato con color.** Rojo, verde, ámbar y las zonas solo aparecen pegados a un dato que significan. Un
badge naranja para "Pendiente" es un error: pendiente es `warning` tintado.

**La regla del texto blanco.** Texto blanco solo sobre `primary`, `ink`, `live` o `destructive`. Nunca sobre `flare`
ni `warning`.

## Typography

**Display Font:** Archivo Variable, ancho 68–72 % (con ui-sans-serif)
**Body Font:** Archivo Variable, ancho 100 % (con system-ui)

**Character:** La misma letra en dos registros: condensada, negra y en mayúsculas cuando habla la marca o el marcador,
como en una camiseta o un tablero de estadio; normal, tranquila y chica cuando hay que trabajar.

### Hierarchy
- **Display** (800, `clamp(2rem, 5vw, 5.25rem)`, 0.95, mayúsculas, utilidad `type-display`): títulos públicos (nombre
  del torneo, del equipo), la frase de la pantalla de ingreso, el nombre corto de los equipos en el marcador.
- **Score** (800, tabular, utilidad `type-score`): el resultado de un partido, los puntos en la tabla, el líder de
  cada estadística. Tamaño según el lugar: 40–80 px en la cabecera del partido, 16–20 px en las filas.
- **Headline** (700, 24 px, −0.01em): título de página en la administración ("Miembros", "Torneos"), en ancho normal y
  sin mayúsculas: Linear, no póster.
- **Title** (600, 16 px): títulos de sección y de tarjeta.
- **Body** (400, 14 px, 1.5): texto de interfaz. 16 px en campos del celular (evita el zoom de iOS). Medida máxima
  70ch en texto corrido.
- **Label** (600, 11 px, 0.06em, mayúsculas, utilidad `type-label`): encabezados de columna, estados, rótulos de
  cuarto (1C, 2C…).

### Named Rules
**La regla de las dos voces.** Condensada solo para marca y números. Formularios, menús, tablas de la administración y
mensajes van en ancho normal. Nunca condensada en minúsculas para párrafos.

**La regla tabular.** Todo número que se compara con otro (marcador, tabla, planilla, líderes, fechas en columnas) va
con `tabular` o `type-score`. Las tablas ya lo traen por defecto.

## Layout

Base de 4 px. Escala: 4 · 8 · 12 · 16 · 24 · 32 · 48 · 64. Más aire arriba de un título que abajo. Puntos de corte
de Tailwind: `sm` 640, `md` 768, `lg` 1024, `xl` 1280.

### Público (Sofascore)
- **Encabezado**: banda de tinta de 56 px, fija, con el escudo y nombre de la organización a la izquierda y el
  selector de torneo y categoría. Debajo, pestañas del torneo (Partidos, Tabla, Líderes, Equipos) con subrayado
  naranja de 2 px, fijas al hacer scroll y con desplazamiento horizontal en el celular.
- **Escritorio (≥ 1024)**: contenedor de 1200 px en tres columnas: riel izquierdo de 240 px (torneos y categorías),
  centro fluido (el contenido de la pestaña) y riel derecho de 320 px (en vivo, próximos, líderes destacados).
- **Tablet (768–1023)**: dos columnas, el riel izquierdo pasa al selector del encabezado.
- **Celular (< 768)**: una columna, paneles a lo ancho con 12 px de margen, filas de 56 px. Las tablas largas se
  desplazan en horizontal con la primera columna (equipo o jugador) fija.

### Portada (`/`)
- Para quien organiza una liga; la única acción es escribir por WhatsApp con el mensaje ya escrito (`whatsapp()` en
  `components/Landing/demo.ts`). Con la sesión iniciada, `/` lleva directo a `/inicio`.
- Primera pantalla en tinta: el titular, un partido de ejemplo que se juega solo con el marcador como lo más grande de
  la pantalla, la acción, el botón para pausarlo y las últimas jugadas.
- Después, sobre el gris cancha y separadas por 8 px: la demo con controles del nivel de detalle, cómo funciona
  (acordeón de cinco pasos), lo que trae (seis celdas con recortes de la app), planes, preguntas, la fila de la acción y
  el pie con el nombre construido en bloques.
- Los recortes (`components/Landing/Fragmentos.tsx`) copian las pantallas reales con datos ficticios ("Liga del
  Centro") y llevan `data-ui`. Nunca clientes, cifras ni testimonios inventados.
- Fotos en `public/assets/landing/` (WebP de 1200 px, Wikimedia Commons), con su crédito en el pie. Nada de fotos de
  menores.

### Administración (Linear)
- Riel lateral de 240 px, colapsable a íconos; en el celular se abre como hoja.
- Encabezado de 48 px con el disparador del riel y la ruta (Organización › Sección).
- Contenido sobre panel blanco: formularios hasta 720 px, tablas a lo ancho. Sin pie de página.
- En el celular las tablas pasan a listas de filas apiladas (dato principal arriba, secundarios en una línea muted).

### Mesa del planillero
- Pantalla completa, sin riel ni encabezado de la administración. Arriba, la tira del marcador fija.
- **Tablet y notebook**: tres columnas, local | acciones | visitante. Con teclado, atajos para cada acción.
- **Celular vertical**: un equipo por vez con pestañas, grilla de acciones de 2–3 columnas.
- Objetivos táctiles de 56 px como mínimo (44 px es el piso absoluto de toda la app).

## Elevation & Depth

Plano por defecto. La profundidad sale de capas de tono (gris cancha → panel blanco → tiza) y de bordes de 1 px. Las
sombras solo aparecen en lo que flota encima del contenido.

### Shadow Vocabulary
- **Flotante** (`box-shadow: 0 1px 2px oklch(0.2 0.04 265 / 0.06), 0 8px 24px -6px oklch(0.2 0.04 265 / 0.16)`):
  menús desplegables, popovers, diálogos, hojas.
- **Toque** (`box-shadow: 0 1px 2px oklch(0.2 0.04 265 / 0.08)`): botones secundarios y de la mesa, para que se lean
  como tocables sobre panel blanco.

### Named Rules
**La regla de lo plano.** Paneles, tarjetas y tablas no llevan sombra en reposo. Si algo necesita destacarse, se le
cambia el tono o el borde, no se lo levanta.

## Shapes

Esquinas suaves y chicas: 6 px en botones y campos, 8 px en paneles de la administración, 12 px en tarjetas públicas.
Los escudos van en círculo o en su forma original; los puestos de la tabla, en un cuadrado de 4 px de radio con el
color de su zona. Las líneas de la cancha (trazo fino, `ink-line`) son el único ornamento permitido, y solo sobre tinta.

## Components

### Buttons
- **Forma:** 6 px de radio, 36 px de alto (32 en barras densas, 44 en el celular para acciones principales, 56 en la
  mesa).
- **Primario:** `primary` con texto `primary-foreground`, 600. Uno por vista.
- **Secundario:** panel blanco, borde `input`, sombra de toque.
- **Fantasma:** sin fondo; hover con `accent`. Para acciones de fila (Anular, Editar).
- **Hover / Focus:** transición de 150 ms con `ease-out-quart`; foco con anillo `ring` (naranja) de 3 px al 50 %.

### Chips
- **Estado de partido:** Programado (tiza), EN VIVO (`live`, texto blanco, punto que late), Finalizado (tiza, texto
  fuerte), Cerrado (sin fondo, muted).
- **Estado de invitación y similares:** fondos tintados al 12 % del color de estado con texto del mismo tono; nunca
  sólidos naranja.
- **Rol:** tiza con texto `foreground`.

### Cards / Containers
- **Público:** panel blanco, 12 px de radio, sin sombra, título de sección dentro del panel (16 px, 600) con acción a la
  derecha ("Ver todos").
- **Administración:** sin tarjetas alrededor de las tablas: la tabla es el panel (borde de 1 px, 8 px de radio).
- Nunca tarjetas dentro de tarjetas.

### Inputs / Fields
- **Estilo:** panel blanco, borde `input`, 6 px de radio, 36 px de alto (44 px y 16 px de letra en el celular).
- **Focus:** borde `ring` + anillo al 50 %.
- **Error:** borde y mensaje `destructive`; el mensaje dice qué pasó y cómo arreglarlo.

### Navigation
- **Público:** banda de tinta + pestañas con subrayado naranja; en el celular, pestañas con scroll horizontal.
- **Administración:** riel con secciones, ítem activo con fondo `sidebar-accent` y texto 600; íconos de 16 px de
  lucide con trazo uniforme.

### Fila de partido (firma pública)
Patrón Sofascore: a la izquierda la hora o el estado (48 px), al centro los dos equipos apilados con escudo de 20 px,
a la derecha el resultado en `type-score` 18 px, con el ganador en `foreground` y el perdedor en `muted-foreground`.
En vivo: el estado pasa al chip EN VIVO y el resultado a `live`.

### Tira del marcador (firma de marca)
Sobre tinta: nombre corto de cada equipo en `type-display`, resultado en `type-score` de 40–80 px y debajo la tira de
cuartos (1C · 2C · 3C · 4C · Supl.) en `type-label`. Es la misma pieza en la cabecera pública del partido, en la mesa
del planillero y en la vista de TV.

### Tabla de posiciones
Columnas PJ · PG · PP · PF · PC · Dif · Pts · Últimos 5. Puesto en un cuadrado con el color de su zona, equipo fijo a la
izquierda, Pts en 600, Dif con `win`/`loss`, últimos 5 como cuadraditos G/P. Leyenda de zonas debajo de la tabla.

## Do's and Don'ts

### Do:
- **Do** usar solo tokens (`bg-ink`, `text-flare`, `text-live`, `bg-zone-1`…): ningún color de Tailwind suelto
  (`zinc-900`, `orange-500`).
- **Do** usar `type-display` para la voz de marca, `type-score` para números de marcador y `tabular` para cualquier
  número en columna.
- **Do** probar cada pantalla a 390, 768 y 1440 px, en claro y en oscuro.
- **Do** acompañar todo color de estado con texto o ícono (EN VIVO, G/P, Pendiente).
- **Do** marcar como "de ejemplo" cualquier dato de demostración.

### Don't:
- **Don't** copiar logos, nombres ni piezas de identidad de EuroLeague, Sofascore o Linear: se copian patrones.
- **Don't** poner texto blanco sobre `flare` o `warning`, ni usar `primary` sólido para estados.
- **Don't** usar la voz condensada en formularios, menús o párrafos.
- **Don't** poner sombras en paneles en reposo, ni barras de color en un costado de una tarjeta redondeada.
- **Don't** mostrar fotos de menores en lo público.
- **Don't** agregar rótulos chiquitos arriba de los títulos ni números de sección decorativos.
