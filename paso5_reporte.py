"""PASO 5 · Reporte (sin IA).

    python paso5_reporte.py

Genera reporte.html: una sola página estática, sin servidor ni librerías externas, con los datos dentro como JSON.
Lee:
  datos/ia/<juzgado>/salidas/*.jsonl   lo que leyó la IA (paso 3), para cada juzgado que ya tenga salidas
  datos/<juzgado>/texto.jsonl          los machotes resueltos por regla (paso 2)
  datos/<juzgado>/muestra.jsonl        expediente, fecha y liga a la versión pública (paso 1)
  datos/validacion.jsonl               (opcional) {"id": "<juzgado>/R000", "cita_literal": true|false}; sin él, toda cita
                                       se marca "por revisar"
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


def nombre_corto(juzgado):
    m = re.match(r"Juzgado (\w+) de Distrito", juzgado)
    return f"Juzgado {m.group(1)}" if m else juzgado


def casos_y_juzgados():
    validacion = {v["id"]: bool(v.get("cita_literal")) for v in leer(RAIZ / "datos" / "validacion.jsonl")}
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
        juzgados.append({"nombre": next(iter(muestra.values()))["juzgado"], "corto": nombre_corto(next(iter(muestra.values()))["juzgado"])})

        def base(rid):
            m = muestra[rid]
            return {"j": j, "x": m.get("expediente") or "", "f": m.get("fecha") or "", "u": m.get("url_version_publica") or "",
                    "v": validacion.get(f"{nombre}/{rid}")}

        for s in salidas:  # lectura de la IA
            rid = s["id"].split("/", 1)[1]
            libros[s.get("libro", "")] += 1
            es_busc = s["tema"] == buscador["tema"] and s["causal"] == buscador["causal"]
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
        "reglas": {k: REGLAS[k] for k in ("marca", "marca_larga", "subtitulo", "grupos", "etiquetas_grupo", "etiquetas_sentido",
                                          "etiquetas_tema", "etiquetas_causal", "etiquetas_efectos", "articulo_no_presentada")},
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


PLANTILLA = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITULO__</title>
<style>
:root{--tinta:#1d2327;--suave:#5c6670;--linea:#dfe3e6;--fondo:#f7f7f5;--papel:#fff;
--concede:#2f7d5b;--niega:#b4532a;--nofondo:#7a8691;--mixto:#c9a227;--acento:#24435f}
*{box-sizing:border-box}
body{margin:0;background:var(--fondo);color:var(--tinta);font:17px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
header{background:var(--acento);color:#fff;padding:18px 16px 16px}
header .marca{font-weight:800;font-size:28px;letter-spacing:.06em;line-height:1}
header .larga{font-size:15px;opacity:.9;margin-top:2px}
header .sub{font-size:13px;opacity:.75;margin-top:8px}
main{max-width:760px;margin:0 auto;padding:16px}
.filtros{display:grid;gap:10px;background:var(--papel);border:1px solid var(--linea);border-radius:10px;padding:14px}
label{font-size:13px;color:var(--suave);font-weight:600;display:block;margin-bottom:4px}
select{width:100%;font:inherit;font-size:16px;padding:10px;border:1px solid #c6ccd1;border-radius:8px;background:#fff;color:var(--tinta)}
.interruptor{display:flex;align-items:center;gap:10px;font-size:15px;cursor:pointer;user-select:none}
.interruptor input{width:20px;height:20px;accent-color:var(--acento)}
.nota{font-size:13px;color:var(--suave)}
h2{font-size:19px;margin:26px 0 10px}
.resumen{background:var(--papel);border:1px solid var(--linea);border-radius:10px;padding:14px;margin-top:14px}
.n{font-size:14px;color:var(--suave);margin-bottom:8px}
.barra{display:flex;height:30px;border-radius:6px;overflow:hidden;background:#eceff1}
.barra div{height:100%}
.leyenda{display:grid;gap:6px;margin-top:12px}
.fila{display:flex;align-items:baseline;gap:8px;font-size:16px}
.punto{width:12px;height:12px;border-radius:3px;flex:none;transform:translateY(1px)}
.fila .cifra{margin-left:auto;font-variant-numeric:tabular-nums;font-weight:600;text-align:right}
.fila .ic{display:block;font-weight:400;font-size:12px;color:var(--suave)}
details{background:var(--papel);border:1px solid var(--linea);border-radius:10px;margin:8px 0}
summary{list-style:none;cursor:pointer;padding:12px 14px;display:flex;gap:10px;align-items:baseline}
summary::-webkit-details-marker{display:none}
summary::before{content:"▸";color:var(--suave);flex:none}
details[open]>summary::before{content:"▾"}
summary .razon{font-weight:600}
summary .art{display:block;font-size:13px;color:var(--suave);font-weight:400}
summary .cuenta{margin-left:auto;font-variant-numeric:tabular-nums;color:var(--suave);white-space:nowrap}
.casos{padding:0 14px 6px}
.caso{border-top:1px solid var(--linea);padding:12px 0}
.caso .cab{font-size:13px;color:var(--suave);display:flex;flex-wrap:wrap;gap:4px 12px}
.paso{margin-top:8px}
.paso b{display:block;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--suave)}
blockquote{margin:4px 0 0;padding:8px 12px;border-left:3px solid var(--acento);background:#f3f5f7;font-family:Georgia,"Times New Roman",serif;font-size:16px}
.sello{display:inline-block;font-size:12px;font-weight:600;padding:2px 8px;border-radius:99px;margin-top:8px}
.sello.ok{background:#e3f1ea;color:#1f5a40}
.sello.rev{background:#fbefd9;color:#7a5410}
.etq{font-size:12px;background:#eceff1;border-radius:4px;padding:1px 6px}
a{color:var(--acento)}
.vacio{color:var(--suave);font-style:italic;padding:8px 0}
footer{max-width:760px;margin:30px auto 0;padding:16px;border-top:1px solid var(--linea);font-size:14px;color:var(--suave)}
footer p{margin:6px 0}
@media(min-width:640px){.filtros{grid-template-columns:1fr 1fr}.filtros .interruptor,.filtros .nota{grid-column:1/-1}}
</style>
</head>
<body>
<header><div class="marca" id="marca"></div><div class="larga" id="larga"></div><div class="sub" id="sub"></div></header>
<main>
  <div class="filtros">
    <div><label for="selJ">Juzgado</label><select id="selJ"></select></div>
    <div><label for="selT">Tipo de acto reclamado</label><select id="selT"></select></div>
    <label class="interruptor"><input type="checkbox" id="busc"> Incluir amparos buscadores</label>
    <div class="nota" id="notaBusc"></div>
  </div>
  <div class="resumen">
    <div class="n" id="n"></div>
    <div class="barra" id="barra" role="img"></div>
    <div class="leyenda" id="leyenda"></div>
    <div class="nota" id="fuera" style="margin-top:10px"></div>
  </div>
  <div id="razones"></div>
</main>
<footer id="pie"></footer>
<script type="application/json" id="datos">__DATOS__</script>
<script>
(function(){
"use strict";
var D=JSON.parse(document.getElementById("datos").textContent), R=D.reglas;
var COLOR={concede:"var(--concede)",niega:"var(--niega)",no_fondo:"var(--nofondo)",mixto:"var(--mixto)"};
var ORDEN=["concede","niega","no_fondo","mixto"];
function el(tag,cls,txt){var e=document.createElement(tag);if(cls)e.className=cls;if(txt!=null)e.textContent=txt;return e;}
function grupo(s){for(var g in R.grupos){if(R.grupos[g].indexOf(s)>=0)return g;}return "fuera";}
function pct(x){return Math.round(x*100)+" %";}
function wilson(k,n){if(!n)return[0,0];var z=D.z,p=k/n,d=1+z*z/n,c=(p+z*z/(2*n))/d,h=z*Math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d;return[Math.max(0,c-h),Math.min(1,c+h)];}
function etqTema(t){return R.etiquetas_tema[t]||t;}

document.getElementById("marca").textContent=R.marca;
document.getElementById("larga").textContent=R.marca_larga;
document.getElementById("sub").textContent=R.subtitulo;

var selJ=document.getElementById("selJ"), selT=document.getElementById("selT"), busc=document.getElementById("busc");
selJ.appendChild(new Option("Todos los juzgados","todos"));
D.juzgados.forEach(function(j,i){selJ.appendChild(new Option(j.corto,String(i)));});
var temas={};D.casos.forEach(function(c){temas[c.t]=(temas[c.t]||0)+1;});
selT.appendChild(new Option("Todos los actos","todos"));
Object.keys(R.etiquetas_tema).forEach(function(t){if(temas[t])selT.appendChild(new Option(etqTema(t),t));});

function filtrar(){
  var j=selJ.value,t=selT.value,b=busc.checked;
  return D.casos.filter(function(c){return (j==="todos"||String(c.j)===j)&&(t==="todos"||c.t===t)&&(b||!c.b);});
}

function tarjeta(c){
  var d=el("div","caso"), cab=el("div","cab");
  cab.appendChild(el("span",null,"Exp. "+(c.x||"s/n")));
  if(c.f)cab.appendChild(el("span",null,c.f.split("-").reverse().join("-")));
  if(selJ.value==="todos")cab.appendChild(el("span",null,D.juzgados[c.j].corto));
  if(c.b)cab.appendChild(el("span","etq","buscador"));
  if(c.r==="regla")cab.appendChild(el("span","etq","regla"));
  d.appendChild(cab);
  function paso(t,v,q){var p=el("div","paso");p.appendChild(el("b",null,t));p.appendChild(el(q?"blockquote":"div",null,v));d.appendChild(p);}
  paso("Acto fijado por el juzgado",c.a==="NO_CONSTA"?"No consta en el texto":c.a);
  var sent=R.etiquetas_sentido[c.s]||c.s;
  if(c.c&&c.c!=="NO_CONSTA")sent+=" · "+(R.etiquetas_causal[c.c]||c.c)+(c.fr?" ("+c.fr+")":"");
  if(c.e&&c.e!=="NO_CONSTA")sent+=" · "+(R.etiquetas_efectos[c.e]||c.e);
  paso("Sentido",sent);
  if(c.m&&c.m!=="NO_CONSTA")paso("Motivo",c.m);
  if(c.p)paso("Cita textual",c.p,true);
  var s=el("span","sello "+(c.v===true?"ok":"rev"),c.v===true?"✓ cita verificada: literal en la sentencia":"cita por revisar");
  d.appendChild(s);
  if(c.u){var a=el("a",null,"Ver la sentencia en el OAJ ↗");a.href=c.u;a.target="_blank";a.rel="noopener noreferrer";var p=el("div","paso");p.appendChild(a);d.appendChild(p);}
  return d;
}

function bloque(cont,titulo,grupos){
  if(!grupos.length)return;
  cont.appendChild(el("h2",null,titulo));
  grupos.forEach(function(g){
    var det=el("details"), sum=el("summary"), raz=el("span","razon",g.etiqueta);
    if(g.art)raz.appendChild(el("span","art",g.art));
    sum.appendChild(raz);sum.appendChild(el("span","cuenta",g.casos.length+(g.casos.length===1?" caso":" casos")));
    det.appendChild(sum);
    var lista=el("div","casos");det.appendChild(lista);
    det.addEventListener("toggle",function(){
      if(det.open&&!lista.childNodes.length){
        g.casos.slice().sort(function(a,b){return a.f<b.f?1:a.f>b.f?-1:(a.id<b.id?-1:1);}).forEach(function(c){lista.appendChild(tarjeta(c));});
      }
    });
    cont.appendChild(det);
  });
}

function agrupar(casos,clave){
  var m={};casos.forEach(function(c){var k=clave(c);(m[k]=m[k]||[]).push(c);});
  return Object.keys(m).map(function(k){return{clave:k,casos:m[k]};}).sort(function(a,b){return b.casos.length-a.casos.length||(a.clave<b.clave?-1:1);});
}

function pintar(){
  var casos=filtrar(), cuenta={concede:0,niega:0,no_fondo:0,mixto:0,fuera:0}, porG={concede:[],niega:[],no_fondo:[],mixto:[],fuera:[]};
  casos.forEach(function(c){var g=grupo(c.s);cuenta[g]++;porG[g].push(c);});
  var n=cuenta.concede+cuenta.niega+cuenta.no_fondo+cuenta.mixto;
  var nb=D.casos.filter(function(c){return c.b&&(selJ.value==="todos"||String(c.j)===selJ.value)&&(selT.value==="todos"||c.t===selT.value);}).length;
  document.getElementById("notaBusc").textContent=nb?("Buscadores en esta selección: "+nb+" (orden de aprehensión sobreseída porque la autoridad negó el acto). "+(busc.checked?"Están incluidos.":"No están en los porcentajes.")):"No hay amparos buscadores en esta selección.";
  document.getElementById("n").textContent="n = "+n+" resoluciones"+(n&&n<10?" · pocos casos: léase con cautela":"");
  var barra=document.getElementById("barra"), ley=document.getElementById("leyenda");
  barra.textContent="";ley.textContent="";
  var desc=[];
  ORDEN.forEach(function(g){
    var k=cuenta[g];if(n&&k){var s=el("div");s.style.width=(100*k/n)+"%";s.style.background=COLOR[g];barra.appendChild(s);}
    var f=el("div","fila"),pt=el("span","punto");pt.style.background=COLOR[g];f.appendChild(pt);
    f.appendChild(el("span",null,R.etiquetas_grupo[g]));
    var w=wilson(k,n), cif=el("span","cifra",n?(k+" · "+pct(k/n)):"—");
    if(n)cif.appendChild(el("span","ic","IC "+Math.round(D.nivel*100)+" %: "+pct(w[0])+"–"+pct(w[1])));
    f.appendChild(cif);ley.appendChild(f);
    if(n)desc.push(R.etiquetas_grupo[g]+" "+pct(k/n));
  });
  barra.setAttribute("aria-label",desc.join(", "));
  var fuera=agrupar(porG.fuera,function(c){return c.s;});
  document.getElementById("fuera").textContent=fuera.length?("Fuera de los porcentajes: "+fuera.map(function(g){return g.casos.length+" "+(R.etiquetas_sentido[g.clave]||g.clave).toLowerCase();}).join(" · ")+"."):"";

  var cont=document.getElementById("razones");cont.textContent="";
  if(!n&&!cuenta.fuera){cont.appendChild(el("p","vacio","No hay resoluciones para esta combinación."));return;}
  bloque(cont,"Por qué no llega al fondo",agrupar(porG.no_fondo,function(c){return c.s==="no_presentada"?"NO_PRESENTADA":(c.c||"NO_CONSTA");}).map(function(g){
    var art=g.clave==="NO_PRESENTADA"?R.articulo_no_presentada:(D.articulos[g.clave]?"art. "+D.articulos[g.clave]+" de la Ley de Amparo":"");
    return{etiqueta:R.etiquetas_causal[g.clave]||g.clave,art:art,casos:g.casos};}));
  bloque(cont,"Cuando concede: con qué efectos",agrupar(porG.concede,function(c){return c.e||"NO_CONSTA";}).map(function(g){
    return{etiqueta:R.etiquetas_efectos[g.clave]||g.clave,art:"",casos:g.casos};}));
  bloque(cont,"Cuando niega",porG.niega.length?[{etiqueta:"Niega el amparo",art:"",casos:porG.niega}]:[]);
  bloque(cont,"Mixtos: actos con sentidos distintos",porG.mixto.length?[{etiqueta:"Mixto",art:"Se cuentan aparte; no suman a concede",casos:porG.mixto}]:[]);
}

var pie=document.getElementById("pie"), C=D.concordancia;
var pc=el("p");pc.appendChild(el("strong",null,"Concordancia humano–IA. "));
if(C.comparables){pc.appendChild(document.createTextNode("Sobre "+C.comparables+" de "+C.n+" resoluciones codificadas a ciegas por el autor: sentido "+C.sentido_ok+"/"+C.comparables+" ("+pct(C.sentido_ok/C.comparables)+"), causal "+C.causal_ok+"/"+C.comparables+" ("+pct(C.causal_ok/C.comparables)+")."));}
else{pc.appendChild(document.createTextNode("Pendiente: el autor codifica a ciegas "+(C.n||20)+" resoluciones sorteadas (n = "+(C.n||20)+")."));}
pie.appendChild(pc);
var pl=el("p");pl.appendChild(el("strong",null,"Libro de códigos: "));pl.appendChild(document.createTextNode(D.libros.join(", ")+(D.libros.length===1&&D.libros[0]===D.libro_actual?" (versión vigente)":" · vigente: "+D.libro_actual)));pie.appendChild(pl);
var pv=el("p");pv.appendChild(el("strong",null,"Citas: "));pv.appendChild(document.createTextNode(D.validacion?"cada cita se cotejó contra el texto completo de la sentencia.":"aún sin cotejar contra el texto completo; todas aparecen como “por revisar”."));pie.appendChild(pv);
pie.appendChild(el("p",null,"Intervalos de Wilson al "+Math.round(D.nivel*100)+" %. El mixto se cuenta aparte; competencia, impedimento y acumulación no entran en los porcentajes. Lectura con IA bajo un libro de códigos fijado por el autor; sin cita textual no hay dato."));

selJ.addEventListener("change",pintar);selT.addEventListener("change",pintar);busc.addEventListener("change",pintar);
pintar();
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
