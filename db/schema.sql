-- Esquema de la base de exportaciones lácteas. Idempotente: se aplica en cada corrida del cargador.

-- Una fila por ítem de DUA de exportación láctea (0401-0406, régimen 40, subrégimen 41).
-- Los ítems no tienen número propio en la fuente: la clave de actualización es (anio, nro_dua).
CREATE TABLE IF NOT EXISTS dua_items (
    id             bigserial PRIMARY KEY,
    anio           smallint     NOT NULL,
    nro_dua        integer      NOT NULL,
    fecha          date         NOT NULL,      -- DDFECH_INGSI: fecha de la solicitud
    mes            date         NOT NULL,      -- primer día del mes de fecha
    ncm            varchar(10)  NOT NULL,
    pais_destino   varchar(3)   NOT NULL,      -- DDPUER_EMBAR, código numérico ISO-3166
    peso_neto_kg   numeric(16,3) NOT NULL,
    valor_usd      numeric(16,2) NOT NULL,     -- DDVAD_INCR: US$ FOB (validado contra INALE)
    archivo_origen text         NOT NULL,      -- p. ej. dm202410.zip:mod
    cargado_en     timestamptz  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS dua_items_dua_idx ON dua_items (anio, nro_dua);
CREATE INDEX IF NOT EXISTS dua_items_mes_idx ON dua_items (mes);

-- Mapeo NCM -> producto por prefijo (gana el prefijo más largo).
CREATE TABLE IF NOT EXISTS productos (
    ncm_prefijo    varchar(10) PRIMARY KEY,
    producto       text     NOT NULL,
    orden          smallint NOT NULL,
    factor_litros  numeric,          -- litros de leche por kg de producto; NULL hasta tener fuente
    fuente_factor  text
);

CREATE TABLE IF NOT EXISTS paises (
    codigo  varchar(3) PRIMARY KEY,
    nombre  text NOT NULL,
    iso2    varchar(2)
);

-- Log de cada archivo procesado.
CREATE TABLE IF NOT EXISTS cargas (
    id                    bigserial PRIMARY KEY,
    corrida               uuid        NOT NULL,
    archivo               text        NOT NULL,   -- dm202410.zip
    mes_archivo           date        NOT NULL,
    tipo                  text        NOT NULL,   -- ing | mod | anu
    duas_en_archivo       integer     NOT NULL,
    filas_insertadas      integer     NOT NULL,
    filas_reemplazadas    integer     NOT NULL,   -- filas previas borradas por un ing o un mod
    filas_borradas        integer     NOT NULL,   -- filas borradas por anulación
    filas_excluidas_subregimen integer NOT NULL,  -- lácteos de exportación con subrégimen != 41
    usd_excluido_subregimen    numeric(16,2) NOT NULL,
    subregimenes_excluidos text,                  -- p. ej. "N1:3 (US$ 12); N2:1 (US$ 117)"
    filas_excluidas_fecha integer     NOT NULL,   -- ítems con fecha anterior al inicio del rango
    archivo_completo      boolean     NOT NULL,   -- false si el mensual es del mes en curso
    cargado_en            timestamptz NOT NULL DEFAULT now()
);

-- Mapeo de cada NCM cargado a su producto (prefijo más largo).
CREATE OR REPLACE VIEW ncm_producto AS
SELECT DISTINCT ON (i.ncm) i.ncm, p.producto, p.orden
FROM (SELECT DISTINCT ncm FROM dua_items) i
JOIN productos p ON i.ncm LIKE p.ncm_prefijo || '%'
ORDER BY i.ncm, length(p.ncm_prefijo) DESC;

-- Estado de cada mes: incompleto (el mensual del mes en curso), provisorio (los 2 anteriores), cerrado.
CREATE OR REPLACE VIEW meses AS
WITH ultima AS (
    SELECT max(mes_archivo) AS ultimo_mes,
           bool_and(archivo_completo) FILTER (WHERE mes_archivo = (SELECT max(mes_archivo) FROM cargas)) AS ultimo_completo,
           max(cargado_en) AS ultima_carga
    FROM cargas
),
m AS (SELECT DISTINCT mes FROM dua_items)
SELECT m.mes,
       CASE
         WHEN m.mes = u.ultimo_mes AND NOT u.ultimo_completo THEN 'incompleto'
         WHEN m.mes > (CASE WHEN u.ultimo_completo THEN u.ultimo_mes ELSE (u.ultimo_mes - interval '1 month')::date END)
                      - interval '2 month' THEN 'provisorio'
         ELSE 'cerrado'
       END AS estado,
       u.ultima_carga
FROM m CROSS JOIN ultima u;

-- Celdas mes × producto × destino.
CREATE OR REPLACE VIEW celdas_mes AS
SELECT d.mes,
       np.producto,
       np.orden,
       d.pais_destino,
       coalesce(pa.nombre, 'Código ' || d.pais_destino) AS pais_nombre,
       sum(d.peso_neto_kg) / 1000.0 AS toneladas,
       sum(d.valor_usd)             AS usd,
       count(*)                     AS items
FROM dua_items d
JOIN ncm_producto np ON np.ncm = d.ncm
LEFT JOIN paises pa ON pa.codigo = d.pais_destino
GROUP BY d.mes, np.producto, np.orden, d.pais_destino, pa.nombre;
