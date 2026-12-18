// Package fondo calcula el libro del fondo de reserva a partir de sus movimientos.
package fondo

import (
	"bytes"
	"sort"
	"time"

	"github.com/google/uuid"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/fecha"
	"github.com/shopspring/decimal"
)

const (
	AporteCobrado = "aporte_cobrado"
	PagoConFondo  = "pago_con_fondo"
)

// MovimientoBase todavía no tiene saldo: representa una entrada obtenida de la base.
type MovimientoBase struct {
	Fecha      fecha.Fecha
	Tipo       string
	Concepto   string
	Referencia string
	Importe    decimal.Decimal
	CreadoEn   time.Time
	ID         uuid.UUID
}

type Movimiento struct {
	Fecha      fecha.Fecha     `json:"fecha"`
	Tipo       string          `json:"tipo"`
	Concepto   string          `json:"concepto"`
	Referencia string          `json:"referencia"`
	Importe    decimal.Decimal `json:"importe"`
	Saldo      decimal.Decimal `json:"saldo"`
}

type Libro struct {
	FechaCorte   *fecha.Fecha    `json:"fecha_corte"`
	SaldoInicial decimal.Decimal `json:"saldo_inicial"`
	Movimientos  []Movimiento    `json:"movimientos"`
	SaldoFinal   decimal.Decimal `json:"saldo_final"`
}

// Calcular ordena por fecha, creación e id, y aplica cada importe al saldo acumulado.
// Sin fecha de corte no existe un saldo inicial cargado: el libro comienza en cero.
func Calcular(corte *fecha.Fecha, saldoInicial decimal.Decimal, bases []MovimientoBase) Libro {
	if corte == nil {
		saldoInicial = decimal.Zero
	}
	sort.SliceStable(bases, func(i, j int) bool {
		if bases[i].Fecha.Antes(bases[j].Fecha) {
			return true
		}
		if bases[j].Fecha.Antes(bases[i].Fecha) {
			return false
		}
		if !bases[i].CreadoEn.Equal(bases[j].CreadoEn) {
			return bases[i].CreadoEn.Before(bases[j].CreadoEn)
		}
		return bytes.Compare(bases[i].ID[:], bases[j].ID[:]) < 0
	})

	libro := Libro{FechaCorte: corte, SaldoInicial: saldoInicial, SaldoFinal: saldoInicial,
		Movimientos: make([]Movimiento, 0, len(bases))}
	for _, b := range bases {
		libro.SaldoFinal = libro.SaldoFinal.Add(b.Importe)
		libro.Movimientos = append(libro.Movimientos, Movimiento{
			Fecha: b.Fecha, Tipo: b.Tipo, Concepto: b.Concepto, Referencia: b.Referencia,
			Importe: b.Importe, Saldo: libro.SaldoFinal,
		})
	}
	return libro
}
