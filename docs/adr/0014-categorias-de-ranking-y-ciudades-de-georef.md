# El ranking compara por categorías de ranking de la plataforma y ciudades de Georef

Cada organización arma sus categorías con un nombre libre ("Masters", "Libre", "Maxi +35") y edades que son solo
informativas, así que no hay forma de saber que dos categorías de ligas distintas son la misma. Para el ranking (E13.3)
la plataforma tiene un catálogo de **categorías de ranking** (rama y edad mínima: Libre, Maxi +30 a +60 masculino;
Libre, Maxi +30 a +40 femenino) que solo suma el administrador de la plataforma, y cada organización asocia cada una
de sus categorías a una del catálogo o a ninguna. Una categoría sin asociar no entra en el ranking.

La ciudad y la provincia de cada organización se guardan con los códigos del listado oficial de localidades de
Georef (INDEC y BAHRA, CC BY 4.0 con atribución), con una copia en el backend que valida los códigos y los sirve por
provincia. El ranking agrupa por código: "Villa Maria" y "Villa María" no pueden ser dos ciudades.

## Opciones consideradas

- **Sacar la categoría de ranking de la rama y la edad mínima de cada categoría**: las edades son opcionales y la
  "Masters" de la Liga Empresarial no tiene ninguna, así que caería en Libre.
- **Comparar por nombre**: "Maxi +35" y "+35" serían dos categorías.
- **Ciudad en texto libre**: obliga a normalizar a mano y se equivoca con los nombres repetidos (en una misma
  provincia hay 154 localidades con el mismo nombre que otra).
- **`react-country-state-city` u otras listas mundiales**: bajan decenas de MB o tienen licencias GPL u ODbL, y no
  traen los códigos oficiales. La API de Georef en línea no es confiable para un formulario (estuvo caída al decidirlo).

## Consecuencias

- Primera y Primera B de una misma organización caen en la misma categoría de ranking (Libre): alcanza para las ligas
  comerciales y maxi de la zona.
- Villa María y Villa Nueva son dos ciudades para Georef. Si aparece una liga de Villa Nueva, se evalúa sumar el
  departamento como nivel intermedio.
- El listado se actualiza con un script desde Georef; un código que desaparece del listado no rompe las organizaciones
  que ya lo tienen.
