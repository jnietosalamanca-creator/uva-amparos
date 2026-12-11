"""PASO 4 · Validación (sin IA).

    python paso4_validar.py

Revisa todo lo ya leído (datos/ia/<juzgado>/salidas) y los machotes del paso 2, y escribe datos/validacion.jsonl,
una línea por id:
  {"id", "origen": "ia"|"regla", "libro", "libro_vigente", "errores": [...], "alertas": [...],
   "cita_literal", "fraccion_en_texto", "fraccion_cuadra", "buscador", "lote", "lote_con": [...]}
Errores = algo que contradice el libro o el texto. Alertas = algo que el autor debe mirar; no invalida la fila.
Nada se borra, junta ni vuelve a leer: solo se marca.
Si concordancia.csv tiene respuestas, compara las del autor con las de la IA (o la regla): % de acuerdo y kappa.
Lee: prompt.md (listas y fundamentos), reglas_validacion.json, datos/<juzgado>/texto/R000.txt (texto completo limpio).
"""
import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import date
from difflib import SequenceMatcher
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
REGLAS = json.loads((RAIZ / "reglas_validacion.json").read_text(encoding="utf-8"))
PROMPT = (RAIZ / "prompt.md").read_text(encoding="utf-8")
LIBRO_VIGENTE = hashlib.sha256((RAIZ / "prompt.md").read_bytes()).hexdigest()[:8]
SALIDA = RAIZ / "datos" / "validacion.jsonl"
ROMANOS = r"[IVXL]+"


def seccion(campo):
    return re.split(r"^### \d+\. `%s`" % campo, PROMPT, 1, flags=re.M)[1].split("\n### ", 1)[0]


def listas_del_libro():
    """Códigos válidos de cada campo, tal como los define prompt.md."""
    tabla = lambda s: re.findall(r"^\| `([A-Z_]+)` \|", s, re.M)
    sentido = seccion("sentido").split("\n\n", 1)[0]
    return {
        "tema": set(tabla(seccion("tema"))),
        "sentido": set(re.findall(r"`([a-z_]+)`", sentido)),
        "efectos": set(re.findall(r"^- `([A-Za-z_]+)`", seccion("efectos"), re.M)) | {""},
        "causal": set(tabla(seccion("causal"))) | {""},
    }


def fundamentos():
    """Causal → conjunto de (artículo, fracción) que le corresponden, según la tabla de prompt.md.
    '61-XVIII a XX' abre el rango; 'incluye 61-XXII' en la descripción también cuenta."""
    romano = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI",
              "XVII", "XVIII", "XIX", "XX", "XXI", "XXII", "XXIII"]
    res = {}
    for cod, fund, que in re.findall(r"^\| `([A-Z_]+)` \|([^|]*)\|([^|]*)\|", seccion("causal"), re.M):
        pares = set()
        m = re.match(r"\s*(\d+)-(" + ROMANOS + r")(?: a (" + ROMANOS + r"))?", fund)
        if m:
            art, a, b = m.groups()
            fr = romano[romano.index(a):romano.index(b) + 1] if b else [a]
            pares |= {(art, f) for f in fr}
        pares |= set(re.findall(r"(\d+)-(" + ROMANOS + r")\b", que))
        if pares:
            res[cod] = pares
    return res


LISTAS = listas_del_libro()
FUNDAMENTOS = fundamentos()


def normalizar(t):
    """Solo espacios y saltos de línea: cualquier racha de blancos cuenta como un espacio."""
    return re.sub(r"\s+", " ", t or "").strip()


def cita_literal(pasaje, texto):
    p = normalizar(pasaje)
    return bool(p) and p in normalizar(texto)


def errores_de_valores(fila):
    """Regla 1: cada valor en su lista, y desecha nunca con las causales prohibidas."""
    err = [f"fuera de lista: {campo} = {fila.get(campo)!r}" for campo, validos in LISTAS.items() if fila.get(campo) not in validos]
    if fila.get("sentido") == "desecha" and fila.get("causal") in REGLAS["desecha_causales_prohibidas"]:
        err.append(f"desecha con {fila['causal']}")
    return err


def partes_fraccion(fraccion):
    """'61, fracción XXI' → ('61', 'XXI'); '48' → ('48', None); '' → (None, None)."""
    m = re.match(r"\s*(\d+)(?:,\s*fracci[oó]n\s+(" + ROMANOS + r"))?", fraccion or "")
    return (m.group(1), m.group(2)) if m else (None, None)


