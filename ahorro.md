# Medición del ahorro de papel y tinta

`medir_ahorro.py` compara, norma por norma, el PDF que entrega Ley Chile (BCN) con el PDF
limpio que arma esta herramienta, y convierte la diferencia a hojas, papel, cartuchos y pesos.
Los resultados quedan en `salida/ahorro/` y sirven para la web y las presentaciones.

## Cómo correrlo

1. Baja de Ley Chile el PDF **con notas** de cada norma y guárdalo como `datos/pdf/<idNorma>.pdf`
   (es el mismo archivo que usa `bcn_pdf.py`).
2. Si ya corriste `bcn_xml.py` (y `bcn_pdf.py`), se usa ese JSON. Si no, se lee el PDF.
3. Corre:

```bash
python medir_ahorro.py                  # todas las normas de datos/pdf/
python medir_ahorro.py 242302 172986    # solo esas
```

Para medir con otra fuente (por ejemplo Ryman Eco, que tiene trazos huecos para gastar
menos tinta), indica el archivo: todo el texto del PDF limpio pasa a esa fuente y los
resultados quedan en `salida/ahorro/<nombre de la fuente>/`.

```bash
python medir_ahorro.py --fuente ruta/a/RymanEco-Regular.otf
```

Ryman Eco no se sube al repo: su licencia (Ryman Ltd.) prohíbe distribuirla, ofrecerla como
servicio en internet y sublicenciarla. Sirve para medir; antes de usarla en un producto hay
que revisar esa licencia.

No usa la API de BCN. Para que el conteo de planas sea el real, instala las fuentes de
`estilos.css` (Source Serif 4 en `fuentes/` y Source Sans 3 en el sistema): con otras fuentes
el texto ocupa otro espacio y cambia el número de planas.

## Normas sugeridas (canasta de un estudiante de Derecho)

| idNorma | Norma |
| --- | --- |
| 242302 | Constitución Política (DS 100, 2005) |
| 172986 | Código Civil (DFL 1, 2000) |
| 1984 | Código Penal |
| 22740 | Código de Procedimiento Civil |
| 176595 | Código Procesal Penal |
| 25563 | Código Orgánico de Tribunales |
| 207436 | Código del Trabajo (DFL 1, 2002) |
| 1974 | Código de Comercio |
| 6368 | Ley sobre Impuesto a la Renta (DL 824) |
| 29438 | Ley 18.010, operaciones de crédito de dinero |

## Qué se mide

- **Planas**: páginas reales de cada PDF. Las hojas salen de las planas: con impresión por
  ambas caras (supuesto por defecto), `hojas = planas / 2` redondeado hacia arriba.
- **Tinta**: cada plana se dibuja en escala de grises a 100 ppp y se calcula su oscuridad media
  (0 = blanca, 1 = toda negra). Es la **cobertura** de la página: la parte del papel que se
  entinta. Se suma en todas las planas. También se guarda la parte de píxeles «negros»
  (más oscuros que 128 de 255) como control. El detalle por plana queda en `paginas.csv`.
- **Cartuchos**: los rendimientos que publican los fabricantes (ISO/IEC 19752 para tóner,
  ISO/IEC 24711 para tinta) se miden con páginas de cobertura cercana al 5 %. Por eso la tinta
  medida se pasa a «páginas ISO» dividiendo por 0,05, y luego a cartuchos con el rendimiento
  de cada modelo.
- **Precio por plana**: donde se paga por plana impresa (CRISOL UC), el ahorro es
  `planas ahorradas × precio por plana`; ese precio ya incluye papel y tinta.

## Supuestos y fuentes

Están en `ahorro_supuestos.json`, cada uno con su fuente y fecha. Se cambian ahí, sin tocar el código.

| Supuesto | Valor | Fuente |
| --- | --- | --- |
| Impresión | doble faz | supuesto conservador |
| Resma carta 500 hojas, 75 g | $5.990 | Falabella.com, rango $4.990 a $8.990 (18-12-2026) |
| Tinta HP 667XL negro | $40.990, 480 páginas | HP Store Chile (ISO/IEC 24711) |
| Tóner HP 105A negro | $70.990, 1.000 páginas | Ripley.cl (ISO/IEC 19752) |
| CRISOL UC (centro de impresión) | $20 por plana | dato de Joaquín, 18-12-2026 |
| Quiosco CRISOL UC | $35 por plana | dato de Joaquín, 18-12-2026 |
| Cobertura de una página ISO | 5 % | convención de las normas ISO de rendimiento |
| Estudiantes de Derecho en Chile | 50.338 | matrícula 2026, SIES (Mineduc), vía Meganoticias 31-07-2026 |

## Límites (decirlos en la presentación)

- La cobertura en pantalla no es idéntica al consumo de una impresora: cada equipo pone la
  tinta a su modo. Sirve para comparar dos PDF entre sí; las cifras en cartuchos y pesos son
  estimaciones.
- El PDF limpio agrega portada e índice; se cuentan igual (es lo que se imprimiría).
- La página se mide en escala de grises: el rojo del logo y de las franjas del PDF de Ley Chile
  cuenta como un gris (en una impresora a color gastaría tinta de color).
- Los PDF limpios se rehacen solos si cambian el JSON, el PDF de origen, la fuente o el diseño.
- La proyección nacional supone que cada estudiante imprime **una vez** la canasta de normas
  medidas. Es un escenario ilustrativo, no un dato de consumo real.
