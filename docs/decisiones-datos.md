# Decisiones sobre los datos

Registro de los hallazgos sobre la fuente y de las decisiones tomadas en cada caso. Cada entrada tiene tres
partes: qué encontramos (con números), qué decidimos y por qué, y qué alternativa descartamos.

Todos los números salen de los scripts del repo (`scripts/`, `src/`). Ninguno está estimado a mano.

Índice:
1. Fuente y formato
2. Limpieza y clasificación
3. Validación contra INALE
4. Método
5. Limitaciones

---

## 1. Fuente y formato

### 1.1 Cómo publica Aduanas los DUA
- **Qué encontramos.** El FTP público de la Dirección Nacional de Aduanas (DNA) tiene una carpeta por año.
  En cada una hay:
  - un zip diario (`dd20241001.zip`) y uno mensual (`dm202410.zip`), aunque la documentación los llama
    `DDIngaaaammdd`, `DMIngaaaamm`, etc.;
  - dentro de cada zip mensual, tres archivos: los DUA **ingresados** en el mes, los **modificados** y los
    **anulados**.

  El mensual del mes en curso se reescribe todos los días. Un mes completo pesa unos 14 MB comprimido; el XML de
  ingresados, unos 365 MB.
- **Qué decidimos.** Usar los mensuales y aplicarlos en el orden que indica la documentación de Aduanas:
  ingresados, modificados y anulados, mes por mes y en orden cronológico. El XML se lee en streaming,
  directamente desde el zip.
- **Qué descartamos.** Los diarios: son unos 365 archivos por año con el mismo contenido.

### 1.2 Campos mal nombrados en la documentación oficial
- **Qué encontramos.** La documentación muestra tres campos llamados `DDDNOMBRE`. En el XML real hay uno solo,
  que es el **nombre del exportador**. Los otros dos son `DDCODI_REGI` (**régimen**) y `DDTIPO_OPERA`
  (**subrégimen**).
- **Qué decidimos.** Usar régimen y subrégimen para filtrar. El nombre y el documento del exportador
  (`DDDNOMBRE`, `DDLIBR_TRIBU`, `DDTIPO_DOCUM`) no se leen: el lector del XML los descarta.
- **Qué descartamos.** Ignorar los tres campos, como indicaba el plan original: se habría perdido el régimen.

### 1.3 Los ítems no tienen número propio
- **Qué encontramos.** Cada fila del XML es un ítem de un DUA, pero no trae número de ítem. La documentación
  aclara que el orden de las filas tampoco es estable entre publicaciones.
- **Qué decidimos.** La unidad de actualización es el **DUA completo**, identificado por año y número público.
  Cuando un DUA reaparece, se borran todas sus filas y se cargan las nuevas. La tabla `dua_items` no tiene número
  de ítem.
- **Qué descartamos.** Actualizar ítem por ítem: no hay forma confiable de emparejar un ítem viejo con uno nuevo.

### 1.4 Las modificaciones cruzan meses
- **Qué encontramos.** El archivo de modificados de octubre de 2024 reescribe unos 500 DUA lácteos. La mayoría
  tiene fecha de septiembre y algunos son de junio a agosto. Un DUA se presenta en un mes y se corrige (pesos,
  valores, destino) uno o dos meses después.
- **Qué decidimos.**
  - Usar siempre los datos corregidos con los modificados de los meses siguientes.
  - Marcar los meses recientes como provisorios (entrada 2.6).
  - Recargar siempre desde un mes hasta el final (entrada 2.5).
- **Qué descartamos.** Tomar cada mes solo con su propio archivo de ingresados: los meses recientes quedarían
  distorsionados.

### 1.5 La carpeta "Cumplidos" está vacía
- **Qué encontramos.** El FTP tiene una carpeta `Cumplidos` junto a las carpetas por año, pero el acceso anónimo la
  muestra vacía, igual que sus posibles subcarpetas por año.
- **Qué decidimos.** Trabajar con las solicitudes (carpetas por año) corregidas por los modificados.
- **Qué descartamos.** Conciliar contra los cumplidos: no hay datos públicos.

### 1.6 Peso en kilos y destino con código ISO
- **Qué encontramos.**
  - En todos los ítems lácteos la unidad física es el código `10` (kilogramo), y el peso neto coincide con la
    cantidad física.
  - El destino (`DDPUER_EMBAR`) usa el código numérico ISO-3166 (156 China, 076 Brasil, 012 Argelia).
  - La tabla `rgpais` de Datos Básicos da el nombre y el código de dos letras de cada país.
