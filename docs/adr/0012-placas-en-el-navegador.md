# Las placas se arman en el navegador

Las placas (resultado, línea del jugador, tabla, líderes, previa de la fecha) se dibujan con los mismos componentes de
React y las mismas fuentes y colores de la interfaz, se pasan a PNG en el navegador de quien la pide y se comparten con
Web Share (o se descargan en la computadora). No se arman en el servidor porque el droplet está compartido con Charyss
(ADR 0010) y un Chromium sin pantalla para hacerlo pesa ~400 MB; Pillow obligaría a mantener el diseño dos veces, en
React y en Python. Los celulares de hoy alcanzan para hacerlo en uno o dos segundos.

## Consecuencias

Una placa no existe hasta que alguien la abre: no hay imagen guardada para adjuntar a un aviso ("tenés una placa
nueva") ni para la vista previa de WhatsApp del perfil, que sigue usando la imagen general. Cuando haga falta (avisos,
vista previa con la placa, celulares que tarden demasiado) o Basyss tenga su propio servidor, se vuelve a decidir: está
anotado en el issue #202.
