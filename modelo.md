# Modelo intermedio de una norma (`norma-bcn/1`)

Todas las entradas (XML de BCN, PDF de Ley Chile) se convierten a este JSON,
y todas las salidas (PDF, HTML, .txt para RAG, módulos JS) se generan desde él.
Así, agregar una entrada o una salida nueva no obliga a tocar las demás.

Reglas generales:

- Texto siempre en UTF-8, sin entidades (`ó`, no `&#243;`).
- Cada párrafo es **un inciso o un literal completo**, ya unido en una sola línea
  (sin los cortes a 60 caracteres del original).
- Fechas en formato `AAAA-MM-DD`.
- Un campo que la fuente no trae se deja como `null` o lista vacía, nunca se inventa.

## Nivel superior

```json
{
  "modelo": "norma-bcn/1",
  "norma": { ... },
  "encabezado": ["párrafo", "..."],
  "notas": [ { ...Nota }, ... ],
  "partes": [ { ...Parte }, ... ],
  "promulgacion": ["párrafo", "..."],
  "fuente": { ... }
}
```

`notas` son las «NOTA n.-» que van en el encabezado, antes de la primera división o artículo
(solo desde el PDF; desde el XML queda vacía).

### `norma`

| Campo | Tipo | Ejemplo | De dónde sale (XML) |
| --- | --- | --- | --- |
| `id_norma` | texto | `"29438"` | atributo `normaId` de `<Norma>` |
| `tipo` | texto | `"Ley"` | `Identificador/TiposNumeros/TipoNumero/Tipo` |
| `numero` | texto | `"18010"` | `.../TipoNumero/Numero` |
| `titulo` | texto | `"ESTABLECE NORMAS PARA LAS OPERACIONES..."` | `Metadatos/TituloNorma` |
| `organismos` | lista de texto | `["MINISTERIO DE HACIENDA"]` | `Identificador/Organismos/Organismo` |
| `materias` | lista de texto | `["OPERACIONES DE CREDITO"]` | `Metadatos/Materias/Materia` |
| `fecha_publicacion` | fecha | `"1981-06-27"` | atributo de `Identificador` |
| `fecha_promulgacion` | fecha | `"1981-06-23"` | atributo de `Identificador` |
| `fecha_version` | fecha | `"2024-05-30"` | atributo `fechaVersion` de `<Norma>`; si BCN trae la fecha de relleno `2222-02-02`, la más nueva de las partes |
| `derogada` | sí/no | `false` | atributo `derogado` de `<Norma>` |
| `url` | texto | `"https://www.bcn.cl/leychile/navegar?idNorma=29438"` | se construye con `id_norma` |

### `fuente`

Dice de dónde salió este JSON, para poder citarlo y reproducirlo.

| Campo | Ejemplo |
| --- | --- |
| `tipo` | `"xml"`, `"pdf"` o `"xml+pdf"` (estructura y texto del XML, notas y anotaciones del PDF; el texto de un artículo se toma del PDF cuando el del XML trae ruido del margen, ver abajo) |
| `archivo` | `"datos/xml/29438.xml"` |
| `archivo_pdf` | `"datos/pdf/29438.pdf"` (solo en `"xml+pdf"`: el PDF del que salieron notas y anotaciones) |
| `ultima_modificacion` | `"2024-05-30"` (solo desde el PDF: la fecha de «Ultima Modificación» de su ficha, que es la que el XML llama `fechaVersion`; «Última Versión De» puede ser posterior, cuando un cambio entra en vigencia más adelante) |
| `verificacion` | solo en `"xml+pdf"`: el veredicto de comparar el XML con el PDF, ver abajo |
| `obtenido` | `"2026-12-10"` (día de la descarga) |
| `aviso` | `"Texto no oficial. Versión oficial y firmada en www.leychile.cl"` |

## `Parte` (recursiva)

Una parte es cualquier división de la norma: Libro, Título, Capítulo, Párrafo,
Artículo, Artículo transitorio, etc. Las divisiones contienen otras partes en `partes`;
los artículos normalmente solo tienen `parrafos`.

