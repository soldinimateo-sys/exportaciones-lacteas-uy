# 01. Prompt inicial

Especificación con la que arrancó el proyecto en Claude Code. Es el texto original sin el contexto personal;
la especificación técnica, las reglas de trabajo y las tareas de cada fase no cambiaron. Las tareas 6 y 7 de la
fase 0 aparecen después de "Parás acá", igual que en el original.

---

# Proyecto: descomposición de las exportaciones lácteas de Uruguay

## Objetivo
Un pipeline que baja los DUA de exportación de la Dirección Nacional de Aduanas (DNA), los carga en PostgreSQL, y un dashboard en Streamlit que descompone la variación de la facturación láctea entre dos períodos en escala, mezcla de productos, mezcla de destinos y precio (LMDI aditivo).

Pregunta que responde: "la facturación cambió X entre A y B: ¿cuánto fue porque exportamos más o menos, cuánto por qué productos, cuánto por a dónde fueron y cuánto por precio?"

## Reglas de trabajo
- Trabajá por fases. Al terminar cada una, parás, me mostrás un resumen y esperás mi OK. La fase 0 decide si seguimos.
- Priorizá que lo mínimo funcione de punta a punta antes de pulir.
- Si un supuesto de este prompt no coincide con los datos, avisá antes de seguir. No inventes códigos, campos ni factores: verificalos o preguntame.
- Los números salen siempre de código (SQL o Python), nunca estimados en texto.
- No cargues ni muestres datos del exportador (nombre ni documento).
- Primera tarea: creá CLAUDE.md con el objetivo, estas decisiones y cómo correr todo. Mantenelo actualizado.

## Fase 0 — Verificar la fuente
Fuente: FTP anónimo ftp://ftp.aduanas.gub.uy/DUA%20Diarios%20XML/ (carpetas por año; archivos diarios DDIngaaaammdd, DDModaaaammdd, DDAnuaaaammdd y mensuales DMIngaaaamm, DMModaaaamm, DMAnuaaaamm, actualizados a diario; XML en ISO-8859-1; desde 2016). Tablas de códigos en ftp://ftp.aduanas.gub.uy/Datos%20Basicos/.

Campos esperados (tag ROW_DUASDIA): DDANO_PRESE (año), DDNUME_CORRE_PUBLICO (número público del DUA, único por año), DDFECH_INGSI (fecha), DDTIPO_REGI (régimen: importación o exportación), DDPART_NANDI (NCM), DDPUER_EMBAR (país de destino en exportaciones), DDPESO_NETO, DDPESO_BRUTO, DDQUNICOM/DDTUNICOM, DDVAD_INCR (valor en aduana; moneda y base sin documentar). DDDNOMBRE aparece tres veces con etiquetas inconsistentes: ignoralo.

Tareas:
1. Listá el FTP y bajá a data/raw/ los archivos mensuales de los meses que tengo en data/control/ (informes de INALE en PDF).
2. Inspeccioná la estructura real del XML y las tablas de Datos Básicos: códigos de régimen (cuál es exportación y si hay subregímenes que no son exportación definitiva), tabla de países, unidad del peso, y si los ítems tienen número propio.
3. Filtrá exportaciones de NCM lácteas y mapealas a productos. Punto de partida, a verificar contra la nomenclatura y contra las definiciones de INALE: LPE 0402.21 y 0402.29; LPD 0402.10; quesos 0406; manteca 0405.10; el resto de 0401–0406 como "Otros lácteos".
4. Extraé de los PDF de INALE la facturación (US$) y las toneladas por producto, y mostrámelas para que las confirme antes de usarlas.
5. Reconciliá: tabla INALE contra DUA por producto y mes (suma de DDVAD_INCR y de DDPESO_NETO), con diferencia %. Concluí si DDVAD_INCR es US$ FOB. Criterio orientativo: diferencias de pocos puntos y explicables (fecha de solicitud contra embarque, anulaciones) → seguimos. Si no cierra, proponé el plan B: UN Comtrade (API gratuita con clave, mensual, HS6 por destino, con peso y valor).
Parás acá.
6. Antes de inspeccionar el XML, leé docs/fuente/FormatoDUADiariosPublicos.htm (documentación oficial del formato) y usala para confirmar los campos, la moneda y la base de DDVAD_INCR, y los códigos de régimen.
7. En el FTP hay una carpeta "Cumplidos" además de las carpetas por año. Averiguá qué contiene y si tiene la misma estructura. Si se puede, conciliá contra INALE tanto las solicitudes (carpetas por año) como los cumplidos, y recomendá cuál usar.

## Fase 1 — Ingesta y base
- Postgres local con docker-compose. Esquema:
  - dua_items: una fila por ítem de DUA de exportación láctea; campos anio, nro_dua, (nro_item si existe), fecha, mes, ncm, pais_destino, peso_neto_kg, valor_usd, archivo_origen, cargado_en.
  - productos: ncm_prefijo → producto, orden, factor_litros (NULL por ahora), fuente_factor.
  - paises: código → nombre (de Datos Básicos).
  - cargas: log de cada corrida (archivo, filas insertadas, reemplazadas y borradas, fecha).
  - vista celdas_mes: mes × producto × destino → toneladas y US$.
