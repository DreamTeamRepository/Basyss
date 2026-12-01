# Una persona única en toda la plataforma

Cada ser humano es una sola persona en toda la plataforma, identificada por su documento, aunque juegue en varias
organizaciones. Lo que hace en cada una tiene su propio nivel: jugador (por organización), inscripción (por equipo y
torneo) y jugadas (contra la inscripción). Así las estadísticas se pueden ver por partido, por torneo, por organización
y como perfil de carrera. Entrenadores y delegados también son personas.

Es la única excepción al ADR 0003: la persona no pertenece a ninguna organización.

## Reglas que sostienen la decisión

- **Documento y fecha de nacimiento obligatorios** para toda persona, cualquiera sea su rol: la misma persona puede
  ser jugador en un torneo y entrenador en otro. Al cargar un documento que ya existe, se vincula con esa
  persona. La identidad (nombre, nacimiento, documento, foto) es una sola y la ven todas las organizaciones donde está
  la persona; lo privado de cada organización (contacto, consentimiento) y en qué otras organizaciones está, nunca. El
  documento nunca se muestra en público.
- **Datos privados por rol**: dentro de la organización, el documento y el contacto los ven el administrador y los
  delegados; planilleros, entrenadores y árbitros ven la identidad sin esos datos.
- **Datos de identidad**: los edita la organización mientras la persona sea solo suya. Cuando aparece en una segunda
  organización o un usuario la reclama, solo los editan la persona y el administrador de la plataforma; las
  organizaciones piden correcciones.
- **Menores**: en público, nombre e inicial del apellido, sin fecha de nacimiento, foto ni perfil de carrera. Se
  inscriben con consentimiento registrado.
- **Reclamar una persona** solo por invitación de una organización donde figura.
- **Fusión** de personas duplicadas a cargo del administrador de la plataforma, con registro. Cada tabla nueva que
  apunte a una persona se suma a `merge_people` (`app/services/people.py`).

## Opciones consideradas

- **Un jugador independiente por organización, sin persona global**: es más simple y aísla mejor, pero sin perfil de
  carrera y con la misma persona repetida.
