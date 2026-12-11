"""PASO 5 · Reporte (sin IA).

    python paso5_reporte.py

Genera reporte.html: una sola página estática, sin servidor ni librerías externas, con los datos dentro como JSON.
Lee:
  datos/ia/<juzgado>/salidas/*.jsonl   lo que leyó la IA (paso 3), para cada juzgado que ya tenga salidas
  datos/<juzgado>/texto.jsonl          los machotes resueltos por regla (paso 2)
  datos/<juzgado>/muestra.jsonl        expediente, fecha y liga a la versión pública (paso 1)
  datos/validacion.jsonl               (opcional, paso 4) por id: "cita_literal" y "buscador"; sin él, toda cita se marca
                                       "por revisar" y el buscador sale de la regla simple de reglas_reporte.json
  concordancia.csv                     (opcional) la codificación a ciegas del autor; sin ella, la concordancia sale pendiente
  prompt.md                            la tabla de causales (artículo de cada una) y la huella del libro
  reglas_reporte.json                  etiquetas, agrupación de sentidos y regla del buscador
Determinista: mismo insumo → mismo archivo (no lleva hora de generación).
"""
import csv
import hashlib
import json
import re
from collections import Counter
from pathlib import Path
from statistics import NormalDist

RAIZ = Path(__file__).resolve().parent
REGLAS = json.loads((RAIZ / "reglas_reporte.json").read_text(encoding="utf-8"))
SALIDA = RAIZ / "reporte.html"


def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def articulos_de_causal():
    """De la tabla de causales de prompt.md: código → fundamento (p. ej. INEXISTENCIA → 63-IV)."""
    texto = (RAIZ / "prompt.md").read_text(encoding="utf-8")
    seccion = texto.split("### 5. `causal`", 1)[1].split("\n### ", 1)[0]
    return {m.group(1): m.group(2).strip() for m in re.finditer(r"^\| `([A-Z_]+)` \| ([^|]*) \|", seccion, re.M)}


ORDINALES = {"Primero": "1.º", "Segundo": "2.º", "Tercero": "3.º", "Cuarto": "4.º", "Quinto": "5.º", "Sexto": "6.º",
             "Séptimo": "7.º", "Octavo": "8.º", "Noveno": "9.º", "Décimo": "10.º"}


def nombre_corto(juzgado):
    m = re.match(r"Juzgado (\w+) de Distrito", juzgado)
    return f"Juzgado {m.group(1)}" if m else juzgado


def ordinal(juzgado):
    m = re.match(r"Juzgado (\w+) de Distrito", juzgado)
    return ORDINALES.get(m.group(1), m.group(1)) if m else juzgado


def casos_y_juzgados():
    val = {v["id"]: v for v in leer(RAIZ / "datos" / "validacion.jsonl")}
    validacion = {k: bool(v.get("cita_literal")) for k, v in val.items()}
    buscador = REGLAS["buscador"]
    juzgados, casos, libros = [], [], Counter()
    for carpeta_ia in sorted((RAIZ / "datos" / "ia").glob("*/salidas")):
        salidas = [s for f in sorted(carpeta_ia.glob("lote_*.jsonl")) for s in leer(f)]
        if not salidas:
            continue
        nombre = carpeta_ia.parent.name
        muestra = {m["id"]: m for m in leer(RAIZ / "datos" / nombre / "muestra.jsonl")}
        textos = leer(RAIZ / "datos" / nombre / "texto.jsonl")
        j = len(juzgados)
        nombre_oficial = next(iter(muestra.values()))["juzgado"]
        juzgados.append({"nombre": nombre_oficial, "corto": nombre_corto(nombre_oficial), "ord": ordinal(nombre_oficial)})

        def base(rid):
            m = muestra[rid]
            return {"j": j, "x": m.get("expediente") or "", "f": m.get("fecha") or "", "u": m.get("url_version_publica") or "",
                    "v": validacion.get(f"{nombre}/{rid}")}

        for s in salidas:  # lectura de la IA
            rid = s["id"].split("/", 1)[1]
            libros[s.get("libro", "")] += 1
            # la marca de buscador la pone el paso 4; sin validacion.jsonl, la regla simple de reglas_reporte.json
            es_busc = (val[s["id"]]["buscador"] if s["id"] in val
                       else s["tema"] == buscador["tema"] and s["causal"] == buscador["causal"])
            casos.append({**base(rid), "id": s["id"], "t": s["tema"], "s": s["sentido"], "c": s["causal"], "e": s["efectos"],
                          "fr": s["fraccion"], "a": s["acto"], "m": s["motivo"], "p": s["pasaje"], "b": es_busc, "r": "ia"})
        for x in textos:  # machotes resueltos por regla
            if x["machote"]:
                casos.append({**base(x["id"]), "id": f"{nombre}/{x['id']}", "t": "NO_CONSTA", "s": "no_presentada", "c": "",
                              "e": "", "fr": "", "a": "NO_CONSTA", "m": "Resuelto por regla de machote, sin IA", "p": x["pasaje"],
                              "b": False, "r": "regla"})
    casos.sort(key=lambda c: (c["j"], c["f"], c["id"]), reverse=False)
    return juzgados, casos, libros


