-- ParkMatch · Migración 004: imágenes guardadas en la base de datos
--
-- Crea la tabla «archivo». Las imágenes ya subidas a backend/uploads y backend/privado
-- se siguen mostrando desde el disco; las nuevas se guardan aquí.
-- NO borra ni modifica datos. Es segura de ejecutar varias veces.

BEGIN;

CREATE TABLE IF NOT EXISTS archivo (
    nombre    VARCHAR(80) PRIMARY KEY,
    tipo      VARCHAR(40) NOT NULL,
    contenido BYTEA       NOT NULL,
    privado   BOOLEAN     NOT NULL DEFAULT FALSE,
    creado_en TIMESTAMPTZ NOT NULL DEFAULT now()
);

COMMIT;
