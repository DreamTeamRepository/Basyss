# La organización va en la ruta, no en el subdominio

BasquetApp se hostea, al menos al principio, en un subdominio de phyros.net. Por eso cada organización se identifica
con un slug en la ruta (`/<organización>/...`) y no con un subdominio propio, que requeriría un subdominio por
organización dentro de otro subdominio, más DNS y certificados comodín.

Los slugs son parte de URLs públicas que se comparten: una vez publicado, el slug de una organización no se cambia sin
redirigir el anterior.
