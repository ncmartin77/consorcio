// Package consorcios: alta y consulta de consorcios de una administración.
package consorcios

import (
	"context"
	"encoding/json"
	"log/slog"
	"net/http"
	"strings"

	"github.com/go-chi/chi/v5"
	"github.com/jackc/pgx/v5"
	"github.com/jackc/pgx/v5/pgxpool"

	"github.com/ncmartin77/consorcio/plataforma/internal/fondo"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/api"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/database"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/dbq"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/fecha"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/httpx"
	"github.com/ncmartin77/consorcio/plataforma/internal/platform/tenant"
)

type Servicio struct{ pool *pgxpool.Pool }

func NuevoServicio(pool *pgxpool.Pool) *Servicio { return &Servicio{pool: pool} }

type Alta struct {
	Nombre    string  `json:"nombre"`
	Direccion *string `json:"direccion"`
	Cuit      *string `json:"cuit"`
}

func (s *Servicio) Listar(ctx context.Context, t tenant.Contexto) (lista []dbq.ListarConsorciosRow, err error) {
	err = database.EnTenant(ctx, s.pool, t.AdministracionID, func(tx pgx.Tx) error {
		lista, err = dbq.New(tx).ListarConsorcios(ctx)
		return err
	})
	return lista, err
}

func (s *Servicio) Crear(ctx context.Context, t tenant.Contexto, a Alta) (c dbq.CrearConsorcioRow, err error) {
	err = database.EnTenant(ctx, s.pool, t.AdministracionID, func(tx pgx.Tx) error {
		c, err = dbq.New(tx).CrearConsorcio(ctx, dbq.CrearConsorcioParams{
			Nombre: a.Nombre, Direccion: a.Direccion, Cuit: a.Cuit,
		})
		return err
	})
	return c, err
}

// Rutas cuelga de /api/v1/administraciones/{administracionID}.
func (s *Servicio) Rutas(r chi.Router) {
	r.Get("/consorcios", func(w http.ResponseWriter, r *http.Request) {
		lista, err := s.Listar(r.Context(), tenant.Desde(r.Context()))
		if err != nil {
			slog.Error("listar consorcios", "error", err)
			httpx.Error(w, http.StatusInternalServerError, "error interno")
			return
		}
		if lista == nil {
			lista = []dbq.ListarConsorciosRow{}
		}
		httpx.JSON(w, http.StatusOK, lista)
	})
	r.Post("/consorcios", func(w http.ResponseWriter, r *http.Request) {
		t := tenant.Desde(r.Context())
		if t.Rol == "consulta" {
			httpx.Error(w, http.StatusForbidden, "sin permiso")
			return
		}
		var a Alta
		if err := json.NewDecoder(r.Body).Decode(&a); err != nil || strings.TrimSpace(a.Nombre) == "" {
			httpx.Error(w, http.StatusBadRequest, "falta el nombre")
			return
		}
		c, err := s.Crear(r.Context(), t, a)
		if err != nil {
			slog.Error("crear consorcio", "error", err)
			httpx.Error(w, http.StatusInternalServerError, "error interno")
			return
		}
		httpx.JSON(w, http.StatusCreated, c)
	})
	r.Get("/consorcios/{consorcioID}/libro-fondo", func(w http.ResponseWriter, r *http.Request) {
		cid, ok := api.ID(w, r, "consorcioID", "consorcio")
		if !ok {
			return
		}
		desde, hasta, ok := rango(w, r)
		if !ok {
			return
		}
		api.Leer(w, r, s.pool, "libro del fondo", func(tx api.Tx) (fondo.Libro, error) {
			if _, err := tx.Q.ObtenerConsorcio(r.Context(), cid); err != nil {
				return fondo.Libro{}, err
			}
			inicial, err := tx.Q.SaldoInicialFondo(r.Context(), cid)
			if err != nil {
				return fondo.Libro{}, err
			}
			filas, err := tx.Q.MovimientosFondo(r.Context(), cid)
			if err != nil {
				return fondo.Libro{}, err
			}
			movimientos := make([]fondo.MovimientoBase, 0, len(filas))
			for _, m := range filas {
				if inicial.FondoSaldoInicialFecha != nil && m.Fecha.Antes(*inicial.FondoSaldoInicialFecha) {
					continue
				}
				movimientos = append(movimientos, fondo.MovimientoBase{Fecha: m.Fecha, Tipo: m.Tipo,
					Concepto: m.Concepto, Referencia: m.Referencia, Importe: m.Importe, CreadoEn: m.CreadoEn, ID: m.ID})
			}
			libro := fondo.Calcular(inicial.FondoSaldoInicialFecha, inicial.FondoSaldoInicial, movimientos)
			// El saldo inicial de un rango es el acumulado hasta el día anterior a
			// "desde". Así, los movimientos devueltos siempre explican la diferencia
			// entre saldo inicial y saldo final, incluso si el rango queda vacío.
			if desde != nil {
				for _, m := range libro.Movimientos {
					if !m.Fecha.Antes(*desde) {
						break
					}
					libro.SaldoInicial = m.Saldo
				}
			}
			filtrados := libro.Movimientos[:0]
			for _, m := range libro.Movimientos {
				if (desde == nil || !m.Fecha.Antes(*desde)) && (hasta == nil || !hasta.Antes(m.Fecha)) {
					filtrados = append(filtrados, m)
				}
			}
			libro.Movimientos = filtrados
			if len(filtrados) == 0 {
				libro.SaldoFinal = libro.SaldoInicial
			} else {
				libro.SaldoFinal = filtrados[len(filtrados)-1].Saldo
			}
			return libro, nil
		})
	})
}

func rango(w http.ResponseWriter, r *http.Request) (desde, hasta *fecha.Fecha, ok bool) {
	parse := func(nombre string) (*fecha.Fecha, bool) {
		valor := r.URL.Query().Get(nombre)
		if valor == "" {
			return nil, true
		}
		f, err := fecha.Parse(valor)
		if err != nil {
			httpx.Error(w, http.StatusBadRequest, nombre+" debe ser AAAA-MM-DD")
			return nil, false
		}
		return &f, true
	}
	desde, ok = parse("desde")
	if !ok {
		return nil, nil, false
	}
	hasta, ok = parse("hasta")
	if !ok {
		return nil, nil, false
	}
	if desde != nil && hasta != nil && hasta.Antes(*desde) {
		httpx.Error(w, http.StatusBadRequest, "hasta no puede ser anterior a desde")
		return nil, nil, false
	}
	return desde, hasta, true
}
