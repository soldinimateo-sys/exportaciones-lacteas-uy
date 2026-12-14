# Exportaciones lácteas de Uruguay: ¿por qué cambió la facturación?

Pipeline que baja los DUA de exportación de la Dirección Nacional de Aduanas, los carga en PostgreSQL y los
valida contra los informes de INALE. Un dashboard en Streamlit descompone la variación de la facturación láctea
entre dos períodos en **escala, mezcla de productos, mezcla de destinos y precio**.

## Pregunta

> La facturación láctea cambió X entre el período A y el B. ¿Cuánto fue porque exportamos más o menos, cuánto por
> **qué** productos exportamos, cuánto por **a dónde** fueron y cuánto por **precio**?

Mirar solo el total, o solo el US$/t promedio, mezcla esas cuatro cosas. Un precio promedio que baja puede ser un
precio que bajó, o más toneladas de un producto barato, o más ventas a un destino que paga menos por el mismo
producto.

## Datos

- **Fuente:** DUA de exportación publicados por la DNA en su FTP público (`ftp.aduanas.gub.uy`, archivos
  mensuales de ingresos, modificaciones y anulaciones). Desde enero de 2024.
- **Universo:** capítulos NCM **0401–0406** (leche, leche en polvo, suero, manteca, quesos), régimen 40,
  subrégimen 41. Cinco productos: leche en polvo entera (LPE), leche en polvo descremada (LPD), quesos, manteca y
  otros lácteos.
- **Valor:** US$ FOB. **Cantidad:** kilos netos. **Destino:** país de destino. **Fecha:** la de solicitud del DUA.
- **No se cargan datos del exportador** (nombre ni documento): el lector los descarta al leer el XML.
- **Correcciones:** Aduanas modifica los DUA hasta uno o dos meses después. La carga reaplica siempre las
  modificaciones posteriores y el dashboard marca los dos últimos meses como **provisorios**.

**Validación contra INALE.** Con los datos tal como estaban cuando INALE publicó sus informes (abril y junio de
2026), las toneladas de LPE, LPD y quesos difieren 0,2% o menos y los dólares quedan dentro de ±0,5%; manteca
queda entre −0,1% y +2,4%. Eso indica que INALE usa los mismos DUA, con la misma fecha y el mismo subrégimen. El
total de INALE es unos US$ 4–5 M por mes mayor porque incluye preparaciones del capítulo 19 (dulce de leche, entre
otras), que acá quedan afuera.

## Método

La facturación es la suma, sobre cada producto *p* y cada destino *d*, de toneladas × US$ por tonelada. Las
toneladas se escriben como una cadena de participaciones:

```
V = Σ_p,d   Q  ×  s_p  ×  s_d|p  ×  u_pd
```

| Término | Qué es | Barra | Pregunta que contesta |
|---|---|---|---|
| Q | toneladas totales exportadas | **Escala** | ¿Exportamos más o menos en total? |
| s_p | participación del producto en las toneladas | **Mezcla de productos** | ¿Cambió qué exportamos? |
| s_d\|p | participación del destino dentro del producto | **Mezcla de destinos** | Para cada producto, ¿cambió a dónde fue? |
| u_pd | US$ FOB por tonelada del producto en el destino | **Precio** | Con todo lo demás igual, ¿cobramos más o menos? |

La variación se reparte con **LMDI-I aditivo** (Ang): cada efecto es la suma, sobre las combinaciones producto ×
destino, de *cuánto cambió el factor* (su logaritmo) × *cuánto pesa la combinación en dólares* (la media
logarítmica de lo facturado en A y en B). Los cuatro efectos suman exactamente la variación total, sin residuo.

El dashboard muestra la cascada de los cuatro efectos, la tabla por producto y destino con las combinaciones que
más explican, y el detalle de cada producto (volumen del producto, mezcla de destinos y precio). La pestaña
"Cómo se calcula" explica la fórmula y cómo leer cada barra.

## Hallazgos (enero–noviembre 2026 contra enero–noviembre 2025)

### 1. Más toneladas compensaron precios más bajos
La facturación láctea subió US$ 7,7 M (+0,9%), de 842,4 a 850,1 M. Las toneladas crecieron 7,6% y aportaron
+59,2 M (escala). Los precios restaron 55,7 M, concentrados en leche en polvo entera (−50,8 M; US$/t −7,8%) y
manteca (−11,7 M; −18,8%). En LPD, quesos y otros lácteos los precios subieron (+6,8 M). La mezcla de productos y
de destinos sumó +4,2 M.

