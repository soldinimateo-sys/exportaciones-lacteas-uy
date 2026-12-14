# 04. Fase 2: descomposición LMDI

Qué encontró Claude Code en la fase 2 y qué se decidió. Formato: **hallazgo → decisión**. El detalle con números
está en [`../decisiones-datos.md`](../decisiones-datos.md), sección 4.

| Hallazgo | Decisión |
|---|---|
| Implementado `src/lmdi.py` como lo pedía la especificación (4 efectos, agrupación en "Otros", factores de unidad, drill-down). Los tests pedidos pasan, incluido el ejemplo de control (escala −83,6, mezcla de productos +3,6, total −80). | — |
| Con datos reales, el reemplazo de ceros por ε = 1e-10 asigna al efecto precio una parte de los destinos ganados o perdidos, porque inventa un precio ε/ε = 1 para el período sin ventas. En enero–septiembre de 2026 contra 2025, mueve US$ 3,4 M de mezcla de destinos a precio, sobre una variación de −10,6 M. Achicar ε no lo corrige (convergencia logarítmica). | Se pidió una explicación más detallada, con un ejemplo mínimo (destino nuevo sin cambio de precio: ε = 1e-10 muestra un efecto precio de +0,09 M sobre +0,4 M) y un caso real (manteca a Rusia: 2,85 M de 12,8 M atribuidos a precio). |
| Opciones: mantener ε = 1e-10 o usar el límite exacto (ε → 0). | **Usar el límite exacto:** una celda de un solo período va entera a mezcla de destinos, o a mezcla de productos si el producto falta entero. Con tests que verifican que es el límite de la versión con ε. |
| `factor_litros` sigue vacío, y LPD y manteca son coproductos. | La opción de litros queda en el código, pero deshabilitada hasta tener factores con fuente. |
