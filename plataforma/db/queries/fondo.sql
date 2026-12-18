-- Libro del fondo de reserva. Todo se ejecuta dentro de la transacción del tenant.

-- name: SaldoInicialFondo :one
SELECT fondo_saldo_inicial, fondo_saldo_inicial_fecha
  FROM consorcios
 WHERE id = $1;

-- name: MovimientosFondo :many
-- Los aportes existen al aplicarse un pago (incluso desde saldo a favor); los gastos
-- del fondo son egresos. Las anulaciones de cualquiera de los documentos fuente no cuentan.
SELECT pa.fecha,
       'aporte_cobrado'::text AS tipo,
       pt.detalle AS concepto,
       pa.referencia,
       a.importe,
       a.creado_en
  FROM aplicaciones a
  JOIN partidas pt ON pt.id = a.partida_id
  JOIN pagos pa ON pa.id = a.pago_id
 WHERE pt.consorcio_id = $1
   AND pt.concepto = 'fondo_reserva'
   AND a.origen IN ('pago', 'credito')
   AND a.anulado_en IS NULL
   AND pt.anulado_en IS NULL
   AND pa.anulado_en IS NULL
UNION ALL
SELECT g.periodo AS fecha,
       'pago_con_fondo'::text AS tipo,
       g.concepto,
       'gasto:' || g.id::text AS referencia,
       -abs(g.importe) AS importe,
       g.creado_en
  FROM gastos g
 WHERE g.consorcio_id = $1
   AND g.financiacion = 'fondo_reserva'
   AND g.anulado_en IS NULL;
