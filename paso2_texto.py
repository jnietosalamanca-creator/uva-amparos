"""PASO 2 · Texto, machotes y recorte (sin IA).

    python paso2_texto.py [--rehacer]

Para cada datos/<juzgado>/muestra.jsonl:
  1. Convierte el documento (PDF, .docx o .doc) a texto; si no hay documento, usa la síntesis.
  2. Limpia sellos de firma y el bloque de evidencia criptográfica.
  3. Resuelve por regla los machotes (reglas_texto.json) y guarda como pasaje la frase que activó la regla.
  4. A los demás les arma un recorte de hasta N caracteres: inicio + frases del acto o de la procedencia
     + resolutivos desde el último "RESUELVE".
Salida: datos/<juzgado>/texto.jsonl y el texto limpio completo en datos/<juzgado>/texto/R000.txt.
Reanudable: salta los id ya hechos. --rehacer vuelve a procesar todo (por ejemplo, si cambian las reglas).
"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from pypdf import PdfReader

RAIZ = Path(__file__).resolve().parent
REGLAS = json.loads((RAIZ / "reglas_texto.json").read_text(encoding="utf-8"))
LIMPIEZA, MACHOTES, RECORTE = REGLAS["limpieza"], REGLAS["machotes"], REGLAS["recorte"]
SELLOS = [re.compile(p) for p in LIMPIEZA["sellos"]]
CORTAR = [re.compile(p) for p in LIMPIEZA["cortar_desde"]]  # distingue mayúsculas salvo (?i) en el patrón
REGLAS_MACHOTE = [(r["codigo"], re.compile(r["patron"], re.I)) for r in MACHOTES["reglas"]]
EXCLUIR = re.compile(MACHOTES["excluir_si_el_pasaje_dice"], re.I)
RESUELVE = re.compile(RECORTE["resolutivos"])  # distingue mayúsculas: el rubro va en mayúsculas
FIN_SECCION = re.compile(RECORTE["fin_seccion"])  # distingue mayúsculas
DECISION_AUTO = re.compile(RECORTE["decision_auto"], re.I)
PRIORITARIAS = re.compile("|".join(f"(?:{p})" for p in RECORTE["frases_prioritarias"]), re.I)
FRASES = re.compile("|".join(f"(?:{p})" for p in RECORTE["frases_prioritarias"] + RECORTE["frases"]), re.I)
SEPARADOR = " […] "


def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


# ── 1. Documento → texto ──────────────────────────────────────────────────────
def a_texto(ruta):
    if ruta.suffix == ".pdf":
        return "\n".join((p.extract_text() or "") for p in PdfReader(str(ruta)).pages)
    if ruta.suffix in (".docx", ".doc"):  # textutil viene con macOS
        r = subprocess.run(["/usr/bin/textutil", "-convert", "txt", "-stdout", str(ruta)], capture_output=True, timeout=120)
        return r.stdout.decode("utf-8", "replace")
    return ""


# ── 2. Limpieza ───────────────────────────────────────────────────────────────
def limpiar(t):
    t = t.replace("\r", "")
    for p in SELLOS:
        t = p.sub("", t)
    for p in CORTAR:
        m = p.search(t)
        if m:
            t = t[:m.start()]
    return re.sub(r"\s+", " ", t).strip()


# ── 3. Machotes ───────────────────────────────────────────────────────────────
def oracion(t, ini, fin, ventana):
    """La oración que contiene t[ini:fin]; si es muy larga, una ventana alrededor."""
    a = max(t.rfind(". ", 0, ini), t.rfind("; ", 0, ini))
    a = 0 if a < 0 else a + 2
    b = min([x for x in (t.find(". ", fin), t.find("; ", fin)) if x >= 0] or [len(t)])
    b = min(b + 1, len(t))
    if b - a > 2 * ventana:
        a, b = max(a, ini - ventana), min(b, fin + ventana)
    return a, b


def machote(t):
    """Devuelve (código, pasaje) si una regla de machote aplica; si no, (None, None)."""
    if MACHOTES["solo_si_no_hay_resuelve"] and RESUELVE.search(t):
        return None, None
    for codigo, p in REGLAS_MACHOTE:
        for m in p.finditer(t):
            a, b = oracion(t, m.start(), m.end(), 300)
            pasaje = t[a:b]
            if not EXCLUIR.search(pasaje):
                return codigo, pasaje
    return None, None


# ── 4. Recorte ────────────────────────────────────────────────────────────────
def recorte(t):
    maximo = RECORTE["maximo"]
    if len(t) <= maximo:
        return t
    # Resolutivos: desde el último RESUELVE; en autos, desde la oración de la última decisión; si no, el final
    ultimos = list(RESUELVE.finditer(t))
    decisiones = [] if ultimos else list(DECISION_AUTO.finditer(t))
    if ultimos:
        ini_res = ultimos[-1].start()
    elif decisiones:
        ini_res = oracion(t, decisiones[-1].start(), decisiones[-1].end(), RECORTE["ventana"])[0]
    else:
        ini_res = max(0, len(t) - RECORTE["final_sin_resuelve"])
    resolutivos = t[ini_res:ini_res + RECORTE["resolutivos_max"]]
    # Inicio
    fin_ini = min(RECORTE["inicio"], ini_res)
    inicio = t[:fin_ini]
    # Frases del acto o de la procedencia, sin encimarse; cada tramo recuerda si es prioritario
    presupuesto = maximo - len(inicio) - len(resolutivos) - 2 * len(SEPARADOR)
    tramos = []
    for m in FRASES.finditer(t, fin_ini, ini_res):
        a, b = oracion(t, m.start(), m.end(), RECORTE["ventana"])
        if b - a < RECORTE["titulo_max"]:  # es un título: lo que importa viene después, hasta el siguiente considerando
            tope = b + RECORTE["tras_titulo"]
            sig = FIN_SECCION.search(t, b, tope)
            if sig:
                b = sig.start()
            else:
                fin = t.find(". ", tope - 300, tope)
                b = tope if fin < 0 else fin + 1
        a, b = max(a, fin_ini), min(b, ini_res)
        prioritario = bool(PRIORITARIAS.match(t, m.start()))
        if tramos and a <= tramos[-1][1]:
            tramos[-1][1] = max(tramos[-1][1], b)
            tramos[-1][2] = tramos[-1][2] or prioritario
        else:
            tramos.append([a, b, prioritario])
    # Si no cabe todo: primero los prioritarios (precisión del acto y procedencia), luego los demás; un tramo que no cabe se salta
    elegidos = []
    for prioridad in (True, False):
        for a, b, proc in tramos:
            costo = b - a + len(SEPARADOR)
            if proc == prioridad and costo <= presupuesto:
                elegidos.append((a, b))
                presupuesto -= costo
    medio = [t[a:b] for a, b in sorted(elegidos)]  # en el orden del documento
    partes = [inicio] + medio + [resolutivos]
    return SEPARADOR.join(p for p in partes if p)


# ── Programa principal ────────────────────────────────────────────────────────
def procesar(carpeta, rehacer):
    salida = carpeta / "texto.jsonl"
    if rehacer and salida.exists():
        salida.unlink()
    hechas = {r["id"] for r in leer(salida)}
    (carpeta / "texto").mkdir(exist_ok=True)
    nuevos = 0
    for r in leer(carpeta / "muestra.jsonl"):
        if r["id"] in hechas:
            continue
        bruto, fuente = "", "documento"
        if r.get("documento") and (carpeta / r["documento"]).exists():
            try:
                bruto = a_texto(carpeta / r["documento"])
            except Exception as e:  # PDF dañado o sin texto: se cae a la síntesis
                print(f"   {r['id']}: no se pudo leer el documento ({e})")
        if len(bruto.strip()) < 200:
            bruto, fuente = r.get("sintesis") or "", "sintesis"
        t = limpiar(bruto)
        (carpeta / "texto" / f"{r['id']}.txt").write_text(t, encoding="utf-8")
        codigo, pasaje = machote(t)
        linea = {"id": r["id"], "juzgado": r["juzgado"], "expediente": r["expediente"], "fuente": fuente,
                 "caracteres": len(t), "machote": codigo, "pasaje": pasaje,
                 "recorte": None if codigo else recorte(t)}
        with open(salida, "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        nuevos += 1
    filas = leer(salida)
    por_machote = {}
    for x in filas:
        if x["machote"]:
            por_machote[x["machote"]] = por_machote.get(x["machote"], 0) + 1
    print(f"{carpeta.name}: {len(filas)} textos ({nuevos} nuevos) · machote {sum(por_machote.values())} {por_machote} · "
          f"desde síntesis {sum(1 for x in filas if x['fuente'] == 'sintesis')}")


def main():
    rehacer = "--rehacer" in sys.argv
    carpetas = sorted(p.parent for p in (RAIZ / "datos").glob("*/muestra.jsonl"))
    if not carpetas:
        sys.exit("No hay datos/<juzgado>/muestra.jsonl: corre primero paso1_bajar.py")
    for c in carpetas:
        procesar(c, rehacer)


if __name__ == "__main__":
    main()
