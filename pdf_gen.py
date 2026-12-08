"""
Generación de PDFs de liquidación con ReportLab.
Formato basado en ejemplo.pdf: una página por unidad.
"""
import io
from datetime import date
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable, PageBreak, KeepTogether, Image as RLImage
)
from reportlab.lib.enums import TA_CENTER, TA_RIGHT, TA_LEFT
import qrcode


def _fmt(val):
    """Formatea número como moneda argentina."""
    try:
        return f"$ {float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    except (ValueError, TypeError):
        return "$ 0,00"


def _make_logo_image(logo_bytes: bytes, max_height_cm: float = 1.8) -> RLImage | None:
    if not logo_bytes:
        return None
    try:
        img = RLImage(io.BytesIO(logo_bytes))
        max_h = max_height_cm * cm
        scale = max_h / img.imageHeight
        img.drawHeight = max_h
        img.drawWidth = img.imageWidth * scale
        return img
    except Exception:
        return None


def _mes_nombre(periodo: str):
    meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio",
             "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
    try:
        m = int(periodo[5:7])
        y = periodo[:4]
        return f"{meses[m-1]}/{y[-2:]}"
    except Exception:
        return periodo


def _mes_nombre_largo(periodo: str):
    """Returns 'MARZO 2026' format."""
    meses = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO",
             "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]
    try:
        m = int(periodo[5:7])
        y = periodo[:4]
        return f"{meses[m-1]} {y}"
    except Exception:
        return periodo


def _mes_abrev(periodo: str):
    """Returns 'MAR/26' format."""
    meses = ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN",
             "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]
    try:
        m = int(periodo[5:7])
        y = periodo[:4]
        return f"{meses[m-1]}/{y[-2:]}"
    except Exception:
        return periodo


def _fecha_generacion(config: dict) -> str:
    """'DD/MM/YYYY a las HH:MM' usando la fecha del sistema (config fecha_simulada) si está fijada."""
    from datetime import datetime
    ahora = datetime.now()
    fs = (config or {}).get("fecha_simulada", "") or ""
    try:
        dia = datetime.strptime(fs.strip(), "%Y-%m-%d").date() if fs.strip() else ahora.date()
    except ValueError:
        dia = ahora.date()
    return f"{dia.strftime('%d/%m/%Y')} a las {ahora.strftime('%H:%M')}"


