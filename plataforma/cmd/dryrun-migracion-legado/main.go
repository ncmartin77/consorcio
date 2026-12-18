// dryrun-migracion-legado carga en un destino descartable los dos consorcios
// del legado que forman parte de B5. No conoce ni debe recibir la URL de la
// base compartida de plataforma.
//
// Requiere SOURCE_DATABASE_URL y DATABASE_URL_OWNER. La conexión de destino
// debe apuntar a una base efímera ya migrada por cmd/migrate.
package main

import (
	"context"
	"fmt"
	"log"
	"os"
	"strconv"
	"strings"
	"time"

	"github.com/google/uuid"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"
	"github.com/shopspring/decimal"

	"github.com/ncmartin77/consorcio/plataforma/internal/fondo"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/fecha"
)

const (
	peruID   = "28693516"
	brasilID = "edificio_brasil"

	// El GENERAL de Brasil suma 100,001 % en el legado. Por decisión
	// confirmada se corrige la unidad 1: 7,721 % -> 7,720 %. Es la de
	// mayor coeficiente, por lo que el ajuste absoluto de 0,001 punto tiene
	// la menor incidencia relativa. No se modifica el dato de origen.
	brasilCoeficienteUnidadAjustada = "1"
	brasilCoeficienteAjuste         = "0.001"
)

type legadoConsorcio struct {
	id, nombre, direccion string
	dia, fondo, tasa      string
}

type unidad struct {
	numero, descripcion, propietario, inquilino, piso  string
	activo                                             bool
	deuda, deudaFecha, propietarioMail, propietarioTel string
	inquilinoMail, inquilinoTel, destinatario          string
}

type persona struct {
	id     uuid.UUID
	nombre string
	email  string
	tel    string
}

func mustEnv(name string) string {
	v := os.Getenv(name)
	if v == "" {
		log.Fatalf("falta %s", name)
	}
	return v
}

func nullText(s string) any {
	s = strings.TrimSpace(s)
	if s == "" {
		return nil
	}
	return s
}

func periodo(s string) (time.Time, error) { return time.Parse("2006-01", strings.TrimSpace(s)) }

func esNoCero(s string) (bool, error) {
	v, err := strconv.ParseFloat(strings.TrimSpace(s), 64)
	return err == nil && v != 0, err
}

func primeraFecha(ctx context.Context, src *pgxpool.Pool, cid string) (time.Time, error) {
	var p string
	err := src.QueryRow(ctx, `
SELECT min(periodo) FROM (
  SELECT periodo FROM gastos WHERE consorcio_id=$1
  UNION ALL
  SELECT periodo FROM liquidaciones WHERE consorcio_id=$1
) x`, cid).Scan(&p)
	if err != nil {
		return time.Time{}, err
	}
	return periodo(p)
}

func main() {
	ctx := context.Background()
	src, err := pgxpool.New(ctx, mustEnv("SOURCE_DATABASE_URL"))
	if err != nil {
		log.Fatal(err)
	}
	defer src.Close()
	dst, err := pgxpool.New(ctx, mustEnv("DATABASE_URL_OWNER"))
	if err != nil {
		log.Fatal(err)
	}
	defer dst.Close()
	if err = src.Ping(ctx); err != nil {
		log.Fatalf("fuente: %v", err)
	}
	if err = dst.Ping(ctx); err != nil {
		log.Fatalf("destino: %v", err)
	}

	tx, err := dst.Begin(ctx)
	if err != nil {
		log.Fatal(err)
	}
	defer func() { _ = tx.Rollback(ctx) }()

	var adminID uuid.UUID
	err = tx.QueryRow(ctx, `INSERT INTO administraciones (nombre) VALUES ($1) RETURNING id`,
		"Dry-run B5 — migración legado 2026-12-18").Scan(&adminID)
	if err != nil {
		log.Fatal(err)
	}
	if _, err = tx.Exec(ctx, "SELECT set_config('app.administracion_id', $1, true)", adminID.String()); err != nil {
		log.Fatal(err)
	}

	// Sólo se migran los usuarios que tienen permiso explícito sobre uno de los
	// dos consorcios. No hay hashes de contraseña legados: quedan en NULL.
	if err = copiarUsuarios(ctx, src, tx, adminID); err != nil {
		log.Fatal(err)
	}

	consorcios, err := leerConsorcios(ctx, src)
	if err != nil {
		log.Fatal(err)
	}
	for _, c := range consorcios {
		if err = copiarConsorcio(ctx, src, tx, adminID, c); err != nil {
			log.Fatal(err)
		}
	}
	if err = tx.Commit(ctx); err != nil {
		log.Fatal(err)
	}
	if err = verificarLibroPeru(ctx, dst, adminID); err != nil {
		log.Fatal(err)
	}
	fmt.Println("dry-run B5: carga confirmada en destino efímero")
}

