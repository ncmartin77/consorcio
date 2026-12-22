// cargar-b5-aditivo incorpora solamente los hechos B5 de Peru 376 que aún no
// estaban en la plataforma. Requiere SOURCE_DATABASE_URL y DATABASE_URL_OWNER.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"strings"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/shopspring/decimal"
)

const (
	peruID     = "28693516"
	peruNombre = "Peru 376"
)

func env(k string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	log.Fatalf("falta %s", k)
	return ""
}
func mes(s string) (time.Time, error) { return time.Parse("2006-01", strings.TrimSpace(s)) }

func main() {
	ctx := context.Background()
	src, err := pgxpool.New(ctx, env("SOURCE_DATABASE_URL"))
	if err != nil {
		log.Fatal(err)
	}
	defer src.Close()
	dst, err := pgxpool.New(ctx, env("DATABASE_URL_OWNER"))
	if err != nil {
		log.Fatal(err)
	}
	defer dst.Close()
	if err := src.Ping(ctx); err != nil {
		log.Fatalf("fuente: %v", err)
	}
	if err := dst.Ping(ctx); err != nil {
		log.Fatalf("destino: %v", err)
	}
	tx, err := dst.Begin(ctx)
	if err != nil {
		log.Fatal(err)
	}
	defer tx.Rollback(ctx)
	var admin uuid.UUID
	if err = tx.QueryRow(ctx, `SELECT id FROM administraciones WHERE nombre='Administracion (migrada de legado)'`).Scan(&admin); err != nil {
		log.Fatalf("administración B5: %v", err)
	}
	if _, err = tx.Exec(ctx, `SELECT set_config('app.administracion_id',$1,true)`, admin.String()); err != nil {
		log.Fatal(err)
	}
	var peru uuid.UUID
	if err = tx.QueryRow(ctx, `SELECT id FROM consorcios WHERE administracion_id=$1 AND nombre=$2`, admin, peruNombre).Scan(&peru); err != nil {
		log.Fatalf("consorcio %s: %v", peruNombre, err)
	}
	// La carga previa ya contiene los maestros de Peru. Se validan sólo por las
	// claves naturales de ese consorcio antes de agregar movimientos.
	var origen, destino int
	if err = src.QueryRow(ctx, `SELECT count(*) FROM unidades WHERE consorcio_id=$1`, peruID).Scan(&origen); err != nil {
		log.Fatal(err)
	}
	if err = tx.QueryRow(ctx, `SELECT count(*) FROM unidades WHERE consorcio_id=$1`, peru).Scan(&destino); err != nil {
		log.Fatal(err)
	}
	if origen != destino {
		log.Fatalf("unidades %s: origen=%d destino=%d", peruNombre, origen, destino)
	}
	// Sólo completa el saldo inicial si la carga anterior no lo había fijado.
	if _, err = tx.Exec(ctx, `UPDATE consorcios SET fondo_saldo_inicial=0, fondo_saldo_inicial_fecha='2026-09-01' WHERE id=$1 AND fondo_saldo_inicial_fecha IS NULL`, peru); err != nil {
		log.Fatal(err)
	}
	insertados := map[string]int{"liquidaciones": 0, "liquidacion_calculos": 0, "partidas": 0, "pagos": 0, "aplicaciones": 0}
	if err = copiarLiquidaciones(ctx, src, tx, admin, peru, peruID, insertados); err != nil {
		log.Fatal(err)
	}
	if err = tx.Commit(ctx); err != nil {
		log.Fatal(err)
	}
	fmt.Printf("insertadas=liquidaciones:%d,liquidacion_calculos:%d,partidas:%d,pagos:%d,aplicaciones:%d\n", insertados["liquidaciones"], insertados["liquidacion_calculos"], insertados["partidas"], insertados["pagos"], insertados["aplicaciones"])
}

