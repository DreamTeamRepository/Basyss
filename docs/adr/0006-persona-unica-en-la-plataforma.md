# Una persona única en toda la plataforma

Cada ser humano es una sola persona en toda la plataforma, identificada por su documento, aunque juegue en varias
organizaciones. Lo que hace en cada una tiene su propio nivel: jugador (por organización), inscripción (por equipo y
torneo) y jugadas (contra la inscripción). Así las estadísticas se pueden ver por partido, por torneo, por organización
y como perfil de carrera. Entrenadores y delegados también son personas.

Es la única excepción al ADR 0003: la persona no pertenece a ninguna organización.

## Reglas que sostienen la decisión

- **Documento obligatorio** para los jugadores. Al cargar un documento que ya existe, el jugador se vincula con esa
  persona sin mostrarle a la organización ningún dato que no haya cargado ella. El documento nunca se muestra en
  público.
- **Datos de identidad**: los edita la organización mientras la persona sea solo suya. Cuando aparece en una segunda
  organización o un usuario la reclama, solo los editan la persona y el administrador de la plataforma; las
  organizaciones piden correcciones.
- **Menores**: en público, nombre e inicial del apellido, sin fecha de nacimiento, foto ni perfil de carrera. Se
  inscriben con consentimiento registrado.
- **Reclamar una persona** solo por invitación de una organización donde figura.
- **Fusión** de personas duplicadas a cargo del administrador de la plataforma, con registro.

## Opciones consideradas

- **Un jugador independiente por organización, sin persona global**: es más simple y aísla mejor, pero sin perfil de
  carrera y con la misma persona repetida.
