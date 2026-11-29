-- ParkMatch · Migración 005: cargo por exceso como transacción (US-19)
--
-- Al registrar una salida tardía, el tiempo adicional y la penalización se guardan como un
-- cargo propio: se cobran a la tarjeta de la reserva o quedan pendientes hasta que el
-- arrendador registre el pago. Así el cargo aparece en el historial de transacciones.
-- NO borra ni modifica datos. Es segura de ejecutar varias veces.

BEGIN;

CREATE TABLE IF NOT EXISTS cargo_exceso (
    id             SERIAL PRIMARY KEY,
    reserva_id     INTEGER       NOT NULL UNIQUE REFERENCES reserva(id) ON DELETE CASCADE,
    minutos        INTEGER       NOT NULL CHECK (minutos > 0),
    cargo          NUMERIC(10,2) NOT NULL CHECK (cargo >= 0),
    penalizacion   NUMERIC(10,2) NOT NULL CHECK (penalizacion >= 0),
    monto          NUMERIC(10,2) NOT NULL CHECK (monto >= 0),     -- cargo + penalización
    estado         VARCHAR(20)   NOT NULL DEFAULT 'pendiente'
                   CHECK (estado IN ('pendiente', 'pagado')),
    medio          VARCHAR(20)   CHECK (medio IN ('tarjeta', 'efectivo', 'billetera')),
    referencia     VARCHAR(40),                    -- operación de la pasarela simulada
    motivo_rechazo VARCHAR(200),                   -- si la tarjeta rechazó el cobro
    cobrado_en     TIMESTAMPTZ,
    registrado_por INTEGER       REFERENCES usuario(id),
    creado_en      TIMESTAMPTZ   NOT NULL DEFAULT now()
);

COMMIT;
