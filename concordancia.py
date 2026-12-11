"""Concordancia · muestra para codificar a ciegas.

    python concordancia.py ["Nombre oficial del juzgado" ...] [--n=20]

Sortea con la semilla de config.json n casos de las muestras de los juzgados indicados (si no se indica ninguno,
de todas las ya bajadas: datos/<juzgado>/muestra.jsonl), machotes incluidos, y escribe concordancia.csv con: id, liga, sentido, causal. Las dos últimas van vacías
para que el autor las llene leyendo la versión pública, sin ver lo que dijo la IA ni las reglas.
El id es el mismo que usan los lotes ("<juzgado>/R000"). No sobrescribe un concordancia.csv existente.
"""
import csv
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
CONFIG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
SALIDA = RAIZ / "concordancia.csv"


def slug(t):  # el mismo que paso1_bajar.py
    t = "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:80]


def main():
    n = int(next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--n=")), 20))
    if SALIDA.exists():
        sys.exit(f"{SALIDA.name} ya existe (puede tener tu codificación): no se sobrescribe.")
    juzgados = [a for a in sys.argv[1:] if not a.startswith("--")]
    archivos = ([RAIZ / "datos" / slug(j) / "muestra.jsonl" for j in juzgados] if juzgados
                else sorted((RAIZ / "datos").glob("*/muestra.jsonl")))
    for a in archivos:
        if not a.exists():
            sys.exit(f"No hay {a.relative_to(RAIZ)}: corre primero paso1_bajar.py")
    casos = []
    for archivo in sorted(archivos):
        for l in open(archivo, encoding="utf-8"):
            if l.strip():
                x = json.loads(l)
                casos.append({"id": f"{archivo.parent.name}/{x['id']}", "liga": x.get("url_version_publica") or ""})
    casos.sort(key=lambda c: c["id"])  # orden estable: mismo sorteo siempre
    elegidos = random.Random(CONFIG["semilla"]).sample(casos, n)
    with open(SALIDA, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "liga", "sentido", "causal"])
        w.writeheader()
        for c in elegidos:
            w.writerow({**c, "sentido": "", "causal": ""})
    sin_liga = sum(1 for c in elegidos if not c["liga"])
    print(f"{n} casos sorteados de {len(casos)} (semilla {CONFIG['semilla']}) → {SALIDA.name}"
          + (f" · {sin_liga} sin liga" if sin_liga else ""))


if __name__ == "__main__":
    main()
