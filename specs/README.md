# Modelos TLA+

Modelos del diseño de los protocolos difíciles (ADR 0011). Hoy: la carga del partido sin conexión y su sincronización
(etapas 7 a 9, ADR 0004 y 0009). Verifican el diseño, no el código: las pruebas de propiedades de la API repiten sus
acciones para que los dos no se separen.

- Cada modelo es un `Nombre.tla` con su `Nombre.cfg` al lado (constantes chicas, invariantes y propiedades).
- El workflow `TLA+` corre TLC sobre todos los `.cfg` en cada PR que toque `specs/`.
- Local: con la extensión `tlaplus.vscode-ide`, o con Java 11+ y `tla2tools.jar` v1.8.0:

  ```bash
  java -cp tla2tools.jar tlc2.TLC -workers auto -config specs/Nombre.cfg specs/Nombre.tla
  ```

- Las invariantes y propiedades son el contrato: un cambio en ellas lo revisa una persona.
