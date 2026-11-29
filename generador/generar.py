# -*- coding: utf-8 -*-
"""
La Gaceta — generador de la edición.

Lee los RSS de medios de todo el espectro, agrupa las noticias que hablan de lo mismo,
elige el texto más neutral disponible, saca las frases clave, añade opinión de ambos
lados, leyes (BOE, BOJA y noticias), bolsa americana y cine, y detecta la última hora.

Uso:  python generar.py --salida ../public
      (en "public/estado" guarda la memoria entre ejecuciones: textos ya extraídos,
       cuándo se vio cada noticia por primera vez y el seguimiento de leyes)
Sin IA y sin APIs de pago.
"""
import argparse, hashlib, html, json, os, re, sys, time, unicodedata, warnings
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

warnings.filterwarnings("ignore")
import feedparser, requests
from bs4 import BeautifulSoup
from sklearn.cluster import AgglomerativeClustering
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

try:
    import trafilatura
except Exception:  # pragma: no cover
    trafilatura = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fuentes import MEDIOS, FEEDS, PRIORIDAD_TEXTO, LADO_OPINION

UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36")
HDR = {"User-Agent": UA, "Accept-Language": "es-ES,es;q=0.9,en;q=0.6"}
AHORA = datetime.now(timezone.utc)
MADRID = timezone(timedelta(hours=1))  # hora peninsular de invierno (aprox.)

# Medios cuyas páginas no dejan sacar el texto (piden JavaScript / anti-bots).
SIN_EXTRACCION = {"europapress", "elpais", "rtve", "efe", "lavanguardia"}

SECCIONES = ["portada", "nacional", "politica", "internacional", "economia", "bolsa",
             "sociedad", "sevilla", "ciencia", "cultura", "cine", "deportes"]

STOP = set("""a al algo algunas algunos ante antes aquel aquella aquellas aquellos aqui así asi aun
aunque cada como con contra cual cuales cuando de del desde donde dos el ella ellas ello ellos
en entre era eran es esa esas ese eso esos esta estaba estado estan estar este esto estos
fue fueron ha habia han has hasta hay la las le les lo los mas más me mi mientras muy nada ni
no nos nosotros o os otra otras otro otros para pero poco por porque que qué quien quienes se
sea ser si sí sido sin sino sobre son su sus tambien también tan tanto te tiene tienen todo todos
tras tu un una uno unos y ya yo the of and to in a is for on with as at by from that this be are
was it its an or has have will after over new says said dice dijo segun según tras hoy ayer
este esta mañana tarde noche año años dia día dias días semana va van ser hacer puede pueden
mas millones euros vez durante sus nuevo nueva""".split())

KW_SECCION = [
    ("deportes", r"\b(f[uú]tbol|laliga|la liga|champions|real madrid|bar[cç]a|barcelona fc|atl[eé]tico de madrid|real betis|\bbetis\b|sevilla fc|gol(es)?\b|entrenador|selecci[oó]n espa[ñn]ola|tenis|alcaraz|nadal|f[oó]rmula 1|motogp|baloncesto|\bnba\b|euroliga|ciclismo|partido de vuelta|jornada \d+)"),
    ("cine", r"\b(pel[ií]cula|cine|taquilla|tr[aá]iler|rodaje|director de cine|actor|actriz|premios goya|goya|oscar|[oó]scar|netflix|hbo|festival de (cannes|san sebasti[aá]n|venecia|m[aá]laga|sevilla)|filmin|hollywood)"),
    ("bolsa", r"(wall street|s&p ?500|nasdaq|dow jones|reserva federal|\bfed\b|powell|nyse|bolsa(s)? (de nueva york|estadounidense)|nvidia|apple|microsoft|tesla|amazon|alphabet|meta platforms|bonos del tesoro|stocks?\b|earnings|treasury)"),
    ("economia", r"\b(econom[ií]a|ibex|bolsa|inflaci[oó]n|\bipc\b|\bpib\b|paro|empleo|afiliad|salario|pensiones|hacienda|impuesto|fiscal|\bbce\b|euribor|eur[ií]bor|hipoteca|vivienda|alquiler|empresa|banco|beneficio|ventas|aranceles|exportaci)"),
    ("politica", r"\b(gobierno|psoe|\bpp\b|vox|sumar|podemos|congreso|senado|elecciones|electoral|feij[oó]o|s[aá]nchez|abascal|d[ií]az|ministr[oa]|moncloa|parlamento|diputad|campa[ñn]a|votaci[oó]n|urnas|investidura|coalici[oó]n|partido|candidat|escrutinio|comicios|29-?n)"),
    ("ciencia", r"\b(cient[ií]fic|investigador|estudio publicado|nasa|esa\b|universidad|telescopio|espacio|planeta|inteligencia artificial|\bia\b|openai|google|chip|software|tecnolog[ií]a|ciberataque|sat[eé]lite|vacuna|c[aá]ncer|gen[eé]tic)"),
    ("cultura", r"\b(libro|novela|escritor|m[uú]sica|concierto|museo|exposici[oó]n|teatro|arte|pintura|cantante|disco|\brae\b|patrimonio|festival)"),
    ("internacional", r"\b(ee\.? ?uu|estados unidos|trump|rusia|ucrania|putin|zelenski|china|israel|gaza|ir[aá]n|onu|otan|uni[oó]n europea|bruselas|francia|alemania|reino unido|venezuela|argentina|m[eé]xico|brasil|colombia|siria|l[ií]bano|jap[oó]n|india)"),
    ("sevilla", r"\b(sevilla|sevillan|andaluc[ií]a|andaluz|junta de andaluc|moreno bonilla|juanma moreno|triana|nervi[oó]n|dos hermanas|c[aá]diz|m[aá]laga|huelva|c[oó]rdoba|granada|ja[eé]n|almer[ií]a)"),
    ("sociedad", r"\b(sanidad|hospital|educaci[oó]n|colegio|polic[ií]a|guardia civil|sucesos|tribunal|juez|jueza|juicio|violencia|accidente|temporal|aemet|lluvia|incendio|dana|tiempo|tr[aá]fico|salud|universidad|estudiantes)"),
]
RX_SECCION = [(s, re.compile(p, re.I)) for s, p in KW_SECCION]
RX_BOLSA_US = re.compile(KW_SECCION[2][1], re.I)
RX_SEVILLA = re.compile(r"\bsevill", re.I)
RX_CINE_LISTAS = re.compile(r"(estreno|cartelera|estrenos de (la|esta) semana|qu[eé] ver (hoy|este)|d[oó]nde ver|mejores pel[ií]culas para|ofertas|black friday|chollo)", re.I)
RX_BASURA = re.compile(r"(hor[oó]scopo|loter[ií]a|sorteo|bonoloto|euromillones|cupon|cup[oó]n de la once|black friday|chollo|oferta|descuento|investingpro|cyber monday|consigue el precio|patrocinad|branded|consultorio|test:|quiz|crucigrama|receta)", re.I)


