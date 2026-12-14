# Exportaciones lácteas de Uruguay: ¿por qué cambió la facturación?

Pipeline que baja los DUA de exportación de la Dirección Nacional de Aduanas, los carga en PostgreSQL y los
valida contra los informes de INALE. Un dashboard descompone la variación de la facturación láctea entre dos
períodos en **escala, mezcla de productos, mezcla de destinos y precio** (LMDI aditivo).

> En construcción. Hechas: fase 0 (verificación de la fuente y conciliación contra INALE) y fase 1 (ingesta y
> base). Siguen la descomposición LMDI y el dashboard. Cómo correrlo: ver `CLAUDE.md`.

## Cómo trabajé con IA

- **El código lo escribió Claude Code a partir de una especificación mía.** Se trabajó por fases, y en cada
  parada revisé lo hecho y aprobé, corregí o tomé las decisiones abiertas antes de seguir. El prompt inicial y
  las decisiones de cada fase están en [`docs/proceso/`](docs/proceso/).
- **Ningún número lo estima el modelo.** Todas las cifras salen de consultas SQL o de scripts de Python, y los
  datos se validan contra los informes publicados por INALE.
- **Las decisiones sobre los datos están documentadas**, con lo que se descartó y por qué, en
  [`docs/decisiones-datos.md`](docs/decisiones-datos.md).