def generar_pdf_liquidacion(liquidacion_rows: list, gastos: list, config: dict, periodo: str,
                            logo_bytes: bytes = None) -> bytes:
    """
    Genera un PDF con una página por unidad funcional.
    Retorna bytes del PDF.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=1.5 * cm,
        leftMargin=1.5 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
    )

    styles = getSampleStyleSheet()
    style_title = ParagraphStyle("title", fontSize=13, fontName="Helvetica-Bold",
                                 alignment=TA_CENTER, spaceAfter=4)
    style_subtitle = ParagraphStyle("subtitle", fontSize=10, fontName="Helvetica-Bold",
                                    alignment=TA_CENTER, spaceAfter=2)
    style_normal = ParagraphStyle("normal", fontSize=9, fontName="Helvetica",
                                  alignment=TA_LEFT, spaceAfter=2)
    style_small = ParagraphStyle("small", fontSize=8, fontName="Helvetica",
                                 alignment=TA_LEFT, spaceAfter=1)
    style_center = ParagraphStyle("center", fontSize=9, fontName="Helvetica",
                                  alignment=TA_CENTER)
    style_right = ParagraphStyle("right", fontSize=9, fontName="Helvetica",
                                 alignment=TA_RIGHT)

    edificio = config.get("edificio_nombre", "EDIFICIO")
    direccion = config.get("edificio_direccion", "")
    alias = config.get("alias_cbu", "")
    titular = config.get("titular_cuenta", "")
    admin = config.get("administrador", "")
    telefono = config.get("telefono", "")
    email = config.get("email", "")
    whatsapp = config.get("whatsapp", "")
    dia_venc = config.get("dia_vencimiento", "15")
    total_gastos = sum(g["importe"] for g in gastos)
    mes_nombre = _mes_nombre(periodo)
    año = periodo[:4]
    mes_num = int(periodo[5:7])
    # Fecha de vencimiento: dia_vencimiento del mes siguiente
    next_mes = mes_num + 1 if mes_num < 12 else 1
    next_año = int(año) if mes_num < 12 else int(año) + 1
    fecha_venc = f"{dia_venc}/{next_mes:02d}/{next_año}"

    story = []

    for idx, row in enumerate(liquidacion_rows):
        ocupante = row.get("inquilino") or row.get("propietario") or ""
        unidad_num = row["unidad"]
        descripcion = row.get("descripcion", "")

        # ---- CABECERA ----
        logo_img = _make_logo_image(logo_bytes)
        if logo_img:
            logo_row = Table([[logo_img, Paragraph(edificio.upper(), style_title), ""]],
                             colWidths=[3*cm, 12*cm, 3*cm])
            logo_row.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                                          ("ALIGN", (0,0), (0,-1), "LEFT"),
                                          ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
            story.append(logo_row)
        else:
            story.append(Paragraph(edificio.upper(), style_title))
        if direccion:
            story.append(Paragraph(direccion, style_subtitle))
        story.append(Spacer(1, 0.2 * cm))

        # Período y totales
        header_data = [
            ["PERÍODO", "TOTAL GASTOS EDIFICIO", "VENCIMIENTO"],
            [mes_nombre.upper(), _fmt(total_gastos), fecha_venc],
        ]
        header_table = Table(header_data, colWidths=[5 * cm, 8 * cm, 5 * cm])
        header_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, 1), 10),
            ("ROWBACKGROUNDS", (0, 1), (-1, 1), [colors.HexColor("#e8f0fe")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(header_table)
        story.append(Spacer(1, 0.3 * cm))

        # ---- DATOS DE LA UNIDAD ----
        unit_data = [
            ["DEPTO.", "UNIDAD", "PROPIETARIO / INQUILINO", "% U.F."],
            [descripcion, str(unidad_num), ocupante.upper(), f"{row['pct_aplicado']:.2f}%"],
        ]
        unit_table = Table(unit_data, colWidths=[3 * cm, 3 * cm, 9 * cm, 3 * cm])
        unit_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e6da4")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, 1), 10),
            ("ROWBACKGROUNDS", (0, 1), (-1, 1), [colors.HexColor("#dce8f8")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(unit_table)
        story.append(Spacer(1, 0.3 * cm))

        # ---- TABLA DE IMPORTES ----
        importe_data = [
            ["EXPENSAS", "DEUDA ANTERIOR", "INTERÉS MORA", "TOTAL A PAGAR"],
            [
                _fmt(row["expensas"]),
                _fmt(row["deuda_anterior"]) if row["deuda_anterior"] else "-",
                _fmt(row["interes"]) if row["interes"] else "-",
                _fmt(row["total_a_pagar"]),
            ],
        ]
        importe_table = Table(importe_data, colWidths=[4.5 * cm, 4.5 * cm, 4.5 * cm, 4.5 * cm])
        importe_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, 0), 9),
            ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, 1), 11),
            ("TEXTCOLOR", (3, 1), (3, 1), colors.HexColor("#c00000")),
            ("ROWBACKGROUNDS", (0, 1), (-1, 1), [colors.HexColor("#fff3cd")]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(importe_table)
        story.append(Spacer(1, 0.4 * cm))

        # ---- DETALLE DE GASTOS ----
        story.append(Paragraph("DETALLE DE GASTOS DEL MES", ParagraphStyle(
            "det", fontSize=9, fontName="Helvetica-Bold",
            alignment=TA_CENTER, spaceAfter=3,
            textColor=colors.HexColor("#1a3a5c"))))

        gasto_data = [["Concepto", "Importe", "Tipo"]]
        for g in gastos:
            gasto_data.append([g["concepto"], _fmt(g["importe"]), g.get("tipo", "")])
        gasto_data.append(["TOTAL", _fmt(total_gastos), ""])

        col_widths = [11 * cm, 4 * cm, 3 * cm]
        gasto_table = Table(gasto_data, colWidths=col_widths)
        gasto_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2e6da4")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (1, 0), (1, -1), "RIGHT"),
            ("ALIGN", (2, 0), (2, -1), "CENTER"),
            ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
            ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e8f0fe")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#f5f5f5")]),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.grey),
            ("TOPPADDING", (0, 0), (-1, -1), 3),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ("LEFTPADDING", (0, 0), (0, -1), 5),
        ]))
        story.append(gasto_table)
        story.append(Spacer(1, 0.4 * cm))

        # ---- DATOS DE PAGO ----
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#1a3a5c")))
        story.append(Spacer(1, 0.2 * cm))

        pago_lines = [f"<b>VENCIMIENTO:</b> {fecha_venc}"]
        if alias:
            pago_lines.append(f"<b>Alias CBU:</b> {alias}")
        if titular:
            pago_lines.append(f"<b>Titular:</b> {titular}")
        if admin:
            pago_lines.append(f"<b>Administración:</b> {admin}")
        if telefono:
            pago_lines.append(f"<b>Tel:</b> {telefono}")
        if email:
            pago_lines.append(f"<b>Email:</b> {email}")
        if whatsapp:
            pago_lines.append(f"<b>WhatsApp:</b> {whatsapp}")

        pago_text = "  |  ".join(pago_lines)
        story.append(Paragraph(pago_text, ParagraphStyle(
            "pago", fontSize=8, fontName="Helvetica",
            alignment=TA_CENTER, spaceAfter=2)))

        story.append(Spacer(1, 0.2 * cm))
        story.append(Paragraph(
            f"Estado: {'✓ PAGADO' if row.get('pagado') else 'PENDIENTE DE PAGO'}",
            ParagraphStyle("estado", fontSize=9, fontName="Helvetica-Bold",
                           alignment=TA_CENTER,
                           textColor=colors.HexColor("#006400") if row.get("pagado") else colors.HexColor("#c00000"))
        ))

        # Salto de página entre unidades (menos la última)
        if idx < len(liquidacion_rows) - 1:
            story.append(PageBreak())

    doc.build(story)
    return buffer.getvalue()


def _texto_registro_admin(config: dict) -> str:
    """Leyenda del registro de administradores (Ord. Paraná 9.131). Solo afirma la inscripción
    si el estado es INSCRIPTO; "en trámite" o "pendiente" se informan como tales (lineamientos §6)."""
    estado = (config.get("registro_estado") or "").upper()
    numero = config.get("registro_numero") or ""
    if estado == "INSCRIPTO":
        return "<b>Registro de Administradores</b> N° " + numero if numero else "<b>Registro de Administradores:</b> inscripto"
    if estado == "EN_TRAMITE":
        return "<b>Registro de Administradores:</b> inscripción en trámite"
    return ""


def generar_pdf_resumen_edificio(liquidacion_rows: list, gastos: list, config: dict,
                                  periodo: str, saldo_caja: float, fondo_reserva: float,
                                  notas: list = None, extras: list = None,
                                  logo_bytes: bytes = None, caja_mes: dict = None,
                                  anterior: dict = None) -> bytes:
    """
    PDF único de resumen para el edificio (A4 horizontal, v9.6):
    - Tabla de todas las unidades (UF, %, liquidado y pago del mes anterior, deuda, expensas,
      total, estado) y, debajo, el cuadro de totales (gastos, a cobrar, cobrado, pendiente)
    - Detalle de gastos del mes
    - Saldo en caja y fondo de reserva
    `anterior`: {unidad: fila de la liquidación anterior} para "Liquidado mes ant." y "Pago anterior".
    """
    anterior = anterior or {}
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                            rightMargin=1.2*cm, leftMargin=1.2*cm,
                            topMargin=1.2*cm, bottomMargin=1.2*cm)
    styles = getSampleStyleSheet()
    c_azul = colors.HexColor("#1a3a5c")
    c_verde = colors.HexColor("#155724")
    c_rojo = colors.HexColor("#c00000")

    def st(name, **kw):
        return ParagraphStyle(name, **{"fontName": "Helvetica", "fontSize": 9, **kw})

    edificio = config.get("edificio_nombre", "EDIFICIO")
    admin_res = config.get("administrador", "")
    telefono_res = config.get("telefono", "")
    email_res = config.get("email", "")
    direccion_cobro_res = config.get("direccion_cobro", "")
    mes_nombre = _mes_nombre(periodo).upper()
    gastos_fr     = [g for g in gastos if g.get("tipo") == "VARIABLE_FR"]
    gastos_normal = [g for g in gastos if g.get("tipo") != "VARIABLE_FR"]
    total_gastos = sum(g["importe"] for g in gastos_normal)
    total_a_cobrar = sum(r["total_a_pagar"] for r in liquidacion_rows)
    total_cobrado = sum(r.get("monto_pagado", 0) for r in liquidacion_rows)
    total_pendiente = sum(r["total_a_pagar"] for r in liquidacion_rows if not r["pagado"] and r.get("tipo_pago") != "PARCIAL") + \
                      sum(r.get("saldo_pendiente", 0) for r in liquidacion_rows if r.get("tipo_pago") == "PARCIAL")

    story = []

    # Encabezado
    logo_img = _make_logo_image(logo_bytes, max_height_cm=1.5)
    if logo_img:
        enc_t = Table(
            [[logo_img,
              [Paragraph(edificio.upper(), st("tit", fontSize=14, leading=18, fontName="Helvetica-Bold",
                                              alignment=TA_CENTER, textColor=c_azul)),
               Paragraph(f"LIQUIDACIÓN DE EXPENSAS — {mes_nombre}",
                         st("sub", fontSize=10, fontName="Helvetica-Bold",
                            alignment=TA_CENTER, textColor=c_azul))],
              ""]],
            colWidths=[3*cm, 21.3*cm, 3*cm]  # A4 horizontal: ancho útil 27.3 cm
        )
        enc_t.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                                    ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
        story.append(enc_t)
    else:
        story.append(Paragraph(edificio.upper(), st("tit", fontSize=14, leading=18, fontName="Helvetica-Bold",
                                                     alignment=TA_CENTER, textColor=c_azul)))
        story.append(Paragraph(f"LIQUIDACIÓN DE EXPENSAS — {mes_nombre}",
                                st("sub", fontSize=10, fontName="Helvetica-Bold",
                                   alignment=TA_CENTER, textColor=c_azul, spaceAfter=6)))
    story.append(HRFlowable(width="100%", thickness=2, color=c_azul))
    story.append(Spacer(1, 0.3*cm))

    # Tabla de unidades
    story.append(Paragraph("DETALLE POR UNIDAD FUNCIONAL",
                            st("h", fontSize=9, fontName="Helvetica-Bold", textColor=c_azul,
                               spaceAfter=4)))
    con_interes = any(float(r.get("interes") or 0) for r in liquidacion_rows)
    uf_header = ["UF", "Descripción", "Prop./Inquilino", "%", "Liquidado mes ant.", "Pago anterior",
                 "Deuda", "Expensas", "Total", "MONTO A PAGAR"]
    if con_interes:
        uf_header.insert(7, "Interés")
    uf_data = [uf_header]
    total_liq_ant = total_pago_ant = 0.0
    for r in liquidacion_rows:
        ant = anterior.get(str(r["unidad"]))
        if ant:
            liq_ant = float(ant.get("total_a_pagar") or 0)
            pago_ant = float(ant.get("monto_pagado") or 0)
            total_liq_ant += liq_ant
            total_pago_ant += pago_ant
            liq_ant_txt, pago_ant_txt = _fmt(liq_ant), (_fmt(pago_ant) if pago_ant else "—")
        else:
            liq_ant_txt = pago_ant_txt = "—"
        ocupante = r.get("inquilino") or r.get("propietario") or "—"
        tipo = r.get("tipo_pago", "PENDIENTE")
        if tipo == "TOTAL":
            est = "TOTAL"
            saldo_display = "—"
        elif tipo == "PARCIAL":
            est = "PARCIAL"
            saldo_display = _fmt(r.get("saldo_pendiente", 0))
        else:
            est = "—"
            saldo_display = _fmt(r["total_a_pagar"])  # aún no pagó nada → debe el total
        fila_uf = [
            str(r["unidad"]),
            r["descripcion"][:20 if con_interes else 24],
            ocupante[:22 if con_interes else 26],
            f"{r['pct_aplicado']:.3f}%",
            liq_ant_txt,
            pago_ant_txt,
            _fmt(r["deuda_anterior"]) if r["deuda_anterior"] else "—",
            _fmt(r["expensas"]),
            _fmt(r["total_a_pagar"]),
            saldo_display,
        ]
        if con_interes:
            fila_uf.insert(7, _fmt(r["interes"]) if r.get("interes") else "—")
        uf_data.append(fila_uf)
    # Fila totales
    # Total de la columna Deuda (neto: un saldo a favor, negativo, resta)
    total_deuda = round(sum(float(r.get("deuda_anterior") or 0) for r in liquidacion_rows), 2)
    fila_tot = ["TOTAL", "", "", "100%",
                _fmt(round(total_liq_ant, 2)) if anterior else "—",
                _fmt(round(total_pago_ant, 2)) if anterior else "—",
                _fmt(total_deuda) if total_deuda else "—", _fmt(total_gastos), _fmt(total_a_cobrar),
                _fmt(total_pendiente)]
    if con_interes:
        fila_tot.insert(7, _fmt(round(sum(float(r.get("interes") or 0) for r in liquidacion_rows), 2)))
    uf_data.append(fila_tot)

    # A4 horizontal: ancho útil = 29.7 - 2*1.2 = 27.3 cm → 11 columnas (12 con interés)
    # Columnas de importes anchas para que entren los totales (ej. $ 1.316.352,34)
    col_w = [1.0*cm, 3.8*cm, 4.0*cm, 1.6*cm, 2.6*cm, 2.6*cm, 2.5*cm, 2.6*cm, 3.3*cm, 3.2*cm]  # = 27.2 cm
    if con_interes:
        col_w = [1.0*cm, 3.5*cm, 3.8*cm, 1.4*cm, 2.5*cm, 2.5*cm, 2.4*cm, 1.8*cm, 2.5*cm, 2.6*cm, 3.2*cm]  # = 27.2 cm
    uf_t = Table(uf_data, colWidths=col_w, repeatRows=1)
    n = len(uf_data)
    uf_t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#2e6da4")),
        ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 7),
        ("FONTNAME", (0,n-1), (-1,n-1), "Helvetica-Bold"),
        ("BACKGROUND", (0,n-1), (-1,n-1), colors.HexColor("#dce8f8")),
        ("ROWBACKGROUNDS", (0,1), (-1,n-2), [colors.white, colors.HexColor("#f5f5f5")]),
        ("ALIGN", (3,0), (-1,-1), "RIGHT"),
        ("ALIGN", (0,0), (0,-1), "CENTER"),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
        ("TOPPADDING", (0,0), (-1,-1), 1), ("BOTTOMPADDING", (0,0), (-1,-1), 1),
        ("LEFTPADDING", (0,0), (-1,-1), 3),
    ]))
    story.append(uf_t)
    story.append(Spacer(1, 0.5*cm))

    # Gastos ordinarios del mes (sin aporte al fondo ni extraordinarios) + cuadros a la derecha
    mes_gastos_txt = _mes_nombre_largo(_prev_periodo_helper(periodo)).title()
    # v10.0: la columna muestra la habitualidad (frecuencia); la naturaleza separa las secciones
    _rotulo = {"FIJO": "Recurrente", "VARIABLE": "No recurrente"}
    _rot_hab = {"RECURRENTE": "Recurrente", "NO_RECURRENTE": "No recurrente"}
    ordinarios = [g for g in gastos_normal if g.get("tipo") not in ("FONDO_RESERVA", "EXTRAORDINARIO")]
    extraordinarios = [g for g in gastos_normal if g.get("tipo") == "EXTRAORDINARIO"]
    aporte_fr = round(sum(g["importe"] for g in gastos_normal if g.get("tipo") == "FONDO_RESERVA"), 2)
    extra_cobrar = round(sum(g["importe"] for g in extraordinarios), 2)
    total_ordinarios = round(sum(g["importe"] for g in ordinarios), 2)
    gasto_data = [[f"Gastos Ordinarios — {mes_gastos_txt}", "", ""], ["Concepto", "Frecuencia", "Importe"]]
    for g in ordinarios:
        rot = _rot_hab.get(g.get("habitualidad") or "", _rotulo.get(g.get("tipo", ""), g.get("tipo", "")))
        gasto_data.append([g["concepto"], rot, _fmt(g["importe"])])
    gasto_data.append(["TOTAL GASTOS ORDINARIOS", "", _fmt(total_ordinarios)])
    if extraordinarios:
        gasto_data.append([f"Gastos Extraordinarios — {mes_gastos_txt}", "", ""])
        fila_tit_extra = len(gasto_data) - 1
        for g in extraordinarios:
            txt = g["concepto"] + (f" ({g['respaldo']})" if g.get("respaldo") else "")
            gasto_data.append([Paragraph(txt, st("gx", fontSize=8)),
                               _rot_hab.get(g.get("habitualidad") or "", ""), _fmt(g["importe"])])
        gasto_data.append(["TOTAL GASTOS EXTRAORDINARIOS", "", _fmt(extra_cobrar)])
    else:
        fila_tit_extra = None

    gt = Table(gasto_data, colWidths=[10.5*cm, 2.5*cm, 3.0*cm])  # = 16.0 cm
    ng = len(gasto_data)
    estilo_extra = []
    if fila_tit_extra is not None:
        t_ord = fila_tit_extra - 1
        estilo_extra = [
            ("FONTNAME", (0,t_ord), (-1,t_ord), "Helvetica-Bold"),
            ("BACKGROUND", (0,t_ord), (-1,t_ord), colors.HexColor("#e8f0fe")),
            ("SPAN", (0,fila_tit_extra), (-1,fila_tit_extra)),
            ("ALIGN", (0,fila_tit_extra), (-1,fila_tit_extra), "CENTER"),
            ("BACKGROUND", (0,fila_tit_extra), (-1,fila_tit_extra), c_rojo),
            ("TEXTCOLOR", (0,fila_tit_extra), (-1,fila_tit_extra), colors.white),
            ("FONTNAME", (0,fila_tit_extra), (-1,fila_tit_extra), "Helvetica-Bold"),
            ("BACKGROUND", (0,fila_tit_extra+1), (-1,ng-2), colors.HexColor("#fff5f5")),
        ]
    gt.setStyle(TableStyle([
        ("SPAN", (0,0), (-1,0)), ("ALIGN", (0,0), (-1,0), "CENTER"),
        ("BACKGROUND", (0,0), (-1,0), c_azul), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"),
        ("BACKGROUND", (0,1), (-1,1), colors.HexColor("#2e6da4")),
        ("TEXTCOLOR", (0,1), (-1,1), colors.white),
        ("FONTNAME", (0,1), (-1,1), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
        ("FONTNAME", (0,ng-1), (-1,ng-1), "Helvetica-Bold"),
        ("BACKGROUND", (0,ng-1), (-1,ng-1), colors.HexColor("#e8f0fe")),
        ("ROWBACKGROUNDS", (0,2), (-1,ng-2), [colors.white, colors.HexColor("#f5f5f5")]),
        ("ALIGN", (2,1), (2,-1), "RIGHT"),
        ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
        ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LEFTPADDING", (0,0), (-1,-1), 4),
    ] + estilo_extra))

    # Base de cálculo de la expensa
    base_data = [["BASE DE LA EXPENSA"],
                 ["Gastos ordinarios", _fmt(total_ordinarios)],
                 ["+ Aporte al Fondo de Reserva", _fmt(aporte_fr)]]
    if extra_cobrar:
        base_data.append(["+ Gastos extraordinarios", _fmt(extra_cobrar)])
    base_data.append(["= Total a repartir entre UF", _fmt(total_gastos)])
    nb = len(base_data)
    fila_total = nb - 1
    bt = Table(base_data, colWidths=[7.4*cm, 3.4*cm])
    bt.setStyle(TableStyle([
        ("SPAN", (0,0), (-1,0)), ("ALIGN", (0,0), (-1,0), "CENTER"),
        ("BACKGROUND", (0,0), (-1,0), c_azul), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
        ("ALIGN", (1,1), (1,-1), "RIGHT"),
        ("FONTNAME", (0,fila_total), (-1,fila_total), "Helvetica-Bold"),
        ("BACKGROUND", (0,fila_total), (-1,fila_total), colors.HexColor("#e8f0fe")),
        ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
        ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
        ("LEFTPADDING", (0,0), (-1,-1), 5),
    ]))

    if caja_mes:
        cm_ = caja_mes
        caja_data = [
            [f"INGRESOS Y EGRESOS — {_mes_nombre_largo(periodo).title()}"],
            [f"Saldo de caja al {cm_['fecha_anterior'][8:10]}/{cm_['fecha_anterior'][5:7]}", _fmt(cm_["saldo_anterior"])],
            ["+ Ingresos por pagos de expensas", _fmt(cm_["ingresos_expensas"])],
        ]
        if cm_["otros_ingresos"]:
            caja_data.append(["+ Otros ingresos", _fmt(cm_["otros_ingresos"])])
        caja_data.append(["− Egresos por pagos ordinarios", _fmt(cm_["egresos_ordinarios"])])
        if cm_["egresos_fondo"]:
            caja_data.append(["− Pagos con el Fondo de Reserva", _fmt(cm_["egresos_fondo"])])
        if cm_["bonificaciones"]:
            caja_data.append(["− Bonificaciones", _fmt(cm_["bonificaciones"])])
        caja_data.append([f"Saldo de caja al {cm_['fecha_final'][8:10]}/{cm_['fecha_final'][5:7]}", _fmt(cm_["saldo_final"])])
    else:
        caja_data = [["INGRESOS Y EGRESOS"], ["Saldo en Caja", _fmt(saldo_caja)]]
    nc = len(caja_data)
    ct = Table(caja_data, colWidths=[7.4*cm, 3.4*cm])  # = 10.8 cm
    ct.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), c_verde), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
        ("SPAN", (0,0), (-1,0)), ("ALIGN", (0,0), (-1,0), "CENTER"),
        ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
        ("ALIGN", (1,1), (1,-1), "RIGHT"),
        ("FONTNAME", (0,nc-1), (-1,nc-1), "Helvetica-Bold"),
        ("BACKGROUND", (0,nc-1), (-1,nc-1), colors.HexColor("#d4edda")),
        ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
        ("TOPPADDING", (0,0), (-1,-1), 4), ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING", (0,0), (-1,-1), 6),
    ]))

    derecha = [bt, Spacer(1, 0.3*cm), ct]

    # Fondo de Reserva (v10.0): saldo efectivo según el libro del fondo, aparte de lo liquidado
    # sin cobrar y de los compromisos pendientes de pago (lineamientos §4)
    if isinstance(fondo_reserva, dict) and "saldo" in fondo_reserva:
        fr_ = fondo_reserva
        f_fecha = fr_.get("fecha") or ""
        fdata = [["FONDO DE RESERVA"],
                 [f"Saldo efectivo al {f_fecha[8:10]}/{f_fecha[5:7]}/{f_fecha[:4]}" if f_fecha else "Saldo efectivo",
                  _fmt(fr_["saldo"])],
                 [f"Aporte liquidado ({mes_gastos_txt})", _fmt(fr_.get("aporte", 0))]]
        if fr_.get("usos"):
            fdata.append(["Gastos pagados con el fondo en el mes", _fmt(fr_["usos"])])
        if fr_.get("compromisos"):
            fdata.append(["Compromisos aprobados sin pagar", _fmt(fr_["compromisos"])])
        ft = Table(fdata, colWidths=[7.4*cm, 3.4*cm])
        ft.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#856404")), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("SPAN", (0,0), (-1,0)), ("ALIGN", (0,0), (-1,0), "CENTER"),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
            ("FONTNAME", (0,1), (-1,1), "Helvetica-Bold"),
            ("BACKGROUND", (0,1), (-1,1), colors.HexColor("#fff3cd")),
            ("ALIGN", (1,1), (1,-1), "RIGHT"),
            ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
            ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
            ("LEFTPADDING", (0,0), (-1,-1), 6),
        ]))
        derecha += [Spacer(1, 0.3*cm), ft]
    combo = Table([[gt, derecha]], colWidths=[16.2*cm, 11.1*cm])  # = 27.3 cm
    combo.setStyle(TableStyle([
        ("VALIGN", (0,0), (-1,-1), "TOP"),
        ("LEFTPADDING", (1,0), (1,0), 8),
    ]))
    story.append(combo)
    story.append(Spacer(1, 0.3*cm))

    # Sección Fondo de Reserva (solo si hay gastos VARIABLE_FR)
    if gastos_fr:
        c_naranja = colors.HexColor("#856404")
        story.append(Paragraph("GASTOS EXTRAORDINARIOS PAGADOS CON EL FONDO DE RESERVA (no se cobran en las expensas)",
                                st("frh", fontSize=9, fontName="Helvetica-Bold",
                                   textColor=c_naranja, spaceAfter=4)))
        fr_data = [["Concepto", "Importe"]]
        for g in gastos_fr:
            fr_data.append([g["concepto"], _fmt(g["importe"])])
        total_fr = sum(g["importe"] for g in gastos_fr)
        fr_data.append(["TOTAL", _fmt(total_fr)])
        fr_t = Table(fr_data, colWidths=[21.2*cm, 6.0*cm])
        nfr = len(fr_data)
        fr_t.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), colors.HexColor("#856404")),
            ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
            ("FONTNAME", (0,nfr-1), (-1,nfr-1), "Helvetica-Bold"),
            ("BACKGROUND", (0,nfr-1), (-1,nfr-1), colors.HexColor("#fff3cd")),
            ("ROWBACKGROUNDS", (0,1), (-1,nfr-2), [colors.white, colors.HexColor("#fffbea")]),
            ("ALIGN", (1,0), (1,-1), "RIGHT"),
            ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
            ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
            ("LEFTPADDING", (0,0), (-1,-1), 4),
        ]))
        story.append(fr_t)
        story.append(Spacer(1, 0.3*cm))

    # Notas del período
    if notas:
        story.append(Paragraph("AVISOS Y NOTAS DEL PERÍODO",
                                st("nh", fontSize=9, fontName="Helvetica-Bold",
                                   textColor=c_azul, spaceAfter=4)))
        notas_data = [["Tipo", "Texto"]]
        for n in notas:
            label = "AVISO" if n.get("tipo") == "AVISO" else "INFO"
            notas_data.append([label, n.get("texto", "")])
        nn = len(notas_data)
        nt = Table(notas_data, colWidths=[2.5*cm, 24.7*cm])
        nt.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), c_azul), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
            ("ROWBACKGROUNDS", (0,1), (-1,nn-1), [colors.HexColor("#fffde7"), colors.HexColor("#e3f2fd")]),
            ("FONTNAME", (0,1), (0,nn-1), "Helvetica-Bold"),
            ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
            ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
            ("LEFTPADDING", (0,0), (-1,-1), 5),
        ]))
        story.append(nt)
        story.append(Spacer(1, 0.3*cm))

    # Gastos extra por unidad
    if extras:
        story.append(Paragraph("GASTOS EXTRA POR UNIDAD",
                                st("eh", fontSize=9, fontName="Helvetica-Bold",
                                   textColor=c_rojo, spaceAfter=4)))
        ex_data = [["UF", "Descripción", "Monto"]]
        for e in extras:
            ex_data.append([f"UF {e['unidad']}", e["descripcion"], _fmt(e["monto"])])
        ex_data.append(["TOTAL", "", _fmt(sum(float(e["monto"]) for e in extras))])
        ex_t = Table(ex_data, colWidths=[2.0*cm, 22.2*cm, 3.0*cm])
        nex = len(ex_data)
        ex_t.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), c_rojo), ("TEXTCOLOR", (0,0), (-1,0), colors.white),
            ("FONTNAME", (0,0), (-1,0), "Helvetica-Bold"), ("FONTSIZE", (0,0), (-1,-1), 8),
            ("FONTNAME", (0,nex-1), (-1,nex-1), "Helvetica-Bold"),
            ("BACKGROUND", (0,nex-1), (-1,nex-1), colors.HexColor("#ffe0e0")),
            ("ROWBACKGROUNDS", (0,1), (-1,nex-2), [colors.white, colors.HexColor("#fff5f5")]),
            ("ALIGN", (2,0), (2,-1), "RIGHT"),
            ("GRID", (0,0), (-1,-1), 0.3, colors.grey),
            ("TOPPADDING", (0,0), (-1,-1), 3), ("BOTTOMPADDING", (0,0), (-1,-1), 3),
            ("LEFTPADDING", (0,0), (-1,-1), 4),
        ]))
        story.append(ex_t)
        story.append(Spacer(1, 0.3*cm))

    # Pie de administración
    res_footer_style = st("rft", fontSize=7, alignment=TA_CENTER,
                          textColor=colors.HexColor("#4a4a4a"))
    res_line1 = []
    if admin_res:
        res_line1.append(f"<b>ADMINISTRACIÓN:</b> {admin_res}")
    if telefono_res:
        res_line1.append(f"<b>CEL.</b> {telefono_res}")
    if config.get("admin_cuit"):
        res_line1.append(f"<b>CUIT</b> {config.get('admin_cuit')}")
    _reg = _texto_registro_admin(config)
    if _reg:
        res_line1.append(_reg)
    res_line2 = []
    if direccion_cobro_res:
        res_line2.append(f"<b>DIRECCIÓN:</b> {direccion_cobro_res}")
    if email_res:
        res_line2.append(f"<b>MAIL:</b> {email_res}")
    if res_line1 or res_line2:
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#aaaaaa")))
        story.append(Spacer(1, 0.1*cm))
    if res_line1:
        story.append(Paragraph("  |  ".join(res_line1), res_footer_style))
    if res_line2:
        story.append(Paragraph("  |  ".join(res_line2), res_footer_style))

    doc.build(story)
    return buffer.getvalue()


def generar_recibo_pago(row: dict, config: dict, periodo: str,
                        gastos: list = None, facturas_extras: list = None,
                        codigo_verificacion: str = None,
                        url_verificacion: str = None,
                        logo_bytes: bytes = None) -> bytes:
    """
    Resumen de expensas por unidad funcional.
    Formato basado en referencias/3-2.pdf.
    """
    if gastos is None:
        gastos = []
    if facturas_extras is None:
        facturas_extras = []

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)

    c_azul = colors.HexColor("#1a3a5c")
    c_gris = colors.HexColor("#4a4a4a")
    c_rojo = colors.HexColor("#c00000")
    c_negro = colors.black

    def st(name, **kw):
        defaults = {"fontName": "Helvetica", "fontSize": 9, "textColor": c_negro}
        defaults.update(kw)
        return ParagraphStyle(name, **defaults)

    edificio = config.get("edificio_nombre", "EDIFICIO")
    admin = config.get("administrador", "")
    telefono = config.get("telefono", "")
    email = config.get("email", "")
    dias_cobro = config.get("dias_cobro", "")
    horario_cobro = config.get("horario_cobro", "")
    direccion_cobro = config.get("direccion_cobro", "")
    texto_anuncio = config.get("texto_anuncio", "")

    unidad_num = row.get("unidad", "")
    descripcion = row.get("descripcion", "")
    pct = row.get("pct_aplicado", 0.0)
    expensas = row.get("expensas", 0.0)
    deuda_anterior = row.get("deuda_anterior", 0.0)
    interes = row.get("interes", 0.0)
    total_a_pagar = row.get("total_a_pagar", 0.0)
    tipo_pago = row.get("tipo_pago", "PENDIENTE")
    monto_pagado = row.get("monto_pagado", 0.0)

    mes_liq = _mes_nombre_largo(periodo)          # "MARZO 2026"
    mes_gastos_abrev = _mes_abrev(_prev_periodo_helper(periodo))   # "FEB/26"
    mes_gastos_largo = _mes_nombre_largo(_prev_periodo_helper(periodo))  # "FEBRERO 2026"

    story = []

    # ---- TÍTULO (con logo si está disponible) ----
    titulo_par = Paragraph(
        f"RECIBO PAGO EXPENSAS — {edificio.upper()}",
        st("titulo", fontSize=13, fontName="Helvetica-Bold",
           alignment=TA_CENTER, textColor=c_azul, spaceAfter=4))
    logo_img = _make_logo_image(logo_bytes, max_height_cm=1.5)
    if logo_img:
        tit_t = Table([[logo_img, titulo_par, ""]], colWidths=[2.5*cm, 13*cm, 2.5*cm])
        tit_t.setStyle(TableStyle([("VALIGN", (0,0), (-1,-1), "MIDDLE"),
                                    ("BOTTOMPADDING", (0,0), (-1,-1), 4)]))
        story.append(tit_t)
    else:
        story.append(titulo_par)

    # ---- CABECERA: EXPENSAS MES | UFN°X / DESC | PCT% ----
    header_data = [
        [f"EXPENSAS {mes_liq}", f"UFN°{unidad_num} / {descripcion}", f"{pct:.3f}%"],
    ]
    col_w_header = [6*cm, 8*cm, 4*cm]
    header_t = Table(header_data, colWidths=col_w_header)
    header_t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,-1), c_azul),
        ("TEXTCOLOR", (0,0), (-1,-1), colors.white),
        ("FONTNAME", (0,0), (-1,-1), "Helvetica-Bold"),
        ("FONTSIZE", (0,0), (-1,-1), 10),
        ("ALIGN", (0,0), (0,-1), "LEFT"),
        ("ALIGN", (1,0), (1,-1), "CENTER"),
        ("ALIGN", (2,0), (2,-1), "RIGHT"),
        ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ("TOPPADDING", (0,0), (-1,-1), 6),
        ("BOTTOMPADDING", (0,0), (-1,-1), 6),
        ("LEFTPADDING", (0,0), (0,-1), 8),
        ("RIGHTPADDING", (2,0), (2,-1), 8),
    ]))
    story.append(header_t)
    story.append(Spacer(1, 0.4*cm))

    # ---- RESUMEN / TOTALES ----
    resumen_data = [
        ["Total del período", _fmt(expensas)],
    ]
    if deuda_anterior > 0:
        resumen_data.append([f"SALDO DEUDOR {mes_gastos_abrev}", _fmt(deuda_anterior)])
    elif deuda_anterior < 0:
        resumen_data.append([f"SALDO A FAVOR {mes_gastos_abrev}", "- " + _fmt(-deuda_anterior)])
    else:
        resumen_data.append([f"SALDO DEUDOR {mes_gastos_abrev}", "—"])
    if interes:  # interés sobre la deuda anterior, decidido al cerrar la liquidación
        resumen_data.append(["Interés sobre deuda anterior", _fmt(interes)])
    resumen_data.append(["TOTAL A PAGAR", _fmt(total_a_pagar)])

    # v9.1 (solo pagos de esa versión): interés cobrado al registrar el pago, aparte del total
    interes_cobrado = row.get("interes_cobrado", 0.0) or 0.0
    if interes_cobrado > 0:
        resumen_data.append(["Interés por pago fuera de término", _fmt(interes_cobrado)])

    # Estado de pago
    if tipo_pago == "TOTAL":
        resumen_data.append(["ABONADO", _fmt(monto_pagado)])
        saldo_favor = round(monto_pagado - total_a_pagar, 2)
        if saldo_favor > 0:
            resumen_data.append(["SALDO A FAVOR (próximo mes)", _fmt(saldo_favor)])
        else:
            resumen_data.append(["SALDO", "—"])
    elif tipo_pago == "PARCIAL":
        resumen_data.append(["ABONADO", _fmt(monto_pagado)])
        saldo_pend = round(total_a_pagar - monto_pagado, 2)
        resumen_data.append(["SALDO PENDIENTE", _fmt(saldo_pend)])

    res_t = Table(resumen_data, colWidths=[8*cm, 5*cm])
    n_res = len(resumen_data)
    res_style = [
        ("FONTSIZE", (0,0), (-1,-1), 9),
        ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#cccccc")),
        ("TOPPADDING", (0,0), (-1,-1), 4),
        ("BOTTOMPADDING", (0,0), (-1,-1), 4),
        ("LEFTPADDING", (0,0), (0,-1), 6),
        ("ALIGN", (1,0), (1,-1), "RIGHT"),
        ("RIGHTPADDING", (1,0), (1,-1), 6),
        ("ROWBACKGROUNDS", (0,0), (-1,-2), [colors.white, colors.HexColor("#f5f5f5")]),
        # TOTAL A PAGAR row (index 3) in bold and highlighted
        ("FONTNAME", (0,3), (-1,3), "Helvetica-Bold"),
        ("FONTSIZE", (0,3), (-1,3), 10),
        ("BACKGROUND", (0,3), (-1,3), colors.HexColor("#fff3cd")),
        ("TEXTCOLOR", (1,3), (1,3), c_rojo),
    ]
    res_t.setStyle(TableStyle(res_style))
    story.append(res_t)
    story.append(Spacer(1, 0.4*cm))

    # ---- DETALLE DE GASTOS VARIOS (extraordinary) ----
    if facturas_extras:
        story.append(Paragraph(
            "DETALLE DE GASTOS VARIOS",
            st("ev_title", fontSize=9, fontName="Helvetica-Bold",
               alignment=TA_CENTER, textColor=c_azul, spaceAfter=4)))

        ev_header = [
            [Paragraph("<b>CONCEPTO</b>", st("eh", fontSize=8, textColor=colors.white)),
             Paragraph("<b>PERÍODO</b>", st("eh2", fontSize=8, textColor=colors.white, alignment=TA_CENTER)),
             Paragraph("<b>IMPORTE POR UF</b>", st("eh3", fontSize=8, textColor=colors.white, alignment=TA_RIGHT)),
             Paragraph("<b>IMPORTE TOTAL</b>", st("eh4", fontSize=8, textColor=colors.white, alignment=TA_RIGHT))],
        ]
        ev_rows = []
        for fe in facturas_extras:
            importe_fe = float(fe.get("importe") or 0)
            importe_uf_fe = round(importe_fe * pct / 100, 2)
            concepto = fe.get("descripcion") or fe.get("proveedor_nombre") or "Gasto extraordinario"
            ev_rows.append([
                Paragraph(concepto + " (*)", st("ec", fontSize=8)),
                Paragraph(mes_gastos_abrev, st("ec2", fontSize=8, alignment=TA_CENTER)),
                Paragraph(_fmt(importe_uf_fe), st("ec3", fontSize=8, alignment=TA_RIGHT)),
                Paragraph(_fmt(importe_fe), st("ec4", fontSize=8, alignment=TA_RIGHT)),
            ])

        ev_data = ev_header + ev_rows
        ev_t = Table(ev_data, colWidths=[8*cm, 2.5*cm, 3.5*cm, 4*cm])
        ev_t.setStyle(TableStyle([
            ("BACKGROUND", (0,0), (-1,0), c_gris),
            ("ROWBACKGROUNDS", (0,1), (-1,-1), [colors.white, colors.HexColor("#f5f5f5")]),
            ("GRID", (0,0), (-1,-1), 0.3, colors.HexColor("#cccccc")),
            ("TOPPADDING", (0,0), (-1,-1), 3),
            ("BOTTOMPADDING", (0,0), (-1,-1), 3),
            ("LEFTPADDING", (0,0), (0,-1), 5),
            ("VALIGN", (0,0), (-1,-1), "MIDDLE"),
        ]))
        story.append(ev_t)
        story.append(Paragraph(
            "(*) Gastos no incluidos en liquidaciones anteriores",
            st("nota", fontSize=7, textColor=colors.grey, spaceAfter=4)))
        story.append(Spacer(1, 0.3*cm))

    # ---- ANUNCIO ----
    if texto_anuncio:
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.grey))
        story.append(Spacer(1, 0.15*cm))
        for linea in texto_anuncio.split("\n"):
            if linea.strip():
                story.append(Paragraph(
                    linea.strip().upper(),
                    st("anuncio", fontSize=8, fontName="Helvetica-Bold",
                       alignment=TA_CENTER, textColor=c_azul)))
        story.append(Spacer(1, 0.15*cm))

    # ---- FOOTER ----
    story.append(HRFlowable(width="100%", thickness=1, color=c_azul))
    story.append(Spacer(1, 0.15*cm))

    cobro_parts = []
    if dias_cobro:
        cobro_parts.append(f"<b>DÍAS DE COBRO:</b> {dias_cobro}")
    if horario_cobro:
        cobro_parts.append(f"<b>HORARIO:</b> {horario_cobro}")

    admin_line1 = []
    if admin:
        admin_line1.append(f"<b>ADMINISTRACIÓN:</b> {admin}")
    if telefono:
        admin_line1.append(f"<b>CEL.</b> {telefono}")

    admin_line2 = []
    if direccion_cobro:
        admin_line2.append(f"<b>DIRECCIÓN:</b> {direccion_cobro}")
    if email:
        admin_line2.append(f"<b>MAIL:</b> {email}")

    footer_style = st("footer", fontSize=7, alignment=TA_CENTER, textColor=c_gris)
    all_parts = []
    if cobro_parts:
        all_parts.append("  /  ".join(cobro_parts))
    if admin_line1:
        all_parts.append("  |  ".join(admin_line1))
    if all_parts:
        story.append(Paragraph("  |  ".join(all_parts), footer_style))
    if admin_line2:
        story.append(Paragraph("  |  ".join(admin_line2), footer_style))

    # ---- CÓDIGO DE VERIFICACIÓN + QR ----
    if codigo_verificacion:
        story.append(Spacer(1, 0.3*cm))
        story.append(HRFlowable(width="100%", thickness=0.5,
                                color=colors.HexColor("#cccccc")))
        story.append(Spacer(1, 0.15*cm))

        url_qr = url_verificacion or codigo_verificacion
        qr = qrcode.QRCode(version=1, box_size=4, border=2,
                           error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(url_qr)
        qr.make(fit=True)
        qr_img = qr.make_image(fill_color="black", back_color="white")
        qr_buf = io.BytesIO()
        qr_img.save(qr_buf, format="PNG")
        qr_buf.seek(0)
        qr_rl = RLImage(qr_buf, width=2.2*cm, height=2.2*cm)

        codigo_fmt = "  ".join(
            codigo_verificacion[i:i+8] for i in range(0, len(codigo_verificacion), 8)
        )
        base_url = url_qr.split("/verificar")[0] if "/verificar" in url_qr else url_qr
        verif_table = Table(
            [[
                qr_rl,
                Paragraph(
                    f"<b>CÓDIGO DE VERIFICACIÓN</b><br/>"
                    f"<font size='7.5' color='#222222'><b>{codigo_fmt}</b></font><br/>"
                    f"<font size='6.5' color='#666666'>"
                    f"Escaneá el QR o ingresá el código en {base_url}/verificar<br/>"
                    f"para verificar la autenticidad de este recibo.</font>",
                    st("verif", fontSize=7, alignment=TA_LEFT)
                )
            ]],
            colWidths=[2.6*cm, 14*cm]
        )
        verif_table.setStyle(TableStyle([
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (0, -1), 0),
            ("LEFTPADDING", (1, 0), (1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 2),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ]))
        story.append(verif_table)

    doc.build(story)
    return buffer.getvalue()


_MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
             "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _fecha_larga(iso: str) -> str:
    """'2026-11-06' -> '6 de noviembre de 2026'."""
    try:
        y, m, d = int(iso[:4]), int(iso[5:7]), int(iso[8:10])
        return f"{d} de {_MESES_ES[m - 1]} de {y}"
    except Exception:
        return iso


def _esc(texto) -> str:
    """Escapa texto libre para usarlo dentro de un Paragraph de ReportLab."""
    return (str(texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _bloque_qr(codigo: str, url: str, st, leyenda: str):
    qr = qrcode.QRCode(version=1, box_size=4, border=2,
                       error_correction=qrcode.constants.ERROR_CORRECT_M)
    qr.add_data(url or codigo)
    qr.make(fit=True)
    qr_buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(qr_buf, format="PNG")
    qr_buf.seek(0)
    codigo_fmt = "  ".join(codigo[i:i+8] for i in range(0, len(codigo), 8))
    t = Table([[
        RLImage(qr_buf, width=2.2*cm, height=2.2*cm),
        Paragraph(
            f"<b>CÓDIGO DE VERIFICACIÓN</b><br/>"
            f"<font size='7.5' color='#222222'><b>{codigo_fmt}</b></font><br/>"
            f"<font size='6.5' color='#666666'>{leyenda}</font>",
            st("verif_ld", fontSize=7, alignment=TA_LEFT)),
    ]], colWidths=[2.6*cm, 14*cm])
    t.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (0, -1), 0),
        ("LEFTPADDING", (1, 0), (1, -1), 10),
    ]))
    return t


def generar_libre_deuda(cert: dict, config: dict, url_verificacion: str = "",
                        logo_bytes: bytes = None) -> bytes:
    """Certificado de libre deuda de una unidad funcional."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=2.2*cm, leftMargin=2.2*cm,
                            topMargin=1.8*cm, bottomMargin=1.5*cm,
                            title=f"Libre deuda N° {cert['numero']}")
    c_azul = colors.HexColor("#1a3a5c")
    c_gris = colors.HexColor("#4a4a4a")

    def st(name, **kw):
        base = {"fontName": "Helvetica", "fontSize": 10.5, "leading": 16, "textColor": colors.black}
        base.update(kw)
        return ParagraphStyle(name, **base)

    edificio = _esc(config.get("edificio_nombre", "") or "Consorcio")
    direccion = _esc(config.get("edificio_direccion", ""))
    admin = _esc(config.get("administrador", ""))
    numero = f"{int(cert['numero']):04d}"
    unidad = _esc(cert.get("unidad", ""))
    desc = _esc(cert.get("descripcion", ""))
    propietario = _esc(cert.get("propietario", ""))
    periodo_txt = _mes_nombre_largo(cert["periodo_hasta"]).title()
    fecha_txt = _fecha_larga(cert["fecha_emision"])
    vence_txt = _fecha_larga(cert.get("vence", ""))

    story = []
    titulo = Paragraph(edificio.upper(), st("ed", fontName="Helvetica-Bold", fontSize=13,
                                             alignment=TA_CENTER, textColor=c_azul))
    sub = Paragraph(direccion, st("dir", fontSize=9, alignment=TA_CENTER, textColor=c_gris))
    logo_img = _make_logo_image(logo_bytes, max_height_cm=1.8)
    if logo_img:
        t = Table([[logo_img, [titulo, sub], ""]], colWidths=[3*cm, 10.6*cm, 3*cm])
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(t)
    else:
        story += [titulo, sub]
    story.append(Spacer(1, 0.3*cm))
    story.append(HRFlowable(width="100%", thickness=1.2, color=c_azul))
    story.append(Spacer(1, 0.6*cm))

    story.append(Paragraph("CERTIFICADO DE LIBRE DEUDA",
                           st("tit", fontName="Helvetica-Bold", fontSize=16, leading=22, spaceAfter=4,
                              alignment=TA_CENTER, textColor=c_azul)))
    story.append(Paragraph(f"N° {numero}", st("num", fontSize=11, alignment=TA_CENTER, textColor=c_gris)))
    story.append(Spacer(1, 0.8*cm))

    lugar = f"{direccion}, " if direccion else ""
    story.append(Paragraph(f"{lugar}{fecha_txt}.", st("fecha", alignment=TA_RIGHT)))
    story.append(Spacer(1, 0.6*cm))

    uf = f"la <b>Unidad Funcional N° {unidad}</b>"
    if desc:
        uf += f" ({desc})"
    titular = f", cuyo titular registrado es <b>{propietario}</b>," if propietario else ","
    cuerpo = (
        f"Por medio del presente, la Administración del <b>{edificio}</b>"
        f"{' sito en ' + direccion if direccion else ''} certifica que {uf}{titular} "
        f"<b>no registra deuda</b> en concepto de expensas comunes ordinarias y extraordinarias, "
        f"intereses ni cargos particulares, hasta la liquidación del período "
        f"<b>{periodo_txt}</b> inclusive."
    )
    j = st("cuerpo", alignment=4, spaceAfter=10)  # 4 = justificado
    story.append(Paragraph(cuerpo, j))
    if cert.get("solicitante") or cert.get("destino"):
        partes = "Se extiende el presente"
        if cert.get("solicitante"):
            partes += f" a pedido de <b>{_esc(cert['solicitante'])}</b>"
        if cert.get("destino"):
            partes += f", para ser presentado ante <b>{_esc(cert['destino'])}</b>"
        story.append(Paragraph(partes + ".", j))
    story.append(Paragraph(
        f"El presente certificado tiene una validez de <b>{int(cert['validez_dias'])} días corridos</b> "
        f"desde su fecha de emisión (hasta el {vence_txt}). No comprende expensas, cargos ni intereses "
        f"que se devenguen con posterioridad al período indicado.", j))

    # Firma
    story.append(Spacer(1, 2.2*cm))
    firma = Table([[""], [Paragraph(admin or "&nbsp;", st("f1", fontName="Helvetica-Bold", alignment=TA_CENTER))],
                   [Paragraph("Administración", st("f2", fontSize=9, alignment=TA_CENTER, textColor=c_gris))]],
                  colWidths=[7*cm], hAlign="RIGHT")
    firma.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), 0.8, colors.black),
                               ("TOPPADDING", (0, 0), (-1, -1), 1)]))
    story.append(firma)

    if cert.get("anulado"):
        story.append(Spacer(1, 0.6*cm))
        story.append(Paragraph("CERTIFICADO ANULADO", st("anul", fontName="Helvetica-Bold", fontSize=18,
                                                          alignment=TA_CENTER,
                                                          textColor=colors.HexColor("#c00000"))))

    story.append(Spacer(1, 1.2*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc")))
    story.append(Spacer(1, 0.15*cm))
    story.append(_bloque_qr(
        cert["codigo"], url_verificacion, st,
        "Escaneá el QR para verificar la autenticidad y vigencia de este certificado."))

    doc.build(story)
    return buffer.getvalue()


def _prev_periodo_helper(periodo: str) -> str:
    """Helper to compute previous period without importing excel_db."""
    y, m = int(periodo[:4]), int(periodo[5:7])
    if m == 1:
        return f"{y-1}-12"
    return f"{y}-{m-1:02d}"


def generar_boleta_cobro_ext(obra: dict, cuota: dict, cobro: dict,
                              config: dict, logo_bytes: bytes = None) -> bytes:
    """Boleta de expensa extraordinaria por UF. Mismo formato visual que generar_recibo_pago."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4,
                            rightMargin=1.5*cm, leftMargin=1.5*cm,
                            topMargin=1.5*cm, bottomMargin=1.5*cm)

    c_azul  = colors.HexColor("#1a3a5c")
    c_rojo  = colors.HexColor("#c00000")
    c_verde = colors.HexColor("#196619")
    c_negro = colors.black

    def st(name, **kw):
        defaults = {"fontName": "Helvetica", "fontSize": 9, "textColor": c_negro}
        defaults.update(kw)
        return ParagraphStyle(name, **defaults)

    edificio     = config.get("edificio_nombre", "EDIFICIO")
    admin        = config.get("administrador", "")
    telefono     = config.get("telefono", "")
    email        = config.get("email", "")
    dias_cobro   = config.get("dias_cobro", "")
    horario_cobro= config.get("horario_cobro", "")
    dir_cobro    = config.get("direccion_cobro", "")

    unidad_num  = cobro.get("unidad", "")
    uf_desc     = cobro.get("uf_descripcion", "")
    propietario = cobro.get("propietario", "")
    inquilino   = cobro.get("inquilino", "")
    monto       = float(cobro.get("monto", 0))
    estado      = cobro.get("estado", "PENDIENTE")
    fecha_pago  = cobro.get("fecha_pago", "")
    periodo     = cobro.get("periodo", "")
    obra_desc   = obra.get("descripcion", "")
    cuota_label = cuota.get("descripcion_cuota") or \
                  ("Anticipo" if cuota.get("numero") == 0 else f"Cuota {cuota.get('numero','')}")

    meses_es = ["", "enero","febrero","marzo","abril","mayo","junio",
                "julio","agosto","septiembre","octubre","noviembre","diciembre"]
    def _mes_largo(p):
        try: return f"{meses_es[int(p[5:7])].capitalize()} {p[:4]}"
        except: return p

    periodo_txt = _mes_largo(periodo).upper() if periodo else "—"

    story = []

    # ── Título ──
    titulo_par = Paragraph(
        f"EXPENSA EXTRAORDINARIA — {edificio.upper()}",
        st("tit", fontSize=13, fontName="Helvetica-Bold", alignment=TA_CENTER,
           textColor=c_azul, spaceAfter=4))
    logo_img = _make_logo_image(logo_bytes, max_height_cm=1.5)
    if logo_img:
        tit_t = Table([[logo_img, titulo_par, ""]], colWidths=[2.5*cm, 13*cm, 2.5*cm])
        tit_t.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"MIDDLE"),("BOTTOMPADDING",(0,0),(-1,-1),4)]))
        story.append(tit_t)
    else:
        story.append(titulo_par)

    # ── Cabecera azul ──
    pct_uf = cobro.get("pct_aplicado", 0.0) or 0.0
    hdr = [[f"EXP. EXT. {periodo_txt}", f"UFN°{unidad_num} / {uf_desc}", ""]]
    ht = Table(hdr, colWidths=[6*cm, 10*cm, 2*cm])
    ht.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1),c_azul), ("TEXTCOLOR",(0,0),(-1,-1),colors.white),
        ("FONTNAME",(0,0),(-1,-1),"Helvetica-Bold"), ("FONTSIZE",(0,0),(-1,-1),10),
        ("ALIGN",(0,0),(0,-1),"LEFT"), ("ALIGN",(1,0),(1,-1),"CENTER"),
        ("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("TOPPADDING",(0,0),(-1,-1),6), ("BOTTOMPADDING",(0,0),(-1,-1),6),
        ("LEFTPADDING",(0,0),(0,-1),8),
    ]))
    story.append(Spacer(1, 0.4*cm))
    story.append(ht)
    story.append(Spacer(1, 0.4*cm))

    # ── Destinatario ──
    story.append(Paragraph(f"<b>Propietario:</b> {propietario or '—'}", st("p1", fontSize=10, spaceAfter=2)))
    if inquilino:
        story.append(Paragraph(f"<b>Inquilino:</b> {inquilino}", st("p2", fontSize=10, spaceAfter=2)))
    story.append(Spacer(1, 0.3*cm))

    # ── Tabla resumen (igual que recibo ordinario) ──
    resumen_data = [
        ["Obra", obra_desc],
        ["Concepto", cuota_label],
        ["TOTAL A PAGAR", _fmt(monto)],
    ]
    if estado == "PAGADO":
        fp = fecha_pago
        try:
            from datetime import datetime as _dt
            fp = _dt.strptime(fecha_pago, "%Y-%m-%d").strftime("%d/%m/%Y")
        except: pass
        resumen_data.append(["ABONADO", _fmt(monto)])
        resumen_data.append(["SALDO", "—"])

    res_t = Table(resumen_data, colWidths=[8*cm, 5*cm])
    total_row_idx = 2
    res_style = [
        ("FONTSIZE",(0,0),(-1,-1),9),
        ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
        ("TOPPADDING",(0,0),(-1,-1),4), ("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("LEFTPADDING",(0,0),(0,-1),6),
        ("ALIGN",(1,0),(1,-1),"RIGHT"), ("RIGHTPADDING",(1,0),(1,-1),6),
        ("ROWBACKGROUNDS",(0,0),(-1,total_row_idx-1),[colors.white, colors.HexColor("#f5f5f5")]),
        ("FONTNAME",(0,total_row_idx),(-1,total_row_idx),"Helvetica-Bold"),
        ("FONTSIZE",(0,total_row_idx),(-1,total_row_idx),10),
        ("BACKGROUND",(0,total_row_idx),(-1,total_row_idx),colors.HexColor("#fff3cd")),
        ("TEXTCOLOR",(1,total_row_idx),(1,total_row_idx),c_rojo),
    ]
    if estado == "PAGADO":
        res_style.append(("TEXTCOLOR",(1,total_row_idx+1),(1,total_row_idx+1),c_verde))
        res_style.append(("FONTNAME",(0,total_row_idx+1),(-1,total_row_idx+1),"Helvetica-Bold"))
    res_t.setStyle(TableStyle(res_style))
    story.append(res_t)
    story.append(Spacer(1, 0.4*cm))

    # ── Estado ──
    if estado == "PAGADO":
        fp = fecha_pago
        try:
            from datetime import datetime as _dt
            fp = _dt.strptime(fecha_pago, "%Y-%m-%d").strftime("%d/%m/%Y")
        except: pass
        story.append(Paragraph(
            f'<font color="#196619"><b>✓ PAGADO el {fp}</b></font>',
            st("pagado", fontSize=11, alignment=TA_CENTER, spaceAfter=4)))
    else:
        story.append(Paragraph(
            "<b>PENDIENTE DE PAGO</b>",
            st("pend", fontSize=11, alignment=TA_CENTER, textColor=c_rojo)))
        if dias_cobro or horario_cobro or dir_cobro:
            story.append(Spacer(1, 0.3*cm))
            cobro_info = []
            if dias_cobro: cobro_info.append(f"Días: {dias_cobro}")
            if horario_cobro: cobro_info.append(f"Horario: {horario_cobro}")
            if dir_cobro: cobro_info.append(f"Lugar: {dir_cobro}")
            story.append(Paragraph("  |  ".join(cobro_info), st("cob", fontSize=8, textColor=colors.HexColor("#555555"), alignment=TA_CENTER)))
        story.append(Spacer(1, 1.0*cm))
        story.append(HRFlowable(width="60%", thickness=0.5, color=c_negro))
        story.append(Spacer(1, 0.1*cm))
        story.append(Paragraph("Firma / Sello", st("firma", fontSize=8, textColor=colors.HexColor("#555555"), alignment=TA_CENTER)))

    # ── Pie ──
    story.append(Spacer(1, 0.6*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc")))
    story.append(Spacer(1, 0.1*cm))
    pie = [edificio]
    if admin: pie.append(f"Adm.: {admin}")
    if telefono: pie.append(f"Tel: {telefono}")
    if email: pie.append(email)
    story.append(Paragraph(" · ".join(pie), st("pie", fontSize=7, textColor=colors.HexColor("#555555"), alignment=TA_CENTER)))

    doc.build(story)
    return buffer.getvalue()


def generar_pdf_resumen_obra(obra: dict, config: dict, logo_bytes: bytes = None) -> bytes:
    """Resumen general de expensa extraordinaria. Landscape A4, estilo resumen de liquidación."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=landscape(A4),
                            rightMargin=1.2*cm, leftMargin=1.2*cm,
                            topMargin=1.2*cm, bottomMargin=1.2*cm)

    c_azul  = colors.HexColor("#1a3a5c")
    c_verde = colors.HexColor("#196619")
    c_rojo  = colors.HexColor("#c00000")
    c_ambar = colors.HexColor("#fff3cd")
    c_gris  = colors.HexColor("#f5f5f5")

    def st(name, **kw):
        defaults = {"fontName": "Helvetica", "fontSize": 8, "textColor": colors.black}
        defaults.update(kw)
        return ParagraphStyle(name, **defaults)

    edificio = config.get("edificio_nombre", "EDIFICIO")
    admin    = config.get("administrador", "")

    meses_es = ["","enero","febrero","marzo","abril","mayo","junio",
                "julio","agosto","septiembre","octubre","noviembre","diciembre"]
    def _ml(p):
        try: return f"{meses_es[int(p[5:7])].capitalize()} {p[:4]}"
        except: return p or "—"

    cuotas   = obra.get("cuotas", [])
    story    = []

    # ── Título ──
    logo_img = _make_logo_image(logo_bytes, max_height_cm=1.2)
    tit_par  = Paragraph(
        f"RESUMEN EXPENSA EXTRAORDINARIA — {edificio.upper()}",
        st("tit", fontSize=12, fontName="Helvetica-Bold", alignment=TA_CENTER, textColor=c_azul))
    if logo_img:
        tt = Table([[logo_img, tit_par, ""]], colWidths=[2*cm, 25*cm, 2*cm])
        tt.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"MIDDLE")]))
        story.append(tt)
    else:
        story.append(tit_par)
    story.append(Spacer(1, 0.3*cm))

    # ── Info obra ──
    label_est = {"PRESUPUESTANDO":"Presupuestando","ADJUDICADA":"Adjudicada",
                 "EN_EJECUCION":"En ejecución","TERMINADA":"Terminada"}
    info_data = [
        [Paragraph("<b>Obra:</b>", st("il")), Paragraph(obra.get("descripcion",""), st("iv")),
         Paragraph("<b>Estado:</b>", st("il")), Paragraph(label_est.get(obra.get("estado",""),"—"), st("iv")),
         Paragraph("<b>Total:</b>", st("il")), Paragraph(_fmt(obra.get("importe_total",0)), st("iv", fontName="Helvetica-Bold", textColor=c_azul))],
        [Paragraph("<b>Proveedor:</b>", st("il")), Paragraph(obra.get("proveedor_nombre","—"), st("iv")),
         Paragraph("<b>Financiación:</b>", st("il")),
         Paragraph({"EXPENSAS":"Expensa extraordinaria","FONDO_RESERVA":"Fondo de Reserva","MIXTO":"Mixto"}.get(obra.get("financiacion",""),"—"), st("iv")),
         "", ""],
    ]
    info_t = Table(info_data, colWidths=[2.5*cm, 7*cm, 2.5*cm, 5*cm, 2*cm, 4*cm])
    info_t.setStyle(TableStyle([
        ("FONTSIZE",(0,0),(-1,-1),8), ("TOPPADDING",(0,0),(-1,-1),2), ("BOTTOMPADDING",(0,0),(-1,-1),2),
        ("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#f0f4f8")),
        ("BOX",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
    ]))
    story.append(info_t)
    story.append(Spacer(1, 0.4*cm))

    # ── Tabla de cuotas ──
    story.append(Paragraph("PLAN DE CUOTAS", st("st", fontName="Helvetica-Bold", fontSize=9, textColor=c_azul, spaceAfter=4)))
    cq_header = [["N°", "Descripción", "Monto", "Período", "Cobrado UF", "Pendiente UF", "Estado"]]
    cq_rows = []
    total_monto = total_cobrado = 0.0
    for c in cuotas:
        cobros = c.get("cobros", [])
        cobrado = sum(cb["monto"] for cb in cobros if cb["estado"] == "PAGADO")
        pend    = sum(cb["monto"] for cb in cobros if cb["estado"] == "PENDIENTE")
        total_monto   += c["monto"]
        total_cobrado += cobrado
        periodo_c = cobros[0].get("periodo","—") if cobros else "—"
        estado_c = "✓ Cobrada" if c["cobrada"] and not pend else ("Parcial" if cobrado > 0 else ("Distribuida" if c["cobrada"] else "Pendiente"))
        lbl = c.get("descripcion_cuota") or ("Anticipo" if c["numero"] == 0 else f"Cuota {c['numero']}")
        cq_rows.append([
            "A" if c["numero"] == 0 else str(c["numero"]),
            lbl,
            _fmt(c["monto"]),
            _ml(periodo_c) if periodo_c != "—" else "—",
            _fmt(cobrado) if cobrado else "—",
            _fmt(pend) if pend else "—",
            estado_c,
        ])
    cq_rows.append(["", "TOTAL", _fmt(total_monto), "", _fmt(total_cobrado), _fmt(total_monto - total_cobrado), ""])
    cq_data = cq_header + cq_rows
    cq_w = [1*cm, 5*cm, 3*cm, 3.5*cm, 3*cm, 3*cm, 2.5*cm]
    cq_t = Table(cq_data, colWidths=cq_w)
    cq_style = [
        ("BACKGROUND",(0,0),(-1,0),c_azul), ("TEXTCOLOR",(0,0),(-1,0),colors.white),
        ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"), ("FONTSIZE",(0,0),(-1,-1),8),
        ("ALIGN",(2,0),(-1,-1),"RIGHT"), ("ALIGN",(0,0),(1,-1),"LEFT"),
        ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
        ("TOPPADDING",(0,0),(-1,-1),3), ("BOTTOMPADDING",(0,0),(-1,-1),3),
        ("ROWBACKGROUNDS",(0,1),(-1,-2),[colors.white, c_gris]),
        ("FONTNAME",(0,-1),(-1,-1),"Helvetica-Bold"),
        ("BACKGROUND",(0,-1),(-1,-1),c_ambar),
    ]
    cq_t.setStyle(TableStyle(cq_style))
    story.append(cq_t)
    story.append(Spacer(1, 0.4*cm))

    # ── Tabla por UF ──
    # Collect all cuota labels for columns
    cuota_labels = []
    for c in cuotas:
        lbl = c.get("descripcion_cuota") or ("Ant." if c["numero"] == 0 else f"C{c['numero']}")
        cuota_labels.append((c["id"], lbl))

    # Build UF dict: unidad -> {cuota_id: cobro}
    uf_data = {}  # unidad -> {"propietario": ..., cuota_id: {monto, estado}}
    for c in cuotas:
        for cb in c.get("cobros", []):
            u = cb["unidad"]
            if u not in uf_data:
                uf_data[u] = {"propietario": cb.get("propietario","") or cb.get("inquilino","") or u}
            uf_data[u][c["id"]] = cb

    if uf_data:
        story.append(Paragraph("DETALLE POR UNIDAD FUNCIONAL", st("st2", fontName="Helvetica-Bold", fontSize=9, textColor=c_azul, spaceAfter=4)))
        uf_header = [["UF", "Propietario"] + [lbl for _, lbl in cuota_labels] + ["Total", "Cobrado", "Pendiente"]]
        uf_rows = []
        for unidad in sorted(uf_data.keys()):
            d = uf_data[unidad]
            row_monto = row_cobrado = 0.0
            row = ["UF " + unidad, d["propietario"][:20]]
            for cid, _ in cuota_labels:
                cb = d.get(cid)
                if cb:
                    m = cb["monto"]
                    row_monto += m
                    if cb["estado"] == "PAGADO": row_cobrado += m
                    row.append(_fmt(m))
                else:
                    row.append("—")
            row += [_fmt(row_monto), _fmt(row_cobrado),
                    _fmt(row_monto - row_cobrado) if row_monto - row_cobrado > 0 else "—"]
            uf_rows.append(row)
        uf_all = uf_header + uf_rows
        n_cuota_cols = len(cuota_labels)
        col_w_base = 1.5*cm
        col_w_prov = 4.5*cm
        total_w = 29*cm - col_w_base - col_w_prov - 3 * 2.2*cm  # remaining for cuota cols
        col_w_c = max(1.5*cm, total_w / max(n_cuota_cols, 1))
        uf_widths = [col_w_base, col_w_prov] + [col_w_c] * n_cuota_cols + [2.2*cm, 2.2*cm, 2.2*cm]
        uf_t = Table(uf_all, colWidths=uf_widths)
        uf_sty = [
            ("BACKGROUND",(0,0),(-1,0),c_azul), ("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"), ("FONTSIZE",(0,0),(-1,-1),7),
            ("ALIGN",(2,0),(-1,-1),"RIGHT"), ("ALIGN",(0,0),(1,-1),"LEFT"),
            ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
            ("TOPPADDING",(0,0),(-1,-1),2), ("BOTTOMPADDING",(0,0),(-1,-1),2),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white, c_gris]),
        ]
        uf_t.setStyle(TableStyle(uf_sty))
        story.append(uf_t)
        story.append(Spacer(1, 0.4*cm))

    # ── Facturas al proveedor ──
    facturas = obra.get("facturas_proveedor", [])
    if facturas:
        story.append(Paragraph("FACTURAS AL PROVEEDOR", st("st3", fontName="Helvetica-Bold", fontSize=9, textColor=c_azul, spaceAfter=4)))
        fac_header = [["Fecha", "N° Factura", "Proveedor", "Descripción", "Importe", "Estado"]]
        fac_rows = []
        total_fac = total_pag = 0.0
        for f in facturas:
            total_fac += f["importe"]
            if f["estado"] == "PAGADA": total_pag += f["importe"]
            fac_rows.append([
                f["fecha"] or "—",
                f["numero_factura"] or "—",
                f["proveedor_nombre"][:20],
                f["descripcion"][:25],
                _fmt(f["importe"]),
                f["estado"],
            ])
        fac_rows.append(["", "", "", "TOTAL", _fmt(total_fac), ""])
        fac_all = fac_header + fac_rows
        fac_w = [2.5*cm, 2.5*cm, 5*cm, 5*cm, 3*cm, 2.5*cm]
        fac_t = Table(fac_all, colWidths=fac_w)
        fac_t.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),c_azul), ("TEXTCOLOR",(0,0),(-1,0),colors.white),
            ("FONTNAME",(0,0),(-1,0),"Helvetica-Bold"), ("FONTSIZE",(0,0),(-1,-1),8),
            ("ALIGN",(4,0),(5,-1),"RIGHT"), ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
            ("TOPPADDING",(0,0),(-1,-1),3), ("BOTTOMPADDING",(0,0),(-1,-1),3),
            ("ROWBACKGROUNDS",(0,1),(-1,-2),[colors.white, c_gris]),
            ("FONTNAME",(0,-1),(-1,-1),"Helvetica-Bold"), ("BACKGROUND",(0,-1),(-1,-1),c_ambar),
        ]))
        story.append(fac_t)
        story.append(Spacer(1, 0.3*cm))

        # Balance
        total_cob_uf = sum(
            sum(cb["monto"] for cb in c.get("cobros",[]) if cb["estado"]=="PAGADO")
            for c in cuotas)
        bal_data = [
            ["Total cobrado a las UF:", _fmt(total_cob_uf)],
            ["Total pagado al proveedor:", _fmt(total_pag)],
            ["Saldo en caja (obra):", _fmt(total_cob_uf - total_pag)],
        ]
        bal_t = Table(bal_data, colWidths=[6*cm, 3*cm])
        bal_t.setStyle(TableStyle([
            ("FONTSIZE",(0,0),(-1,-1),8), ("ALIGN",(1,0),(1,-1),"RIGHT"),
            ("FONTNAME",(0,-1),(-1,-1),"Helvetica-Bold"),
            ("BACKGROUND",(0,-1),(-1,-1),c_ambar),
            ("GRID",(0,0),(-1,-1),0.3,colors.HexColor("#cccccc")),
            ("TOPPADDING",(0,0),(-1,-1),3), ("BOTTOMPADDING",(0,0),(-1,-1),3),
        ]))
        story.append(bal_t)

    # ── Pie ──
    story.append(Spacer(1, 0.4*cm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cccccc")))
    pie = [edificio]
    if admin: pie.append(f"Adm.: {admin}")
    story.append(Paragraph(" · ".join(pie), st("pie", fontSize=7, textColor=colors.HexColor("#555555"), alignment=TA_CENTER)))

    doc.build(story)
    return buffer.getvalue()
