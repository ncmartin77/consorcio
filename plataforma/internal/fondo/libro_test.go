package fondo

import (
	"testing"
	"time"

	"github.com/google/uuid"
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

func TestCalcularDesempataPorID(t *testing.T) {
	corte := fecha.Nueva(2026, time.October, 1)
	momento := time.Date(2026, time.October, 5, 10, 0, 0, 0, time.UTC)
	idPrimero := uuid.MustParse("00000000-0000-0000-0000-000000000001")
	idSegundo := uuid.MustParse("00000000-0000-0000-0000-000000000002")
	libro := Calcular(&corte, importe("100"), []MovimientoBase{
		{Fecha: fecha.Nueva(2026, time.October, 5), Tipo: AporteCobrado, Referencia: "segundo", Importe: importe("20"), CreadoEn: momento, ID: idSegundo},
		{Fecha: fecha.Nueva(2026, time.October, 5), Tipo: PagoConFondo, Referencia: "primero", Importe: importe("-30"), CreadoEn: momento, ID: idPrimero},
	})
	if libro.Movimientos[0].Referencia != "primero" || libro.Movimientos[0].Saldo.String() != "70" {
		t.Fatalf("primer movimiento: %+v", libro.Movimientos[0])
	}
	if libro.Movimientos[1].Referencia != "segundo" || libro.Movimientos[1].Saldo.String() != "90" {
		t.Fatalf("segundo movimiento: %+v", libro.Movimientos[1])
	}
	t.Logf("H3 empate fecha/creado_en: primero=%s saldo=%s; segundo=%s saldo=%s", libro.Movimientos[0].Referencia, libro.Movimientos[0].Saldo, libro.Movimientos[1].Referencia, libro.Movimientos[1].Saldo)
}
