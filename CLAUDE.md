# Exportaciones lácteas de Uruguay: descomposición LMDI

## Objetivo
Pipeline que baja los DUA de exportación de la DNA (FTP de Aduanas), carga en PostgreSQL los ítems de
exportación láctea y alimenta un dashboard Streamlit. El dashboard descompone la variación de la
facturación entre dos períodos en **escala, mezcla de productos, mezcla de destinos y precio** (LMDI-I
aditivo, producto primero).

Pregunta: "la facturación cambió X entre A y B: ¿cuánto porque exportamos más o menos, cuánto por qué
productos, cuánto por a dónde fueron y cuánto por precio?"

Especificación completa: `docs/proceso/01_prompt_inicial.md`.

## Reglas de trabajo
- Se trabaja por fases (0 → 4). Al cerrar cada fase hay que parar, resumir y esperar el OK del usuario.
- Si un supuesto no coincide con los datos, hay que avisar antes de seguir. No se inventan códigos, campos
  ni factores.
- Los números salen siempre de código (SQL/Python), nunca estimados.
- **Nunca se cargan ni se muestran datos del exportador** (`DDDNOMBRE`, `DDLIBR_TRIBU`, `DDTIPO_DOCUM`).
  El parser los descarta al vuelo.
- Este archivo se mantiene actualizado.
- Documentación del proceso:
  - cada hallazgo o decisión sobre los datos va a `docs/decisiones-datos.md`, ordenado por tema (fuente y
    formato, limpieza y clasificación, validación contra INALE, método, limitaciones), con qué se encontró, qué
    se decidió y qué se descartó;
  - al cerrar cada fase se agrega `docs/proceso/NN_decisiones_faseX.md` (hallazgo → decisión).

## Estado
- Fase 0 (verificar la fuente): cerrada.
- Fase 1 (ingesta y base): cerrada.
- Fase 2 (descomposición LMDI): cerrada.
- Fase 3 (dashboard): cerrada, con la pestaña "Cómo se calcula".
- README completo: escrito; los hallazgos los redacta el usuario (los números se verifican con código).
- La fase 4 (despliegue) se hace solo si la pide el usuario.

## Fuente: lo verificado (fase 0)
FTP anónimo `ftp://ftp.aduanas.gub.uy/DUA%20Diarios%20XML/`. Doc oficial: `docs/fuente/FormatoDUADiariosPublicos.htm`
(se bajó del mismo FTP).

- **Nombres reales de archivo** (difieren de la documentación): en cada carpeta de año hay `ddaaaammdd.zip` (diarios) y
  `dmaaaamm.zip` (mensuales). Cada zip mensual trae `dmingaaaamm.xml`, `dmmodaaaamm.xml` y `dmanuaaaamm.xml`. El
  mensual del mes en curso se reescribe a diario.
- XML ISO-8859-1. Ing y Mod: `ROW_DUASDIA` (un ítem por fila). Anu: `ROW` con `DFANOPRE` (año) y `DDNUME_CORRE_PUBLICO`.
- Los tags reales son `DDCODI_REGI` (régimen) y `DDTIPO_OPERA` (subrégimen). `DDDNOMBRE` aparece una sola vez
  (exportador) y no se lee.
- `DDTIPO_REGI`: `I` importación, `E` exportación, `T` tránsito. Exportación: `DDCODI_REGI=40`. En lácteos, el
  subrégimen `41` concentra casi todo. `N1`, `N2` y `4R` aparecen con montos ínfimos. **El significado de cada
  subrégimen no está en Datos Básicos.** Decisión: **solo subrégimen 41**. Lo excluido (US$ 36.965,
  0,0013%) queda en `data/control/excluidos_subregimen.csv`.
- Los ítems **no tienen número propio**. El orden de las filas dentro de un DUA no es estable (lo dice la doc).
- `DDNUME_CORRE_PUBLICO` viene con ceros a la izquierda: se normaliza a entero. La clave del DUA es (año, número).
- Peso: `DDUNID_FIDES=10` (kg) en todos los lácteos, y `DDPESO_NETO` coincide con `DDUNID_FIQTY` → **kg**.
- `DDPUER_EMBAR` = país de destino con código numérico ISO-3166 (tabla `rgpais` de Datos Básicos: `RGPAIS`, `RGPAISDSC`, `RGPAISISO`).
- `DDVAD_INCR`: la doc no dice ni moneda ni base. Los US$/kg de oct-2024 (LPE 3,64; LPD 2,86; manteca 5,92;
  quesos 4,98) son compatibles con US$ FOB. **Confirmado: US$ FOB** (cierra contra INALE, que publica en US$ FOB).