- **Qué decidimos.** Peso neto en kg y destino con la tabla `rgpais`. Todos los destinos cargados tienen nombre.

### 1.7 El valor (`DDVAD_INCR`) no tiene moneda documentada
- **Qué encontramos.**
  - La documentación lo llama "Valor en Aduana", sin moneda ni base (FOB o CIF).
  - En octubre de 2024 los valores por kilo dan LPE 3,64 US$/kg, LPD 2,86, manteca 5,92 y quesos 4,98, compatibles
    con precios FOB en dólares.
- **Qué decidimos.** Tratarlo como **US$ FOB**, después de validarlo contra INALE, que publica en US$ FOB
  (entrada 3.1).

---

## 2. Limpieza y clasificación

### 2.1 Régimen 40, subrégimen 41
- **Qué encontramos.**
  - Exportación es `DDTIPO_REGI = E`, régimen `40`, y en los lácteos el subrégimen `41` concentra casi todo.
  - También aparecen `N1`, `N2` y `4R` con montos ínfimos.
  - Datos Básicos no trae una tabla que explique los subregímenes.
- **Qué decidimos.** Usar solo el **41**. Lo que queda afuera se registra en
  `data/control/excluidos_subregimen.csv`:
  - en 2024–2026: N1 (423 filas, US$ 12.781), N2 (30 filas, US$ 3.538) y 4R (1 fila, US$ 20.553), en total
    **US$ 36.872**;
  - con US$ 92 de DUA de 2023 que entraron por modificaciones, US$ 36.965: el **0,0013%** de lo que pasa por el
    subrégimen 41.

  La conciliación con INALE cierra usando solo el 41, y filtrar o no filtrar no cambia ningún número redondeado.
- **Qué descartamos.** Sumar todo el régimen 40 sin saber qué es cada subrégimen.

### 2.2 Crema en polvo y aceite de manteca
- **Qué encontramos.**
  - **Crema en polvo:** las subpartidas 0402.21 y 0402.29, que el plan original llamaba "leche en polvo entera",
    incluyen 0402.21.30 y 0402.29.30, que son **nata (crema) en polvo**. No hay ninguna exportación con esos
    códigos en 2024–2026.
  - **Aceite de manteca:** 0405.90 (*butter oil*) no está en 0405.10 (manteca). Contra INALE:
    - sin contarlo, la manteca da −7,2% de toneladas en abril de 2026 y −5,9% en junio;
    - contándolo, da −0,1% en abril y +2,4% en junio, y en el acumulado del año +0,6% y +0,8%.
- **Qué decidimos.**
  - **Manteca = 0405.10 + 0405.90**, porque así cierra contra INALE.
  - La crema en polvo queda en LPE, como en el plan original. Las dos definiciones de LPE dan lo mismo, así que no
    cambia ningún número.
  - Regla para el futuro: si la crema en polvo aparece y no cierra contra INALE, pasa a "Otros lácteos".
- **Qué descartamos.** Manteca solo 0405.10: dejaba afuera entre 6% y 7% de lo que INALE cuenta como manteca.

### 2.3 Universo: capítulos 0401–0406
- **Qué encontramos.**
  - En 2025, los capítulos 0401–0406 suman 240.355 t y US$ 922,9 M: LPE 73,2%, quesos 9,8%, manteca 8,1%, LPD
    6,0% y otros lácteos 3,0%.
  - "Otros lácteos" es sobre todo suero (US$ 13,3 M), leche fluida (6,5 M), crema (4,8 M) y yogur y leches
    fermentadas (2,3 M).
  - La partida 1901 ("preparaciones alimenticias" de harina, malta o leche) exportó US$ 39,3 M en 2025:
    - US$ 18,4 M son claramente lácteos (dulce de leche y preparados en polvo a base de leche);
    - el resto son mezclas para panadería y "los demás", sin identificar.
- **Qué decidimos.** Usar solo los capítulos lácteos 0401–0406. Los cuatro productos principales cierran contra
  INALE uno por uno (entrada 3.1).
- **Qué descartamos.**
  - Sumar 1901 entero: metería productos que no son lácteos.
  - Sumar solo el dulce de leche y los preparados lácteos: agrega una regla hecha a mano por unos US$ 18 M al año
    (2% del total).

