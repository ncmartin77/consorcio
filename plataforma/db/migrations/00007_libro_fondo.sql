-- Libro del fondo de reserva: el saldo de corte pertenece al consorcio; los
-- movimientos se derivan de aplicaciones y gastos, por lo que no se duplican.

-- +goose Up
ALTER TABLE consorcios
  ADD COLUMN IF NOT EXISTS fondo_saldo_inicial numeric(14,2) NOT NULL DEFAULT 0,
  ADD COLUMN IF NOT EXISTS fondo_saldo_inicial_fecha date;

-- +goose StatementBegin
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1
    FROM pg_constraint
    WHERE conrelid = 'consorcios'::regclass
      AND conname = 'consorcios_fondo_saldo_inicial_fecha_mes'
  ) THEN
    ALTER TABLE consorcios
      ADD CONSTRAINT consorcios_fondo_saldo_inicial_fecha_mes
      CHECK (fondo_saldo_inicial_fecha IS NULL OR extract(day FROM fondo_saldo_inicial_fecha) = 1);
  END IF;
END
$$;
-- +goose StatementEnd

-- +goose Down
ALTER TABLE consorcios
  DROP CONSTRAINT IF EXISTS consorcios_fondo_saldo_inicial_fecha_mes,
  DROP COLUMN IF EXISTS fondo_saldo_inicial_fecha,
  DROP COLUMN IF EXISTS fondo_saldo_inicial;