| Campo | Tipo | Ejemplo | Notas |
| --- | --- | --- | --- |
| `tipo` | texto | `"articulo"` | normalizado: `libro`, `titulo`, `capitulo`, `parrafo`, `seccion`, `articulo`, `otro` |
| `tipo_bcn` | texto | `"Artículo Transitorio"` | el valor original de `tipoParte`, tal cual. Si BCN marca como artículo un grupo con texto «ARTICULOS TRANSITORIOS» y artículos adentro, `tipo` queda `otro` (es una división). «Disposición Transitoria» (Constitución) se lee como artículo |
| `id_parte` | texto | `"8101657"` | permite enlazar a `navegar?idNorma=…&idParte=…` |
| `nombre` | texto | `"6 bis"` | número o nombre de la parte (`NombreParte`) |
| `rotulo` | texto | `"Artículo 6° bis"` | como se muestra en el índice y en el PDF |
| `titulo` | texto o null | `"De las Operaciones de Crédito de Dinero"` | solo divisiones |
| `transitorio` | sí/no | `false` | |
| `derogado` | sí/no | `false` | |
| `fecha_version` | fecha | `"2013-12-13"` | última modificación de esa parte |
| `parrafos` | lista de texto | `["En las operaciones...", "..."]` | incisos ya unidos, sin el rótulo inicial |
| `notas` | lista de Nota | | notas "NOTA n.-" de BCN (solo desde el PDF: el XML no las trae) |
| `modificaciones` | lista de Modificación | | anotaciones al margen (solo desde el PDF: el XML no las trae) |
| `partes` | lista de Parte | | divisiones o artículos hijos |
| `imagenes` | lista de Imagen | | **opcional**: solo aparece si la parte trae imágenes (tablas que BCN publica como imagen) |

### `Imagen`

```json
{ "archivo": "datos/img/1984/Art56CP.jpeg", "nombre": "Art56CP.jpeg",
  "tipo": "image/jpeg", "despues_del_parrafo": 2 }
```

Algunas tablas vienen como imagen, no como texto: la «TABLA DEMOSTRATIVA» del art. 56 del Código
Penal o las fórmulas del art. 104 del DL 824. En el XML vienen dentro de `<Texto>` como
`<aem:ArchivoBinario>` (JPEG en base64); en el PDF, como imagen JPEG. Se guardan tal cual en
`datos/img/<id>/` (no se sube al repo). `despues_del_parrafo` dice cuántos `parrafos` van antes
de la imagen (0 = antes del primero). `json_a_pdf.py` la incrusta en el HTML en ese lugar. El texto
que viene después de una imagen en el XML también se lee (antes se perdía).

### `Nota`

```json
{ "rotulo": "NOTA 2.-", "parrafos": ["La modificación introducida por la ley N° 18.840..."] }
```

### `Modificación`

```json
{ "texto": "Ley 20715 Art. 1 Nº 1 a) D.O. 13.12.2013",
  "norma": "Ley 20715", "detalle": "Art. 1 Nº 1 a)", "diario_oficial": "2013-12-13" }
```

`texto` siempre va; los otros tres campos se llenan solo si se pudieron separar con seguridad
(`norma` y `detalle` solo cuando la anotación tiene línea de norma, de detalle y de «D.O.»;
`diario_oficial` cuando hay una fecha «D.O. dd.mm.aaaa»).

### Desde el PDF (`bcn_pdf.py`)

- La `Nota` empieza en un párrafo que comienza con `NOTA` en mayúsculas («NOTA 1.-», «NOTA: 2.-»)
  y sigue hasta el próximo artículo, división o nota. Va en el artículo (o división) anterior,
  o en `notas` del nivel superior si está en el encabezado. `rotulo` se guarda tal como viene.
- Cada anotación del margen va en la parte que está a la altura de su primera línea en la columna
  principal (Ley Chile la pone junto a la última línea del inciso que cambió). Una anotación
  termina en «D.O. dd.mm.aaaa» o donde empieza otra norma («LEY 18840 / ART SEGUNDO / VII, a)»
  no trae D.O.); si se corta por falta de espacio o de página, sigue en la próxima línea del margen.
  Los llamados «NOTA 1.-» / «VER NOTA 2.-» del margen solo marcan dónde aplica una nota:
  no son modificaciones.
