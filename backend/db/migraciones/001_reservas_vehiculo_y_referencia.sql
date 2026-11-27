-- ParkMatch · Migración 001 (RF-21, RF-22, RF-23, RF-19, RF-20)
--
-- Agrega columnas e índices nuevos SIN borrar ni recrear nada. Es segura de ejecutar
-- varias veces (IF NOT EXISTS) y no modifica los datos existentes.
--
-- Cómo aplicarla (elige una):
--   · pgAdmin: Query Tool sobre la base «parkmatch» → abrir este archivo → F5.
--   · Consola: psql -U postgres -d parkmatch -f backend/db/migraciones/001_reservas_vehiculo_y_referencia.sql
--
-- NO ejecutes db/schema.sql sobre una base con datos: ese archivo reinicia las tablas.

BEGIN;

-- Medidas opcionales del vehículo (largo y ancho, en metros)
ALTER TABLE vehiculo ADD COLUMN IF NOT EXISTS largo_m NUMERIC(4,2);
ALTER TABLE vehiculo ADD COLUMN IF NOT EXISTS ancho_m NUMERIC(4,2);
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vehiculo_largo_positivo') THEN
        ALTER TABLE vehiculo ADD CONSTRAINT vehiculo_largo_positivo CHECK (largo_m IS NULL OR largo_m > 0);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'vehiculo_ancho_positivo') THEN
        ALTER TABLE vehiculo ADD CONSTRAINT vehiculo_ancho_positivo CHECK (ancho_m IS NULL OR ancho_m > 0);
    END IF;
END $$;

-- Vehículo con el que se solicita la reserva (si el vehículo se borra, la reserva se conserva)
ALTER TABLE reserva ADD COLUMN IF NOT EXISTS vehiculo_id INTEGER REFERENCES vehiculo(id) ON DELETE SET NULL;
CREATE INDEX IF NOT EXISTS idx_reserva_vehiculo ON reserva(vehiculo_id);

-- Referencia del hecho que origina cada notificación, para no duplicarlas
ALTER TABLE notificacion ADD COLUMN IF NOT EXISTS referencia VARCHAR(80);
CREATE UNIQUE INDEX IF NOT EXISTS uq_notificacion_referencia
    ON notificacion(usuario_id, referencia) WHERE referencia IS NOT NULL;

COMMIT;