# ----------------------------------------------------------------------------- utilidades
def limpiar(txt):
    if not txt:
        return ""
    txt = BeautifulSoup(html.unescape(txt), "lxml").get_text(" ")
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt


def parrafos_de_html(h):
    if not h:
        return []
    soup = BeautifulSoup(h, "lxml")
    ps = [p.get_text(" ", strip=True) for p in soup.find_all(["p", "h2", "h3", "li"])]
    if not ps:
        ps = [t.strip() for t in soup.get_text("\n").split("\n")]
    return depurar_parrafos(ps)


RX_RUIDO = re.compile(r"(suscr[ií]bete|lee tambi[eé]n|te puede interesar|basado en hechos observados|"
                      r"puedes seguir|s[ií]guenos|newsletter|haz clic|pulsa aqu[ií]|m[aá]s informaci[oó]n:|"
                      r"cookies|publicidad|recibe cada|ap[uú]ntate|whatsapp|telegram|©|todos los derechos|"
                      r"esta noticia ha sido|foto:|imagen:|fuente:|v[ií]deo:|\(europa press\)$)", re.I)


def depurar_parrafos(ps):
    out, vistos = [], set()
    for p in ps:
        p = re.sub(r"\s+", " ", p or "").strip()
        if len(p) < 45 or p.startswith(("- ", "• ")) or RX_RUIDO.search(p):
            continue
        k = p[:60]
        if k in vistos:
            continue
        vistos.add(k)
        out.append(p)
    return out[:28]


def norm(t):
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def hid(*partes):
    return hashlib.sha1("|".join(partes).encode()).hexdigest()[:12]


def fecha_entry(e):
    for k in ("published_parsed", "updated_parsed"):
        v = e.get(k)
        if v:
            try:
                return datetime(*v[:6], tzinfo=timezone.utc)
            except Exception:
                pass
    return None


def imagen_entry(e):
    for k in ("media_content", "media_thumbnail"):
        for m in e.get(k) or []:
            u = m.get("url")
            if u and not u.endswith(".gif"):
                return u
    for l in e.get("links", []):
        if l.get("rel") == "enclosure" and "image" in (l.get("type") or "image"):
            return l.get("href")
    h = (e.get("content") or [{}])[0].get("value", "") + e.get("summary", "")
    m = re.search(r'<img[^>]+src="([^"]+)"', h)
    return m.group(1) if m else None


FRASE = re.compile(r"(?<=[\.\!\?»\"”])\s+(?=[A-ZÁÉÍÓÚÑ¿¡«\"“])")


def frases(texto):
    return [f.strip() for f in FRASE.split(texto) if 50 <= len(f.strip()) <= 380]


