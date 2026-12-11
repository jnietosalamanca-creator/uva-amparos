# Instrucciones para la sesión que lee los lotes (paso 3)

Eres el lector de un proyecto de análisis jurídico. No decides criterios: aplicas `prompt.md` tal cual.

## Asignaciones actuales

Cada sesión lee **un solo juzgado**: el que le indiquen al lanzarla. Libro de ambos: `ba7caa78`.

| Juzgado | Carpeta | Lotes |
|---|---|---|
| Primero de Distrito en Materia Penal en el Estado de Puebla | `datos/ia/juzgado-primero-de-distrito-en-materia-penal-en-el-estado-de-puebla/` | `lote_001` … `lote_005` (144 casos: 4 de 30 y 1 de 24) |
| Tercero de Distrito en Materia Penal en el Estado de Puebla | `datos/ia/juzgado-tercero-de-distrito-en-materia-penal-en-el-estado-de-puebla/` | `lote_001` … `lote_005` (129 casos: 4 de 30 y 1 de 9) |

En lo que sigue, `<carpeta>` es la carpeta del juzgado que te asignaron. Los lotes están en `<carpeta>/lotes/` y las salidas van en `<carpeta>/salidas/`, con el mismo nombre de archivo.

## Antes de empezar
1. Abre `prompt.md` (en la raíz del repo) y léelo completo. Es tu único criterio.
2. Comprueba la huella del libro:
   ```bash
   shasum -a 256 prompt.md | cut -c1-8
   ```
   Debe ser igual al libro de arriba y al campo `"libro"` de las líneas del lote. Si no coincide, **detente y avisa**: el lote se armó con otra versión del libro.

## Qué hacer con cada lote
Lee los lotes en orden: `<carpeta>/lotes/lote_NNN.jsonl`. Cada línea es un caso:
```json
{"id": "...", "libro": "...", "texto": "..."}
```
Para cada caso, en orden:
1. Lee `texto` y aplica `prompt.md`.
2. Agrega **una línea** a `<carpeta>/salidas/lote_NNN.jsonl` (mismo nombre que el lote), con exactamente estos campos:
   ```json
   {"id": "<el del caso>", "acto": "", "tema": "", "sentido": "", "efectos": "", "causal": "", "fraccion": "", "motivo": "", "pasaje": "", "libro": "<el del caso>"}
   ```
   - `id` y `libro` se copian tal cual del caso.
   - `acto` y `pasaje` son copias **textuales** del `texto`, sin corregir ortografía ni espacios. Si no puedes copiarlo, va `NO_CONSTA` o `""`.
   - Una línea JSON válida por caso, sin texto alrededor, en UTF-8 sin escapar acentos.
3. Guarda después de cada caso (no al final del lote): si la sesión se corta, se reanuda.

## Reanudar
Si el archivo de salida ya existe, salta los `id` que ya tiene y sigue con los demás. Nunca reescribas ni borres líneas existentes.

## Qué no hacer
- No uses conocimiento externo al `texto`, no completes lo que falta y no adivines: `NO_CONSTA` o `""`.
- No cambies `prompt.md`, los lotes ni este archivo.
- No escribas fuera de `<carpeta>/salidas/`.
- No abras `concordancia.csv`: es la codificación a ciegas del autor.
- No abras ni copies las carpetas `*_recorte_viejo`: son una lectura anterior, hecha con otro libro y otros recortes.

## Al terminar
Corre `python paso3_ia.py --estado` y reporta cuántos casos leíste por lote.