### 2.4 Rango de fechas
- **Qué encontramos.** Los modificados de enero de 2024 incluyen DUA presentados en 2023.
- **Qué decidimos.** Cargar ítems con fecha desde el 1 de enero de 2024. Los anteriores se cuentan en el log de
  cargas (`filas_excluidas_fecha`).

### 2.5 Recargar siempre desde un mes hasta el final
- **Qué encontramos.** Como los modificados de un mes corrigen DUA de meses anteriores, volver a cargar solo un mes
  viejo reinstalaría la versión original de sus DUA y borraría las correcciones posteriores.
- **Qué decidimos.** El cargador procesa siempre desde el mes indicado hasta el último disponible, en orden. La
  carga diaria recarga el mes anterior (Aduanas lo cierra días después) y el actual. Cada mes se aplica en una
  transacción, y recargar el mismo archivo no duplica filas.
- **Qué descartamos.** Recargar un mes suelto: es idempotente, pero puede dejar datos viejos.

### 2.6 Meses incompletos y provisorios
- **Qué encontramos.** Un mes puede cambiar durante uno o dos meses después de cerrado (entradas 1.4 y 3.2).
- **Qué decidimos.**
  - El mes en curso es **incompleto** y el dashboard lo excluye por defecto.
  - Los dos anteriores son **provisorios**: se muestran, marcados.
  - El resto está **cerrado**.

  A diciembre de 2026: diciembre incompleto, octubre y noviembre provisorios.

---

## 3. Validación contra INALE

### 3.1 La conciliación cierra
- **Qué encontramos.**
  - Hay dos informes de INALE. El título del PDF es el mes de publicación: "Mayo 2026" trae los datos de
    **abril** y "Julio 2026" los de **junio**.
  - La facturación mensual de INALE viene redondeada a millones, así que comparamos contra toneladas × precio
    promedio, que tiene más precisión.

  Diferencia DUA contra INALE con los datos **tal como estaban cuando INALE publicó**:

  | Mes | Producto | Toneladas | US$ |
  |---|---|---|---|
  | abr-2026 | LPE | 0,0% | +0,1% |
  | abr-2026 | LPD | 0,0% | +0,4% |
  | abr-2026 | Quesos | 0,0% | −0,5% |
  | abr-2026 | Manteca | −0,1% | −0,1% |
  | jun-2026 | LPE | +0,2% | −0,2% |
  | jun-2026 | LPD | 0,0% | +0,5% |
  | jun-2026 | Quesos | 0,0% | −0,1% |
  | jun-2026 | Manteca | +2,4% | +2,4% |

  En el acumulado del año, todas las diferencias quedan entre −0,7% y +1,7%.

  Que coincidan las toneladas exactas indica que INALE usa **los mismos DUA, con la misma fecha (la de la
  solicitud) y el mismo subrégimen 41**.
- **Qué decidimos.**
  - Seguir con los DUA de Aduanas.
  - `DDVAD_INCR` es **US$ FOB**.
- **Qué descartamos.** El plan B, UN Comtrade: no hizo falta.

### 3.2 Los datos corregidos se alejan de lo publicado por INALE
- **Qué encontramos.** Con los datos de diciembre de 2026, que ya incluyen todas las modificaciones posteriores,
  abril cambió:
  - LPE: 12.811 t contra las 13.081 t que INALE publicó en mayo (**−2,1%**), y US$ −2,0%;
  - LPD: mismas toneladas, pero **+4,5%** en US$ (se corrigieron valores, no kilos).

  Junio casi no cambió.
- **Qué decidimos.** Usar los **datos corregidos**, que son la mejor versión disponible de cada mes, y marcar los
  meses recientes como provisorios (entrada 2.6).
- **Qué descartamos.** Congelar cada mes como estaba al publicarse para coincidir con INALE: sería coincidir con un
  número que Aduanas ya corrigió.

### 3.3 El "Total Exportado" de INALE es más amplio que 0401–0406
- **Qué encontramos.**
  - Restando los cuatro productos al total de INALE, su "otros" implícito es de unos US$ 6,4 M en abril de 2026 y
    7,6 M en junio (±0,5 M por el redondeo del total).
  - Con los DUA, los "otros" de 0401–0406 dan 2,3 M y 2,6 M:
    - con dulce de leche y preparados lácteos en polvo, 4,0 M y 4,5 M;
    - con 1901 entero, 6,2 M y 6,4 M.
