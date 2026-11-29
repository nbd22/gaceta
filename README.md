# La Gaceta

App personal de noticias: los hechos de varios medios de todo el espectro, cómo lo cuenta cada uno,
opinión de ambos lados, leyes (BOE, BOJA y prensa), bolsa de EE. UU., cine y avisos de última hora.

- `generador/` — script en Python que cada 30 min lee los RSS, agrupa noticias y publica `noticias.json`.
- `.github/workflows/edicion.yml` — lo ejecuta gratis en GitHub Actions y lo publica en GitHub Pages.
- `web/` — la interfaz (estilo periódico).
- `android/` — la APK: envuelve la interfaz, guarda la última edición para leer sin conexión y avisa de la última hora.

Puesta en marcha: repo público `la-gaceta` → Settings → Pages → rama `gh-pages`.
Los datos quedan en `https://guille027.github.io/la-gaceta/noticias.json`.