def fraccion_en_texto(fraccion, texto):
    art, fr = partes_fraccion(fraccion)
    if not art:
        return None
    t, v = normalizar(texto), REGLAS["ventana_fraccion"]
    if fr:
        return bool(re.search(r"(?i:fracci[oó]n(?:es)?)[^.;]{0,%d}?\b%s\b" % (v, fr), t))
    return bool(re.search(r"(?i:art[ií]culos?)[^.;]{0,%d}?\b%s\b" % (v, art), t))


def fraccion_cuadra(fila):
    art, fr = partes_fraccion(fila.get("fraccion"))
    pares = FUNDAMENTOS.get(fila.get("causal"))
    if not art or not pares:  # sin fracción, o causal sin fundamento fijo (OTRA, NO_CONSTA, "")
        return None
    return (art, fr) in pares


def es_buscador(fila):
    b = REGLAS["buscador"]
    return fila.get("tema") in b["temas"] and fila.get("causal") == b["causal"] and fila.get("sentido") not in b["excepto_sentidos"]


def alertas_de_reglas(fila):
    _, fr = partes_fraccion(fila.get("fraccion"))
    return [a["texto"] for a in REGLAS["alertas"]
            if fila.get("causal") == a["causal"] and fr == a["fraccion"] and fila.get("tema") in a["temas"]]


def marcar_lotes(filas):
    """Regla 6: mismo juzgado, actos casi idénticos, fechas cercanas. Agrupa por componentes conexos."""
    umbral, dias = REGLAS["posible_lote"]["similitud"], REGLAS["posible_lote"]["dias"]
    llano = lambda a: re.sub(r"[\s*]+", " ", a.lower()).strip()
    padre = {f["id"]: f["id"] for f in filas}

    def raiz(x):
        while padre[x] != x:
            padre[x] = padre[padre[x]]
            x = padre[x]
        return x

    por_juzgado = defaultdict(list)
    for f in filas:
        if f["acto"] and f["acto"] != "NO_CONSTA" and f["fecha"]:
            por_juzgado[f["juzgado"]].append(f)
    for grupo in por_juzgado.values():
        grupo.sort(key=lambda f: f["fecha"])
        for i, a in enumerate(grupo):
            da = date.fromisoformat(a["fecha"])
            for b in grupo[i + 1:]:
                if (date.fromisoformat(b["fecha"]) - da).days > dias:
                    break
                if SequenceMatcher(None, llano(a["acto"]), llano(b["acto"])).ratio() >= umbral:
                    padre[raiz(a["id"])] = raiz(b["id"])
    grupos = defaultdict(list)
    for f in filas:
        grupos[raiz(f["id"])].append(f["id"])
    lotes = {}
    for n, miembros in enumerate(sorted((sorted(g) for g in grupos.values() if len(g) > 1)), 1):
        for m in miembros:
            lotes[m] = (f"L{n:02d}", [x for x in miembros if x != m])
    return lotes


def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def cargar():
    filas = []
    for carpeta in sorted((RAIZ / "datos" / "ia").glob("*/salidas")):
        salidas = [s for f in sorted(carpeta.glob("lote_*.jsonl")) for s in leer(f)]
        if not salidas:
            continue
        j = carpeta.parent.name
        muestra = {m["id"]: m for m in leer(RAIZ / "datos" / j / "muestra.jsonl")}
        for s in salidas:
            rid = s["id"].split("/", 1)[1]
            filas.append({**s, "origen": "ia", "juzgado": j, "rid": rid, "fecha": muestra.get(rid, {}).get("fecha", "")})
        for x in leer(RAIZ / "datos" / j / "texto.jsonl"):
            if x["machote"]:
                filas.append({"id": f"{j}/{x['id']}", "acto": "NO_CONSTA", "tema": "NO_CONSTA", "sentido": "no_presentada",
                              "efectos": "", "causal": "", "fraccion": "", "motivo": "", "pasaje": x["pasaje"], "libro": "",
                              "origen": "regla", "juzgado": j, "rid": x["id"], "fecha": muestra.get(x["id"], {}).get("fecha", "")})
    return sorted(filas, key=lambda f: f["id"])


