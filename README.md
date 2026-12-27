# normas-bcn (prueba de concepto)

Convierte una norma de Ley Chile (BCN) en un PDF limpio: una columna de ancho
completo, índice, Títulos destacados, artículos con rótulo en negrita, literales
con sangría y sin los cortes del PDF original.

```
XML de BCN ──► bcn_xml.py ──► JSON intermedio ──► json_a_pdf.py ──► HTML ──► PDF
                               (modelo.md)                          (estilos.css)
```

El XML no trae las «NOTA n.-» ni las anotaciones al margen. Para eso, `bcn_pdf.py` lee el PDF
de Ley Chile, entrega **el mismo JSON** y le agrega esas notas y anotaciones al JSON del XML:

```
PDF de Ley Chile ──► bcn_pdf.py ──► notas y anotaciones ──► datos/json/<id>.json (xml+pdf)
```

## Archivos

| Archivo | Qué es |
| --- | --- |
| `modelo.md` | Definición del JSON intermedio (campos, de dónde sale cada uno, qué se revisa) |
| `bcn_xml.py` | Baja el XML de BCN y lo convierte al JSON. Solo librería estándar |
| `bcn_pdf.py` | Lee el PDF de Ley Chile (con notas): «NOTA n.-» y anotaciones al margen. Necesita `pdfplumber` |
| `json_a_pdf.py` | JSON → HTML → PDF (WeasyPrint; o Chrome para probar) |
| `medir_ahorro.py` | Mide el ahorro de papel y tinta frente al PDF de Ley Chile (método en `ahorro.md`, supuestos en `ahorro_supuestos.json`) |
| `estilos.css` | Todo el diseño: tipografía, colores, márgenes, encabezados de página |
| `pruebas/ley18010_muestra.xml` | Muestra **armada a mano** con la estructura del XML de BCN y el texto real de algunos artículos, para probar sin conexión. No es el XML oficial |
| `pruebas/ley18010_muestra.pdf` | PDF **de prueba** que imita la disposición del de Ley Chile, con el texto de la muestra XML y notas y anotaciones **inventadas** (leyes 99997 a 99999). Se rehace con `pruebas/armar_muestra_pdf.py` (necesita `reportlab`) |

## Paso 1. Preparar (una vez)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

En Windows, WeasyPrint necesita además GTK: sigue la guía de instalación de WeasyPrint para
Windows. Si se complica, usa `--motor chrome` mientras tanto: funciona con Chrome o Edge
instalados, pero el índice sale sin número de página y sin encabezados de página.

Opcional: baja las fuentes libres **Source Serif 4** (Regular, Bold, Italic) y ponlas en `fuentes/`.

## Paso 1b. Guardar tu API Key (una vez)

1. Copia el archivo `.env.ejemplo` y nombra la copia `.env` (con el punto al inicio).
2. Ábrelo en VS Code y pega tu clave después del `=`, sin espacios ni comillas:
   `LEYCHILE_API_KEY=abc123...`
3. Guarda. El archivo `.gitignore` impide que `.env` se suba a GitHub. Nunca pongas la
   clave en el código, en un commit ni en un chat.

La herramienta cuenta tus consultas en `datos/consumo.json` y se detiene en 450 cada
24 horas (BCN permite 500). Cada norma se baja una sola vez: las siguientes veces usa la
copia guardada. Para forzar una descarga nueva, `--rehacer`.

## Paso 2. Probar la ruta XML con la Ley 18.010

```bash
python bcn_xml.py 29438
python json_a_pdf.py datos/json/29438.json
```

El primer comando baja `datos/xml/29438.xml`, crea `datos/json/29438.json` y muestra:

```
Ley 18010 — ESTABLECE NORMAS PARA LAS OPERACIONES DE CREDITO ...
  versión: 2024-05-30
  divisiones: N   artículos: N permanentes + N transitorios   derogados: N
  revisión: OK
```

El segundo deja `salida/Ley_18010.pdf` y `salida/Ley_18010.html` (el HTML también se lee bien en el celular).

Sin conexión, o para ver cómo funciona: `python bcn_xml.py --archivo pruebas/ley18010_muestra.xml`.

Prueba automática (sin red): `python -m unittest discover pruebas`. GitHub la corre sola en
cada cambio, en Windows y Linux (`.github/workflows/pruebas.yml`); si falla, el PR sale en rojo. Revisa que las muestras
XML y PDF den `revisión: OK` y 6 artículos permanentes + 2 transitorios.

## Paso 2b. Agregar las notas y anotaciones del PDF

1. En Ley Chile abre la norma (`https://www.bcn.cl/leychile/navegar?idNorma=29438`) y bájala en
   PDF **con notas**. Guárdala como `datos/pdf/29438.pdf`.
2. Después de `bcn_xml.py`:

```bash
python bcn_pdf.py 29438
python json_a_pdf.py datos/json/29438.json
```

`bcn_pdf.py` deja `datos/json/29438.pdf.json` (la norma leída solo desde el PDF) y agrega las
notas y anotaciones a `datos/json/29438.json`, que pasa a tener fuente `xml+pdf`. Muestra:

```
  notas: N   anotaciones al margen: N   llamados a nota en el margen: N
  revisión: OK
```

