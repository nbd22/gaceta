# -*- coding: utf-8 -*-
"""Lista de fuentes de La Gaceta.

sesgo: etiqueta aproximada de línea editorial, solo para mostrar el espectro.
  izq = izquierda · cizq = centroizquierda · centro · cder = centroderecha · der = derecha
  agencia = agencia de noticias · int = medio internacional · oficial = boletín oficial
seccion: pista de sección si el feed ya viene separado por temas (None = portada, se clasifica por palabras).
tipo: noticia | opinion
"""

EP = "https://www.europapress.es/rss/rss.aspx?ch="

MEDIOS = {
    "europapress": {"nombre": "Europa Press", "sesgo": "agencia"},
    "efe":         {"nombre": "EFE", "sesgo": "agencia"},
    "eldiario":    {"nombre": "elDiario.es", "sesgo": "izq"},
    "infolibre":   {"nombre": "infoLibre", "sesgo": "izq"},
    "elpais":      {"nombre": "El País", "sesgo": "cizq"},
    "cincodias":   {"nombre": "Cinco Días", "sesgo": "centro"},
    "20minutos":   {"nombre": "20minutos", "sesgo": "centro"},
    "lavanguardia":{"nombre": "La Vanguardia", "sesgo": "centro"},
    "rtve":        {"nombre": "RTVE", "sesgo": "centro"},
    "diariosevilla":{"nombre": "Diario de Sevilla", "sesgo": "centro"},
    "elconfidencial":{"nombre": "El Confidencial", "sesgo": "cder"},
    "elmundo":     {"nombre": "El Mundo", "sesgo": "cder"},
    "elespanol":   {"nombre": "El Español", "sesgo": "cder"},
    "expansion":   {"nombre": "Expansión", "sesgo": "cder"},
    "abc":         {"nombre": "ABC", "sesgo": "der"},
    "okdiario":    {"nombre": "OKDIARIO", "sesgo": "der"},
    "bbcmundo":    {"nombre": "BBC Mundo", "sesgo": "int"},
    "investing":   {"nombre": "Investing.com", "sesgo": "centro"},
    "marketwatch": {"nombre": "MarketWatch", "sesgo": "int"},
    "fotogramas":  {"nombre": "Fotogramas", "sesgo": "centro"},
    "espinof":     {"nombre": "Espinof", "sesgo": "centro"},
    "variety":     {"nombre": "Variety", "sesgo": "int"},
    "boe":         {"nombre": "BOE", "sesgo": "oficial"},
    "boja":        {"nombre": "BOJA", "sesgo": "oficial"},
}

FEEDS = [
    # --- Agencia (base de "Los hechos") ---
    ("europapress", EP + "00066", "nacional", "noticia"),
    ("europapress", EP + "00069", "internacional", "noticia"),
    ("europapress", EP + "00136", "economia", "noticia"),
    ("europapress", EP + "00145", "bolsa", "noticia"),
    ("europapress", EP + "00073", "sociedad", "noticia"),
    ("europapress", EP + "00068", "nacional", "noticia"),
    ("europapress", EP + "00298", "ciencia", "noticia"),
    ("europapress", EP + "00072", "ciencia", "noticia"),
    ("europapress", EP + "00071", "cultura", "noticia"),
    ("europapress", EP + "00128", "cine", "noticia"),
    ("europapress", EP + "00067", "deportes", "noticia"),
    ("europapress", EP + "00279", "sevilla", "noticia"),
    ("europapress", EP + "00140", None, "urgente"),
    ("efe", "https://efe.com/feed/", None, "noticia"),

    # --- Periódicos generalistas ---
    ("eldiario", "https://www.eldiario.es/rss/", None, "noticia"),
    ("eldiario", "https://www.eldiario.es/rss/andalucia/", "sevilla", "noticia"),
    ("infolibre", "https://www.infolibre.es/rss/", None, "noticia"),
    ("elpais", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/portada", None, "noticia"),
    ("elpais", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/espana/portada", "nacional", "noticia"),
    ("elpais", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/internacional/portada", "internacional", "noticia"),
    ("20minutos", "https://www.20minutos.es/rss/", None, "noticia"),
    ("lavanguardia", "https://www.lavanguardia.com/rss/home.xml", None, "noticia"),
    ("rtve", "https://api2.rtve.es/rss/temas_noticias.xml", None, "noticia"),
    ("elconfidencial", "https://rss.elconfidencial.com/espana/", "nacional", "noticia"),
    ("elmundo", "https://e00-elmundo.uecdn.es/elmundo/rss/portada.xml", None, "noticia"),
    ("elespanol", "https://www.elespanol.com/rss/", None, "noticia"),
    ("abc", "https://www.abc.es/rss/2.0/portada/", None, "noticia"),
    ("okdiario", "https://okdiario.com/feed", None, "noticia"),
    ("bbcmundo", "https://feeds.bbci.co.uk/mundo/rss.xml", "internacional", "noticia"),
    ("diariosevilla", "https://www.diariodesevilla.es/rss/sevilla/", "sevilla", "noticia"),
    ("diariosevilla", "https://www.diariodesevilla.es/rss/andalucia/", "sevilla", "noticia"),

    # --- Economía y bolsa ---
    ("cincodias", "https://feeds.elpais.com/mrss-s/pages/ep/site/cincodias.elpais.com/portada", "economia", "noticia"),
    ("expansion", "https://e00-expansion.uecdn.es/rss/mercados.xml", "bolsa", "noticia"),
    ("investing", "https://es.investing.com/rss/news_25.rss", None, "noticia"),
    ("marketwatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories", "bolsa", "noticia"),
    ("marketwatch", "https://feeds.content.dowjones.io/public/rss/mw_marketpulse", "bolsa", "noticia"),

    # --- Cine ---
    ("fotogramas", "https://www.fotogramas.es/rss/all.xml/", "cine", "noticia"),
    ("espinof", "https://www.espinof.com/feedburner.xml", "cine", "noticia"),

    # --- Opinión (solo para el apartado de opinión) ---
    ("elpais", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/section/opinion/portada", None, "opinion"),
    ("eldiario", "https://www.eldiario.es/rss/opinion/", None, "opinion"),
    ("elmundo", "https://e00-elmundo.uecdn.es/elmundo/rss/opinion.xml", None, "opinion"),
    ("abc", "https://www.abc.es/rss/2.0/opinion/", None, "opinion"),
]

# Fuentes que se prefieren para el texto completo de "Los hechos" (de más neutral a menos),
# siempre que su página deje extraer el texto.
PRIORIDAD_TEXTO = ["europapress", "efe", "20minutos", "bbcmundo", "rtve", "lavanguardia",
                   "diariosevilla", "cincodias", "investing", "elconfidencial", "elespanol",
                   "elpais", "elmundo", "eldiario", "abc", "infolibre", "okdiario",
                   "expansion", "fotogramas", "espinof", "marketwatch", "variety"]

LADO_OPINION = {"izq": "izquierda", "cizq": "izquierda", "cder": "derecha", "der": "derecha"}
