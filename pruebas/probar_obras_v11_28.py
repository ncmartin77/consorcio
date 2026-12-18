"""
Prueba de obras / tareas / cotizaciones (v11.20–v11.28) contra la base de PRUEBA.

- v11.28: get_all_presupuestos_obra() (todas las cotizaciones de la obra, de nivel obra y por
  tarea, con tarea_descripcion, ORDER BY tarea_id NULLS FIRST, id), su uso en get_obra() y la
  sección "Cotizaciones y contratistas" de obras.html (columna Tarea, sin botón Agregar).
- v11.26–v11.27: monto contratado y estado de la obra calculados desde las tareas contratadas,
  igual en get_obra() y get_obras().
- Contratar / quitar / borrar cotizaciones por las rutas reales (cliente de pruebas de Flask).
- Aislamiento por consorcio_id: cotizaciones y tareas de otro consorcio no aparecen ni se tocan.

Arma DOS consorcios temporales ("A" y "B") y los borra al final (en cascada: obras, tareas,
cotizaciones, proveedores). No depende de los datos que tenga la base de prueba.

Los casos marcados [BUG] documentan comportamiento observado que se considera un defecto:
el control compara contra lo ESPERADO, así que fallan mientras el defecto exista.
"""
import os
import re
import shutil
import sys

from entorno_prueba import preparar, RAIZ

app, db, cliente = preparar()
ok_total, fallas = 0, []


def chk(caso, esperado, real):
    global ok_total
    if esperado == real:
        ok_total += 1
        print(f"  OK  {caso}: {real!r}")
    else:
        fallas.append(caso)
        print(f"  MAL {caso}: esperado {esperado!r}, real {real!r}")


def activar(c):
    """Activa el consorcio `c` en la capa de datos y en la sesión del cliente."""
    db.set_active_consorcio(c["data_dir_abs"], c["db_path_abs"])
    with cliente.session_transaction() as s:
        s["consorcio_id"] = c["id"]


def post(url, data=None):
    r = cliente.post(url, data=data or {})
    if r.status_code != 302:
        print(f"  !! POST {url} → {r.status_code}")
    return r


def obra_en_lista(oid):
    return next((o for o in db.get_obras() if o["id"] == oid), None)


def ultimo_pres(oid):
    return db._fetchone("SELECT MAX(id) AS id FROM presupuestos_obra WHERE obra_id=%s", (oid,))["id"]


def seccion_cotizaciones(html):
    """HTML de la tarjeta 'Cotizaciones y contratistas' (hasta la tarjeta siguiente)."""
    i = html.find("Cotizaciones y contratistas")
    if i < 0:
        return ""
    j = html.find('<div class="col-12">', i)
    return html[i:j if j > 0 else len(html)]


# Primer request: before_request corre los ensure_* (crea obras, tareas_obra, presupuestos_obra…)
cliente.get("/obras")
db.ensure_obras()