def cargar_json(ruta, defecto):
    try:
        with open(ruta, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return defecto


def guardar_json(ruta, datos, compacto=False):
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    with open(ruta, "w", encoding="utf-8") as f:
        if compacto:
            json.dump(datos, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(datos, f, ensure_ascii=False, indent=1)


def get(url, **kw):
    kw.setdefault("timeout", 20)
    h = dict(HDR); h.update(kw.pop("headers", {}))
    return requests.get(url, headers=h, **kw)


# ----------------------------------------------------------------------------- 1. RSS
RX_URL_OPINION = re.compile(r"/(opinion|opiniones|tribuna|tribunas|columnas?|editorial(es)?|blogs?|firmas|cartas-al-director)/", re.I)


def leer_feed(feed):
    medio, url, pista, tipo = feed
    try:
        r = get(url)
        if r.status_code != 200:
            print(f"  ! {medio} {r.status_code} {url}")
            return []
        f = feedparser.parse(r.content)
    except Exception as ex:
        print(f"  ! {medio} {ex}")
        return []
    items = []
    for e in f.entries[:60]:
        titulo = limpiar(e.get("title", ""))
        link = e.get("link")
        if not titulo or not link:
            continue
        fecha = fecha_entry(e) or AHORA
        contenido = (e.get("content") or [{}])[0].get("value", "")
        resumen_html = e.get("summary", "") or ""
        resumen = limpiar(resumen_html)
        # Si el RSS trae el artículo entero, lo guardamos (20minutos, elDiario, infoLibre...)
        largo = contenido if len(contenido) > len(resumen_html) else resumen_html
        texto_rss = parrafos_de_html(largo) if len(limpiar(largo)) > 900 else []
        if len(resumen) > 600:
            resumen = " ".join(frases(resumen)[:3]) or resumen[:500]
        items.append({
            "medio": medio, "titulo": titulo, "url": link, "fecha": fecha,
            "resumen": resumen[:700], "imagen": imagen_entry(e), "pista": pista,
            "tipo": tipo, "autor": limpiar(e.get("author", ""))[:80],
            "texto_rss": texto_rss,
            "idioma": "en" if medio in ("marketwatch", "variety") else "es",
        })
        if RX_URL_OPINION.search(link):
            items[-1]["tipo"] = "opinion"
    return items


def recoger():
    print("· Leyendo RSS…")
    with ThreadPoolExecutor(12) as ex:
        res = list(ex.map(leer_feed, FEEDS))
    items, vistos = [], set()
    for lst in res:
        for it in lst:
            k = it["url"].split("?")[0]
            if k in vistos:
                # mismo artículo en dos feeds del mismo medio: nos quedamos con la pista de sección
                for x in items:
                    if x["url"].split("?")[0] == k and not x["pista"] and it["pista"]:
                        x["pista"] = it["pista"]
                    if x["url"].split("?")[0] == k and it["tipo"] == "urgente":
                        x["urgente_ep"] = True
                continue
            vistos.add(k)
            if it["tipo"] == "urgente":
                it["urgente_ep"] = True
                it["tipo"] = "noticia"
            items.append(it)
    print(f"  {len(items)} artículos de {len(set(i['medio'] for i in items))} medios")
    return items


# ----------------------------------------------------------------------------- 2. clasificar
def clasificar(it):
    texto = it["titulo"] + " " + it["resumen"][:300]
    tags = set()
    if RX_BOLSA_US.search(texto) and (it["medio"] == "marketwatch" or
                                      re.search(r"bolsa|wall street|acciones|s&p|nasdaq|dow jones|cotiza|parqu[eé]|inversor|resultados trimestrales|\bfed\b|reserva federal", texto, re.I)):
        tags.update({"bolsa", "eeuu"})
    elif it["pista"] == "bolsa" and re.search(r"bolsa|mercado|acciones|ibex|cotiza|bonos|parqu[eé]|inversor", texto, re.I):
        tags.add("bolsa")
    if it["pista"] == "cine" or (re.search(KW_SECCION[1][1], it["titulo"], re.I) and it["pista"] in (None, "cultura")):
        tags.add("cine")
    if it["pista"] == "sevilla" or RX_SEVILLA.search(texto):
        tags.add("sevilla")
    seccion = it["pista"]
    if seccion in (None, "nacional"):
        for s, rx in RX_SECCION:
            if s in ("bolsa", "sevilla"):
                continue
            if rx.search(it["titulo"]) or (s not in ("cine", "cultura") and rx.search(texto)):
                if seccion == "nacional" and s in ("internacional",):
                    continue
                seccion = s
                break
    if seccion in (None, "nacional"):
        seccion = "sociedad"
    if seccion == "bolsa":
        seccion = "economia"
    if seccion == "cine":
        seccion = "cultura"
        tags.add("cine")
    it["seccion"], it["tags"] = seccion, tags


# ----------------------------------------------------------------------------- 3. agrupar
def vectorizar(textos):
    vec = TfidfVectorizer(stop_words=list(STOP), strip_accents="unicode", lowercase=True,
                          ngram_range=(1, 1), sublinear_tf=True, min_df=1, token_pattern=r"(?u)\b\w\w+\b")
    X = vec.fit_transform(textos)
    return vec, X


def texto_item(it):
    return f"{it['titulo']} {it['titulo']} {it['resumen'][:280]}"


def agrupar(noticias):
    print("· Agrupando…")
    textos = [texto_item(i) for i in noticias]
    vec, X = vectorizar(textos)
    if len(noticias) < 2:
        return [[0]] if noticias else [], vec, X
    D = 1 - cosine_similarity(X)
    np.clip(D, 0, 2, out=D)
    modelo = AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                     distance_threshold=0.82)
    etiquetas = modelo.fit_predict(D)
    grupos = defaultdict(list)
    for i, e in enumerate(etiquetas):
        grupos[e].append(i)
    # Partimos los grupos que mezclan idiomas
    out = []
    for g in grupos.values():
        por_idioma = defaultdict(list)
        for i in g:
            por_idioma[noticias[i]["idioma"]].append(i)
        out.extend(por_idioma.values())
    print(f"  {len(out)} grupos")
    return out, vec, X


# ----------------------------------------------------------------------------- 4. texto
def extraer(url):
    if trafilatura is None:
        return []
    try:
        r = get(url, timeout=15)
        if r.status_code != 200 or len(r.text) < 2000:
            return []
        t = trafilatura.extract(r.text, favor_precision=True, include_comments=False, include_tables=False)
        if not t or len(t) < 500 or "complete the check" in t or "enable JS" in t:
            return []
        return depurar_parrafos(t.split("\n"))
    except Exception:
        return []


def puntuar_claves(parrafos, excluir, n=3):
    fr = []
    for i, p in enumerate(parrafos[:14]):
        for f in frases(p):
            fr.append((i, f))
    if len(fr) < 2:
        return [f for _, f in fr]
    excl = norm(excluir)[:400]
    textos = [f for _, f in fr]
    try:
        v = TfidfVectorizer(stop_words=list(STOP), strip_accents="unicode").fit(textos + [excl or "x"])
        M = v.transform(textos)
        cen = np.asarray(M.mean(axis=0))
        sim = cosine_similarity(M, cen).ravel()
        simx = cosine_similarity(M, v.transform([excl])).ravel() if excl else np.zeros(len(textos))
    except ValueError:
        return textos[:n]
    puntos = []
    for k, ((i, f), s, sx) in enumerate(zip(fr, sim, simx)):
        if sx > 0.55:
            continue  # repite la entradilla
        pos = 1.0 / (1 + 0.15 * i)
        dato = 0.15 if re.search(r"\d", f) else 0
        cita = -0.1 if f.count("\"") + f.count("«") >= 2 else 0
        puntos.append((s * 0.7 + pos * 0.3 + dato + cita, k, f))
    mejores = sorted(puntos, reverse=True)[:n]
    return [f for _, _, f in sorted(mejores, key=lambda x: x[1])]


# ----------------------------------------------------------------------------- 5. construir noticias
def sesgo(medio):
    return MEDIOS[medio]["sesgo"]


def grupo_espectro(s):
    return {"izq": "izq", "cizq": "izq", "centro": "centro", "agencia": "centro", "int": "centro",
            "oficial": "centro", "cder": "der", "der": "der"}.get(s, "centro")


def construir(noticias, grupos, X, visto, cache_textos):
    print("· Construyendo noticias…")
    salida = []
    pendientes = []  # (noticia, [items candidatos para texto])
    for g in grupos:
        items = sorted((noticias[i] for i in g), key=lambda x: x["fecha"])
        medios = []
        por_medio = {}
        for it in items:
            if it["medio"] not in por_medio:
                por_medio[it["medio"]] = it
        n_medios = len(por_medio)
        espectro = Counter(sesgo(m) for m in por_medio)
        grupos_esp = {grupo_espectro(s) for s in espectro}

        # ¿se publica sola? (una sola fuente: solo si es neutral o de un tema poco ideológico)
        secs = Counter(i["seccion"] for i in items)
        seccion = secs.most_common(1)[0][0]
        tags = set().union(*[i["tags"] for i in items])
        if n_medios == 1:
            unico = items[0]
            neutral = sesgo(unico["medio"]) in ("agencia", "centro", "int")
            tematica_tranquila = seccion in ("cultura", "ciencia", "deportes") or tags & {"bolsa", "cine", "sevilla"}
            if not (neutral or tematica_tranquila):
                continue
        if all(RX_BASURA.search(i["titulo"]) for i in items):
            continue
        if "cine" in tags and all(RX_CINE_LISTAS.search(i["titulo"]) for i in items):
            continue

        # titular neutral: agencia > centro > el más representativo
        rep = None
        for m in PRIORIDAD_TEXTO:
            if m in por_medio and por_medio[m]["idioma"] == items[0]["idioma"]:
                rep = por_medio[m]; break
        rep = rep or items[0]
        idx = [noticias.index(i) for i in items]
        centro = np.asarray(X[idx].mean(axis=0))
        entradilla = rep["resumen"]
        for m in ("europapress", "efe"):
            if m in por_medio and len(por_medio[m]["resumen"]) > 80:
                entradilla = por_medio[m]["resumen"]; break
        if len(entradilla) < 60:
            entradilla = max((i["resumen"] for i in items), key=len)
        entradilla = " ".join(frases(entradilla)[:3]) or entradilla[:420]

        imagen = rep.get("imagen") or next((i["imagen"] for i in items if i.get("imagen")), None)
        primera = min(datetime.fromisoformat(visto.get(i["url"], AHORA.isoformat())) for i in items)
        ultima = max(i["fecha"] for i in items)
        nid = hid(min(i["url"] for i in items))
        n = {
            "id": nid,
            "titulo": rep["titulo"],
            "entradilla": entradilla,
            "seccion": "sevilla" if (seccion in ("sociedad", "politica", "economia", "nacional", "cultura") and "sevilla" in tags and n_medios <= 4) else seccion,
            "tags": sorted(tags),
            "imagen": imagen,
            "fecha": ultima.isoformat(),
            "primera_vez": primera.isoformat(),
            "idioma": rep["idioma"],
            "n_medios": n_medios,
            "cobertura": {"izq": sum(1 for m in por_medio if grupo_espectro(sesgo(m)) == "izq"),
                          "centro": sum(1 for m in por_medio if grupo_espectro(sesgo(m)) == "centro"),
                          "der": sum(1 for m in por_medio if grupo_espectro(sesgo(m)) == "der")},
            "medios": [{"medio": m, "nombre": MEDIOS[m]["nombre"], "sesgo": sesgo(m),
                        "titulo": it["titulo"], "url": it["url"], "fecha": it["fecha"].isoformat()}
                       for m, it in sorted(por_medio.items(), key=lambda kv: "izq cizq agencia centro int cder der".split().index(sesgo(kv[0])))],
            "urgente_ep": any(i.get("urgente_ep") for i in items),
            "_centro": centro,
            "_items": items,
        }
        # importancia
        horas = max(0.0, (AHORA - ultima).total_seconds() / 3600)
        especial = 0.6 if (tags & {"bolsa", "cine"} or seccion in ("deportes",)) else 1.0
        n["importancia"] = round((n_medios + 1.2 * (len(grupos_esp) - 1) + (0.8 if n["urgente_ep"] else 0))
                                 * especial * (0.5 ** (horas / 18)), 3)
        candidatos = sorted(items, key=lambda i: PRIORIDAD_TEXTO.index(i["medio"]) if i["medio"] in PRIORIDAD_TEXTO else 99)
        salida.append(n)
        pendientes.append((n, candidatos))

    # Texto completo: solo para las que van a salir (las más importantes de cada sección)
    salida.sort(key=lambda n: -n["importancia"])
    elegidas = set()
    cuenta = Counter()
    for n in salida:
        s = n["seccion"]
        if cuenta[s] < 22 or n["importancia"] > 3:
            elegidas.add(n["id"]); cuenta[s] += 1
    trabajos = []
    for n, cands in pendientes:
        if n["id"] in elegidas:
            trabajos.append((n, cands))

    def rellenar(par):
        n, cands = par
        for it in cands:
            if it["idioma"] != n["idioma"]:
                continue
            if it["texto_rss"] and sum(len(p) for p in it["texto_rss"]) > 700:
                return n, it, it["texto_rss"]
        for it in cands[:4]:
            if it["medio"] in SIN_EXTRACCION or it["idioma"] != n["idioma"]:
                continue
            if it["url"] in cache_textos:
                ps = cache_textos[it["url"]]["p"]
            else:
                ps = extraer(it["url"])
                cache_textos[it["url"]] = {"p": ps, "t": AHORA.isoformat()}
            if ps and sum(len(p) for p in ps) > 600:
                return n, it, ps
        return n, None, []

    print(f"  extrayendo texto de {len(trabajos)} noticias…")
    with ThreadPoolExecutor(10) as ex:
        for n, it, ps in ex.map(rellenar, trabajos):
            if it:
                n["texto"] = ps
                n["texto_fuente"] = {"medio": it["medio"], "nombre": MEDIOS[it["medio"]]["nombre"], "sesgo": sesgo(it["medio"])}
            else:
                n["texto"] = []
            n["claves"] = puntuar_claves(n["texto"], n["entradilla"]) if n["texto"] else []
            palabras_rap = len((n["entradilla"] + " ".join(n["claves"])).split())
            palabras_tot = len(" ".join(n["texto"]).split()) or palabras_rap
            n["min_rapido"] = max(1, round(palabras_rap / 200))
            n["seg_rapido"] = max(15, int(round(palabras_rap / 200 * 60 / 5) * 5))
            n["min_total"] = max(1, round(palabras_tot / 200))
    return [n for n in salida if n["id"] in elegidas]


# ----------------------------------------------------------------------------- 6. opinión
RX_VINETA = re.compile(r"^(peridis|sciammarella|el roto|flavita|riki blanco|ramón|mingote|puebla|ferreres|j\. ?r\. ?mora|vi[ñn]eta)", re.I)
def opinion(noticias_out, opiniones, vec):
    print("· Buscando opinión de ambos lados…")
    ops = [o for o in opiniones if (AHORA - o["fecha"]).total_seconds() < 60 * 3600]
    if not ops:
        return
    M = vec.transform([f"{o['titulo']} {o['titulo']} {o['resumen'][:400]}" for o in ops])
    for n in noticias_out:
        if n["seccion"] not in ("politica", "economia", "sociedad", "nacional", "sevilla") or n["n_medios"] < 2:
            continue
        sim = cosine_similarity(M, n["_centro"]).ravel()
        lados = {"izquierda": [], "derecha": []}
        for k in np.argsort(-sim):
            if sim[k] < 0.14:
                break
            o = ops[k]
            if RX_VINETA.search(o["titulo"]) or "/vineta" in o["url"] or len(o["resumen"]) < 40:
                continue
            lado = LADO_OPINION.get(sesgo(o["medio"]))
            if not lado or len(lados[lado]) >= 2:
                continue
            texto = o["texto_rss"] or []
            lados[lado].append({
                "medio": o["medio"], "nombre": MEDIOS[o["medio"]]["nombre"], "autor": o["autor"],
                "titulo": o["titulo"], "resumen": o["resumen"][:420], "texto": texto[:14],
                "url": o["url"], "afinidad": round(float(sim[k]), 2)})
        if lados["izquierda"] or lados["derecha"]:
            n["opinion"] = lados


# ----------------------------------------------------------------------------- 7. leyes
NOISE_RD = re.compile(r"(subvenci[oó]n|se crea la|agregadur[ií]a|consejer[ií]a de|nombra|cese|condecor|"
                      r"centro de referencia nacional|cuerpo de|escala de|organizaci[oó]n b[aá]sica|estructura org[aá]nica)", re.I)


def boe_texto(ident, cache):
    if ident in cache:
        return cache[ident]
    try:
        r = get(f"https://www.boe.es/diario_boe/xml.php?id={ident}", timeout=25)
        soup = BeautifulSoup(r.content, "xml")
        meta = {"vigencia": (soup.find("fecha_vigencia").text if soup.find("fecha_vigencia") else ""),
                "rango": (soup.find("rango").text if soup.find("rango") else "")}
        ps = [p.get_text(" ", strip=True) for p in soup.select("texto p")]
        # Nos quedamos con la exposición de motivos / preámbulo (lo que explica la norma)
        out = []
        for p in ps:
            if re.match(r"^(art[ií]culo|cap[ií]tulo|t[ií]tulo) (1|primero|i)\b", p, re.I) and len(out) > 2:
                break
            if len(p) > 80:
                out.append(p)
            if len(out) >= 9:
                break
        meta["preambulo"] = out
    except Exception:
        meta = {"vigencia": "", "rango": "", "preambulo": []}
    cache[ident] = meta
    return meta


def leyes_boe(cache):
    out = []
    for d in range(0, 8):
        dia = (AHORA - timedelta(days=d)).astimezone(MADRID).strftime("%Y%m%d")
        clave = "sumario_" + dia
        if clave in cache and d > 0:
            items = cache[clave]
        else:
            items = []
            try:
                r = get(f"https://www.boe.es/datosabiertos/api/boe/sumario/{dia}", headers={"Accept": "application/json"})
                if r.status_code == 200:
                    diario = r.json()["data"]["sumario"]["diario"]
                    for dia_ in (diario if isinstance(diario, list) else [diario]):
                        secciones = dia_["seccion"]
                        for s in (secciones if isinstance(secciones, list) else [secciones]):
                            if s.get("codigo") != "1":
                                continue
                            deps = s["departamento"]
                            for dep in (deps if isinstance(deps, list) else [deps]):
                                eps = dep.get("epigrafe", [])
                                eps = eps if isinstance(eps, list) else [eps]
                                its = []
                                for ep in eps:
                                    it = ep.get("item", [])
                                    its += [(ep.get("nombre", ""), x) for x in (it if isinstance(it, list) else [it])]
                                it = dep.get("item")
                                if it:
                                    its += [("", x) for x in (it if isinstance(it, list) else [it])]
                                for epi, x in its:
                                    items.append({"id": x["identificador"], "titulo": x["titulo"], "dep": dep["nombre"],
                                                  "epigrafe": epi, "url": (x.get("url_html") or ""), "dia": dia})
            except Exception as ex:
                print("  ! BOE", dia, ex)
            cache[clave] = items
        for x in items:
            t = x["titulo"]
            tl = t.lower()
            if tl.startswith(("ley orgánica", "ley ", "real decreto-ley", "real decreto legislativo")):
                rango = "ley"
            elif tl.startswith("real decreto ") and not NOISE_RD.search(t) and not NOISE_RD.search(x["epigrafe"]):
                rango = "norma"
            elif tl.startswith("decreto-ley") or tl.startswith("decreto legislativo"):
                rango = "ley"
            else:
                continue
            ambito = "Andalucía" if "ANDALUC" in x["dep"].upper() else ("España" if not x["dep"].upper().startswith("COMUNIDAD") else None)
            if ambito is None:
                continue  # leyes de otras comunidades
            out.append({"fuente": "BOE", "ident": x["id"], "titulo": t, "ambito": ambito, "rango": rango,
                        "url": x["url"] or f"https://www.boe.es/buscar/doc.php?id={x['id']}",
                        "fecha": datetime.strptime(x["dia"], "%Y%m%d").replace(tzinfo=MADRID).isoformat(),
                        "tema": x["epigrafe"]})
    return out


def leyes_boja():
    out = []
    try:
        r = get("https://www.juntadeandalucia.es/boja/distribucion/boja.xml")
        f = feedparser.parse(r.content)
    except Exception:
        return out
    for e in f.entries[:8]:
        fecha = fecha_entry(e) or AHORA
        soup = BeautifulSoup(e.get("summary", ""), "lxml")
        en_disp, organismo = False, ""
        for el in soup.find_all(["p", "li"]):
            t = el.get_text(" ", strip=True).replace("Descarga en PDF", "").strip()
            if el.name == "p":
                if re.match(r"^\d(\.\d)?\.\s", t):
                    en_disp = t.startswith("1.")
                else:
                    organismo = t
                continue
            if not en_disp or not re.match(r"^(Ley|Decreto-ley|Decreto|Orden)\b", t):
                continue
            if t.startswith("Orden") and not re.search(r"(regula|aprueba|establece)", t, re.I):
                continue
            if re.search(r"subvenci|correcci[oó]n de errores|bases reguladoras", t, re.I):
                continue
            rango = "ley" if re.match(r"^(Ley|Decreto-ley)\b", t) else "norma"
            a = el.find("a")
            out.append({"fuente": "BOJA", "ident": hid(t), "titulo": t, "ambito": "Andalucía", "rango": rango,
                        "url": a["href"] if a and a.get("href") else e.get("link"), "fecha": fecha.isoformat(),
                        "tema": organismo})
    return out


RX_LEY_NOTICIA = re.compile(r"\b(ley|anteproyecto|proyecto de ley|proposici[oó]n de ley|decreto|ordenanza|reglamento|"
                            r"norma(tiva)?|reforma legal)\b", re.I)
RX_ESTADO = [
    ("En vigor", re.compile(r"(entra(r[aá])? en vigor|publica(do)? en el (boe|boja))", re.I)),
    ("Aprobada", re.compile(r"(aprueba(n)? (definitivamente|la ley|el decreto|la ordenanza|el real decreto)|"
                            r"convalida|luz verde definitiva|queda aprobad|pleno aprueba|parlamento aprueba|congreso aprueba|"
                            r"senado aprueba|consejo de ministros aprueba (el|un) real decreto)", re.I)),
    ("En trámite", re.compile(r"(toma en consideraci|tramita|enmiendas|ponencia|comisi[oó]n aprueba|"
                              r"proyecto de ley|consejo de ministros aprueba el (anteproyecto|proyecto))", re.I)),
    ("Propuesta", re.compile(r"(anteproyecto|propone|propuesta|proposici[oó]n de ley|plantea|estudia|prepara|"
                             r"registra|llevar[aá]|quiere aprobar|presentar[aá])", re.I)),
]


def leyes_noticias(noticias_out):
    out = []
    for n in noticias_out:
        if n["seccion"] in ("deportes", "cultura", "ciencia") or "bolsa" in n["tags"]:
            continue
        t = n["titulo"] + " " + n["entradilla"]
        if not RX_LEY_NOTICIA.search(n["titulo"]):
            continue
        estado = None
        for nombre, rx in RX_ESTADO:
            if rx.search(t):
                estado = nombre; break
        if not estado:
            continue
        tn = norm(t)
        if re.search(r"ayuntamiento de sevilla|pleno municipal|ordenanza", tn) and "sevill" in tn:
            ambito = "Sevilla"
        elif re.search(r"junta|parlamento (andaluz|de andalucia)|andaluc|consejo de gobierno", tn):
            ambito = "Andalucía"
        elif n["seccion"] == "internacional":
            continue
        else:
            ambito = "España"
        out.append({"fuente": "Prensa", "ident": n["id"], "titulo": n["titulo"], "ambito": ambito,
                    "rango": "noticia", "estado": estado, "url": None, "fecha": n["fecha"],
                    "resumen": n["entradilla"], "noticia": n["id"], "tema": ""})
    return out


def montar_leyes(noticias_out, estado_dir, cache):
    print("· Leyes (BOE, BOJA y prensa)…")
    previas = cargar_json(os.path.join(estado_dir, "leyes.json"), {})
    nuevas = leyes_boe(cache) + leyes_boja() + leyes_noticias(noticias_out)
    hoy = AHORA.astimezone(MADRID).date()
    for x in nuevas:
        lid = hid(x["fuente"], x["ident"])
        if x["fuente"] == "BOE":
            meta = boe_texto(x["ident"], cache) if x["rango"] == "ley" or len([1 for k in cache if k.startswith("BOE-")]) < 400 else {"preambulo": [], "vigencia": ""}
            vig = meta.get("vigencia") or ""
            if vig:
                fv = datetime.strptime(vig, "%Y%m%d").date()
                x["estado"] = "En vigor" if fv <= hoy else "Publicada"
                x["vigencia"] = fv.isoformat()
            else:
                x["estado"] = "Publicada"
            x["texto"] = meta.get("preambulo", [])
            x["resumen"] = (x["texto"][0][:420] if x["texto"] else "")
        elif x["fuente"] == "BOJA":
            x["estado"] = "Publicada"
            if x["ident"] not in cache:
                cache[x["ident"]] = extraer(x["url"])[:9] if x["rango"] == "ley" and x["url"] else []
            x["texto"] = cache[x["ident"]]
            x["resumen"] = x["texto"][0][:420] if x["texto"] else ""
        prev = previas.get(lid)
        historial = prev["historial"] if prev else []
        if not historial or historial[-1]["estado"] != x["estado"]:
            historial.append({"estado": x["estado"], "fecha": AHORA.isoformat()})
        x["historial"] = historial
        x["id"] = lid
        previas[lid] = x
    # Olvidamos lo de hace más de 45 días
    limite = AHORA - timedelta(days=45)
    previas = {k: v for k, v in previas.items() if datetime.fromisoformat(v["fecha"]) > limite}
    guardar_json(os.path.join(estado_dir, "leyes.json"), previas)
    orden_estado = {"Propuesta": 0, "En trámite": 1, "Aprobada": 2, "Publicada": 3, "En vigor": 4}
    lst = sorted(previas.values(), key=lambda v: v["fecha"], reverse=True)
    for v in lst:
        v["orden"] = orden_estado.get(v["estado"], 0)
    return lst


# ----------------------------------------------------------------------------- 8. bolsa
def mercados():
    out = []
    for sim, nombre in [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^DJI", "Dow Jones"), ("^IBEX", "IBEX 35")]:
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{sim}?range=5d&interval=1d",
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=15).json()
            res = r["chart"]["result"][0]
            cierres = [c for c in res["indicators"]["quote"][0]["close"] if c]
            ts = res["timestamp"]
            precio = res["meta"].get("regularMarketPrice") or cierres[-1]
            previo = cierres[-2] if len(cierres) > 1 else res["meta"].get("chartPreviousClose")
            out.append({"nombre": nombre, "valor": round(precio, 2), "cambio": round((precio / previo - 1) * 100, 2),
                        "fecha": datetime.fromtimestamp(ts[-1], timezone.utc).isoformat(),
                        "serie": [round(c, 2) for c in cierres]})
        except Exception as ex:
            print("  ! mercado", sim, ex)
    return out


# ----------------------------------------------------------------------------- 9. ensamblar
DIAS = "lunes martes miércoles jueves viernes sábado domingo".split()
MESES = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--salida", default="public")
    args = ap.parse_args()
    salida = args.salida
    estado_dir = os.path.join(salida, "estado")
    t0 = time.time()

    visto = cargar_json(os.path.join(estado_dir, "visto.json"), {})
    cache_textos = cargar_json(os.path.join(estado_dir, "textos.json"), {})
    cache_leyes = cargar_json(os.path.join(estado_dir, "cache_leyes.json"), {})
    avisadas = cargar_json(os.path.join(estado_dir, "avisadas.json"), {})

    items = recoger()
    if len(items) < 30:
        print("Muy pocos artículos; no se publica para no dejar la app vacía.")
        sys.exit(1)
    for it in items:
        visto.setdefault(it["url"], AHORA.isoformat())
        clasificar(it)
    ventana = AHORA - timedelta(hours=36)
    noticias = [i for i in items if i["tipo"] == "noticia" and i["fecha"] > ventana and not RX_BASURA.search(i["titulo"])]
    opiniones = [i for i in items if i["tipo"] == "opinion"]

    grupos, vec, X = agrupar(noticias)
    salida_n = construir(noticias, grupos, X, visto, cache_textos)
    opinion(salida_n, opiniones, vec)
    leyes = montar_leyes(salida_n, estado_dir, cache_leyes)

    # --- última hora
    ultima = []
    for n in salida_n:
        primera = datetime.fromisoformat(n["primera_vez"])
        nueva = (AHORA - primera) < timedelta(hours=2)
        reciente = (AHORA - datetime.fromisoformat(n["fecha"])) < timedelta(hours=6)
        espectro = sum(1 for v in n["cobertura"].values() if v)
        fuerte = n["n_medios"] >= 6 and espectro >= 2
        if reciente and ((nueva and fuerte) or (n["urgente_ep"] and n["n_medios"] >= 3 and nueva) or n["id"] in avisadas):
            n["urgente"] = True
            avisadas.setdefault(n["id"], AHORA.isoformat())
            ultima.append({"id": n["id"], "titulo": n["titulo"], "hora": n["primera_vez"], "n_medios": n["n_medios"]})
    avisadas = {k: v for k, v in avisadas.items() if AHORA - datetime.fromisoformat(v) < timedelta(hours=6)}
    ultima.sort(key=lambda x: x["hora"], reverse=True)

    # --- portada y secciones
    for n in salida_n:
        n.pop("_centro", None); n.pop("_items", None)
    por_imp = sorted(salida_n, key=lambda n: -n["importancia"])
    portada = [n["id"] for n in por_imp if n["n_medios"] >= 2 and n["seccion"] != "deportes" and n["idioma"] == "es"][:16]
    secciones = defaultdict(list)
    for n in por_imp:
        secciones[n["seccion"]].append(n["id"])
        for t in n["tags"]:
            if t in ("bolsa", "cine", "sevilla") and t != n["seccion"]:
                secciones[t].append(n["id"])
    eeuu = {n["id"] for n in por_imp if "eeuu" in n["tags"]}
    secciones["bolsa"] = sorted(secciones.get("bolsa", []), key=lambda i: i not in eeuu)
    for s in secciones:
        secciones[s] = secciones[s][:30]

    local = AHORA.astimezone(MADRID)
    edicion = {
        "generado": AHORA.isoformat(),
        "fecha_texto": f"{DIAS[local.weekday()].capitalize()}, {local.day} de {MESES[local.month-1]} de {local.year}",
        "numero": (local.date() - datetime(2026, 11, 29).date()).days + 1,
        "mercados": mercados(),
        "ultima_hora": ultima[:8],
        "portada": portada,
        "secciones": secciones,
        "noticias": por_imp,
        "leyes": leyes[:80],
        "medios": {k: v for k, v in MEDIOS.items() if any(f[0] == k for f in FEEDS)},
    }
    guardar_json(os.path.join(salida, "noticias.json"), edicion, compacto=True)
    # Versión mínima para el aviso de última hora (la descarga el móvil cada 30 min)
    guardar_json(os.path.join(salida, "urgente.json"), {"generado": AHORA.isoformat(), "ultima_hora": ultima[:8],
                 "leyes": [{"id": l["id"], "estado": l["estado"], "titulo": l["titulo"]} for l in leyes[:80]]}, compacto=True)

    # --- memoria entre ejecuciones (podada)
    limite = (AHORA - timedelta(days=3)).isoformat()
    visto = {k: v for k, v in visto.items() if v > limite}
    cache_textos = {k: v for k, v in cache_textos.items() if v.get("t", "") > limite}
    cache_leyes = {k: v for k, v in cache_leyes.items() if not k.startswith("sumario_") or k[8:] >= (AHORA - timedelta(days=9)).strftime("%Y%m%d")}
    guardar_json(os.path.join(estado_dir, "visto.json"), visto, compacto=True)
    guardar_json(os.path.join(estado_dir, "textos.json"), cache_textos, compacto=True)
    guardar_json(os.path.join(estado_dir, "cache_leyes.json"), cache_leyes, compacto=True)
    guardar_json(os.path.join(estado_dir, "avisadas.json"), avisadas)
    print(f"✓ {len(por_imp)} noticias, {len(portada)} en portada, {len(ultima)} de última hora, "
          f"{len(leyes)} leyes · {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
