"""PASO 3 · Lotes para la lectura con IA.

    python paso3_ia.py            arma los lotes
    python paso3_ia.py --estado   cuántos lotes hay y cuántos ya tienen salida

Toma los casos de datos/<juzgado>/texto.jsonl que NO se resolvieron por machote y los reparte
en lotes de TAM_LOTE en datos/ia/lotes/lote_001.jsonl, … Cada línea del lote:
    {"id": "<juzgado>/R000", "libro": "<8 car. del sha256 de prompt.md>", "texto": "<recorte>"}
Los lee otra sesión siguiendo AGENTES.md y escribe datos/ia/salidas/lote_001.jsonl, una línea JSON por caso,
con los campos de prompt.md más "libro".
El orden de los casos se baraja con la semilla de config.json, para que cada lote mezcle juzgados.
Si cambia prompt.md, cambia "libro": los lotes se rearman y las salidas viejas no se mezclan con las nuevas.
"""
import hashlib
import json
import random
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
PROMPT = RAIZ / "prompt.md"
IA = RAIZ / "datos" / "ia"
TAM_LOTE = 30


def leer(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()] if Path(p).exists() else []


def libro():
    """Huella del libro de códigos: los primeros 8 caracteres del sha256 de prompt.md."""
    return hashlib.sha256(PROMPT.read_bytes()).hexdigest()[:8]


def armar():
    huella = libro()
    lotes, salidas = IA / "lotes", IA / "salidas"
    anterior = (IA / "libro.txt").read_text().strip() if (IA / "libro.txt").exists() else None
    if anterior and anterior != huella and any(salidas.glob("*.jsonl")):
        sys.exit(f"prompt.md cambió ({anterior} → {huella}) y ya hay salidas leídas con el libro {anterior}.\n"
                 f"Guárdalas aparte (mueve datos/ia/salidas) antes de rearmar los lotes.")
    casos = []
    for archivo in sorted((RAIZ / "datos").glob("*/texto.jsonl")):
        for x in leer(archivo):
            if x["recorte"]:
                casos.append({"id": f"{archivo.parent.name}/{x['id']}", "libro": huella, "texto": x["recorte"]})
    if not casos:
        sys.exit("No hay recortes: corre primero paso2_texto.py")
    random.Random(CONFIG["semilla"]).shuffle(casos)
    lotes.mkdir(parents=True, exist_ok=True)
    salidas.mkdir(parents=True, exist_ok=True)
    for viejo in lotes.glob("lote_*.jsonl"):
        viejo.unlink()
    for k in range(0, len(casos), TAM_LOTE):
        with open(lotes / f"lote_{k // TAM_LOTE + 1:03d}.jsonl", "w", encoding="utf-8") as f:
            for c in casos[k:k + TAM_LOTE]:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
    (IA / "libro.txt").write_text(huella + "\n")
    (IA / f"prompt_{huella}.md").write_bytes(PROMPT.read_bytes())  # copia exacta del libro con que se arman
    print(f"{len(casos)} casos en {-(-len(casos) // TAM_LOTE)} lotes de {TAM_LOTE} · libro {huella} · datos/ia/lotes/")


def estado():
    huella = libro()
    for lote in sorted((IA / "lotes").glob("lote_*.jsonl")):
        n = len(leer(lote))
        salida = leer(IA / "salidas" / lote.name)
        otros = sum(1 for s in salida if s.get("libro") != huella)
        print(f"{lote.name}: {len(salida)}/{n} leídos" + (f" · {otros} con otro libro" if otros else ""))


if __name__ == "__main__":
    estado() if "--estado" in sys.argv else armar()
