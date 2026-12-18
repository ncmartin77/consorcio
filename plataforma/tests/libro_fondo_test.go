package tests

import (
	"context"
	"net/http"
	"testing"
)

func TestLibroFondo(t *testing.T) {
	e := armarEscenario(t)
	A := "/api/v1/administraciones/" + e.admA.String()
	B := "/api/v1/administraciones/" + e.admB.String()
	ctx := context.Background()
	owner := conectar(t, "DATABASE_URL_OWNER")
	t.Cleanup(func() {
		for _, q := range []string{
			"DELETE FROM aplicaciones WHERE administracion_id = $1",
			"DELETE FROM pagos WHERE administracion_id = $1",
			"DELETE FROM partidas WHERE administracion_id = $1",
			"UPDATE liquidaciones SET calculo_id = NULL, estado = 'borrador', vencimiento = NULL, emitida_en = NULL WHERE administracion_id = $1",
			"DELETE FROM liquidacion_calculos WHERE administracion_id = $1",
			"DELETE FROM liquidaciones WHERE administracion_id = $1",
			"DELETE FROM gastos WHERE administracion_id = $1",
			"DELETE FROM tasas_mora WHERE administracion_id = $1",
			"DELETE FROM parametros_consorcio WHERE administracion_id = $1",
		} {
			if _, err := owner.Exec(ctx, q, e.admA); err != nil {
				t.Errorf("limpiar: %s: %v", q, err)
			}
		}
	})
	ok := func(que string, code, esperado int, m map[string]any) map[string]any {
		t.Helper()
		esperar(t, que, code, esperado, m)
		return m
	}
	igual := func(que string, obtenido any, esperado string) {
		t.Helper()
		if s, _ := obtenido.(string); s != esperado {
			t.Errorf("%s: obtenido %v, esperado %s", que, obtenido, esperado)
		}
	}

	code, cons := e.a.enviar(http.MethodPost, A+"/consorcios", map[string]any{"nombre": "Fondo 376"})
	cid := ok("consorcio", code, http.StatusCreated, cons)["id"].(string)
	C := A + "/consorcios/" + cid
	code, unidad := e.a.enviar(http.MethodPost, C+"/unidades", map[string]any{"codigo": "1"})
	uid := ok("unidad", code, http.StatusCreated, unidad)["id"].(string)
	code, grupo := e.a.enviar(http.MethodPost, C+"/grupos", map[string]any{"nombre": "GENERAL"})
	gid := ok("grupo", code, http.StatusCreated, grupo)["id"].(string)
	code, tabla := e.a.enviar(http.MethodPut, A+"/grupos/"+gid+"/coeficientes", map[string]any{
		"vigente_desde": "2026-01-01", "coeficientes": []map[string]any{{"unidad_id": uid, "porcentaje": "100"}}})
	ok("coeficientes", code, http.StatusOK, tabla)

	code, p := e.a.enviar(http.MethodPost, C+"/parametros", map[string]any{
		"vigente_desde": "2026-09-01", "dia_vencimiento": 10, "fondo_reserva_mensual": "100", "grupo_fondo_id": gid})
	ok("parámetros", code, http.StatusCreated, p)
	code, tasa := e.a.enviar(http.MethodPost, C+"/tasas-mora", map[string]any{
		"vigente_desde": "2026-09-01", "tasa_mensual": "0", "fundamento": "Reglamento"})
	ok("tasa", code, http.StatusCreated, tasa)
	code, anterior := e.a.enviar(http.MethodPost, C+"/gastos", map[string]any{"periodo": "2026-09-01", "grupo_id": gid,
		"concepto": "Gasto anterior al corte", "importe": "25", "financiacion": "fondo_reserva"})
	ok("gasto anterior al corte", code, http.StatusCreated, anterior)

	emitir := func(periodo, calculo string) {
		t.Helper()
		code, liq := e.a.enviar(http.MethodPost, C+"/liquidaciones", map[string]any{"periodo": periodo})
		lid := ok("crear liquidación "+periodo, code, http.StatusCreated, liq)["id"].(string)
		code, det := e.a.enviar(http.MethodPost, A+"/liquidaciones/"+lid+"/calcular", map[string]any{"fecha_calculo": calculo})
		ok("calcular "+periodo, code, http.StatusOK, det)
		code, det = e.a.enviar(http.MethodPost, A+"/liquidaciones/"+lid+"/aprobar", nil)
		ok("aprobar "+periodo, code, http.StatusOK, det)
		code, det = e.a.enviar(http.MethodPost, A+"/liquidaciones/"+lid+"/emitir", nil)
		ok("emitir "+periodo, code, http.StatusOK, det)
	}

	emitir("2026-10-01", "2026-10-01")
	code, pago := e.a.enviar(http.MethodPost, C+"/pagos", map[string]any{"unidad_id": uid, "fecha": "2026-10-05", "importe": "100", "referencia": "TRF-FONDO"})
	ok("aporte cobrado", code, http.StatusCreated, pago)
	code, credito := e.a.enviar(http.MethodPost, C+"/pagos", map[string]any{"unidad_id": uid, "fecha": "2026-10-06", "importe": "50", "referencia": "TRF-CREDITO"})
	ok("saldo a favor", code, http.StatusCreated, credito)

	code, gasto := e.a.enviar(http.MethodPost, C+"/gastos", map[string]any{"periodo": "2026-10-01", "grupo_id": gid,
		"concepto": "Bomba", "importe": "250", "financiacion": "fondo_reserva"})
	ok("gasto con fondo", code, http.StatusCreated, gasto)
	code, notaCredito := e.a.enviar(http.MethodPost, C+"/gastos", map[string]any{"periodo": "2026-10-01", "grupo_id": gid,
		"concepto": "Nota de crédito bomba", "importe": "-40", "financiacion": "fondo_reserva"})
	ok("nota de crédito con fondo", code, http.StatusCreated, notaCredito)
	code, anulado := e.a.enviar(http.MethodPost, C+"/gastos", map[string]any{"periodo": "2026-10-01", "grupo_id": gid,
		"concepto": "Gasto anulado", "importe": "20", "financiacion": "fondo_reserva"})
	agid := ok("gasto a anular", code, http.StatusCreated, anulado)["id"].(string)
	code, respuesta := e.a.enviar(http.MethodPost, A+"/gastos/"+agid+"/anular", map[string]any{"motivo": "duplicado"})
	ok("anular gasto", code, http.StatusOK, respuesta)

	emitir("2026-11-01", "2026-11-01") // aplica el saldo a favor a la nueva partida del fondo.
	code, cancelado := e.a.enviar(http.MethodPost, C+"/pagos", map[string]any{"unidad_id": uid, "fecha": "2026-11-05", "importe": "50", "referencia": "TRF-ANULAR"})
	pid := ok("aporte a anular", code, http.StatusCreated, cancelado)["pago"].(map[string]any)["id"].(string)
	code, respuesta = e.a.enviar(http.MethodPost, A+"/pagos/"+pid+"/anular", map[string]any{"motivo": "error"})
	ok("anular aporte", code, http.StatusOK, respuesta)
	emitir("2026-12-01", "2026-12-01")
	code, bonificacion := e.a.enviar(http.MethodPost, C+"/pagos", map[string]any{"unidad_id": uid, "fecha": "2026-12-05",
		"importe": "100", "medio": "bonificacion", "referencia": "BONIF-FONDO"})
	ok("bonificación aplicada al fondo", code, http.StatusCreated, bonificacion)

	if _, err := owner.Exec(ctx, `UPDATE consorcios SET fondo_saldo_inicial = 1000, fondo_saldo_inicial_fecha = '2026-10-01' WHERE id = $1`, cid); err != nil {
		t.Fatal(err)
	}
	code, libro := e.a.enviar(http.MethodGet, C+"/libro-fondo", nil)
	ok("libro", code, http.StatusOK, libro)
	igual("fecha de corte", libro["fecha_corte"], "2026-10-01")
	igual("saldo inicial", libro["saldo_inicial"], "1000")
	igual("saldo final", libro["saldo_final"], "940") // 1000 - 250 + 40 + 100 + 50.
	movs := libro["movimientos"].([]any)
	if len(movs) != 4 {
		t.Fatalf("movimientos: %v", movs)
	}
	for i, esperado := range []struct{ tipo, importe string }{{"pago_con_fondo", "-250"}, {"pago_con_fondo", "40"}, {"aporte_cobrado", "100"}, {"aporte_cobrado", "50"}} {
		m := movs[i].(map[string]any)
		igual("tipo", m["tipo"], esperado.tipo)
		igual("importe", m["importe"], esperado.importe)
		if m["referencia"] == "BONIF-FONDO" {
			t.Error("la bonificación no debe aparecer como aporte cobrado")
		}
	}
	t.Logf("H1 nota de crédito: importe=%s saldo_final=%s", movs[1].(map[string]any)["importe"], libro["saldo_final"])
	t.Logf("H4 bonificación aplicada a fondo: referencia=BONIF-FONDO, movimientos=%d, saldo_final=%s", len(movs), libro["saldo_final"])

	code, acotado := e.a.enviar(http.MethodGet, C+"/libro-fondo?desde=2026-10-05&hasta=2026-10-05", nil)
	ok("libro acotado", code, http.StatusOK, acotado)
	if ms := acotado["movimientos"].([]any); len(ms) != 1 {
		t.Errorf("movimientos acotados: %v", ms)
	}
	igual("saldo inicial al 05/10", acotado["saldo_inicial"], "790")
	igual("saldo final al 05/10", acotado["saldo_final"], "890")
	t.Logf("H2 desde 2026-10-05: saldo_inicial=%s saldo_final=%s movimientos=%d", acotado["saldo_inicial"], acotado["saldo_final"], len(acotado["movimientos"].([]any)))

	code, intermedio := e.a.enviar(http.MethodGet, C+"/libro-fondo?desde=2026-10-06&hasta=2026-11-30", nil)
	ok("libro desde intermedio", code, http.StatusOK, intermedio)
	igual("saldo inicial desde intermedio", intermedio["saldo_inicial"], "890")
	igual("saldo final desde intermedio", intermedio["saldo_final"], "940")
	if ms := intermedio["movimientos"].([]any); len(ms) != 1 || ms[0].(map[string]any)["importe"] != "50" {
		t.Errorf("movimientos desde intermedio: %v", ms)
	}
	t.Logf("H2 desde intermedio: saldo_inicial=%s saldo_final=%s movimientos=%d", intermedio["saldo_inicial"], intermedio["saldo_final"], len(intermedio["movimientos"].([]any)))

	code, sinMovimientos := e.a.enviar(http.MethodGet, C+"/libro-fondo?desde=2027-01-01", nil)
	ok("libro sin movimientos posterior", code, http.StatusOK, sinMovimientos)
	igual("saldo inicial sin movimientos", sinMovimientos["saldo_inicial"], "940")
	igual("saldo final sin movimientos", sinMovimientos["saldo_final"], "940")
	if ms := sinMovimientos["movimientos"].([]any); len(ms) != 0 {
		t.Errorf("movimientos posteriores: %v", ms)
	}
	t.Logf("H2 rango vacío posterior: saldo_inicial=%s saldo_final=%s movimientos=%d", sinMovimientos["saldo_inicial"], sinMovimientos["saldo_final"], len(sinMovimientos["movimientos"].([]any)))

	code, _ = e.b.enviar(http.MethodGet, B+"/consorcios/"+cid+"/libro-fondo", nil)
	esperar(t, "otra administración no ve el libro", code, http.StatusNotFound)
}
