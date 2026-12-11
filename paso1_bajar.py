"""PASO 1 · Bajar del OAJ (sin IA).

    python paso1_bajar.py "Nombre oficial del juzgado" ["Otro juzgado" ...] [--n=300] [--max=K]

Por cada juzgado guarda en datos/<juzgado>/:
  listado.jsonl   todas las resoluciones del tipo de asunto de config.json, con fecha >= desde
  muestra.jsonl   n resoluciones sorteadas con la semilla, con síntesis completa y liga a la versión pública
  docs/R000.pdf   el documento completo (no se sube a git)

Los juzgados se escriben con su nombre oficial (el del catálogo del buscador).
config.json fija la fecha de inicio, la semilla, el tipo de asunto y n.
--max=K procesa solo las primeras K de la muestra (para probar). Todo es reanudable:
si se corta, se vuelve a correr y sigue donde iba.
"""
import base64
import json
import random
import re
import sys
import time
import unicodedata
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))

# ── Fuente: API pública del Buscador de Sentencias del OAJ ────────────────────
API = "https://apisise.cjf.gob.mx"
# Credenciales genéricas y anónimas que el propio buscador entrega a cualquier visitante (no son secretas)
CLIENTE = {"ClientID": "CJF_DGETD_BSS_Gen", "ClientSecret": "NpyYcnNt62j8Et5+&J4gFnwgHAYV#Vzt",
           "data": {"IdPerspectiva": "EXT", "NombreUsuario": "generico", "idOrgano": "",
                    "IdSistemaCredGen": "9", "IdEmpleado": "", "IdCargo": ""}}
LOGIN_DOC = "https://serviciossige.oaj.gob.mx/wsConfiguration/api/Login/Safe/System"
BASIC_DOC = "Basic QlNfU0lTRTpzQDVHXkZ2dWF+WypnWnhOdU1VK0JMdw=="  # también genérica y pública
URL_DOC = "https://serviciosvistaee.cjf.gob.mx/wsSentenceFinder/api/Sentencia"
CAMPOS_CATALOGO = ("Estado", "Ciudad", "OrganoTipo", "CircuitoRegion", "EspecialidadOrgano",
                   "OrganoNombreOficial", "Materia", "TipoAsunto")

sesion = requests.Session()
sesion.headers["User-Agent"] = "Mozilla/5.0 (uva-amparos)"
_ultima = 0.0
_token_vence = 0.0


# ── Una petición a la vez, con pausa ──────────────────────────────────────────
def pausa():
    """Servidor público: 1.5–2 s entre una petición y la siguiente."""
    global _ultima
    espera = _ultima + random.uniform(1.5, 2.0) - time.monotonic()
    if espera > 0:
        time.sleep(espera)
    _ultima = time.monotonic()


def token():
    """Token anónimo del buscador; dura 8 h, se renueva antes."""
    global _token_vence
    if time.time() > _token_vence:
        pausa()
        r = sesion.put(f"{API}/IdentityManager/token/", json=CLIENTE, timeout=60)
        r.raise_for_status()
        sesion.headers["Authorization"] = "Bearer " + r.json()["token"]
        _token_vence = time.time() + 7 * 3600


def pedir(ruta, cuerpo, intentos=3):
    """POST a la API; devuelve "data". Reintenta si el servidor falla (con pausas más largas)."""
    for i in range(intentos):
        token()
        pausa()
        try:
            r = sesion.post(f"{API}/{ruta}", json=cuerpo, timeout=90)
            if r.status_code == 401:
                global _token_vence
                _token_vence = 0
                continue
            r.raise_for_status()
            return r.json()["data"]
        except (requests.RequestException, ValueError) as e:
            if i == intentos - 1:
                raise
            print(f"   (reintento tras error: {e})", flush=True)
            time.sleep(10 * (i + 1))


# ── Herramientas pequeñas ─────────────────────────────────────────────────────
def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def slug(t):
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:80]


def fecha_iso(f):
    """El OAJ da dd-mm-aaaa; se guarda como aaaa-mm-dd para comparar y ordenar."""
    f = f or ""
    return f"{f[6:10]}-{f[3:5]}-{f[0:2]}" if len(f) == 10 else ""