func copiarLiquidaciones(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin, cid uuid.UUID, legacy string, n map[string]int) error {
	rows, err := src.Query(ctx, `SELECT id::text,periodo,unidad,total_a_pagar::text,pagado,coalesce(monto_pagado,0)::text,fecha_pago::text FROM liquidaciones WHERE consorcio_id=$1 ORDER BY id`, legacy)
	if err != nil {
		return err
	}
	defer rows.Close()
	liq := map[string]uuid.UUID{}
	for rows.Next() {
		var old, p, codigo, total, monto string
		var pagado bool
		var fechaPago *string
		if err := rows.Scan(&old, &p, &codigo, &total, &pagado, &monto, &fechaPago); err != nil {
			return err
		}
		montoPagado, err := decimal.NewFromString(strings.TrimSpace(monto))
		if err != nil {
			return fmt.Errorf("monto_pagado inválido para liquidación %s: %w", old, err)
		}
		if !pagado && !montoPagado.IsZero() {
			return fmt.Errorf("pago parcial no soportado para liquidación %s: monto_pagado=%s", old, montoPagado)
		}
		fecha, err := mes(p)
		if err != nil {
			return err
		}
		var uid uuid.UUID
		if err = tx.QueryRow(ctx, `SELECT id FROM unidades WHERE consorcio_id=$1 AND codigo=$2`, cid, codigo).Scan(&uid); err != nil {
			return fmt.Errorf("unidad %s: %w", codigo, err)
		}
		lid, ok := liq[p]
		if !ok {
			var creado bool
			err = tx.QueryRow(ctx, `WITH i AS (INSERT INTO liquidaciones(administracion_id,consorcio_id,periodo) VALUES($1,$2,$3) ON CONFLICT(consorcio_id,periodo) DO NOTHING RETURNING id) SELECT id,true FROM i UNION ALL SELECT id,false FROM liquidaciones WHERE consorcio_id=$2 AND periodo=$3 LIMIT 1`, admin, cid, fecha).Scan(&lid, &creado)
			if err != nil {
				return err
			}
			if creado {
				n["liquidaciones"]++
			}
			var existe bool
			if err = tx.QueryRow(ctx, `SELECT EXISTS(SELECT 1 FROM liquidacion_calculos WHERE liquidacion_id=$1)`, lid).Scan(&existe); err != nil {
				return err
			}
			if !existe {
				var suma string
				if err = src.QueryRow(ctx, `SELECT sum(total_a_pagar)::text FROM liquidaciones WHERE consorcio_id=$1 AND periodo=$2`, legacy, p).Scan(&suma); err != nil {
					return err
				}
				var calc uuid.UUID
				if err = tx.QueryRow(ctx, `INSERT INTO liquidacion_calculos(administracion_id,consorcio_id,liquidacion_id,fecha_calculo,tasa_mensual,entrada,resultado,total_cargos) VALUES($1,$2,$3,$4,0,'{"origen":"legado"}','{"origen":"legado"}',$5) RETURNING id`, admin, cid, lid, fecha, suma).Scan(&calc); err != nil {
					return err
				}
				if _, err = tx.Exec(ctx, `UPDATE liquidaciones SET estado='emitida',calculo_id=$1,vencimiento=$2,emitida_en=now() WHERE id=$3`, calc, fecha, lid); err != nil {
					return err
				}
				n["liquidacion_calculos"]++
			}
			liq[p] = lid
		}
		var partida uuid.UUID
		var creado bool
		err = tx.QueryRow(ctx, `WITH i AS (INSERT INTO partidas(administracion_id,consorcio_id,unidad_id,liquidacion_id,periodo,tipo,concepto,detalle,importe,vencimiento) SELECT $1,$2,$3,$4,$5,'capital','expensas','Liquidación migrada del legado',$6,$5 WHERE NOT EXISTS (SELECT 1 FROM partidas WHERE liquidacion_id=$4 AND unidad_id=$3 AND tipo='capital' AND concepto='expensas' AND importe=$6) RETURNING id) SELECT id,true FROM i UNION ALL SELECT id,false FROM partidas WHERE liquidacion_id=$4 AND unidad_id=$3 AND tipo='capital' AND concepto='expensas' AND importe=$6 LIMIT 1`, admin, cid, uid, lid, fecha, total).Scan(&partida, &creado)
		if err != nil {
			return err
		}
		if creado {
			n["partidas"]++
		}
		if pagado && !montoPagado.IsZero() {
			pagoFecha := fecha
			if fechaPago != nil {
				if x, e := time.Parse("2006-01-02", *fechaPago); e == nil {
					pagoFecha = x
				}
			}
			var pago uuid.UUID
			var nuevo bool
			err = tx.QueryRow(ctx, `WITH i AS (INSERT INTO pagos(administracion_id,consorcio_id,unidad_id,fecha,importe,referencia) VALUES($1,$2,$3,$4,$5,$6) ON CONFLICT(consorcio_id,referencia) DO NOTHING RETURNING id) SELECT id,true FROM i UNION ALL SELECT id,false FROM pagos WHERE consorcio_id=$2 AND referencia=$6 LIMIT 1`, admin, cid, uid, pagoFecha, monto, "legado-liquidacion-"+old).Scan(&pago, &nuevo)
			if err != nil {
				return err
			}
			if nuevo {
				n["pagos"]++
			}
			var appNueva bool
			err = tx.QueryRow(ctx, `WITH i AS (INSERT INTO aplicaciones(administracion_id,unidad_id,pago_id,partida_id,importe,origen) SELECT $1,$2,$3,$4,least($5::numeric,$6::numeric),'pago' WHERE NOT EXISTS (SELECT 1 FROM aplicaciones WHERE pago_id=$3 AND partida_id=$4) RETURNING pago_id) SELECT EXISTS(SELECT 1 FROM i)`, admin, uid, pago, partida, monto, total).Scan(&appNueva)
			if err != nil {
				return err
			}
			if appNueva {
				n["aplicaciones"]++
			}
		}
	}
	return rows.Err()
}