func verificarLibroPeru(ctx context.Context, dst *pgxpool.Pool, admin uuid.UUID) error {
	tx, err := dst.Begin(ctx)
	if err != nil {
		return err
	}
	defer tx.Rollback(ctx)
	if _, err = tx.Exec(ctx, "SELECT set_config('app.administracion_id', $1, true)", admin.String()); err != nil {
		return err
	}
	var saldo string
	var corte time.Time
	if err = tx.QueryRow(ctx, `SELECT fondo_saldo_inicial::text, fondo_saldo_inicial_fecha FROM consorcios WHERE nombre='Peru 376'`).Scan(&saldo, &corte); err != nil {
		return err
	}
	d, err := decimal.NewFromString(saldo)
	if err != nil {
		return err
	}
	f := fecha.Nueva(corte.Year(), corte.Month(), corte.Day())
	libro := fondo.Calcular(&f, d, nil)
	if !libro.SaldoInicial.IsZero() {
		return fmt.Errorf("libro Peru 376: saldo inicial=%s, esperado 0", libro.SaldoInicial)
	}
	fmt.Printf("libro_peru_saldo_inicial=%s fecha_corte=%s\n", libro.SaldoInicial, corte.Format("2006-01-02"))
	return nil
}

func copiarUsuarios(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin uuid.UUID) error {
	rows, err := src.Query(ctx, `
SELECT DISTINCT u.email, u.nombre, u.activo, u.es_admin
  FROM usuarios u JOIN permisos_consorcio p ON p.usuario_id=u.id
 WHERE p.consorcio_id IN ($1,$2) ORDER BY u.email`, peruID, brasilID)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var email, nombre string
		var activo, esAdmin bool
		if err := rows.Scan(&email, &nombre, &activo, &esAdmin); err != nil {
			return err
		}
		var uid uuid.UUID
		if err := tx.QueryRow(ctx, `INSERT INTO usuarios (email,nombre,activo) VALUES ($1,$2,$3) RETURNING id`, email, nombre, activo).Scan(&uid); err != nil {
			return err
		}
		rol := "operador"
		if esAdmin {
			rol = "admin"
		}
		if _, err := tx.Exec(ctx, `INSERT INTO membresias (usuario_id,administracion_id,rol) VALUES ($1,$2,$3)`, uid, admin, rol); err != nil {
			return err
		}
	}
	return rows.Err()
}

func leerConsorcios(ctx context.Context, src *pgxpool.Pool) ([]legadoConsorcio, error) {
	rows, err := src.Query(ctx, `
SELECT c.id, c.nombre,
       coalesce(nullif(max(cf.valor) FILTER (WHERE cf.clave='edificio_direccion'),''), c.descripcion, ''),
       coalesce(max(cf.valor) FILTER (WHERE cf.clave='dia_vencimiento'),'0'),
       coalesce(max(cf.valor) FILTER (WHERE cf.clave='fondo_reserva_mensual'),'0'),
       coalesce(max(cf.valor) FILTER (WHERE cf.clave='tasa_mora'),'0')
  FROM consorcios c LEFT JOIN config cf ON cf.consorcio_id=c.id
 WHERE c.id IN ($1,$2) GROUP BY c.id,c.nombre,c.descripcion ORDER BY c.id`, peruID, brasilID)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []legadoConsorcio
	for rows.Next() {
		var c legadoConsorcio
		if err := rows.Scan(&c.id, &c.nombre, &c.direccion, &c.dia, &c.fondo, &c.tasa); err != nil {
			return nil, err
		}
		out = append(out, c)
	}
	return out, rows.Err()
}