- **Qué decidimos.** Mantener el universo 0401–0406 (entrada 2.3). Nuestro total es unos US$ 4–5 M por mes menor
  que el de INALE.
- **Qué descartamos.** Ajustar el universo para imitar el total de INALE: ni con 1901 entero cierra del todo.

### 3.4 Verificación cruzada de la base
- **Qué encontramos.** La base en Postgres y la reconstrucción en memoria de la fase 0 (dos programas
  independientes con la misma regla) dan exactamente los mismos kilos y dólares en los 36 meses. La base tiene
  16.017 ítems entre enero de 2024 y diciembre de 2026.
- **Qué decidimos.** Usar la base como fuente única para el análisis. El control contra INALE con la base está en
  `data/control/control_inale_base.csv`: en el acumulado del año, todo queda entre −1,2% y +1,7%.

---

## 4. Método

### 4.1 Identidad de cuatro factores, producto primero
- **Qué decidimos.** La facturación de cada celda (producto × destino) se escribe como
  V = Q × s_p × s_d|p × p:
  - **Q:** la cantidad total exportada;
  - **s_p:** la participación del producto en esa cantidad;
  - **s_d|p:** la participación del destino dentro del producto;
  - **p:** el valor unitario de la celda.

  La variación se reparte con LMDI-I aditivo (media logarítmica), que no deja residuo: en los datos reales, la
  suma de los efectos difiere de ΔV en menos de US$ 0,000001.

  Cada efecto se lee así:
  - **Escala:** cuánto explica que se exportara más o menos cantidad total.
  - **Mezcla de productos:** cuánto explica el cambio de composición entre productos con distinto valor por kilo.
  - **Mezcla de destinos:** cuánto explica el cambio de destinos dentro de cada producto.
  - **Precio:** cuánto explica el cambio del valor unitario de cada producto en cada destino.

  "Volumen del producto" es escala + mezcla de productos: lo que explica el cambio de toneladas de ese producto.
- **Qué descartamos.** La vista con destino primero (V = Q × s_d × s_p|d × p): está fuera de alcance, y para una
  láctea la pregunta natural es primero qué se vendió y después a dónde.

### 4.2 Destinos chicos agrupados en "Otros"
- **Qué encontramos.** Hay muchos destinos chicos que aparecen y desaparecen entre períodos. En enero–septiembre de
  2026 contra 2025 hay 176 celdas, y 62 existen en un solo período.
- **Qué decidimos.** Dentro de cada producto, los destinos con menos del **1% de las toneladas del producto en los
  dos períodos** se agrupan en "Otros"; el umbral es un parámetro. Un destino que supera el umbral en al menos
  un período se mantiene. Con el 1%:

  | Comparación | Celdas | De un solo período | Toneladas en "Otros" |
  |---|---|---|---|
  | Ene–Sep 2026 vs 2025 | 176 → 79 | 62 → 9 | 8,0% en A, 6,3% en B |
  | 12 meses a sep-26 vs anteriores | 190 → 73 | 65 → 6 | 7,6% en A, 6,8% en B |
  | Sep 2026 vs Sep 2025 | 100 → 76 | 55 → 38 | 4,9% en A, 2,6% en B |

- **Qué descartamos.** No agrupar: llena la tabla de destinos sin peso y de celdas de un solo período, que son
  justamente las más difíciles de repartir (entrada 4.3).

### 4.3 Celdas que existen en un solo período: límite exacto
- **Qué encontramos.** Una celda que existe en un solo período (un destino ganado o perdido) no tiene precio ni
  participación en el otro, y los logaritmos del método no se pueden calcular. La solución estándar (Ang y Liu,
  2007) reemplaza los ceros por un número diminuto ε. Eso inventa un precio de ε/ε = 1 US$/t para el período sin
  ventas, y una parte del destino ganado o perdido termina en el efecto precio:
  - **Ejemplo mínimo:** Argelia igual en A y B, y Senegal aparece en B al mismo precio. Ningún precio cambió, pero
    con ε = 1e-10 el efecto precio da +US$ 0,09 M sobre una variación de +0,4 M.
  - **Manteca a Rusia:** 1.975 t (US$ 12,8 M) en enero–septiembre de 2025 y cero en 2026. Con ε = 1e-10, US$ 2,85 M
    de esa pérdida se atribuyen a precio.
  - **En total, enero–septiembre de 2026 contra 2025:** ε = 1e-10 pasa US$ 3,4 M de mezcla de destinos a precio,
    sobre una variación total de −10,6 M.

  Achicar ε no lo resuelve, porque la convergencia es logarítmica: con ε = 1e-300 todavía se escapa algo más
  del 1%.
