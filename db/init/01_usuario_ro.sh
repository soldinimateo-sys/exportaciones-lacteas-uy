#!/bin/bash
# Usuario de solo lectura para el dashboard (se crea una sola vez, al inicializar el volumen).
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE lacteos_ro LOGIN PASSWORD '${LACTEOS_RO_PASSWORD}';
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO lacteos_ro;
GRANT USAGE ON SCHEMA public TO lacteos_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE ${POSTGRES_USER} IN SCHEMA public GRANT SELECT ON TABLES TO lacteos_ro;
SQL