### 2. El volumen de LPE no cayó: se redistribuyó desde Argelia
La facturación de LPE a Argelia bajó US$ 98,2 M, pero no porque Uruguay exportara menos LPE: las toneladas del
producto crecieron 8%. Si Argelia hubiera mantenido su porción, ese crecimiento le habría sumado 19,1 M. Lo que
cambió es el destino. Argelia pasó de recibir el 50% de las toneladas de LPE al 35% (de 76 mil a 57 mil t), lo
que explica −90,0 M de mezcla de destinos. Ese volumen fue sobre todo a Brasil (+10 mil t; +25,9 M de mezcla de
destinos), Nigeria (+19,9 M), Venezuela (+17,5 M), México (+14,7 M) y Egipto (+13,5 M). Además, el precio en
Argelia cayó 10% (−27,3 M), el doble que en Brasil (−5%).

**Preguntas que abre:** ¿Argelia compró menos (por sus licitaciones) o los exportadores eligieron otros mercados?
¿Por qué el precio cayó más ahí? Para responderlas habría que cruzar con las importaciones de Argelia por origen
(UN Comtrade) y con el precio de referencia de Oceanía.

*Octubre y noviembre de 2026 son provisorios: los DUA siguen modificándose durante uno o dos meses.*

## Decisiones de diseño

El detalle de cada una, con números y alternativas descartadas, está en
[`docs/decisiones-datos.md`](docs/decisiones-datos.md).

- **Producto primero.** La cadena es *qué se vendió → a dónde*: la mezcla de destinos se mide dentro de cada
  producto. Para una láctea, la pregunta natural es primero el producto; la vista destino primero queda fuera de
  alcance.
- **Kilos, no litros de leche equivalentes.** Medir en litros pondría a todos los productos en la misma moneda
  física, pero no hay factores de conversión con fuente verificada, y LPD y manteca son **coproductos**: salen de
  la misma leche (la grasa a manteca, el resto a LPD), así que sumarles litros a los dos cuenta dos veces la misma
  leche. La opción queda en el código y se habilita solo con factores para todos los productos.
- **Valor unitario no es precio.** El "efecto precio" es el cambio de US$ FOB por tonelada de cada producto en
  cada destino. Mezcla calidades, presentaciones dentro de un mismo código (por ejemplo, tipos de queso) y
  contratos pactados antes. No es un precio de mercado.
- **Destinos chicos agrupados en "Otros".** Dentro de cada producto, los destinos con menos del 1% de las
  toneladas en los dos períodos se tratan como un solo destino (el umbral es un parámetro). Sin esto, la tabla se
  llena de destinos sin peso que aparecen y desaparecen.
- **Ceros: límite exacto.** Un destino que existe en un solo período no tiene precio en el otro. La solución
  habitual (reemplazar el cero por un número diminuto) inventa un precio y pasa parte del destino ganado o perdido
  al efecto precio: en enero–septiembre de 2026, US$ 3,4 M. Se usa el límite exacto de ese método: el destino va
  entero a mezcla de destinos (o a mezcla de productos si falta el producto entero).
- **Fecha de solicitud, no de embarque.** Es la única fecha que publica la fuente y la misma que usa INALE. Una
  exportación puede embarcarse el mes siguiente.

## Puntos a mejorar

- **Lectura de un destino suelto.** En el detalle de un producto, la columna "volumen del producto" de un destino
  es lo que le habría tocado si mantenía su porción, y el cambio de porción va a "mezcla de destinos": el cambio
  real de toneladas del destino es la suma de las dos (en Argelia, +19,1 − 90,0 = −70,9 M). Una columna "volumen
  de la celda" lo haría directo.

## Cómo correrlo

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && cp .env.example .env
docker-compose up -d                                        # Postgres 16 en el puerto 5433
.venv/bin/python -m src.cargar --desde 2024-01 --descargar  # baja del FTP y carga (unos 5 minutos)
.venv/bin/streamlit run app/dashboard.py
.venv/bin/python -m pytest -q
```

Más detalle técnico (estructura, base, carga diaria, scripts de validación) en [`CLAUDE.md`](CLAUDE.md).

## Cómo trabajé con IA

- **El código lo escribió Claude Code a partir de una especificación mía.** Se trabajó por fases, y en cada
  parada revisé lo hecho y aprobé, corregí o tomé las decisiones abiertas antes de seguir. El prompt inicial y
  las decisiones de cada fase están en [`docs/proceso/`](docs/proceso/).
- **Ningún número lo estima el modelo.** Todas las cifras salen de consultas SQL o de scripts de Python, y los
  datos se validan contra los informes publicados por INALE.
- **Las decisiones sobre los datos están documentadas**, con lo que se descartó y por qué, en
  [`docs/decisiones-datos.md`](docs/decisiones-datos.md).
