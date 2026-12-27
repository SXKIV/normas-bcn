# CLAUDE.md — normas-bcn

> Contexto del proyecto `normas-bcn` para Claude Code. Este proyecto **no** tiene relación con
> KURVO, KURVOZINE ni otros repos: ignora cualquier `CLAUDE.md` de carpetas superiores.

## Qué es

Prueba de concepto que convierte normas de Ley Chile (BCN) en PDF y HTML limpios y legibles
(una columna, índice, Títulos destacados, artículos con rótulo en negrita, literales con sangría).

```
XML de BCN ──► bcn_xml.py ──► JSON intermedio ──► json_a_pdf.py ──► HTML ──► PDF
PDF de Ley Chile ─► bcn_pdf.py ─┘ (modelo.md)                       (estilos.css)
```

Repo: https://github.com/SXKIV/normas-bcn (público, rama `main`).

## Archivos clave

- `modelo.md` — contrato del JSON intermedio (`norma-bcn/1`). **Fuente de verdad**: todas las
  entradas producen este JSON y todas las salidas se generan desde él. Si cambias el JSON,
  actualiza `modelo.md` en el mismo cambio.
- `bcn_xml.py` — baja el XML de BCN y lo convierte al JSON. Solo librería estándar.
- `json_a_pdf.py` — JSON → HTML → PDF (WeasyPrint, o `--motor chrome`). Opciones de diseño en
  su "ZONA EDITABLE" al inicio.
- `estilos.css` — todo el diseño del PDF/HTML.
- `pruebas/ley18010_muestra.xml` — muestra armada a mano, **no** es el XML oficial.
- `datos/xml/`, `datos/json/` — caché de normas bajadas (por id de norma); `datos/img/<id>/` — tablas que BCN publica como imagen. `salida/` — generados.

- `bcn_pdf.py` — lee el PDF de Ley Chile (`datos/pdf/<id>.pdf`, bajado a mano con notas) con
  `pdfplumber`: separa la columna principal del margen, arma el mismo JSON (`<id>.pdf.json`) y
  copia `notas` y `modificaciones` al JSON del XML (fuente `xml+pdf`).
- `pruebas/ley18010_muestra.pdf` — PDF de prueba con notas y anotaciones **inventadas**
  (leyes 99997 a 99999); se rehace con `pruebas/armar_muestra_pdf.py`. `bcn_pdf.py` se validó con
  el PDF real de la Ley 18.010 (versión 04-06-2025): si está en `datos/pdf/29438.pdf`, las pruebas
  lo usan también (no se sube al repo).

- `pruebas/normas_reales.py` — pruebas con normas reales del computador: `fijar <id>` guarda el
  resultado revisado (modos xml, pdf y xml+pdf) en `datos/referencia/<id>/` (no se sube);
  `test_normas_reales.py` avisa si un cambio lo altera. Si el cambio es correcto, se vuelve a fijar.

- `medir_ahorro.py` — compara el PDF de Ley Chile (`datos/pdf/<id>.pdf`) con el PDF limpio: planas,
  cobertura de tinta por plana y su paso a hojas, cartuchos y CLP (`salida/ahorro/`). Método en
  `ahorro.md`; supuestos con fuente en `ahorro_supuestos.json`.

## Reglas

- **API Key:** vive solo en `.env` (`LEYCHILE_API_KEY`), que está en `.gitignore`. Nunca la
  leas en voz alta, ni la pongas en código, commits, logs o mensajes. Plantilla: `.env.ejemplo`.
- **Cuota BCN:** 500 consultas/24 h; la herramienta corta en 450 y lleva la cuenta en
  `datos/consumo.json`. No hagas descargas en bucle; usa la caché y `--rehacer` solo si hace falta.
  Para probar sin red: `python bcn_xml.py --archivo pruebas/ley18010_muestra.xml`.
- **No inventar texto legal:** un campo que la fuente no trae queda `null` o lista vacía.
  La revisión de `bcn_xml.py` debe decir `OK` (no se perdió texto).
- Texto en UTF-8 sin entidades; fechas `AAAA-MM-DD`.
- Código, comentarios, documentación y commits en **español**. Commits cortos, en imperativo.

## Cómo probar

```bash
python -m unittest discover pruebas     # prueba sin red con la muestra (GitHub la corre en cada PR)
python pruebas/normas_reales.py ver     # compara normas reales con su referencia (datos/referencia/)
python bcn_xml.py 29438                       # Ley 18.010
python bcn_pdf.py 29438                       # agrega notas y anotaciones (datos/pdf/29438.pdf)
python json_a_pdf.py datos/json/29438.json    # deja salida/Ley_18010.pdf y .html
```

Después de cambiar el parser o el diseño, revisa la lista de control del README (Paso 3) y,
si es posible, prueba también una norma larga (172986 Código Civil, 242302 Constitución).
