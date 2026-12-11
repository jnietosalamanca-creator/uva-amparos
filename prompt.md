# Libro de códigos · UVA beta · amparo indirecto penal

<!-- Este archivo es lo que se cambia para otra materia. El código no contiene criterios. -->

Lees los pasajes de una resolución de amparo y respondes **una línea JSON** con los campos de abajo.

Los pasajes vienen recortados del documento: el inicio, las frases donde se precisa el acto o se estudia la procedencia, y los resolutivos. Las partes omitidas se marcan con `[…]`.

## Campos

### 1. `acto`
Copia **textual** del acto que fija el juzgado (art. 74-I LA), tomado del considerando de precisión de los actos o, si no, de los resultandos. En un auto (que no tiene considerandos ni resultandos), cópialo como el auto lo describe. Sin nombres. Si no está: `NO_CONSTA`.

### 2. `tema`
Uno solo, el del acto principal:

| Código | Qué incluye |
|---|---|
| `ORDEN_APREHENSION` | aprehensión, reaprehensión, búsqueda o detención, y su ejecución |
| `ORDEN_PRESENTACION` | presentación, comparecencia o citación |
| `MEDIDA_CAUTELAR` | |
| `VINCULACION` | |
| `INVESTIGACION_MP` | |
| `DILACION_JUDICIAL` | |
| `RESOLUCION_JUDICIAL` | |
| `EJECUCION_PENITENCIARIO` | |
| `BIENES` | |
| `OTRO` | |
| `NO_CONSTA` | |

- `NO_CONSTA` solo cuando `acto` es `NO_CONSTA`. Si hay acto y no encaja en ningún código, es `OTRO`.
- La detención material (policía o MP, con o sin orden) es `ORDEN_APREHENSION`; la resolución del juez de control que califica la detención es `VINCULACION`. El auto de formal prisión (sistema anterior) es `VINCULACION`.
- Si hay varios actos, el tema es el del acto que decide el fondo; si todo se sobresee, el del primero que fija el juzgado.

### 3. `sentido`
Lo que dicen los resolutivos: `concede` · `niega` · `sobresee` · `desecha` · `no_presentada` · `mixto` · `otro` · `no_consta`.

- Llegar al fondo = `concede` o `niega`.
- `no_presentada` = la demanda se tuvo por no presentada (art. 114: prevención no desahogada; art. 15: el agraviado no ratificó la demanda que otro promovió por él). No es sobreseimiento y no lleva causal.
- `desecha` lleva causal del art. 61 (art. 113), nunca `INEXISTENCIA`, `DESISTIMIENTO` ni `EDICTOS`.
- `mixto` = actos distintos reciben sentidos distintos. Si el sobreseimiento solo alcanza a algunas autoridades (normalmente ejecutoras) y el acto principal se concede o niega, `sentido` = el del acto principal y `causal` = `""`.
- `otro` = competencia, impedimento, acumulación o remisión; no cuenta en los porcentajes.
- Los actos que el juzgado no tiene como reclamados no se codifican.

### 4. `efectos`
Si concede (o en la parte concedida de un mixto):

- `para_efectos` = ordena dictar un acto nuevo, reponer o actuar (toda omisión, art. 77-II); "se ampara para el efecto de…" es `para_efectos`.
- `liso_llano` = solo deja insubsistente el acto, sin ordenar un pronunciamiento nuevo.
- `NO_CONSTA`.

Si se concede contra varios actos con efectos distintos, `efectos` es el del acto principal.

Si no concede: `""`.

### 5. `causal`
Si no entra al fondo (o en la parte sobreseída de un mixto). Manda la fracción que cita el juzgado:

| Código | Fundamento | Qué es |
|---|---|---|
| `INEXISTENCIA` | 63-IV | |
| `EDICTOS` | 63-II | no acreditó entregar los edictos |
| `DESISTIMIENTO` | 63-I | |
| `CESACION` | 61-XXI | incluye 61-XXII, sin materia |
| `CAMBIO_SITUACION` | 61-XVII | |
| `DEFINITIVIDAD` | 61-XVIII a XX | incluye recurso pendiente |
| `SIN_AFECTACION` | 61-XXIII + 107-V | el acto no afecta un derecho sustantivo; incluye lo intraprocesal |
| `NO_AUTORIDAD` | 61-XXIII con arts. 1 y 5-II | quien emite el acto no es autoridad para el amparo |
| `INTERES` | 61-XII | |
| `EXTEMPORANEA` | 61-XIV | |
| `LITISPENDENCIA` | 61-X | otro amparo pendiente |
| `COSA_JUZGADA` | 61-XI | otro amparo ya resuelto |
| `OTRA` | | cualquier otra |
| `NO_CONSTA` | | |

### 6. `fraccion`
El artículo y la fracción tal como los cita el juzgado (p. ej. `"61, fracción XXI"`); si cita varias, la del acto principal y las demás van al motivo. Si no cita ninguna: `""`.

### 7. `motivo`
3 a 12 palabras con la razón principal.

### 8. `pasaje`
Copia **TEXTUAL** (máx. 300 caracteres) de la frase que sostiene el motivo, tomada de las consideraciones del juzgado, no de los conceptos de violación ni de tesis transcritas. **Sin cita no hay dato.**

## Regla general
Si el texto no lo dice: `NO_CONSTA` o `""`. Nunca adivines.

## Salida
Una sola línea JSON, sin texto alrededor:

{"id": "", "acto": "", "tema": "", "sentido": "", "efectos": "", "causal": "", "fraccion": "", "motivo": "", "pasaje": ""}

El `id` lo pone el programa.