- **INALE usa los mismos DUA, con fecha de solicitud (`DDFECH_INGSI`) y subrégimen 41.** Con los datos tal como
  estaban al publicar, cierra en 0–0,5% en LPE, LPD y quesos. Los datos corregidos de hoy pueden diferir un par de
  puntos (abril de 2026, LPE: −2,1%). Usamos los corregidos y marcamos los 2 últimos meses como provisorios.
- **Los Mod cruzan meses.** `dmmod202410` reescribe unos 500 DUA lácteos, la mayoría con fecha de septiembre y
  algunos de junio a agosto. Por eso el mes más reciente sigue cambiando por uno o dos meses, y la ingesta tiene que
  procesar los Mod de los meses posteriores.
- La carpeta `Cumplidos` aparece vacía en el listado anónimo.
- Hay una carpeta `Indicadores` (CSV mensuales de la DNA, con peso bruto y valor CIF por aduana). No se usa.

## Mapeo NCM → producto (verificado contra INALE)
| Prefijo | Producto | Nota |
|---|---|---|
| 040221, 040229 | LPE | Incluye la crema en polvo (0402.21.30, 0402.29.30), que tuvo 0 exportaciones en 2024–2026 |
| 040210 | LPD | |
| 0406 | Quesos | |
| 040510, 040590 | Manteca | Con el aceite de manteca (0405.90) cierra contra INALE; sin él da −6% |
| resto de 0401–0406 | Otros lácteos | incluye lactosuero 0404 |

**Universo decidido: solo 0401–0406.** El "Total Exportado" de INALE incluye además el capítulo 1901 (dulce de
leche, preparaciones), unos US$ 4–5 M por mes. No se incluye (ver la entrada 2.3 de `docs/decisiones-datos.md`).

## Base (fase 1)
- Postgres 16 en docker-compose, **puerto 5433** (el 5432 lo usa otro proyecto). Credenciales en `.env`
  (copia de `.env.example`).
- Tablas:
  - `dua_items`: sin `nro_item`, porque la fuente no lo tiene;
  - `productos`: prefijo NCM → producto, gana el prefijo más largo;
  - `paises`: de `rgpais`;
  - `cargas`: log por archivo y tipo (ing/mod/anu), con lo excluido por subrégimen y por fecha.
- Vistas: `ncm_producto`, `celdas_mes` (mes × producto × destino → t y US$) y `meses` (estado `incompleto` /
  `provisorio` / `cerrado`).
- Usuario de solo lectura `lacteos_ro` para el dashboard: se crea en `db/init/` al inicializar el volumen.
- Filtros al cargar: exportación, régimen 40, subrégimen 41, NCM 0401–0406, fecha ≥ 2024-01-01.
- **Recargar siempre desde un mes hasta el último.** Los Mod cruzan meses: recargar solo un mes viejo revertiría
  correcciones posteriores. `src.cargar` lo hace solo.
- `cargas.usd_excluido_subregimen` es un flujo (cuenta cada vez que un DUA aparece en un ing o un mod), no un
  stock. Lo que hay hoy excluido está en `data/control/excluidos_subregimen.csv`.

## Método (fase 2)
- La identidad es V = Q × s_p × s_d|p × p, producto primero, con LMDI-I aditivo; no deja residuo. El drill-down de
  un producto usa 3 efectos y coincide con la suma por destino de los 4.
- **Ceros: límite exacto (ε → 0), no ε fijo.** Una celda de un solo período va entera a mezcla de destinos, o a
  mezcla de productos si el producto falta entero. Con ε = 1e-10 se inflaba el efecto precio (ver la entrada 4.3
  de `docs/decisiones-datos.md`).
- Los destinos con < 1% de las toneladas del producto en los dos períodos se agrupan en "Otros" (parámetro).
- Unidad: kilos. Litros solo si hay `factor_litros` para todos los productos (hoy ninguno).
- Las cantidades van en toneladas (en LMDI da lo mismo que kilos) y los valores en US$.

## Dashboard (fase 3)
- Atajos de período: mes contra el mismo mes del año anterior, acumulado del año, 12 meses móviles y
  personalizado. Por defecto excluye el mes incompleto y avisa si el período tiene meses provisorios.
