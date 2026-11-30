# La carga del planillero funciona sin conexión

En los gimnasios la conexión suele fallar, así que la carga del partido es offline-first. La app del planillero es una
PWA que guarda las jugadas en el dispositivo y las sincroniza cuando hay red. Cada jugada lleva un ID generado en el
dispositivo, y el backend acepta reenvíos sin duplicarlas (operación idempotente). El reloj de juego también corre en
el dispositivo.

Agregar esto después obligaría a rehacer la carga y el modelo de jugadas. El costo es sincronizar y resolver conflictos,
por ejemplo si se corrige una jugada desde otro dispositivo mientras el primero estaba sin conexión.