- Ingesta idempotente en el orden que indica Aduanas: ingresados (insertar, reemplazando si el DUA ya existe), modificados (borrar todas las filas de ese DUA e insertar las nuevas), anulados (borrar el DUA). Mes a mes, en orden cronológico.
- Rango: desde enero de 2024 hasta el último mes disponible. El mes en curso queda marcado como incompleto.
- Parseo con iterparse (los archivos son grandes), filtrando exportaciones lácteas al vuelo.
- Tests: un modificado reemplaza, un anulado borra, recargar el mismo archivo no duplica.
- Al final: tabla de control INALE contra base para todos los meses que tengan número de INALE (data/control/inale.csv).
Parás acá.

## Fase 2 — Descomposición (src/lmdi.py)
Celdas c = (producto p, destino d), con toneladas Q_pd y facturación V_pd en los períodos A y B.

Antes de descomponer: agrupá en "Otros" los destinos de cada producto con menos del 1% de las toneladas del producto en los dos períodos (parámetro).

Unidad: Q_pd^u = f_p × Q_pd, con f_p = 1 (kilos) o factor_litros si existe para todos los productos. Si falta alguno, la opción de litros no está disponible.

Identidad (producto primero, 4 factores):
  V_pd = Q × s_p × s_d|p × p_pd
  Q = Σ Q_pd^u ; s_p = Q_p / Q ; s_d|p = Q_pd / Q_p ; p_pd = V_pd / Q_pd^u

LMDI-I aditivo:
  L(a,b) = (a − b) / (ln a − ln b), con L(a,a) = a
  efecto_k = Σ_celdas L(V_pd^B, V_pd^A) × ln(x_k,pd^B / x_k,pd^A)
  Efectos: escala (Q), mezcla de productos (s_p), mezcla de destinos (s_d|p), precio (p_pd).

Ceros (celda que existe en un período y no en el otro): reemplazá 0 por ε = 1e-10 en cantidades y valores (Ang y Liu). Documentalo.

Salidas:
  - agregado: los 4 efectos y ΔV;
  - por celda: los 4 términos, ΔV_pd, toneladas y US$/t en A y en B;
  - por producto: suma sobre destinos de cada columna, más "volumen del producto" = escala + mezcla de productos;
  - drill-down de un producto p: V_pd = Q_p × s_d|p × p_pd (3 efectos).

Tests (pytest, con datos sintéticos):
  - la suma de los efectos da ΔV (tolerancia 1e-6), en total y por producto;
  - el precio y la mezcla de destinos no cambian con los factores f_p;
  - escala + mezcla de productos no cambia con f_p;
  - el drill-down de un producto suma su ΔV_p;
  - ejemplo de control: LPE 100 t a 4 y queso 20 t a 5; en B, LPE 80 t y el resto igual. En kilos: escala −83,6, mezcla de productos +3,6, total −80.
Parás acá.

## Fase 3 — Dashboard (Streamlit + Plotly)
Lee de Postgres con un usuario de solo lectura.
1. Períodos con atajos: mes contra el mismo mes del año anterior; acumulado del año contra el mismo período; 12 meses móviles contra los 12 anteriores; personalizado. Por defecto excluye el mes incompleto.
2. Unidad: kilos o litros equivalentes (deshabilitado, con aviso, si faltan factores).
3. Cascada (waterfall): facturación A → escala → mezcla de productos → mezcla de destinos → precio → facturación B. Tooltip con la definición de cada barra.
4. Texto automático debajo, con plantilla y sin IA. Ejemplo: "La facturación bajó US$ 12,3 M (−8%). Volumen del producto: −9,1 M, sobre todo LPE (−8,0 M). Precio: −4,0 M. Destinos: +0,8 M." Nunca "mejoró la mezcla": decir "subió o bajó el valor promedio por kilo (o por litro) por composición".
5. Tabla debajo de la cascada: filas por producto, expandibles a producto × destino. Columnas: ΔV, volumen del producto, mezcla de destinos, precio, toneladas A y B, US$/t A y B. Resaltá con un color llamativo las celdas producto × destino de mayor |ΔV_pd| que juntas explican el 80% de Σ|ΔV_pd|, con un máximo de 5 (los dos parámetros configurables).
6. Drill-down: al elegir un producto (en la tabla o en un selector) se muestra su cascada de 3 efectos por destino.
7. Botón para descargar en Excel la tabla y los efectos.
8. Pie de página: fuente (DNA, DUA de exportación), fecha de la última carga y nota de método (LMDI, valor unitario, la fecha es la de la solicitud).
Parás acá.

## Fase 4 — Despliegue (solo si te lo pido)
Railway: Postgres, un servicio web (Streamlit) y un cron diario que carga el mes en curso. railway.toml, .env.example y requirements.txt. Probá que el FTP funcione desde Railway (modo pasivo).

## Fuera de alcance por ahora
Agente analista, precios internacionales, datos por exportador, la vista con destino primero.

## README (en español y corto)
Pregunta → datos (fuente y validación contra INALE) → método (fórmula y qué significa cada barra) → hallazgos (los escribo yo) → decisiones de diseño: por qué producto primero; kilos o litros equivalentes (y el problema de los coproductos LPD y manteca); valor unitario no es precio; agrupación en "Otros"; ceros; fecha de solicitud contra fecha de embarque.
