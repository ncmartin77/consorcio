package fondo

import (
	"testing"
	"time"

	"github.com/ncmartin77/consorcio/plataforma/internal/platform/fecha"
	"github.com/shopspring/decimal"
)

func importe(s string) decimal.Decimal { return decimal.RequireFromString(s) }

func TestCalcularOrdenaYAcumulaSaldo(t *testing.T) {
	corte := fecha.Nueva(2026, time.October, 1)
	libro := Calcular(&corte, importe("1000"), []MovimientoBase{
		{Fecha: fecha.Nueva(2026, time.October, 5), Tipo: AporteCobrado, Concepto: "Fondo octubre", Referencia: "TRF-2", Importe: importe("200"), CreadoEn: time.Date(2026, time.October, 5, 11, 0, 0, 0, time.UTC)},
		{Fecha: fecha.Nueva(2026, time.October, 5), Tipo: PagoConFondo, Concepto: "Bomba", Referencia: "gasto:2", Importe: importe("-300"), CreadoEn: time.Date(2026, time.October, 5, 10, 0, 0, 0, time.UTC)},
		{Fecha: fecha.Nueva(2026, time.November, 1), Tipo: AporteCobrado, Concepto: "Fondo noviembre", Referencia: "TRF-3", Importe: importe("100"), CreadoEn: time.Date(2026, time.November, 1, 9, 0, 0, 0, time.UTC)},
	})

	if libro.SaldoInicial.String() != "1000" || libro.SaldoFinal.String() != "1000" {
		t.Fatalf("saldos: inicial=%s final=%s", libro.SaldoInicial, libro.SaldoFinal)
	}
	if len(libro.Movimientos) != 3 {
		t.Fatalf("movimientos: %d", len(libro.Movimientos))
	}
	for i, esperado := range []struct{ tipo, saldo string }{
		{PagoConFondo, "700"}, {AporteCobrado, "900"}, {AporteCobrado, "1000"},
	} {
		m := libro.Movimientos[i]
		if m.Tipo != esperado.tipo || m.Saldo.String() != esperado.saldo {
			t.Errorf("movimiento %d: tipo=%s saldo=%s; esperado tipo=%s saldo=%s", i, m.Tipo, m.Saldo, esperado.tipo, esperado.saldo)
		}
	}
}

func TestCalcularSinCorteEmpiezaEnCero(t *testing.T) {
	libro := Calcular(nil, importe("999"), []MovimientoBase{
		{Fecha: fecha.Nueva(2026, time.January, 1), Tipo: AporteCobrado, Importe: importe("25")},
	})
	if libro.SaldoInicial.String() != "0" || libro.SaldoFinal.String() != "25" {
		t.Errorf("sin corte: inicial=%s final=%s", libro.SaldoInicial, libro.SaldoFinal)
	}
}
