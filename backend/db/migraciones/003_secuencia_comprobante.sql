-- ParkMatch · Migración 003: numeración de comprobantes con una secuencia
--
-- Antes el número se calculaba contando comprobantes + 1, y dos pagos registrados a la vez
-- podían recibir el mismo número. La secuencia continúa desde el número más alto emitido.
-- NO borra ni modifica datos. Es segura de ejecutar varias veces.
-- El backend la aplica solo al arrancar; también se puede correr a mano en pgAdmin (F5).

BEGIN;

CREATE SEQUENCE IF NOT EXISTS comprobante_numero_seq OWNED BY comprobante.numero;

-- Si ya hay comprobantes PM-000NNN, el siguiente será el máximo + 1; si no hay, empieza en 1.
SELECT setval(
    'comprobante_numero_seq',
    GREATEST(COALESCE((SELECT max(substring(numero FROM 4)::int) FROM comprobante
                       WHERE numero ~ '^PM-[0-9]+$'), 0),
             (SELECT last_value FROM comprobante_numero_seq), 1),
    EXISTS (SELECT 1 FROM comprobante WHERE numero ~ '^PM-[0-9]+$')
        OR (SELECT is_called FROM comprobante_numero_seq)
);

COMMIT;
