# Ecosistema Go — índice mantenido

Demo: **https://go-ecosystem.netlify.app** · código: **https://github.com/bioodev/go-ecosystem**

Hecho por [bioodev](https://github.com/bioodev) (Enrique Fernández). Código MIT, datos CC BY 4.0.

Índice de librerías, frameworks, bases de datos y servidores Go con **uso real medido**, actividad,
licencia y señales de riesgo. Cada entrada declara `kind`: `lib` (paquete importable) o `app`
(servidor o herramienta que no se importa). El tipo se deriva del dato, no de la sección de
awesome-go: si pkg.go.dev no reporta un paquete importable en la raíz del módulo, se puntúa
como app. Se regenera con un script una vez al mes y se publica como sitio
estático: HTML + CSS + JS + un `data.json`. Sin bundler, sin framework, sin base de datos.

## Por qué existe

Go no publica descargas por módulo. No hay equivalente a npm o PyPI, así que las listas de
«las más usadas» suelen ser opinión o estrellas de GitHub. Este índice usa `imported by` de
pkg.go.dev (cuántos módulos importan el paquete) y lo cruza con actividad, contribuidores,
releases y CVEs que afectan a la última versión.

El objetivo no es rankear por popularidad sino **descartar proyectos muertos o débiles** y saber
cuándo usar qué.

## Cómo funciona

```
seed.yaml ──► collect.py ──► data/raw/*.json
                                   │
                                   ▼
                              score.py ──► data/latest.json
                                   │        data/history/YYYY-MM.json
                                   ▼
                              build.py ──► site/data.json
                                   │
                                   ▼
                       deploy_netlify.sh ──► Netlify
```

| Paso | Qué hace | Coste |
|---|---|---|
| `collect.py` | GitHub REST (repo, contribuidores, releases, actividad), pkg.go.dev (`imported by`), proxy.golang.org, OSV | ~6 min la primera vez; después segundos por caché |
| `score.py` | filtros duros + score 0-100 + snapshot mensual | instantáneo |
| `build.py` | escribe `site/data.json` con deltas del mes anterior | instantáneo |
| `deploy_netlify.sh` | publica `site/` y **verifica** la URL pública | segundos |

Caché: 24 h para GitHub y proxy, 30 días para `imported by`, 7 días para OSV. Una corrida
interrumpida se reanuda con `--only <substring>`.

## Uso

Requisitos: Python 3 con `requests` y `PyYAML`, y un token de GitHub con acceso de lectura a la
API en `GITHUB_TOKEN`. Para publicar: `netlify-cli` y `NETLIFY_AUTH_TOKEN` (en el entorno o en
`.env.netlify`, que no se versiona).

```bash
./monthly.sh          # refresco completo: datos → score → JSON → deploy
./preview.sh          # servidor local en http://127.0.0.1:8099/ (fetch necesita HTTP)
./deploy_netlify.sh   # solo publicar site/ y verificar
python3 -m unittest discover -s tests -v
```

Un mes normal:

```bash
./monthly.sh
```

Programado:

```cron
0 4 1 * * cd /ruta/al/repo && ./monthly.sh >> monthly.log 2>&1
```

## Añadir un módulo

En `seed.yaml`:

```yaml
- {module: github.com/foo/bar/v2, repo: foo/bar, category: http, notes: "para qué sirve"}
```

- `module`: ruta de importación exacta, con `/v2`, `/v5`, mayúsculas incluidas.
- `repo`: `owner/repo` en GitHub.
- `pkg_path`: opcional. Si la raíz del módulo no es un paquete importable (apps como rqlite,
  SDKs multi-paquete como Temporal), apunta al subpaquete que sí lo es. Sin esto, `imported_by`
  queda en `null`.

Después:

```bash
python3 collect.py --only foo/bar && python3 score.py && python3 build.py
```

Categorías disponibles en el bloque `categories` del mismo archivo.

## Descubrir candidatos

```bash
python3 discover.py
python3 discover.py --deps rqlite/rqlite --deps nalgeon/redka
```

Promoción de awesome-go (masiva y revisable):

```bash
python3 -u enrich_candidates.py --workers 8   # data/proposals.csv
python3 classify_proposals.py                 # data/proposals_classified.csv (lib|app)
python3 promote.py --dry-run                  # ver qué entra
python3 promote.py                            # añade a seed.yaml sin duplicar
```

`classify_proposals.py` consulta pkg.go.dev; si responde 429, espera y reintenta. El resultado se
cachea en `data/raw_usage/` y `collect.py` lo reutiliza.

Genera `data/candidates.csv` con repos de awesome-go, búsqueda de GitHub y módulos que importan
proyectos insignia. Es una **lista de leads** (3.000+ filas), no el índice: incluye apps,
tutoriales y repos que no son librerías. Se revisa a mano y se mueve lo que interese al seed.

Enriquecimiento de awesome-go (filtra archivados, sin licencia, sin push en un año y <300 stars;
lee el `go.mod` para obtener la ruta real del módulo):

```bash
python3 -u enrich_candidates.py --workers 8
```

Escribe `data/proposals.csv`. Sigue mezclando librerías con servidores y apps: la sección de
awesome-go no distingue unos de otros, así que la decisión final es manual.

## Deploy

Netlify sirve `site/` tal cual: `netlify.toml` declara `publish = "site"` y los headers de caché
(`data.json` revalida; CSS/JS son inmutables porque llevan `?v=<hash>`). No hay build en Netlify.

`deploy_netlify.sh` sube la carpeta y comprueba el resultado contra la URL pública: 200, el título
esperado y `data.json` con módulos. Un deploy «live» sin esa comprobación no cuenta como publicado.

Todas las rutas del HTML son relativas (`./styles.css`, `./data.json`), así que el sitio funciona
igual en la raíz que bajo un subpath.

## Interfaz

- **Tabs**: Todo · Librerías · Apps y servidores. Cambian el conjunto y todos los gráficos.
- **Gráficos que filtran**: el donut de estado filtra por tier; las barras de categorías filtran por
  categoría; se desactivan pulsando el mismo segmento otra vez.
- **Controles**: búsqueda, categoría, tier y orden. Todo se refleja en la URL
  (`?kind=app&tier=core`), así que un enlace reproduce la vista.

## Datos

| Métrica | Fuente | Nota |
|---|---|---|
| `imported_by` | pkg.go.dev | módulos que importan el paquete; solo para `kind: lib` |
| stars, forks, issues, licencia, push | GitHub REST | visibilidad y estado del repo |
| contribuidores | GitHub REST | conteo por paginación |
| commits 52 semanas | GitHub stats/participation | actividad sostenida |
| release | GitHub releases + proxy.golang.org | última versión publicada |
| CVEs | OSV.dev | solo las que afectan a la última versión |

### Lo que este índice no puede decir

- **Descargas.** No existen para módulos Go. Cualquier cifra de descargas es inventada o de otro
  ecosistema.
- **Rendimiento.** Mide salud del proyecto, no velocidad. Para eso hace falta benchmark propio.
- **Tendencia con un solo mes.** El delta aparece desde el segundo snapshot mensual; el primer
  mes muestra «—».
- **Cobertura total.** 409 entradas (240 librerías, 169 apps/servidores) de 3.225 candidatos. No es «todo Go».

### Lectura de señales

- **`bajo mantenimiento`**: push antiguo pero uso alto (`google/uuid`, `gorilla/mux`). Librerías
  terminadas, no abandonadas.
- **`movido`**: repo archivado en GitHub con desarrollo en otra forja
  (`pocketbase/pocketbase` → `ganigeorgiev.com`). Se enlaza al destino, no se descarta.
- **`descartado`**: archivado, sin push >730 días con uso bajo, o sin licencia. Se conserva en el
  índice con sus razones para poder explicar la ausencia.

## Score

Dos escalas, porque una app no es importable y no tiene `imported by`. Pesos en `seed.yaml`,
visibles en el sitio:

| Señal | Librería (`lib`) | App/servidor (`app`) |
|---|---|---|
| `imported_by` (log) | 30 | — |
| stars (log) | 10 | 30 |
| contribuidores | 15 | 20 |
| actividad 52 semanas | 15 | 20 |
| release dentro de 12 meses | 10 | 15 |
| presión de issues | 10 | 15 |
| CVEs de la última versión | 10 | — |

Tiers: `core` ≥75, `estable` ≥55, `emergente` ≥35, `riesgo`, `descartado`.

El score ordena, no decide: el sitio muestra todas las métricas crudas.

## JSON

`site/data.json`:

```json
{
  "meta": {"generated_at": "...", "count": 71, "weights": {}, "thresholds": {}, "sources": []},
  "items": [{
    "module": "github.com/gin-gonic/gin",
    "repo": "gin-gonic/gin",
    "category": "http",
    "tier": "core",
    "score": 84.5,
    "reasons": [],
    "metrics": {"stars": 89616, "imported_by": 80811, "contributors": 543, "pushed_at": "..."},
    "raw_flags": {"maintenance_low": false},
    "delta": null
  }]
}
```

## Estructura

```
seed.yaml          # verdad curada: módulos, categorías, pesos, umbrales
collect.py         # recolección con caché y reanudación
discover.py        # candidatos (awesome-go, GitHub search, go list -m all)
enrich_candidates.py # metadata + go.mod de awesome-go → proposals.csv
classify_proposals.py # lib vs app + imported_by → proposals_classified.csv
promote.py         # proposals_classified.csv → seed.yaml (sin duplicar)
score.py           # filtros duros + score (dos escalas) + snapshot mensual
build.py           # genera site/data.json (con deltas)
deploy.py          # empaqueta site/ y lo publica por API
deploy_netlify.sh  # publica site/ en Netlify y verifica
monthly.sh         # collect + score + build + deploy
preview.sh         # servidor local
site/              # index.html + app.js + styles.css + data.json (artefacto)
data/raw/          # caché (no versionado)
data/latest.json   # resultado del score
data/history/      # un snapshot por mes (versionado)
tests/             # unittest del scoring
```

## Decisiones de diseño

- **Buildless de verdad.** El sitio es una tabla con filtros; 7 KB de JS vanilla resuelven sin
  bundler, sin dependencias y sin paso de compilación. Preact también habría funcionado, pero
  añade una capa que aquí no compra nada.
- **El JSON es el contrato.** El HTML no se regenera: se cambia `data.json` y el sitio queda
  actualizado. Eso permite reemplazar el front sin tocar el pipeline.
- **Sin analytics, sin cookies, sin fuentes externas.** Todo se sirve desde el mismo origen.
- **Git commitea el resultado, no el caché.** `data/history/` y `site/data.json` quedan
  versionados; `data/raw/` no.

## Publicación

| Destino | URL | Rol |
|---|---|---|
| GitHub | https://github.com/bioodev/go-ecosystem | código, público |
| Netlify | https://go-ecosystem.netlify.app | demo en vivo |

```bash
git push origin main
./deploy_netlify.sh       # publica site/ y verifica
```

## Tests

`python3 -m unittest discover -s tests` cubre: sano → core, archivado → descartado, push viejo
con uso bajo → descartado, push viejo con uso alto → no descartado, sin licencia → descartado,
métricas conservadas al descartar.
