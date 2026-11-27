-- ParkMatch · Migración 002 (RF-18, RF-19, RF-20): notificaciones push del navegador
--
-- Crea la tabla push_suscripcion y un índice para el historial de notificaciones.
-- NO borra ni modifica datos. Es segura de ejecutar varias veces.
-- Requiere haber aplicado antes la migración 001 (columna notificacion.referencia).
--
--   · pgAdmin: Query Tool sobre «parkmatch» → abrir este archivo → F5.
--   · Consola: psql -U postgres -d parkmatch -f backend/db/migraciones/002_push_suscripcion.sql

BEGIN;

CREATE TABLE IF NOT EXISTS push_suscripcion (
    id         SERIAL PRIMARY KEY,
    usuario_id INTEGER      NOT NULL REFERENCES usuario(id) ON DELETE CASCADE,
    endpoint   VARCHAR(600) NOT NULL UNIQUE,
    p256dh     VARCHAR(200) NOT NULL,
    auth       VARCHAR(100) NOT NULL,
    agente     VARCHAR(200),
    creado_en  TIMESTAMPTZ  NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_push_usuario ON push_suscripcion(usuario_id);

-- Paginación del historial: notificaciones de una persona, de la más nueva a la más antigua
CREATE INDEX IF NOT EXISTS idx_notificacion_historial ON notificacion(usuario_id, id DESC);

COMMIT;