- **Qué decidimos.** Usar el **límite exacto** del método de Ang y Liu cuando ε tiende a 0, que se conoce de
  antemano:
  - una celda de un solo período va **entera a mezcla de destinos**;
  - si el producto entero falta en un período, va **entera a mezcla de productos**;
  - las demás celdas se calculan con LMDI normal.

  La suma sigue siendo exactamente ΔV. Un test verifica que la versión literal con ε se acerca a este resultado a
  medida que ε → 0. Con el límite exacto, enero–septiembre de 2026 contra 2025 queda: ΔV −10,6 M = escala +30,4,
  mezcla de productos +1,8, mezcla de destinos +1,3 y precio −44,1.
- **Qué descartamos.** ε = 1e-10 fijo, como indicaba la especificación original: contamina el efecto precio cada
  vez que se gana o se pierde un destino.

### 4.4 Kilos o litros equivalentes
- **Qué encontramos.**
  - La cantidad puede medirse en kilos (f_p = 1) o en litros de leche equivalentes (f_p = litros por kilo de cada
    producto).
  - Cambiar la unidad mueve escala y mezcla de productos por separado, pero no su suma (volumen del producto), ni
    la mezcla de destinos, ni el precio (verificado con tests).
  - La tabla `productos` tiene `factor_litros` vacío para todos los productos: no hay todavía una fuente de factores
    verificada.
  - Además, LPD y manteca son **coproductos** de la misma leche (la grasa va a manteca, el resto a LPD). Sumarles
    litros equivalentes a los dos cuenta dos veces la misma leche.
- **Qué decidimos.** Por ahora solo kilos. La opción de litros queda en el código y se habilita solo si hay factor
  para todos los productos, con su fuente en `fuente_factor`.
- **Qué descartamos.** Inventar factores, o usar uno solo para todo.

---

## 5. Limitaciones

- **Fecha de solicitud, no de embarque.** La fecha de cada DUA es la de su presentación (`DDFECH_INGSI`). Una
  exportación puede embarcarse en el mes siguiente. Es el mismo criterio que usa INALE (entrada 3.1).
- **Meses recientes provisorios.** Los dos últimos meses cerrados todavía pueden cambiar entre uno y dos puntos
  (entradas 1.4 y 3.2).
- **Validación acotada.** La conciliación contra INALE cubre dos meses de control (abril y junio de 2026) y sus
  acumulados del año. Un informe de INALE nuevo se agrega a `data/control/` y entra en la tabla de control.
- **Subregímenes sin documentar.** No hay tabla pública que explique N1, N2 y 4R. Se excluyen por un monto
  ínfimo (entrada 2.1).
- **Total más chico que el de INALE.** El universo 0401–0406 deja afuera preparaciones del capítulo 19 que INALE
  incluye en su total (entrada 3.3).
- **Valor unitario no es precio.** El "efecto precio" es el cambio del valor por tonelada de cada producto en cada
  destino. Mezcla calidades, presentaciones (por ejemplo, tipos de queso dentro de 0406) y contratos pactados con
  anterioridad. No es un precio de mercado.
- **Un destino suelto se lee en dos columnas.** En el detalle de un producto, la columna "volumen del producto" de
  cada destino es lo que le habría tocado si mantenía su porción del producto, y el cambio de esa porción va a
  "mezcla de destinos". El cambio real de toneladas del destino es la suma de las dos. Ejemplo: LPE → Argelia en
  enero–noviembre de 2026 contra 2025 bajó de 76.095 t a 57.427 t (−24,5%), con una porción del LPE que pasó de
  49,7% a 34,8%; muestra volumen del producto +19 M y mezcla de destinos −90 M, es decir −71 M por volumen. La
  descomposición está pensada para el total, donde cada columna tiene sentido propio; para un destino suelto la
  lectura no es directa. Queda como punto a mejorar.
- **Mezcla dentro de "Otros".** Los destinos agrupados en "Otros" (entrada 4.2) se tratan como un solo destino.
  Un cambio de composición entre ellos aparece como efecto precio de "Otros".
