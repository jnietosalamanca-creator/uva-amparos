"""PASO 3 · Lotes para la lectura con IA, por juzgado.

    python paso3_ia.py "Nombre oficial del juzgado" ["Otro juzgado" ...]   arma los lotes de esos juzgados
    python paso3_ia.py --estado                                            cuántos casos tiene ya leídos cada lote

Toma los casos de datos/<juzgado>/texto.jsonl que NO se resolvieron por machote y los reparte en lotes
de TAM_LOTE en datos/ia/<juzgado>/lotes/lote_001.jsonl, … Cada línea del lote:
    {"id": "<juzgado>/R000", "libro": "<8 car. del sha256 de prompt.md>", "texto": "<recorte>"}
Los lee otra sesión siguiendo AGENTES.md y escribe datos/ia/<juzgado>/salidas/lote_001.jsonl, una línea JSON
por caso, con los campos de prompt.md más "libro".
El orden de los casos se baraja con la semilla de config.json.
Si cambia prompt.md, cambia "libro": no se rearman lotes sobre salidas leídas con otro libro.
"""
import hashlib
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
PROMPT = RAIZ / "prompt.md"
IA = RAIZ / "datos" / "ia"
TAM_LOTE = 30


def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def slug(t):  # el mismo que paso1_bajar.py
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:80]


def libro():
    """Huella del libro de códigos: los primeros 8 caracteres del sha256 de prompt.md."""
    return hashlib.sha256(PROMPT.read_bytes()).hexdigest()[:8]


def armar(juzgado):
    huella, nombre = libro(), slug(juzgado)
    textos = RAIZ / "datos" / nombre / "texto.jsonl"
    if not textos.exists():
        sys.exit(f"No hay {textos.relative_to(RAIZ)}: corre primero paso1_bajar.py y paso2_texto.py")
    base = IA / nombre
    lotes, salidas = base / "lotes", base / "salidas"
    anterior = (base / "libro.txt").read_text().strip() if (base / "libro.txt").exists() else None
    if any(salidas.glob("*.jsonl")):
        if anterior != huella:
            sys.exit(f"{nombre}: prompt.md cambió ({anterior} → {huella}) y ya hay salidas leídas con el libro {anterior}.\n"
                     f"Guárdalas aparte (mueve {salidas.relative_to(RAIZ)}) antes de rearmar los lotes.")
        sys.exit(f"{nombre}: ya hay salidas; los lotes no se rearman para no desalinearlos.")
    casos = [{"id": f"{nombre}/{x['id']}", "libro": huella, "texto": x["recorte"]} for x in leer(textos) if x["recorte"]]
    random.Random(CONFIG["semilla"]).shuffle(casos)
    lotes.mkdir(parents=True, exist_ok=True)
    salidas.mkdir(parents=True, exist_ok=True)
    for viejo in lotes.glob("lote_*.jsonl"):
        viejo.unlink()
    for k in range(0, len(casos), TAM_LOTE):
        with open(lotes / f"lote_{k // TAM_LOTE + 1:03d}.jsonl", "w", encoding="utf-8") as f:
            for c in casos[k:k + TAM_LOTE]:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (base / "libro.txt").write_text(huella + "\n")
    (base / f"prompt_{huella}.md").write_bytes(PROMPT.read_bytes())  # copia exacta del libro con que se arman
    print(f"{juzgado}: {len(casos)} casos en {-(-len(casos) // TAM_LOTE)} lotes · libro {huella} · {lotes.relative_to(RAIZ)}/")


def estado():
    huella = libro()
    for lote in sorted(IA.glob("*/lotes/lote_*.jsonl")):
        n = len(leer(lote))
        salida = leer(lote.parent.parent / "salidas" / lote.name)
        otros = sum(1 for s in salida if s.get("libro") != huella)
        print(f"{lote.parent.parent.name[:40]} {lote.name}: {len(salida)}/{n} leídos" + (f" · {otros} con otro libro" if otros else ""))


if __name__ == "__main__":
    if "--estado" in sys.argv:
        estado()
    else:
        juzgados = [a for a in sys.argv[1:] if not a.startswith("--")]
        if not juzgados:
            sys.exit(__doc__)
        for j in juzgados:
            armar(j)