def clave(x):
    """Identifica una resolución: expediente (NEUN) + orden de la síntesis + número de orden."""
    return (x["AsuntoNeunId"], x.get("SintesisOrden") or 0, x.get("NumeroOrden") or 0)


def extension(b):
    if b[:4] == b"%PDF":
        return "pdf"
    if b[:2] == b"PK":
        return "docx"
    if b[:4] == b"\xd0\xcf\x11\xe0":
        return "doc"
    return "bin"


# ── 1. Listado ────────────────────────────────────────────────────────────────
def nombre_en_catalogo(juzgado):
    """Confirma que el nombre oficial existe en el catálogo del buscador (coincidencia exacta)."""
    cat = pedir("bss/por-sentencia/catalogos/", {c: -1 for c in CAMPOS_CATALOGO})
    nombres = {o["value"] for o in cat["organo"]}
    if juzgado not in nombres:
        parecidos = [n for n in nombres if slug(juzgado)[:30] in slug(n)][:5]
        sys.exit(f"No está en el catálogo: {juzgado}\n¿Quisiste decir?: {parecidos}")


def bajar_listado(juzgado, carpeta):
    """Lee TODAS las páginas: el OAJ no ordena estrictamente por fecha, así que no se puede cortar antes.
    Guarda página por página en listado_paginas.jsonl para poder reanudar."""
    parcial = carpeta / "listado_paginas.jsonl"
    hechas = {p["pagina"]: p for p in leer(parcial)}
    filtros = {"OrganoNombreOficial": [juzgado], "TipoAsunto": CONFIG["tipo_asunto"]}
    pagina, total = 1, None
    while True:
        if pagina not in hechas:
            d = pedir("bss/por-sentencia/buscar/", {"FiltrosPrimarios": filtros, "Paginate": {"page": pagina, "size": 25}})
            hechas[pagina] = {"pagina": pagina, "total_paginas": d["paginate"]["total_pages"],
                              "siguiente": d["paginate"].get("next_page"), "filas": d["datosTabla"]}
            with open(parcial, "a", encoding="utf-8") as f:
                f.write(json.dumps(hechas[pagina], ensure_ascii=False) + "\n")
        total = hechas[pagina]["total_paginas"]
        if pagina % 20 == 0 or pagina == total:
            print(f"   listado: página {pagina} de {total}", flush=True)
        if not hechas[pagina]["siguiente"]:
            break
        pagina += 1

    # Une, quita repetidos, filtra por fecha y ordena de forma estable (para que el sorteo sea replicable)
    unicas = {}
    for p in hechas.values():
        for x in p["filas"]:
            unicas[clave(x)] = x
    filas = [x for x in unicas.values()
             if fecha_iso(x.get("FechaDeLaSentencia")) >= CONFIG["desde"] and x.get("TipoAsunto") in CONFIG["tipo_asunto"]]
    filas.sort(key=clave)
    with open(carpeta / "listado.jsonl", "w", encoding="utf-8") as f:
        for x in filas:
            f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(f"   listado: {len(unicas)} resoluciones de {CONFIG['tipo_asunto']}, {len(filas)} desde {CONFIG['desde']}")
    return filas


# ── 2. Síntesis y documento ───────────────────────────────────────────────────
def bajar_sintesis(x):
    d = pedir("bss/sintesis/", {"AsuntoNeunId": x["AsuntoNeunId"], "SintesisOrden": x.get("SintesisOrden")})
    return (d.get("Sintesis") or "") if isinstance(d, dict) else (d or "")


def bajar_documento(x):
    """Login por documento (da un token) → el documento llega en base64 o como liga a la versión pública.
    Devuelve (bytes o None, liga o None)."""
    pausa()
    login = requests.post(LOGIN_DOC, headers={"Authorization": BASIC_DOC}, timeout=60, json={
        "System": "5", "IdUser": "0", "IdPerspectiva": "EXT", "NombreUsuario": "Generico", "IdOrgano": "0",
        "Neun": str(x["AsuntoNeunId"]), "Modulo": "2", "SintesisOrden": str(x.get("SintesisOrden")),
        "NumeroOrden": str(x.get("NumeroOrden"))}).json()
    if not login.get("token"):
        return None, None
    pausa()
    d = requests.get(URL_DOC, headers={"Authorization": "Bearer " + login["token"]}, timeout=90).json().get("data") or {}
    liga = d.get("sURLVesionPublica") or None
    if d.get("fileBase64"):
        return base64.b64decode(d["fileBase64"]), liga
    if liga:
        pausa()
        r = requests.get(liga, timeout=180)
        return (r.content if r.ok and r.content else None), liga
    return None, liga