A = B = None
try:
    A = db.create_consorcio("Prueba obras v11.28 A", f"temporal: {os.path.basename(sys.argv[0])}")
    B = db.create_consorcio("Prueba obras v11.28 B", f"temporal: {os.path.basename(sys.argv[0])}")
    print(f"Consorcios temporales A={A['id']} B={B['id']}")

    # ── Alta y edición de obra con el formulario por defecto ("— Sin proveedor aún —") ─────
    print("[0] Obra sin proveedor (opción por defecto del formulario)")
    activar(B)
    r = cliente.post("/obras/nueva", data={"descripcion": "Sin proveedor", "proveedor_tipo": "",
                                           "fecha": "2026-12-01", "financiacion": "EXPENSAS"})
    chk("[BUG] Nueva obra sin proveedor: redirige (no 500)", 302, r.status_code)
    # Para seguir, las obras se crean con un proveedor de nombre libre.
    SIN_PROV = {"proveedor_tipo": "nombre_libre", "proveedor_nombre": "(prov. obra)"}

    # ── Consorcio B: obra con tarea y cotización (para el aislamiento) ───────────────────────
    post("/obras/nueva", {"descripcion": "Obra B", "fecha": "2026-12-01", **SIN_PROV})
    obra_b = db.get_obras()[0]["id"]
    r = cliente.post(f"/obras/{obra_b}/editar", data={"descripcion": "Obra B", "fecha": "2026-12-01",
                     "estado": "PRESUPUESTANDO", "proveedor_tipo": "", "financiacion": "EXPENSAS"})
    chk("[BUG] Editar obra eligiendo 'Sin proveedor': redirige (no 500)", 302, r.status_code)
    obra_b = db.get_obras()[0]["id"]
    post(f"/obras/{obra_b}/tareas/add", {"descripcion": "Tarea B"})
    tarea_b = db.get_tareas_obra(obra_b)[0]["id"]
    post(f"/obras/{obra_b}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Proveedor B", "importe": "999", "tarea_id": str(tarea_b)})
    pres_b = ultimo_pres(obra_b)

    # ── Consorcio A: obra con 2 tareas, cotizaciones por tarea y una de nivel obra ──────────
    activar(A)
    print("[1] Armado y orden de get_obra (A)")
    post("/obras/nueva", {"descripcion": "Impermeabilización terraza", "fecha": "2026-12-01", **SIN_PROV})
    obra = db.get_obras()[0]["id"]
    post(f"/obras/{obra}/tareas/add", {"descripcion": "Membrana"})
    post(f"/obras/{obra}/tareas/add", {"descripcion": "Pintura"})
    t1, t2 = [t["id"] for t in db.get_tareas_obra(obra)]
    prov_alfa = db.save_proveedor({"nombre": "Alfa SRL"})
    # Orden de carga a propósito distinto del esperado: primero una de T2, después la de obra.
    post(f"/obras/{obra}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Gamma", "importe": "50000", "tarea_id": str(t2), "tipo_costo": "AMBOS"})
    p3 = ultimo_pres(obra)
    post(f"/obras/{obra}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Nivel obra", "importe": "300000"})
    p0 = ultimo_pres(obra)
    post(f"/obras/{obra}/presupuestos/add", {"proveedor_tipo": "existente",
         "proveedor_id": str(prov_alfa), "importe": "100000", "tarea_id": str(t1),
         "tipo_costo": "MANO_DE_OBRA", "notas": "incluye garantía"})
    p1 = ultimo_pres(obra)
    post(f"/obras/{obra}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Beta", "importe": "120000", "tarea_id": str(t1)})
    p2 = ultimo_pres(obra)

    o = db.get_obra(obra)
    chk("get_obra: 4 cotizaciones (obra + T1 + T2)", 4, len(o["presupuestos"]))
    chk("Orden: NULLS FIRST, luego tarea_id, luego id", [p0, p1, p2, p3], [p["id"] for p in o["presupuestos"]])
    chk("tarea_descripcion de cada una", ["", "Membrana", "Membrana", "Pintura"],
        [p["tarea_descripcion"] for p in o["presupuestos"]])
    chk("tarea_id de cada una", [None, t1, t1, t2], [p["tarea_id"] for p in o["presupuestos"]])
    chk("Proveedor registrado: nombre desde proveedores", "Alfa SRL",
        next(p for p in o["presupuestos"] if p["id"] == p1)["proveedor_nombre"])
    chk("Campos importe/tipo/notas", (100000.0, "MANO_DE_OBRA", "incluye garantía"),
        next((p["importe"], p["tipo_costo"], p["notas"]) for p in o["presupuestos"] if p["id"] == p1))
    chk("Cotizaciones por tarea (modal): T1 / T2", ([p1, p2], [p3]),
        ([c["id"] for c in o["tareas"][0]["cotizaciones"]], [c["id"] for c in o["tareas"][1]["cotizaciones"]]))
    chk("n_cotizaciones T1 / T2", (2, 1), (o["tareas"][0]["n_cotizaciones"], o["tareas"][1]["n_cotizaciones"]))
    chk("Sin contratar: monto None, PRESUPUESTANDO (get_obra)", (None, "PRESUPUESTANDO"),
        (o["importe_total"], o["estado"]))
    ol = obra_en_lista(obra)
    chk("Sin contratar: igual en get_obras", (None, "PRESUPUESTANDO"), (ol["importe_total"], ol["estado"]))
    chk("get_obras: 'presupuestos' solo de nivel obra (get_presupuestos_obra)", [p0],
        [p["id"] for p in ol["presupuestos"]])

    # ── Página de la obra ────────────────────────────────────────────────────────────────────
    print("[2] Página de la obra")
    r = cliente.get(f"/obras/{obra}")
    html = r.get_data(as_text=True)
    sec = seccion_cotizaciones(html)
    chk("GET /obras/<id> responde 200", 200, r.status_code)
    chk("Sección 'Cotizaciones y contratistas' presente", True, bool(sec))
    chk("Encabezado con columna Tarea", True, "<th>Tarea</th>" in sec)
    chk("Columnas en orden Tarea/Proveedor/Tipo/Importe/Estado", True,
        bool(re.search(r"<th>Tarea</th>\s*<th>Proveedor</th>\s*<th>Tipo</th>", sec)))
    chk("Sección sin botón 'Agregar'", False, "Agregar" in sec)
    chk("Sección sin disparador del modal de cotización de obra", False, "modalPresupuesto" in sec)
    chk("Ningún botón de la página abre #modalPresupuesto", False,
        'data-bs-target="#modalPresupuesto"' in html)
    filas = re.findall(r"<tr class=\"[^\"]*\">\s*<td class=\"text-muted\">\s*(.*?)\s*</td>", sec, re.S)
    chk("Columna Tarea por fila (— para nivel obra)", ["—", "Membrana", "Membrana", "Pintura"], filas)
    chk("4 botones Contratar", 4, sec.count('title="Contratar"'))
    r = cliente.get("/obras")
    chk("GET /obras responde 200", 200, r.status_code)

    # ── Contratar / quitar: monto y estado desde las tareas ─────────────────────────────────
    print("[3] Contratar y quitar")
    post(f"/obras/{obra}/presupuestos/{p1}/adjudicar")
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    chk("Contratar P1: tarea T1 con Alfa SRL y 100.000", ("Alfa SRL", 100000.0),
        (o["tareas"][0]["proveedor_nombre"], o["tareas"][0]["importe"]))
    chk("Contratar P1: get_obra monto 100.000, ADJUDICADA", (100000.0, "ADJUDICADA"), (o["importe_total"], o["estado"]))
    chk("Contratar P1: get_obras igual", (100000.0, "ADJUDICADA"), (ol["importe_total"], ol["estado"]))
    chk("Contratar P1: marcado seleccionado", True, next(p for p in o["presupuestos"] if p["id"] == p1)["seleccionado"])
    html = cliente.get(f"/obras/{obra}").get_data(as_text=True)
    chk("Página: 'Monto adjudicado: $ 100000,00'", True, "Monto adjudicado: $ 100000,00" in html)
    chk("Página: badge de estado 'Contratada'", True,
        bool(re.search(r'badge bg-info fs-6">\s*Contratada\s*</span>', html)))
    chk("Página: borrar deshabilitado para la contratada", True,
        "Quitá primero la contratación" in seccion_cotizaciones(html))

    post(f"/obras/{obra}/presupuestos/{p3}/adjudicar")
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    chk("Contratar P3 (T2): monto 150.000 en get_obra / get_obras", (150000.0, 150000.0),
        (o["importe_total"], ol["importe_total"]))
    chk("Columna obras.importe_total en la base", 150000.0,
        float(db._fetchone("SELECT importe_total FROM obras WHERE id=%s", (obra,))["importe_total"]))

    post(f"/obras/{obra}/presupuestos/{p3}/adjudicar")   # quitar P3
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    chk("Quitar P3: monto 100.000 en get_obra / get_obras", (100000.0, 100000.0),
        (o["importe_total"], ol["importe_total"]))
    chk("Quitar P3: tarea T2 sin proveedor ni importe", ("", None),
        (o["tareas"][1]["proveedor_nombre"], o["tareas"][1]["importe"]))

    post(f"/obras/{obra}/presupuestos/{p1}/adjudicar")   # quitar P1 → nada contratado
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    chk("Quitar todo: monto None (get_obra / get_obras)", (None, None), (o["importe_total"], ol["importe_total"]))
    chk("Quitar todo: se muestra PRESUPUESTANDO (get_obra / get_obras)", ("PRESUPUESTANDO", "PRESUPUESTANDO"),
        (o["estado"], ol["estado"]))
    estado_bd = db._fetchone("SELECT estado FROM obras WHERE id=%s", (obra,))["estado"]
    print(f"  (info) obras.estado en la base tras quitar todo: {estado_bd} "
          f"(get_obra/get_obras lo muestran PRESUPUESTANDO)")
    chk("Quitar todo: obras.importe_total en la base queda NULL", None,
        db._fetchone("SELECT importe_total FROM obras WHERE id=%s", (obra,))["importe_total"])

    # Estado manual EN_EJECUCION: no se pisa al recalcular
    db._exec("UPDATE obras SET estado='EN_EJECUCION' WHERE id=%s", (obra,))
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    chk("EN_EJECUCION sin tareas contratadas: se respeta (get_obra / get_obras)",
        ("EN_EJECUCION", "EN_EJECUCION"), (o["estado"], ol["estado"]))
    db._exec("UPDATE obras SET estado='PRESUPUESTANDO' WHERE id=%s", (obra,))

    # Dos cotizaciones contratadas en la MISMA tarea
    print("[4] Dos cotizaciones de la misma tarea")
    post(f"/obras/{obra}/presupuestos/{p1}/adjudicar")   # Alfa 100.000
    post(f"/obras/{obra}/presupuestos/{p2}/adjudicar")   # Beta 120.000, misma tarea T1
    o = db.get_obra(obra)
    sel = [p["id"] for p in o["presupuestos"] if p["seleccionado"]]
    chk("[BUG] Contratar P2 en T1 desmarca P1 (una contratada por tarea)", [p2], sel)
    chk("Tarea T1 queda con el último contratado (Beta 120.000)", ("Beta", 120000.0),
        (o["tareas"][0]["proveedor_nombre"], o["tareas"][0]["importe"]))
    post(f"/obras/{obra}/presupuestos/{p1}/adjudicar")   # quitar P1 (P2 sigue "Contratado")
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    p2_sel = next(p for p in o["presupuestos"] if p["id"] == p2)["seleccionado"]
    chk("[BUG] Quitar P1 con P2 contratado: T1 sigue con Beta 120.000",
        ("Beta", 120000.0), (o["tareas"][0]["proveedor_nombre"], o["tareas"][0]["importe"]))
    print(f"  (info) P2 seleccionado={p2_sel}; monto get_obra={o['importe_total']} get_obras={ol['importe_total']}")
    # dejar todo sin contratar
    for p in db.get_obra(obra)["presupuestos"]:
        if p["seleccionado"]:
            post(f"/obras/{obra}/presupuestos/{p['id']}/adjudicar")

    # Cotización de nivel obra contratada (dato heredado: ya no hay botón para cargarlas)
    print("[5] Cotización de nivel obra contratada")
    post(f"/obras/{obra}/presupuestos/{p0}/adjudicar")
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    estado_bd = db._fetchone("SELECT estado FROM obras WHERE id=%s", (obra,))["estado"]
    chk("P0 queda marcada Contratado", True, next(p for p in o["presupuestos"] if p["id"] == p0)["seleccionado"])
    chk("obras.estado en la base pasa a ADJUDICADA", "ADJUDICADA", estado_bd)
    chk("get_obra y get_obras coinciden (monto, estado)", (o["importe_total"], o["estado"]),
        (ol["importe_total"], ol["estado"]))
    print(f"  (info) nivel obra contratada 300.000 → get_obra muestra monto={o['importe_total']} "
          f"estado={o['estado']} (no cuenta: el monto sale solo de tareas)")
    post(f"/obras/{obra}/presupuestos/{p0}/adjudicar")   # quitar

    # ── Borrar cotizaciones ─────────────────────────────────────────────────────────────────
    print("[6] Borrar cotizaciones")
    post(f"/obras/{obra}/presupuestos/{p2}/eliminar")
    o = db.get_obra(obra)
    chk("Borrar P2 (no contratada): desaparece", [p0, p1, p3], [p["id"] for p in o["presupuestos"]])
    chk("Borrar P2: n_cotizaciones T1 = 1", 1, o["tareas"][0]["n_cotizaciones"])
    post(f"/obras/{obra}/presupuestos/{p0}/eliminar")
    chk("Borrar P0 (nivel obra)", [p1, p3], [p["id"] for p in db.get_obra(obra)["presupuestos"]])

    post(f"/obras/{obra}/presupuestos/{p1}/adjudicar")   # contratar P1 y borrarla por la ruta
    post(f"/obras/{obra}/presupuestos/{p1}/eliminar")
    o, ol = db.get_obra(obra), obra_en_lista(obra)
    quedo = db._fetchone("SELECT COUNT(*) AS n FROM presupuestos_obra WHERE id=%s", (p1,))["n"]
    chk("[BUG] Borrar una contratada por la ruta: se rechaza (la UI deshabilita el botón)", 1, quedo)
    if not quedo:
        chk("[BUG] Borrada la contratada: T1 y la obra no quedan con 100.000", (None, None),
            (o["tareas"][0]["importe"], o["importe_total"]))
    print(f"  (info) tras borrar P1 contratada: T1={o['tareas'][0]['proveedor_nombre']!r} "
          f"{o['tareas'][0]['importe']}, monto get_obra={o['importe_total']} get_obras={ol['importe_total']}")

    # Borrar la tarea: sus cotizaciones pasan a nivel obra (FK ON DELETE SET NULL)
    post(f"/obras/{obra}/tareas/{t2}/delete")
    o = db.get_obra(obra)
    chk("Borrar tarea T2: P3 queda como nivel obra (tarea_id NULL, '—')", [(p3, None, "")],
        [(p["id"], p["tarea_id"], p["tarea_descripcion"]) for p in o["presupuestos"] if p["id"] == p3])

    # ── Aislamiento por consorcio ───────────────────────────────────────────────────────────
    print("[7] Aislamiento por consorcio")
    chk("A: get_obra(obra de B) → None", None, db.get_obra(obra_b))
    chk("A: get_all_presupuestos_obra(obra de B) → []", [], db.get_all_presupuestos_obra(obra_b))
    chk("A: get_obras no incluye la obra de B", False, any(x["id"] == obra_b for x in db.get_obras()))
    r = cliente.get(f"/obras/{obra_b}")
    chk("A: GET /obras/<obra de B> redirige (no la muestra)", 302, r.status_code)
    # Fila "cruzada" en la base: consorcio B pero obra_id de A → no aparece en A
    db._exec("""INSERT INTO presupuestos_obra (consorcio_id, obra_id, proveedor_nombre, importe)
                VALUES (%s,%s,'Intruso B',1)""", (B["id"], obra))
    chk("Fila con consorcio_id de B y obra de A: no aparece en A", False,
        any(p["proveedor_nombre"] == "Intruso B" for p in db.get_obra(obra)["presupuestos"]))
    # Cotización de A que apunta a una tarea de B (tarea_id desde el form)
    post(f"/obras/{obra}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Apunta a tarea B", "importe": "7", "tarea_id": str(tarea_b)})
    px = ultimo_pres(obra)
    o = db.get_obra(obra)
    chk("Cotización con tarea de B: no muestra la descripción de B", "",
        next(p for p in o["presupuestos"] if p["id"] == px)["tarea_descripcion"])
    post(f"/obras/{obra}/presupuestos/{px}/adjudicar")
    chk("Contratarla no toca la tarea de B", (None, None),
        tuple(db._fetchone("SELECT proveedor_nombre, importe FROM tareas_obra WHERE id=%s", (tarea_b,)).values()))
    # Rutas de A sobre la cotización de B
    post(f"/obras/{obra_b}/presupuestos/{pres_b}/adjudicar")
    post(f"/obras/{obra_b}/presupuestos/{pres_b}/eliminar")
    fila_b = db._fetchone("SELECT seleccionado FROM presupuestos_obra WHERE id=%s", (pres_b,))
    chk("A no puede contratar ni borrar la cotización de B", False, fila_b["seleccionado"] if fila_b else "borrada")
    n_antes = db._fetchone("SELECT COUNT(*) AS n FROM presupuestos_obra WHERE obra_id=%s", (obra_b,))["n"]
    post(f"/obras/{obra_b}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Cargada desde A", "importe": "1"})
    n_despues = db._fetchone("SELECT COUNT(*) AS n FROM presupuestos_obra WHERE obra_id=%s", (obra_b,))["n"]
    chk("[BUG] A no puede cargar una cotización en la obra de B (ruta sin control de dueño)",
        n_antes, n_despues)
    activar(B)
    ob = db.get_obra(obra_b)
    chk("B ve solo su cotización (ni 'Cargada desde A' ni la de A)", [pres_b], [p["id"] for p in ob["presupuestos"]])
    chk("B: tarea_descripcion 'Tarea B'", "Tarea B", ob["presupuestos"][0]["tarea_descripcion"])
    r = cliente.get(f"/obras/{obra_b}")
    chk("B: página 200 sin 'Intruso B' ni 'Cargada desde A'", (200, False, False),
        (r.status_code, "Intruso B" in r.get_data(as_text=True), "Cargada desde A" in r.get_data(as_text=True)))

    # ── [8] Borrar tarea contratada recalcula el total guardado; [9] anticipo inválido ─────────
    activar(A)

    def obra_con_total(desc, importe):
        post("/obras/nueva", {"descripcion": desc, "fecha": "2026-12-01", **SIN_PROV})
        oid = next(x["id"] for x in db.get_obras() if x["descripcion"] == desc)
        post(f"/obras/{oid}/tareas/add", {"descripcion": f"T {desc}"})
        tid = db.get_tareas_obra(oid)[0]["id"]
        post(f"/obras/{oid}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
             "proveedor_nombre": "Prov " + desc, "importe": str(importe), "tarea_id": str(tid)})
        post(f"/obras/{oid}/presupuestos/{ultimo_pres(oid)}/adjudicar")
        return oid, tid

    def total_base(oid):
        return db._fetchone("SELECT importe_total FROM obras WHERE id=%s", (oid,))["importe_total"]

    print("[8] Borrar tarea contratada recalcula obras.importe_total")
    ob8, tx = obra_con_total("Obra recalculo", 100000)
    post(f"/obras/{ob8}/tareas/add", {"descripcion": "Y"})
    ty = db.get_tareas_obra(ob8)[1]["id"]
    post(f"/obras/{ob8}/presupuestos/add", {"proveedor_tipo": "nombre_libre",
         "proveedor_nombre": "Prov Y", "importe": "50000", "tarea_id": str(ty)})
    post(f"/obras/{ob8}/presupuestos/{ultimo_pres(ob8)}/adjudicar")
    chk("Contratadas X e Y: importe_total 150.000 en la base", 150000.0, float(total_base(ob8)))
    post(f"/obras/{ob8}/tareas/{ty}/delete")
    chk("Borrar tarea Y contratada: importe_total baja a 100.000 en la base", 100000.0, float(total_base(ob8)))
    chk("Borrar tarea Y: get_obra coincide", 100000.0, db.get_obra(ob8)["importe_total"])
    post(f"/obras/{ob8}/tareas/{tx}/delete")
    chk("Borrar la última tarea contratada: importe_total queda NULL", None, total_base(ob8))

    print("[9] Anticipo inválido no borra el plan vigente")
    ob9, _ = obra_con_total("Obra anticipo", 100000)
    db.crear_plan_cuotas_obra(ob9, 20000, 4)
    contar = lambda: db._fetchone("SELECT COUNT(*) AS n FROM cuotas_obra WHERE obra_id=%s AND consorcio_id=%s",
                                  (ob9, A["id"]))["n"]
    n_antes = contar()
    err = None
    try:
        db.crear_plan_cuotas_obra(ob9, 150000, 4)
    except ValueError as e:
        err = str(e)
    chk("Anticipo mayor al total: se rechaza con ValueError", True,
        err is not None and "no puede ser mayor" in err)
    chk("Anticipo inválido: el plan anterior se conserva intacto", n_antes, contar())

finally:
    for c in (A, B):
        if c:
            try:
                db.delete_consorcio(c["id"])
                shutil.rmtree(c["data_dir_abs"], ignore_errors=True)
                print(f"Consorcio temporal {c['id']} borrado.")
            except Exception as ex:
                print(f"⚠️ No se pudo borrar el consorcio temporal {c['id']}: {ex}")

print(f"\nResultado: {ok_total}/{ok_total + len(fallas)} OK")
if fallas:
    print("Fallaron:\n  - " + "\n  - ".join(fallas))
sys.exit(0 if not fallas else 1)
