-- Libro del fondo de reserva: el saldo de corte pertenece al consorcio; los
-- movimientos se derivan de aplicaciones y gastos, por lo que no se duplican.

-- +goose Up
ALTER TABLE consorcios
  ADD COLUMN fondo_saldo_inicial numeric(14,2) NOT NULL DEFAULT 0,
  ADD COLUMN fondo_saldo_inicial_fecha date,
  ADD CONSTRAINT consorcios_fondo_saldo_inicial_fecha_mes
    CHECK (fondo_saldo_inicial_fecha IS NULL OR extract(day FROM fondo_saldo_inicial_fecha) = 1);

-- +goose Down
ALTER TABLE consorcios
  DROP CONSTRAINT consorcios_fondo_saldo_inicial_fecha_mes,
  DROP COLUMN fondo_saldo_inicial_fecha,
  DROP COLUMN fondo_saldo_inicial;