func copiarConsorcio(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin uuid.UUID, c legadoConsorcio) error {
	var cid uuid.UUID
	if err := tx.QueryRow(ctx, `INSERT INTO consorcios (administracion_id,nombre,direccion) VALUES ($1,$2,$3) RETURNING id`, admin, c.nombre, nullText(c.direccion)).Scan(&cid); err != nil {
		return err
	}
	if c.id == peruID {
		if _, err := tx.Exec(ctx, `UPDATE consorcios SET fondo_saldo_inicial=0, fondo_saldo_inicial_fecha='2026-09-01' WHERE id=$1`, cid); err != nil {
			return err
		}
	}
	desde, err := primeraFecha(ctx, src, c.id)
	if err != nil {
		return err
	}

	us, err := leerUnidades(ctx, src, c.id)
	if err != nil {
		return err
	}
	unidadIDs := map[string]uuid.UUID{}
	personas := map[string]persona{}
	for _, u := range us {
		var uid uuid.UUID
		if err := tx.QueryRow(ctx, `INSERT INTO unidades (administracion_id,consorcio_id,codigo,descripcion,piso,activa) VALUES ($1,$2,$3,$4,$5,$6) RETURNING id`, admin, cid, u.numero, nullText(u.descripcion), nullText(u.piso), u.activo).Scan(&uid); err != nil {
			return err
		}
		unidadIDs[u.numero] = uid
		if err := vincularPersona(ctx, tx, admin, uid, u, "propietario", desde, personas); err != nil {
			return err
		}
		if err := vincularPersona(ctx, tx, admin, uid, u, "inquilino", desde, personas); err != nil {
			return err
		}
		conDeuda, err := esNoCero(u.deuda)
		if err != nil {
			return fmt.Errorf("%s/%s: deuda inicial inválida: %w", c.id, u.numero, err)
		}
		if conDeuda {
			fecha := desde
			if t, e := periodo(u.deudaFecha); e == nil {
				fecha = t
			}
			if _, err := tx.Exec(ctx, `INSERT INTO partidas (administracion_id,consorcio_id,unidad_id,periodo,tipo,concepto,detalle,importe,vencimiento,deuda_inicial) VALUES ($1,$2,$3,$4,'capital','deuda_inicial','Deuda inicial migrada del legado',$5,$4,true)`, admin, cid, uid, fecha, u.deuda); err != nil {
				return err
			}
		}
	}
	if err := copiarCoeficientes(ctx, src, tx, admin, cid, c.id, unidadIDs, desde); err != nil {
		return err
	}
	var grupo uuid.UUID
	if err := tx.QueryRow(ctx, `SELECT id FROM grupos_prorrateo WHERE consorcio_id=$1 ORDER BY nombre LIMIT 1`, cid).Scan(&grupo); err != nil {
		return err
	}
	dia, err := strconv.Atoi(strings.TrimSpace(c.dia))
	if err != nil {
		return fmt.Errorf("%s: dia_vencimiento: %w", c.id, err)
	}
	fondo := strings.TrimSpace(c.fondo)
	if fondo == "" {
		fondo = "0"
	}
	if _, err = tx.Exec(ctx, `INSERT INTO parametros_consorcio (administracion_id,consorcio_id,vigente_desde,dia_vencimiento,fondo_reserva_mensual,grupo_fondo_id) VALUES ($1,$2,$3,$4,$5,$6)`, admin, cid, desde, dia, fondo, grupo); err != nil {
		return err
	}
	tasa, err := strconv.ParseFloat(strings.ReplaceAll(strings.TrimSpace(c.tasa), ",", "."), 64)
	if err != nil {
		return err
	}
	if _, err = tx.Exec(ctx, `INSERT INTO tasas_mora (administracion_id,consorcio_id,vigente_desde,tasa_mensual,fundamento) VALUES ($1,$2,$3,$4,'Pendiente de administrador: fundamento jurídico no disponible en el legado')`, admin, cid, desde, fmt.Sprintf("%.6f", tasa/100)); err != nil {
		return err
	}
	if err = copiarGastos(ctx, src, tx, admin, cid, c.id, grupo); err != nil {
		return err
	}
	return copiarLiquidaciones(ctx, src, tx, admin, cid, c.id, unidadIDs)
}

func leerUnidades(ctx context.Context, src *pgxpool.Pool, cid string) ([]unidad, error) {
	rows, err := src.Query(ctx, `SELECT numero,descripcion,propietario,inquilino,piso,activo,deuda_inicial::text,coalesce(deuda_inicial_fecha,''),coalesce(propietario_mail,''),coalesce(propietario_celular,''),coalesce(inquilino_mail,''),coalesce(inquilino_celular,''),coalesce(envio_destinatario,'propietario') FROM unidades WHERE consorcio_id=$1 ORDER BY numero`, cid)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []unidad
	for rows.Next() {
		var u unidad
		if err := rows.Scan(&u.numero, &u.descripcion, &u.propietario, &u.inquilino, &u.piso, &u.activo, &u.deuda, &u.deudaFecha, &u.propietarioMail, &u.propietarioTel, &u.inquilinoMail, &u.inquilinoTel, &u.destinatario); err != nil {
			return nil, err
		}
		out = append(out, u)
	}
	return out, rows.Err()
}

