# 02. Fase 0: verificar la fuente

Qué encontró Claude Code en cada parada de la fase 0 y qué se decidió. Formato: **hallazgo → decisión**. El
detalle con números está en [`../decisiones-datos.md`](../decisiones-datos.md).

## Parada 1: estructura de la fuente

| Hallazgo | Decisión |
|---|---|
| `data/control/` estaba vacía: faltaban los informes de INALE para conciliar. | Se agregaron dos informes de INALE en PDF (datos de abril y de junio de 2026). |
| `docs/fuente/FormatoDUADiariosPublicos.htm` no existía en el repo, pero el archivo está en el mismo FTP de Aduanas. | Se bajó del FTP y se usó como documentación oficial. |
| Los archivos reales son `ddaaaammdd.zip` y `dmaaaamm.zip`. Cada mensual trae tres XML: ingresados, modificados y anulados. | Usar los mensuales en el orden ingresados → modificados → anulados. |
| Los tres `DDDNOMBRE` de la documentación son, en el XML real, el exportador, el régimen (`DDCODI_REGI`) y el subrégimen (`DDTIPO_OPERA`). | Filtrar por régimen y subrégimen. El exportador no se lee. |
| Los ítems no tienen número propio. | La unidad de actualización es el DUA completo; `dua_items` no lleva número de ítem. |
| Los modificados de un mes reescriben DUA de meses anteriores (octubre de 2024 corrige unos 500 DUA lácteos, la mayoría de septiembre). | En la conciliación, usar los datos corregidos por los modificados posteriores. En el dashboard, **marcar los dos últimos meses como provisorios**. |
| La carpeta `Cumplidos` aparece vacía por acceso anónimo. | Trabajar con las solicitudes corregidas. |
| `DDVAD_INCR` no tiene moneda documentada. Los valores por kilo son compatibles con US$ FOB. | Validarlo contra INALE (parada 2). |
| Exportación es régimen 40. En lácteos casi todo es subrégimen 41; aparecen N1, N2 y 4R con montos ínfimos y sin tabla que los explique. | **Quedarse solo con el 41**, registrar en el log lo que queda afuera con su monto y confirmarlo si la conciliación cierra solo con el 41. |
| 0402.21.30 y 0402.29.30 son crema en polvo, dentro de lo que el plan llamaba LPE. 0405.90 (aceite de manteca) queda fuera de manteca. | Calcular LPE con y sin crema en polvo y quedarse con la que mejor cierre contra INALE. Si no cierra ninguna, la crema va a "Otros lácteos". Verificar también si INALE cuenta el aceite de manteca dentro de manteca. |
| — | Crear `docs/decisiones-datos.md` y mantenerlo durante todo el proyecto: por cada hallazgo, qué se encontró (con números), qué se decidió y por qué, y qué alternativa se descartó. |

## Parada 2: conciliación contra INALE

| Hallazgo | Decisión |
|---|---|
| Los PDF de INALE se titulan con el mes de publicación: "Mayo 2026" trae abril y "Julio 2026" trae junio. | Conciliar abril y junio de 2026. |
| Con los datos tal como estaban al publicar INALE, las toneladas de LPE, LPD y quesos coinciden exactas y los US$ difieren menos de 0,5%. `DDVAD_INCR` es US$ FOB. | Seguir con los DUA de Aduanas; el plan B (UN Comtrade) no hace falta. |
| Filtrar solo el subrégimen 41 no cambia ningún número redondeado. Lo excluido suma US$ 36.965 (0,0013%). | Subrégimen 41 confirmado. |
| Con el aceite de manteca, la manteca cierra (−0,1% y +2,4%); sin él da −7,2% y −5,9%. La crema en polvo no tuvo exportaciones en 2024–2026. | Manteca = 0405.10 + 0405.90. La crema en polvo queda en LPE (no cambia ningún número). |
| Con los datos corregidos de hoy, abril difiere de lo que INALE publicó en su momento (LPE −2,1%). | Usar los datos corregidos; confirma la necesidad de marcar meses provisorios. |
| El "Total Exportado" de INALE incluye además el capítulo 1901 (dulce de leche, preparaciones a base de leche, mezclas de panadería). Con 0401–0406 solo, el total da −6%; con 1901, entre −0,2% y −1,6%. | Se pidió qué es 1901 y cuánto representa (US$ 39,3 M en 2025, de los cuales US$ 18,4 M son claramente lácteos), y qué incluye 0401–0406 (US$ 922,9 M en 2025). **Decisión: quedarse solo con 0401–0406.** |
| — | Commit de la fase 0 en `main` y arrancar la fase 1. |
