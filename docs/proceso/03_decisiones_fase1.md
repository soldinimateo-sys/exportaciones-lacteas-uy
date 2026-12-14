# 03. Fase 1: ingesta y base

Qué encontró Claude Code al cerrar la fase 1 y qué se decidió. Formato: **hallazgo → decisión**. El detalle con
números está en [`../decisiones-datos.md`](../decisiones-datos.md).

| Hallazgo | Decisión |
|---|---|
| En la máquina de desarrollo el puerto 5432 ya estaba ocupado por otro Postgres. | El Postgres del proyecto (docker-compose) usa el puerto 5433. |
| Recargar un mes viejo de forma aislada revertiría correcciones que llegaron en los modificados de meses posteriores. | El cargador procesa siempre desde el mes indicado hasta el último, en orden. El cron diario recarga el mes anterior y el actual. |
| Los modificados de enero de 2024 traen DUA presentados en 2023. | Cargar desde el 1 de enero de 2024 y contar lo anterior en el log de cargas. |
| La base (16.017 ítems, 2024–2026) coincide exactamente, mes a mes, con la reconstrucción en memoria de la fase 0. | Usar la base como fuente única del análisis. |
| Control contra INALE con la base: en el acumulado del año, entre −1,2% y +1,7%. | Fase 1 cerrada. |
| — | Antes de commitear la fase 1, ordenar la documentación del repo para publicarlo: decisiones ordenadas por tema, `docs/proceso/`, CLAUDE.md como guía técnica, sección "Cómo trabajé con IA" en el README y revisión de datos personales. |