func vincularPersona(ctx context.Context, tx pgx.Tx, admin, uid uuid.UUID, u unidad, tipo string, desde time.Time, personas map[string]persona) error {
	nombre, email, tel := u.propietario, u.propietarioMail, u.propietarioTel
	if tipo == "inquilino" {
		nombre, email, tel = u.inquilino, u.inquilinoMail, u.inquilinoTel
	}
	nombre = strings.TrimSpace(nombre)
	if nombre == "" {
		return nil
	}
	key := strings.ToLower(nombre)
	p, ok := personas[key]
	if !ok {
		var id uuid.UUID
		if err := tx.QueryRow(ctx, `INSERT INTO personas (administracion_id,nombre,email,telefono) VALUES ($1,$2,$3,$4) RETURNING id`, admin, nombre, nullText(email), nullText(tel)).Scan(&id); err != nil {
			return err
		}
		p = persona{id: id, nombre: nombre, email: email, tel: tel}
		personas[key] = p
	}
	recibe := strings.EqualFold(strings.TrimSpace(u.destinatario), tipo)
	_, err := tx.Exec(ctx, `INSERT INTO unidad_personas (administracion_id,unidad_id,persona_id,tipo_vinculo,recibe_liquidacion,desde) VALUES ($1,$2,$3,$4,$5,$6)`, admin, uid, p.id, tipo, recibe, desde)
	return err
}

func copiarCoeficientes(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin, cid uuid.UUID, legacy string, unidadIDs map[string]uuid.UUID, desde time.Time) error {
	rows, err := src.Query(ctx, `SELECT numero,categoria,porcentaje::text FROM unidad_porcentajes WHERE consorcio_id=$1 ORDER BY categoria,numero`, legacy)
	if err != nil {
		return err
	}
	defer rows.Close()
	grupos := map[string]uuid.UUID{}
	for rows.Next() {
		var numero, categoria, pct string
		if err := rows.Scan(&numero, &categoria, &pct); err != nil {
			return err
		}
		g, ok := grupos[categoria]
		if !ok {
			if err := tx.QueryRow(ctx, `INSERT INTO grupos_prorrateo (administracion_id,consorcio_id,nombre) VALUES ($1,$2,$3) RETURNING id`, admin, cid, categoria).Scan(&g); err != nil {
				return err
			}
			grupos[categoria] = g
		}
		u, ok := unidadIDs[numero]
		if !ok {
			return fmt.Errorf("coeficiente sin unidad: %s/%s", legacy, numero)
		}
		if legacy == brasilID && categoria == "GENERAL" && numero == brasilCoeficienteUnidadAjustada {
			valor, err := decimal.NewFromString(pct)
			if err != nil {
				return fmt.Errorf("coeficiente Brasil unidad %s inválido: %w", numero, err)
			}
			ajuste, err := decimal.NewFromString(brasilCoeficienteAjuste)
			if err != nil {
				return err
			}
			pct = valor.Sub(ajuste).StringFixed(6)
		}
		if _, err := tx.Exec(ctx, `INSERT INTO unidad_coeficientes (administracion_id,consorcio_id,grupo_id,unidad_id,porcentaje,vigente_desde) VALUES ($1,$2,$3,$4,$5,$6)`, admin, cid, g, u, pct, desde); err != nil {
			return err
		}
	}
	return rows.Err()
}

func copiarGastos(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin, cid uuid.UUID, legacy string, grupo uuid.UUID) error {
	// La bonificación de emisión O2 que salda una cuota de fondo pertenece al
	// libro/caja del legado, fuera del alcance de esta fase. Este cargador sólo
	// toma gastos; FONDO_RESERVA tampoco se duplica como gasto.
	rows, err := src.Query(ctx, `SELECT periodo,concepto,importe::text,tipo FROM gastos WHERE consorcio_id=$1 ORDER BY id`, legacy)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var p, concepto, importe, tipo string
		if err := rows.Scan(&p, &concepto, &importe, &tipo); err != nil {
			return err
		}
		if tipo == "FONDO_RESERVA" {
			continue
		}
		fecha, err := periodo(p)
		if err != nil {
			return err
		}
		naturaleza, financiacion, habitualidad := "ordinaria", "expensas", "no_recurrente"
		if tipo == "VARIABLE_FR" {
			naturaleza = "extraordinaria"
			financiacion = "fondo_reserva"
		}
		if tipo == "FIJO" {
			habitualidad = "recurrente"
		}
		var respaldo any
		if naturaleza == "extraordinaria" {
			respaldo = "Migración técnica: respaldo documental no disponible en gastos legado"
		}
		if _, err = tx.Exec(ctx, `INSERT INTO gastos (administracion_id,consorcio_id,periodo,grupo_id,concepto,importe,naturaleza,habitualidad,financiacion,respaldo) VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)`, admin, cid, fecha, grupo, concepto, importe, naturaleza, habitualidad, financiacion, respaldo); err != nil {
			return err
		}
	}
	return rows.Err()
}