- La ficha del PDF no trae el idNorma: se indica al llamar a `bcn_pdf.py`.
- Desde el PDF no hay `id_parte`, `fecha_version` por parte ni `materias`: quedan `null` o vacíos.
  `tipo_bcn` es la palabra con que empieza la división en el PDF («TITULO», «Párrafo»).
  Un subtítulo sin número dentro de un Capítulo («Ministros de Estado») queda `tipo` `otro`
  con `tipo_bcn` «Subtítulo». Si es una línea en mayúsculas con su nombre debajo
  («PRIMERA CATEGORIA» / «De las rentas del capital…»), agrupa los Párrafos que siguen. Las disposiciones transitorias de la Constitución («PRIMERA.-»)
  son artículos con `transitorio: true` y rótulo «PRIMERA».
- Desde el XML, si un artículo empieza con una anotación al margen suelta («L. 9.382») antes de
  «Art. 26.», esa línea pasa a `modificaciones` y el rótulo se toma de «Art. 26.».
- Ley anexa de un DFL o DL («ARTICULO 3º: Fíjase el siguiente texto refundido … de la Ley sobre
  Registro Civil», «Apruébase el siguiente texto de la Ley sobre Impuesto a la Renta»): desde el PDF, después de ese artículo va una división `otro` con `tipo_bcn`
  «Texto refundido» y `rotulo` «Ley sobre Registro Civil», que contiene toda esa ley. Desde el
  XML viene dentro del artículo como «Doble Articulado», con el mismo `rotulo`.
- Al fusionar con el JSON del XML, se empareja dentro de cada ley anexa, por rótulo («6° bis» =
  «6 bis») y por si es transitorio, en orden; se copian `notas` y `modificaciones`. Si el
  texto de un par no se parece, se avisa.
- El XML de BCN intercala en el texto las anotaciones del margen y a veces pega o corta palabras
  («L. 9.400 Eldecreto supremo…»). Por eso, en cada par se compara el texto del XML con el del PDF
  letra por letra y sin espacios. Si lo que sobra en el XML son anotaciones del margen (las del
  artículo o de sus vecinos), si el XML solo dice «Derogado. L. …», o si el XML se corta a mitad de
  frase y el PDF sigue, los `parrafos` pasan a ser los del PDF. Si el PDF trae algo más que el XML
  limpio (p. ej. un subtítulo pegado), queda el XML. Cada diferencia va a
  `datos/json/<id>.auditoria.csv` (ley; artículo; diferencia; texto usado; qué sobra en cada uno).
- Al final, `fuente.verificacion` dice si el XML y el PDF calzan:

  ```json
  "verificacion": {
    "veredicto": "coinciden",
    "resumen": "El XML y el PDF son la misma versión y dicen lo mismo",
    "version_xml": "2024-05-30",
    "ultima_modificacion_pdf": "2024-05-30",
    "articulos_xml": 43,
    "articulos_pdf": 43,
    "diferencias_resueltas": {"xml cortado": 1},
    "motivos": []
  }
  ```

  `veredicto` es `"coinciden"`, `"revisar"` (misma versión, pero hay artículos sin par o con
  texto distinto que la fusión no resolvió: «pdf distinto» u «otra») o `"distinta version"`
  (la `fecha_version` del XML no es la `ultima_modificacion` del PDF, o no calzan tipo o número).
  `diferencias_resueltas` cuenta los artículos cuyo texto se tomó del PDF, por categoría;
  `motivos` explica, en una línea cada uno, por qué el veredicto no es «coinciden».
- Las imágenes se comparan por artículo: si el XML y el PDF no traen la misma cantidad, la
  auditoría lo marca como «imagenes distintas» (el veredicto queda en «revisar»); si el XML no
  trae ninguna, se copian las del PDF.
- En las divisiones, si los `parrafos` del XML son solo el nombre más las anotaciones que el PDF
  le pone al margen («Excepciones relativas a la profesión u L. 19.335 / oficio de la mujer
  Art. 28, Nº 8»), se vacían (o quedan en «(DEROGADO)» si lo dicen); el nombre sigue en `titulo`.
- Un artículo derogado que conserva su número antiguo («(148). Derogado.») queda con
  `derogado: true` y ese texto en `parrafos`.

## Qué se considera «bueno» al convertir

1. La cantidad de artículos coincide con la fuente (el script la imprime).
2. No se pierde texto: las letras y números de la fuente, sin espacios, deben
   aparecer todos en el JSON (el script lo revisa y avisa). En el PDF se revisan por separado
   la columna principal y el margen.
3. Todo artículo tiene `rotulo` y al menos un párrafo (o está marcado `derogado`).