- **Cascada de efectos desde cero:** arranca en 0, pasa por los cuatro efectos y termina en ΔV. La facturación de
  A y de B va como números arriba del gráfico. No se usa eje cortado: deformaba las barras de A y B (una
  diferencia de 0,9% se veía como de 8%). Lo mismo en el drill-down.
- Colores de la guía de visualización (par divergente validado): azul suma, rojo resta, gris totales. Las celdas
  destacadas llevan fondo amarillo y ★, para no depender solo del color.
- El texto automático sale de una plantilla (`src/tablero.py`), sin IA. Nunca dice "mejoró la mezcla".
- Streamlit muestra los nulos como "None" aunque el Styler los formatee: en las tablas, los US$/t vacíos se pasan
  a texto "—".
- Dos pestañas: **Descomposición** (todo lo anterior) y **Cómo se calcula** (la fórmula, qué es cada término, qué
  dice cada barra y cómo leerlo; texto fijo, sin números de los datos). Las definiciones de las barras salen de
  `DEFINICIONES` en `src/tablero.py`, las mismas del tooltip.

## Puntos a mejorar
- **Lectura de un destino en el detalle de un producto.** La columna "volumen del producto" de una fila es lo que
  le habría tocado al destino si mantenía su porción (crece con el total del producto), y la caída o suba real de
  sus toneladas queda partida entre esa columna y "mezcla de destinos". Ejemplo: LPE → Argelia, ene–nov 2026
  contra 2025, muestra volumen +19 M aunque sus toneladas cayeron 24,5%; el volumen real es +19 − 90 = −71 M. Una
  opción es agregar la columna "volumen de la celda" (volumen del producto + mezcla de destinos).

## Estructura
```
data/raw/            (gitignored) zips del FTP: dm/ mensuales y datos_basicos/
data/control/        PDF de INALE, inale.csv (extraído), conciliacion_fase0.csv, excluidos_subregimen.csv
data/interim/        (gitignored) salida de reproducir_historia.py
src/dua_xml.py       lectura en streaming de los zip mensuales (sin datos del exportador)
src/descarga.py      descarga por FTP (ftplib, modo pasivo)
src/cargar.py        ingesta a Postgres (Ing → Mod → Anu, mes a mes, una transacción por mes)
src/lmdi.py          descomposición LMDI (4 efectos, drill-down de 3, agrupación en "Otros")
src/consultas.py     celdas producto × destino de dos períodos desde la base
src/tablero.py       lógica del dashboard sin Streamlit: períodos, texto automático, celdas destacadas, Excel
app/dashboard.py     dashboard Streamlit + Plotly (lee con el usuario de solo lectura, DATABASE_URL_RO)
db/schema.sql        esquema y vistas (idempotente; lo aplica src.cargar)
tests/               pytest; los tests de ingesta usan la base lacteos_test en el mismo servidor
docs/decisiones-datos.md  registro de decisiones sobre los datos
docs/proceso/        cómo se construyó el proyecto: prompt inicial y decisiones de cada fase
docs/fuente/         documentación oficial del formato
scripts/explore/     scripts exploratorios de la fase 0
```

## Cómo correr
Entorno: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cp .env.example .env`

Base y carga:
- `docker-compose up -d` (con guion: el plugin `docker compose` no está instalado).
- `.venv/bin/python -m src.cargar --desde 2024-01 --descargar`: baja del FTP y carga todo, unos 5 minutos.
- Cron diario: `.venv/bin/python -m src.cargar --desde <mes anterior> --descargar`.
- `.venv/bin/python scripts/control_inale.py`: tabla de control → `data/control/control_inale_base.csv`.
- `.venv/bin/python -m pytest -q`. `tests/test_dashboard.py` corre el dashboard sin interfaz (AppTest) si la
  base está cargada.
- Dashboard: `.venv/bin/streamlit run app/dashboard.py` (configuración en `.streamlit/config.toml`).

Fase 0 (reproducible):
1. `.venv/bin/python -m src.descarga --desde 2024-01`: baja los mensuales a `data/raw/dm/`.
2. `.venv/bin/python scripts/extraer_inale.py`: tablas de los PDF de INALE → `data/control/inale.csv`.
3. `.venv/bin/python scripts/reproducir_historia.py`: aplica Ing/Mod/Anu de todos los meses en orden; tarda unos
   5 minutos y escribe en `data/interim/`.
4. `.venv/bin/python scripts/conciliar_inale.py`: tabla INALE contra DUA → `data/control/conciliacion_fase0.csv`.
