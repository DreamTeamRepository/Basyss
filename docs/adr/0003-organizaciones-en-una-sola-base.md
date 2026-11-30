# Organizaciones en una sola base, separadas por columna

BasquetApp es multi-organización desde el inicio. Todas las organizaciones comparten una base y un schema de Postgres.
Cada tabla con datos de una organización lleva su columna de organización, y el filtro se aplica en un solo lugar del
backend (una dependencia de FastAPI que resuelve la organización y el rol del usuario a partir de su membresía), no en
cada ruta.

## Opciones consideradas

- **Un schema por organización**: aísla mejor, pero cada migración se corre N veces y las consultas entre organizaciones
  (las del administrador de la plataforma) se complican.
- **Row Level Security de Postgres**: queda como segunda barrera que se puede sumar después sin cambiar el modelo.

## Consecuencias

Si una consulta se escribe por fuera de la dependencia, puede filtrar datos de otra organización. Por eso los tests
deben cubrir el acceso cruzado entre organizaciones.

La persona es la única excepción: es global a la plataforma (ADR 0006).