def validar(filas):
    lotes = marcar_lotes(filas)
    res = []
    for f in filas:
        texto_p = RAIZ / "datos" / f["juzgado"] / "texto" / f"{f['rid']}.txt"
        texto = texto_p.read_text(encoding="utf-8") if texto_p.exists() else ""
        errores = errores_de_valores(f) if f["origen"] == "ia" else []
        literal = cita_literal(f["pasaje"], texto)
        if not normalizar(f["pasaje"]):
            errores.append("sin cita")
        elif not literal:
            errores.append("cita no literal en el texto")
        en_texto, cuadra = fraccion_en_texto(f["fraccion"], texto), fraccion_cuadra(f)
        if en_texto is False:
            errores.append("fracción no aparece en el texto")
        if cuadra is False:
            errores.append(f"fracción no cuadra con la causal ({f['fraccion']} ≠ {f['causal']})")
        alertas = alertas_de_reglas(f)
        lote, con = lotes.get(f["id"], (None, []))
        if lote:
            alertas.append("posible lote")
        vigente = f["origen"] == "regla" or f["libro"] == LIBRO_VIGENTE
        if not vigente:
            alertas.append("leída con libro anterior")
        res.append({"id": f["id"], "origen": f["origen"], "libro": f["libro"], "libro_vigente": vigente, "errores": errores,
                    "alertas": alertas, "cita_literal": literal, "fraccion_en_texto": en_texto, "fraccion_cuadra": cuadra,
                    "buscador": es_buscador(f), "lote": lote, "lote_con": con})
    return res


def kappa(pares):
    """Kappa de Cohen para pares (autor, IA)."""
    n = len(pares)
    if not n:
        return None
    po = sum(a == b for a, b in pares) / n
    ca, cb = Counter(a for a, _ in pares), Counter(b for _, b in pares)
    pe = sum(ca[k] * cb[k] for k in ca) / (n * n)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def concordancia(filas):
    archivo = RAIZ / "concordancia.csv"
    if not archivo.exists():
        return None
    por_id = {f["id"]: f for f in filas}
    llenas = [r for r in csv.DictReader(open(archivo, encoding="utf-8")) if r["sentido"].strip() and r["id"] in por_id]
    if not llenas:
        return None
    out = {"n": len(llenas), "desacuerdos": []}
    for campo, norma in (("sentido", str.lower), ("causal", str.upper)):
        pares = [(norma(r[campo].strip()), norma(por_id[r["id"]][campo] or "")) for r in llenas]
        out[campo] = {"acuerdo": sum(a == b for a, b in pares) / len(pares), "kappa": kappa(pares)}
        out["desacuerdos"] += [(r["id"], campo, a, b) for r, (a, b) in zip(llenas, pares) if a != b]
    return out


def main():
    filas = cargar()
    if not filas:
        raise SystemExit("No hay salidas en datos/ia/*/salidas: corre primero el paso 3.")
    res = validar(filas)
    SALIDA.write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in res), encoding="utf-8")

    ia = [r for r in res if r["origen"] == "ia"]
    print(f"{SALIDA.relative_to(RAIZ)}: {len(res)} filas ({len(ia)} de IA, {len(res) - len(ia)} por regla)\n")
    print("Observaciones por tipo:")
    tipos = Counter(re.sub(r" \(.*\)$| = .*$", "", e) for r in res for e in r["errores"])
    for t, n in tipos.most_common():
        print(f"  {n:4}  {t}")
    print(f"  filas sin ningún error: {sum(not r['errores'] for r in res)} de {len(res)}")
    print(f"  citas literales: {sum(r['cita_literal'] for r in res)} de {len(res)}")
    print(f"\nBuscadores: {sum(r['buscador'] for r in res)}")
    for j, n in sorted(Counter(r['id'].split('/')[0] for r in res if r['buscador']).items()):
        print(f"  {n:4}  {j}")
    print("\nAlertas:")
    for t, n in Counter(a for r in res for a in r["alertas"] if a != "posible lote").most_common() or [("ninguna", 0)]:
        print(f"  {n:4}  {t}")
    lotes = defaultdict(list)
    for r in res:
        if r["lote"]:
            lotes[r["lote"]].append(r["id"])
    print(f"\nPosibles lotes: {len(lotes)} grupos, {sum(map(len, lotes.values()))} filas")
    print("\nFilas por versión del libro:")
    for l, n in sorted(Counter(r["libro"] or "(regla, sin libro)" for r in res).items()):
        print(f"  {n:4}  {l}" + ("  ← vigente" if l == LIBRO_VIGENTE else ""))
    c = concordancia(filas)
    print("\nConcordancia humano–IA:")
    if not c:
        print("  pendiente: concordancia.csv no tiene respuestas todavía.")
    else:
        for campo in ("sentido", "causal"):
            print(f"  {campo}: acuerdo {c[campo]['acuerdo']:.0%} · kappa {c[campo]['kappa']:.2f}  (n = {c['n']})")
        for d in c["desacuerdos"]:
            print(f"  ✗ {d[0]}  {d[1]}: autor {d[2]!r} · IA {d[3]!r}")


if __name__ == "__main__":
    main()
