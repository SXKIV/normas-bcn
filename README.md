# normas-bcn (prueba de concepto)

Convierte una norma de Ley Chile (BCN) en un PDF limpio: una columna de ancho
completo, índice, Títulos destacados, artículos con rótulo en negrita, literales
con sangría y sin los cortes del PDF original.

```
XML de BCN ──► bcn_xml.py ──► JSON intermedio ──► json_a_pdf.py ──► HTML ──► PDF
                               (modelo.md)                          (estilos.css)
```

Más adelante, un `bcn_pdf.py` leerá el PDF de Ley Chile y entregará **el mismo JSON**,
con las notas y anotaciones al margen. Nada de lo de la derecha tendrá que cambiar.

## Archivos

| Archivo | Qué es |
| --- | --- |
| `modelo.md` | Definición del JSON intermedio (campos, de dónde sale cada uno, qué se revisa) |
| `bcn_xml.py` | Baja el XML de BCN y lo convierte al JSON. Solo librería estándar |
| `json_a_pdf.py` | JSON → HTML → PDF (WeasyPrint; o Chrome para probar) |
| `estilos.css` | Todo el diseño: tipografía, colores, márgenes, encabezados de página |
| `pruebas/ley18010_muestra.xml` | Muestra **armada a mano** con la estructura del XML de BCN y el texto real de algunos artículos, para probar sin conexión. No es el XML oficial |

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

Prueba automática (sin red): `python -m unittest discover pruebas`. Revisa que la muestra
dé `revisión: OK` y 6 artículos permanentes + 2 transitorios.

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
- [ ] ¿Faltan las «NOTA n.-» y las anotaciones al margen («Ley 20715 Art. 1 Nº 1 a) D.O. ...»)? Si faltan, se confirma que el XML no las trae y que hay que hacer `bcn_pdf.py`.

Abre también `datos/json/29438.json`: si algo se ve raro en el PDF, casi siempre se ve primero ahí.

## Paso 4. Probar otras normas

```bash
python bcn_xml.py 172986     # DFL 1 de 2000, Justicia (Código Civil y Ley 16.271)
python bcn_xml.py 242302     # Constitución
```

Cada una con su `json_a_pdf.py`. Las normas largas ponen a prueba los Libros/Capítulos/Párrafos
anidados y otras formas de numerar artículos («Art. 1.º», «Artículo primero»).

## Opciones de diseño

Al comienzo de `json_a_pdf.py` (ZONA EDITABLE): tamaño Carta o A4, cada Título en página
nueva, artículos en el índice, mostrar u ocultar derogados. El resto, en `estilos.css`.
