# Stock de tecnología Go

Índice local y reproducible de librerías, frameworks, bases de datos y servidores Go, con
métricas de uso real, actividad y señales de riesgo. Genera una página HTML que abre con doble
clic, sin servidor ni build.

## Cómo se usa

```bash
cd /root/go-stock
python3 collect.py        # APIs → data/raw/ (cacheado; primera vez ~6 min)
python3 score.py          # data/raw/ → data/latest.json
python3 build.py          # data/latest.json → dist/index.html
xdg-open dist/index.html  # o abrir el archivo a mano
```

Filtros por URL (útiles para compartir): `dist/index.html?tier=core&cat=database&q=sqlite`.

## Qué mide y de dónde

| Métrica | Fuente | Nota |
|---|---|---|
| `imported_by` | pkg.go.dev («Imported by: N modules») | uso real; solo existe si el módulo es un paquete importable |
| stars, forks, issues, licencia, push | GitHub REST | visibilidad y estado del repo |
| contribuidores | GitHub REST (conteo por paginación) | no mide bus factor por sí solo |
| commits 52 semanas | GitHub stats/participation | actividad sostenida, no picos |
| release | GitHub releases + proxy.golang.org | última versión publicada |
| CVEs | OSV.dev | **solo las que afectan la última versión** |

**Lo que no existe:** descargas por módulo. Go no las publica; cualquier cifra de «descargas»
para un módulo Go es inventada o de otro ecosistema. `deps.dev` tampoco sirve: su endpoint de
dependents devuelve `404 version not found` para módulos Go (probado 2026-11-28).

## Criterios

Filtros duros (tier `descartado`, con razones visibles):

- repo archivado (salvo que el seed declare `moved_to`),
- sin push hace más de 730 días **y** menos de 1.000 módulos que lo importen,
- sin licencia (un `NOASSERTION` no es «sin licencia»: se marca `licencia: otra`).

Señales del score (0-100, pesos en `seed.yaml`): imported_by 30, stars 10, contribuidores 15,
actividad 15, releases 10, presión de issues 10, CVEs 10.

Tiers: `core` (≥75), `estable` (≥55), `emergente` (≥35), `riesgo`, `descartado`.

Decisiones deliberadas:

- **Un push viejo con uso alto no es un proyecto muerto.** `google/uuid` (93.000 módulos) lleva
  743 días sin push porque está terminado, no abandonado. Se marca «bajo mantenimiento».
- **Un repo archivado puede estar movido.** `pocketbase/pocketbase` está archivado porque el
  desarrollo se mudó a `ganigeorgiev.com/pocketbase/pocketbase`; el seed lo declara con
  `moved_to` y el índice lo muestra como «movido», no como muerto.
- **El score ordena, no decide.** La tabla muestra todas las métricas crudas para que un número
  alto no esconda un riesgo.

## Añadir un módulo

En `seed.yaml`:

```yaml
- {module: github.com/foo/bar/v2, repo: foo/bar, category: http}
```

- `module`: ruta de importación exacta (con `/v2`, `/v5`…).
- `repo`: `owner/repo` en GitHub.
- `pkg_path`: opcional; si la raíz del módulo no es un paquete importable, apunta al subpaquete
  que sí lo es. Sin esto, `imported_by` queda en `null` (p. ej. `prometheus/client_golang` →
  `prometheus/client_golang/prometheus`).

Después: `collect.py --only foo/bar && score.py && build.py`.

## Descubrir candidatos

```bash
python3 discover.py                          # awesome-go + búsqueda GitHub
python3 discover.py --deps rqlite/rqlite     # + módulos que importa un proyecto
```

Genera `data/candidates.csv` (3.000+ filas). Es una **lista de leads**, no el índice: incluye
apps, tutoriales y repos que no son librerías. Revisar y mover a mano los que interesen.

## Crecimiento

`data/history/YYYY-MM.json` guarda un snapshot por mes (stars, imported_by, contribuidores). A
partir del segundo mes el HTML muestra el delta. El primer mes muestra «—» porque no hay contra
qué comparar.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

Cubren: sano → core, archivado → descartado, push viejo con uso bajo → descartado, push viejo
con uso alto → no descartado, sin licencia → descartado, métricas conservadas al descartar.

## Estructura

```
seed.yaml          # verdad curada: módulos, categorías, pesos, umbrales
collect.py         # recolección con caché (24 h GitHub, 30 d uso, 7 d OSV)
discover.py        # candidatos (awesome-go, GitHub search, go list -m all)
score.py           # filtros duros + score + snapshot mensual
build.py           # HTML zero-build con datos embebidos
data/raw/          # caché por repo (no versionar)
data/latest.json   # resultado del score
data/history/      # snapshots mensuales (versionar)
dist/              # índice HTML + data.json
tests/             # unittest
```

## Límites conocidos

- Cobertura: 69 módulos curados; el universo de candidatos es 3.225 y crece. No es «todo Go».
- `imported_by` mide módulos que importan el paquete, no personas ni empresas.
- El score usa proxies (presión de issues, actividad por commits) y es discutible por diseño;
  los pesos están a la vista para cambiarlos.
- Las métricas son una foto: sin histórico no hay tendencia. El primer delta aparece al mes
  siguiente.
- No se ha medido rendimiento de ninguna librería; mide salud del proyecto, no velocidad.