func copiarLiquidaciones(ctx context.Context, src *pgxpool.Pool, tx pgx.Tx, admin, cid uuid.UUID, legacy string, unidadIDs map[string]uuid.UUID) error {
	periodos, err := src.Query(ctx, `SELECT DISTINCT periodo FROM liquidaciones WHERE consorcio_id=$1 ORDER BY periodo`, legacy)
	if err != nil {
		return err
	}
	defer periodos.Close()
	liqs := map[string]uuid.UUID{}
	for periodos.Next() {
		var p string
		if err := periodos.Scan(&p); err != nil {
			return err
		}
		fecha, err := periodo(p)
		if err != nil {
			return err
		}
		var lid, calculo uuid.UUID
		if err = tx.QueryRow(ctx, `INSERT INTO liquidaciones (administracion_id,consorcio_id,periodo) VALUES ($1,$2,$3) RETURNING id`, admin, cid, fecha).Scan(&lid); err != nil {
			return err
		}
		var total string
		if err = src.QueryRow(ctx, `SELECT sum(total_a_pagar)::text FROM liquidaciones WHERE consorcio_id=$1 AND periodo=$2`, legacy, p).Scan(&total); err != nil {
			return err
		}
		if err = tx.QueryRow(ctx, `INSERT INTO liquidacion_calculos (administracion_id,consorcio_id,liquidacion_id,fecha_calculo,tasa_mensual,entrada,resultado,total_cargos) VALUES ($1,$2,$3,$4,0,'{"origen":"legado"}','{"origen":"legado"}',$5) RETURNING id`, admin, cid, lid, fecha, total).Scan(&calculo); err != nil {
			return err
		}
		if _, err = tx.Exec(ctx, `UPDATE liquidaciones SET estado='emitida',calculo_id=$1,vencimiento=$2,emitida_en=now() WHERE id=$3`, calculo, fecha, lid); err != nil {
			return err
		}
		liqs[p] = lid
	}
	if err := periodos.Err(); err != nil {
		return err
	}
	rows, err := src.Query(ctx, `SELECT id::text,periodo,unidad,total_a_pagar::text,pagado,coalesce(monto_pagado,0)::text,fecha_pago::text FROM liquidaciones WHERE consorcio_id=$1 ORDER BY id`, legacy)
	if err != nil {
		return err
	}
	defer rows.Close()
	for rows.Next() {
		var id, p, num, total, monto string
		var pagado bool
		var fechaPago *string
		if err := rows.Scan(&id, &p, &num, &total, &pagado, &monto, &fechaPago); err != nil {
			return err
		}
		uid, ok := unidadIDs[num]
		if !ok {
			return fmt.Errorf("liquidación sin unidad: %s/%s", legacy, num)
		}
		fecha, err := periodo(p)
		if err != nil {
			return err
		}
		var partida uuid.UUID
		if err = tx.QueryRow(ctx, `INSERT INTO partidas (administracion_id,consorcio_id,unidad_id,liquidacion_id,periodo,tipo,concepto,detalle,importe,vencimiento) VALUES ($1,$2,$3,$4,$5,'capital','expensas','Liquidación migrada del legado',$6,$5) RETURNING id`, admin, cid, uid, liqs[p], fecha, total).Scan(&partida); err != nil {
			return err
		}
		if pagado && monto != "0" {
			pagoFecha := fecha
			if fechaPago != nil {
				if x, e := time.Parse("2006-01-02", *fechaPago); e == nil {
					pagoFecha = x
				}
			}
			var pago uuid.UUID
			if err = tx.QueryRow(ctx, `INSERT INTO pagos (administracion_id,consorcio_id,unidad_id,fecha,importe,referencia) VALUES ($1,$2,$3,$4,$5,$6) RETURNING id`, admin, cid, uid, pagoFecha, monto, "legado-liquidacion-"+id).Scan(&pago); err != nil {
				return err
			}
			if _, err = tx.Exec(ctx, `INSERT INTO aplicaciones (administracion_id,unidad_id,pago_id,partida_id,importe,origen) VALUES ($1,$2,$3,$4,least($5::numeric,$6::numeric),'pago')`, admin, uid, pago, partida, monto, total); err != nil {
				return err
			}
		}
	}
	return rows.Err()
}