def concordancia(casos):
    """Compara la codificación a ciegas del autor (concordancia.csv) con lo que dijo la IA o la regla."""
    archivo = RAIZ / "concordancia.csv"
    por_id = {c["id"]: c for c in casos}
    filas = list(csv.DictReader(open(archivo, encoding="utf-8"))) if archivo.exists() else []
    codificadas = [f for f in filas if f["sentido"].strip()]
    res = {"n": len(filas), "codificadas": len(codificadas), "sentido_ok": 0, "causal_ok": 0, "comparables": 0}
    for f in codificadas:
        c = por_id.get(f["id"])
        if not c:
            continue
        res["comparables"] += 1
        res["sentido_ok"] += f["sentido"].strip().lower() == c["s"]
        res["causal_ok"] += f["causal"].strip().upper() == (c["c"] or "").upper()
    return res


def main():
    juzgados, casos, libros = casos_y_juzgados()
    if not casos:
        raise SystemExit("No hay salidas en datos/ia/*/salidas: corre primero el paso 3.")
    huella_actual = hashlib.sha256((RAIZ / "prompt.md").read_bytes()).hexdigest()[:8]
    datos = {
        "reglas": {k: REGLAS[k] for k in ("marca", "marca_larga", "insignia", "antetitulo", "titulo", "entrada", "materia", "desde",
                                          "aviso", "periodos", "grupos", "etiquetas_grupo", "etiquetas_sentido",
                                          "etiquetas_tema", "etiquetas_causal", "etiquetas_efectos", "articulo_no_presentada")},
        "buscador": REGLAS["buscador"]["descripcion"],
        "z": round(NormalDist().inv_cdf(0.5 + REGLAS["nivel_confianza"] / 2), 4),
        "nivel": REGLAS["nivel_confianza"],
        "articulos": articulos_de_causal(),
        "juzgados": juzgados,
        "casos": casos,
        "libros": sorted(libros),
        "libro_actual": huella_actual,
        "concordancia": concordancia(casos),
        "validacion": (RAIZ / "datos" / "validacion.jsonl").exists(),
    }
    js = json.dumps(datos, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    js = js.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    html = PLANTILLA.replace("__TITULO__", f"{REGLAS['marca']} · {REGLAS['marca_larga']}").replace("__DATOS__", js)
    SALIDA.write_text(html, encoding="utf-8")
    print(f"{SALIDA.name}: {len(casos)} casos de {len(juzgados)} juzgados · {SALIDA.stat().st_size / 1024:.0f} KB")


PLANTILLA = (RAIZ / "reporte_plantilla.html").read_text(encoding="utf-8")

if __name__ == "__main__":
    main()