def bajar_muestra(juzgado, carpeta, listado, n, maximo):
    # Mismo listado + misma semilla + mismo n → misma muestra, en el mismo orden
    muestra = random.Random(CONFIG["semilla"]).sample(listado, min(n, len(listado)))[:maximo]
    archivo = carpeta / "muestra.jsonl"
    # Si se cambia n, semilla o fecha, el sorteo es otro: no se mezcla con una muestra ya empezada
    diseno = {"n": n, "semilla": CONFIG["semilla"], "desde": CONFIG["desde"], "tipo_asunto": CONFIG["tipo_asunto"]}
    meta = carpeta / "muestra_diseno.json"
    if archivo.exists() and meta.exists() and json.loads(meta.read_text(encoding="utf-8")) != diseno:
        sys.exit(f"La muestra de {carpeta.name} se sorteó con otro diseño ({meta.read_text(encoding='utf-8')}). "
                 "Bórrala (muestra.jsonl, muestra_diseno.json y docs/) para volver a sortear.")
    meta.write_text(json.dumps(diseno, ensure_ascii=False), encoding="utf-8")
    hechas = {r["id"] for r in leer(archivo)}
    (carpeta / "docs").mkdir(exist_ok=True)
    for i, x in enumerate(muestra):
        rid = f"R{i:03d}"
        if rid in hechas:
            continue
        sintesis = bajar_sintesis(x)
        try:
            doc, liga = bajar_documento(x)
        except (requests.RequestException, ValueError) as e:
            print(f"   {rid}: error al bajar el documento ({e})", flush=True)
            doc, liga = None, None
        ruta_doc = None
        if doc:
            ruta_doc = f"docs/{rid}.{extension(doc)}"
            (carpeta / ruta_doc).write_bytes(doc)
        dg = x.get("DatosGenerales") or {}
        linea = {"id": rid, "juzgado": juzgado, "expediente": x.get("NumeroAlias"),
                 "neun": x["AsuntoNeunId"], "sintesis_orden": x.get("SintesisOrden"), "numero_orden": x.get("NumeroOrden"),
                 "fecha": fecha_iso(x.get("FechaDeLaSentencia")), "tipo_asunto": x.get("TipoAsunto"),
                 "titular": dg.get("Titular"), "tema_juzgado": (x.get("Tema") or "").strip(),
                 "url_version_publica": liga, "documento": ruta_doc, "sintesis": sintesis}
        with open(archivo, "a", encoding="utf-8") as f:
            f.write(json.dumps(linea, ensure_ascii=False) + "\n")
        print(f"   {rid} · exp. {linea['expediente']} · {linea['fecha']} · síntesis {len(sintesis)} car. · "
              f"documento {ruta_doc or 'NO'} · liga {'sí' if liga else 'no'}", flush=True)


# ── Programa principal ────────────────────────────────────────────────────────
def main():
    juzgados = [a for a in sys.argv[1:] if not a.startswith("--")]
    opciones = dict(a[2:].split("=", 1) for a in sys.argv[1:] if a.startswith("--") and "=" in a)
    if not juzgados:
        sys.exit(__doc__)
    n = int(opciones.get("n", CONFIG["n_por_juzgado"]))
    maximo = int(opciones.get("max", n))
    for juzgado in juzgados:
        print(f"\n== {juzgado}")
        carpeta = RAIZ / "datos" / slug(juzgado)
        carpeta.mkdir(parents=True, exist_ok=True)
        listado = leer(carpeta / "listado.jsonl")
        if not listado:
            nombre_en_catalogo(juzgado)
            listado = bajar_listado(juzgado, carpeta)
        print(f"1. listado: {len(listado)} resoluciones desde {CONFIG['desde']}")
        print(f"2. muestra: {min(n, len(listado))} sorteadas (semilla {CONFIG['semilla']}), se procesan {min(maximo, n, len(listado))}")
        bajar_muestra(juzgado, carpeta, listado, n, maximo)
        print(f"Listo: {carpeta.relative_to(RAIZ)}")


if __name__ == "__main__":
    main()