Además compara el texto de cada artículo del XML con el del PDF: donde el XML trae ruido del
margen («L. 9.400 Eldecreto…»), queda el texto limpio del PDF. El detalle por artículo queda en
`datos/json/29438.auditoria.csv` (se abre en Excel); las filas «pdf distinto» u «otra» conviene
revisarlas a mano.

Al final da un veredicto, que también queda en la portada del PDF generado:

```
  Verificación XML + PDF: OK
  El XML y el PDF son la misma versión y dicen lo mismo.
  versión del XML: 2024-05-30   última modificación según el PDF: 2024-05-30
  artículos: 43 en el XML, 43 en el PDF
```

- **OK**: puedes usar el resultado tal cual.
- **REVISAR**: misma versión, pero algún artículo no calzó o su texto difiere de una forma que
  la herramienta no sabe resolver; cada caso sale en una línea con «!». Revisa esos artículos en
  Ley Chile.
- **NO COINCIDEN**: el XML y el PDF son de versiones distintas (la fecha de versión del XML debe
  ser la «Ultima Modificación» de la ficha del PDF). Baja los dos de nuevo, el mismo día.

Si corres `bcn_pdf.py` dos veces seguidas, la segunda compara con un JSON que ya trae el texto
del PDF y cuenta menos diferencias resueltas; para el veredicto completo corre antes `bcn_xml.py`.

El PDF no trae el idNorma, así que siempre se indica (`python bcn_pdf.py 29438 --archivo otro.pdf`).
Si tienes `datos/pdf/29438.pdf`, `python -m unittest discover pruebas` también prueba con él
(con el PDF de la versión 04-06-2025 da 41 + 2 artículos, 2 notas y 58 anotaciones).

Si después vuelves a correr `bcn_xml.py`, corre otra vez `bcn_pdf.py`. Leer el PDF no gasta
consultas de la API. Sin conexión: `python bcn_pdf.py 29438 --archivo pruebas/ley18010_muestra.pdf`
(esa muestra trae notas inventadas: no la fusiones con datos reales).

Si las anotaciones del margen salen mezcladas con el texto, fija `MARGEN_DESDE` en la ZONA
EDITABLE de `bcn_pdf.py` (por ejemplo `0.68`, la fracción del ancho de página donde empieza el margen).

## Paso 3. Revisar el resultado (lista de control)

Compara con el PDF de Ley Chile y anota lo que falle:

- [ ] El resumen cuenta los mismos artículos que tiene la ley (la 18.010 llega al art. 37, más los «bis», derogados y transitorios).
- [ ] La revisión dice `OK` (no se perdió texto).
- [ ] Cada Título aparece en el índice y en el cuerpo con su nombre.
- [ ] Ningún artículo empieza repitiendo «Artículo N°-» después del rótulo en negrita.
- [ ] Los incisos están separados donde corresponde (ni pegados ni partidos).
- [ ] Los literales a), b), c) y los numerales 1), 2) salen con sangría.
- [ ] Los derogados aparecen como «Derogado».
- [ ] Los transitorios quedan al final, bajo su propio encabezado.
- [ ] Con `bcn_pdf.py`: cada «NOTA n.-» queda bajo el artículo correcto y completa.
- [ ] Cada anotación al margen («Ley 20715 Art. 1 Nº 1 a) D.O. ...») queda en su artículo, entera.
- [ ] `bcn_pdf.py` no avisa artículos del PDF que «no calzaron» con el XML.

Abre también `datos/json/29438.json`: si algo se ve raro en el PDF, casi siempre se ve primero ahí.

## Paso 4. Probar otras normas

```bash
python bcn_xml.py 172986     # DFL 1 de 2000, Justicia (Código Civil y Ley 16.271)
python bcn_xml.py 242302     # Constitución
```

Cada una con su `json_a_pdf.py`. Las normas largas ponen a prueba los Libros/Capítulos/Párrafos
anidados y otras formas de numerar artículos («Art. 1.º», «Artículo primero»).

## Paso 5. Pruebas con normas reales (en tu computador)

Sirven para saber si un cambio en el código cambió el resultado de una norma que ya
revisaste. Los archivos de BCN no se suben a GitHub, así que esto corre solo en tu computador.

1. Ten la norma en `datos/xml/<id>.xml` (la deja `bcn_xml.py`) y/o en `datos/pdf/<id>.pdf`.
2. Revisa el PDF que sale y, si está bien, guárdalo como referencia:

```bash
python pruebas/normas_reales.py fijar 29438
```

Esto corre los tres modos (solo XML, solo PDF y XML+PDF) y guarda el resultado en
`datos/referencia/29438/`. Conviene tener 3 o 4 normas distintas (por ejemplo la 18.010, el
Código Civil 172986 y la Constitución 242302).

3. Desde ahí, `python -m unittest discover pruebas` compara cada norma con su referencia y
   avisa exactamente qué cambió («Artículo 3° cambió en parrafos»). Para verlo sin las pruebas:
   `python pruebas/normas_reales.py ver`.
4. Si el cambio era a propósito y el resultado nuevo está bien, vuelve a `fijar` esa norma.

## Opciones de diseño

Al comienzo de `json_a_pdf.py` (ZONA EDITABLE): tamaño Carta o A4, cada Título en página
nueva, artículos en el índice, mostrar u ocultar derogados. El resto, en `estilos.css`.
