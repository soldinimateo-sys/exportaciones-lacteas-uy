# 05. Fase 3: dashboard

Qué encontró Claude Code en la fase 3 y qué se decidió. Formato: **hallazgo → decisión**.

| Hallazgo | Decisión |
|---|---|
| Implementado `app/dashboard.py` (Streamlit + Plotly) con todo lo pedido: atajos de período, unidad, cascada, texto automático, tabla expandible con celdas destacadas, drill-down, descarga en Excel y pie de página. La lógica sin interfaz está en `src/tablero.py`, con tests. | — |
| La unidad de litros no tiene factores: el selector queda deshabilitado con un aviso (falta de factores y coproductos LPD y manteca). | Lo que pedía la especificación. |
| En la primera versión, la cascada con eje desde cero dejaba los efectos (decenas de millones) ilegibles frente a totales de unos US$ 850 M. | Claude Code cortó el eje vertical, con la nota "Eje cortado: no empieza en cero". |
| Con el eje cortado, las barras de efectos no se deforman (miden diferencias), pero las de facturación A y B sí: en enero–noviembre, B es 0,9% mayor que A y se veía 8% más alta. Se plantearon tres opciones: eje cortado, eje desde cero, o cascada solo de efectos desde cero con A y B como números. | Se pidió una explicación detallada. **Decisión: cascada de efectos desde cero** (0 → escala → mezcla de productos → mezcla de destinos → precio → ΔV), con la facturación de A, la de B y la variación como números arriba del gráfico. Ninguna barra se deforma. Se aplica también al drill-down. |
| Colores: la guía de visualización recomienda el par divergente azul/rojo para valores con signo. Validado con su script (pasa contraste y separación para daltonismo). | Azul suma, rojo resta, gris totales. Celdas destacadas con fondo amarillo y ★. |
| Con los parámetros por defecto (80% y máximo 5), las 5 celdas destacadas del acumulado enero–noviembre de 2026 explican el 54% de Σ\|ΔV\|: hay muchas celdas con variaciones medianas. | Se muestra en el texto de la tabla qué porcentaje explican. Los dos parámetros son configurables. |
| Verificado en un navegador sin interfaz: los cuatro atajos corren, elegir una fila de la tabla abre el detalle de ese producto, y el usuario de solo lectura no puede escribir en la base. | Fase 3 cerrada. |
