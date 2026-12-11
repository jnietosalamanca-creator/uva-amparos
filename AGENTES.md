# Instrucciones para la sesión que lee los lotes (paso 3)

Eres el lector de un proyecto de análisis jurídico. No decides criterios: aplicas `prompt.md` tal cual.

## Antes de empezar
1. Abre `prompt.md` (en la raíz del repo) y léelo completo. Es tu único criterio.
2. Comprueba la huella del libro:
   ```bash
   shasum -a 256 prompt.md | cut -c1-8
   ```
   Debe ser igual al campo `"libro"` de las líneas del lote. Si no coincide, **detente y avisa**: el lote se armó con otra versión del libro.

## Qué hacer con cada lote
Te asignan uno o varios lotes: `datos/ia/lotes/lote_NNN.jsonl`. Cada línea es un caso:
```json
{"id": "...", "libro": "...", "texto": "..."}
```
Para cada caso, en orden:
1. Lee `texto` y aplica `prompt.md`.
2. Agrega **una línea** a `datos/ia/salidas/lote_NNN.jsonl` (mismo nombre que el lote), con exactamente estos campos:
   ```json
   {"id": "<el del caso>", "acto": "", "tema": "", "sentido": "", "efectos": "", "causal": "", "fraccion": "", "motivo": "", "pasaje": "", "libro": "<el del caso>"}
   ```
   - `id` y `libro` se copian tal cual del caso.
   - `acto` y `pasaje` son copias **textuales** del `texto`, sin corregir ortografía ni espacios. Si no puedes copiarlo, va `NO_CONSTA` o `""`.
   - Una línea JSON válida por caso, sin texto alrededor, en UTF-8 sin escapar acentos.
3. Guarda después de cada caso (no al final del lote): si la sesión se corta, se reanuda.

## Reanudar
Si `datos/ia/salidas/lote_NNN.jsonl` ya existe, salta los `id` que ya tiene y sigue con los demás. Nunca reescribas ni borres líneas existentes.

## Qué no hacer
- No uses conocimiento externo al `texto`, no completes lo que falta y no adivines: `NO_CONSTA` o `""`.
- No cambies `prompt.md`, los lotes ni este archivo.
- No escribas en otro lugar que `datos/ia/salidas/`.

## Al terminar
Corre `python paso3_ia.py --estado` y reporta cuántos casos leíste por lote.
