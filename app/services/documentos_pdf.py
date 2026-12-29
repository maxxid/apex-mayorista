"""PDFs del mayorista: boleta de venta, remito y consolidado de carga.

reportlab es opcional: la app arranca sin él y el PDF falla con un mensaje claro
solo cuando se pide (mismo criterio que `analisis_precios_pdf`).
"""

from io import BytesIO
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from xml.sax.saxutils import escape

try:
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.units import mm
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import (
        BaseDocTemplate, Flowable, Frame, FrameBreak, KeepTogether, PageTemplate,
        SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
    )
    REPORTLAB_DISPONIBLE = True
except ImportError:  # pragma: no cover
    REPORTLAB_DISPONIBLE = False
    BaseDocTemplate = Flowable = object


class ReportlabNoDisponible(RuntimeError):
    pass


def _asegurar_reportlab():
    if not REPORTLAB_DISPONIBLE:
        raise ReportlabNoDisponible(
            "Los PDFs necesitan reportlab. Instalá con: pip install 'reportlab>=4.0'"
        )


def _ahora() -> datetime:
    """Hora argentina: el servidor trabaja en UTC."""
    return datetime.now(timezone.utc) - timedelta(hours=3)


def _celda(texto) -> "Paragraph":
    """Texto largo de una tabla: baja de renglón en vez de pisar la columna de al lado."""
    return Paragraph(escape(str(texto or "—")), _estilos()["celda"])


def _unidad_label(item) -> str:
    if (item.unidad_pedido or "unidad") != "bulto":
        return "u."
    unidades = int(getattr(getattr(item, "producto", None), "unidades_por_bulto", 1) or 1)
    return f"bulto x{unidades}" if unidades > 1 else "bulto"


def _money(valor) -> str:
    return "${:,.2f}".format(float(valor or 0)).replace(",", "X").replace(".", ",").replace("X", ".")


def _cantidad(valor) -> str:
    numero = float(valor or 0)
    return f"{numero:g}"


@lru_cache(maxsize=1)
def _estilos():
    base = getSampleStyleSheet()
    return {
        "titulo": ParagraphStyle("titulo", parent=base["Title"], fontSize=16, leading=20),
        "normal": base["Normal"],
        "celda": ParagraphStyle("celda", parent=base["Normal"], fontSize=8.5, leading=10),
        "a5": ParagraphStyle("a5", parent=base["Normal"], fontSize=8, leading=9.5),
        "a5_derecha": ParagraphStyle("a5_derecha", parent=base["Normal"], fontSize=8.5, leading=11, alignment=2),
        "a5_titulo": ParagraphStyle("a5_titulo", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11, leading=15),
        "chico": ParagraphStyle("chico", parent=base["Normal"], fontSize=8, leading=10),
        "subtitulo": ParagraphStyle("subtitulo", parent=base["Heading2"], fontSize=11, leading=14),
    }


def _items_boleta(pedido):
    filas = []
    items = list(pedido.items or [])
    hay_entregas = any(float(item.cantidad_entregada or 0) > 0 for item in items)
    for item in items:
        entregada = float(item.cantidad_entregada or 0)
        if hay_entregas and entregada <= 0:
            continue
        cantidad = entregada if hay_entregas else float(item.cantidad or 0)
        filas.append({
            "producto": item.producto.nombre if item.producto else f"Producto {item.producto_id}",
            "unidad": _unidad_label(item),
            "cantidad": cantidad,
            "precio": float(item.precio_unitario or 0),
            "subtotal": round(cantidad * float(item.precio_unitario or 0), 2),
            "bonificacion": bool(item.es_bonificacion),
        })
    return filas


def _story_documento(titulo_doc, linea_numero, entidad, filas, total, firma=True, extra=None, descuento=0.0):
    """Elementos (platypus) de un comprobante: encabezado, cliente, ítems, total y firma."""
    estilos = _estilos()
    elementos = []
    elementos.append(Paragraph(titulo_doc, estilos["titulo"]))
    elementos.append(Paragraph(linea_numero, estilos["normal"]))
    elementos.append(Spacer(1, 4 * mm))

    cliente = getattr(entidad, "cliente", None)
    datos = [
        ["Cliente", _celda(cliente.nombre if cliente else None)],
        ["Documento", (cliente.numero_documento if cliente else "—") or "—"],
        ["Dirección", _celda(cliente.direccion if cliente else None)],
        ["Teléfono", (cliente.telefono if cliente else "—") or "—"],
    ]
    if extra:
        datos.extend(extra)
    tabla_info = Table(datos, colWidths=[35 * mm, 140 * mm])
    tabla_info.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#555555")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elementos.append(tabla_info)
    elementos.append(Spacer(1, 5 * mm))

    encabezado = ["Cant.", "Unidad", "Producto", "P. Unit.", "Subtotal"]
    cuerpo = [encabezado]
    for f in filas:
        nombre = f["producto"] + (" (bonificación)" if f.get("bonificacion") else "")
        cuerpo.append([
            _cantidad(f["cantidad"]), f["unidad"], _celda(nombre),
            _money(f["precio"]), _money(f["subtotal"]),
        ])
    tabla = Table(cuerpo, colWidths=[18 * mm, 18 * mm, 89 * mm, 25 * mm, 25 * mm], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
        ("ALIGN", (0, 0), (1, -1), "CENTER"),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elementos.append(tabla)
    elementos.append(Spacer(1, 4 * mm))
    descuento = max(0.0, float(descuento or 0))
    if descuento > 0:
        desc_tabla = Table(
            [["Descuento", "-" + _money(descuento)]],
            colWidths=[155 * mm, 20 * mm],
        )
        desc_tabla.setStyle(TableStyle([
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ALIGN", (1, 0), (1, 0), "RIGHT"),
            ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#555555")),
        ]))
        elementos.append(desc_tabla)
        elementos.append(Spacer(1, 2 * mm))
    total_final = max(0.0, float(total) - descuento)
    total_tabla = Table([["TOTAL", _money(total_final)]], colWidths=[155 * mm, 20 * mm])
    total_tabla.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 12),
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (1, 0), "RIGHT"),
        ("LINEABOVE", (0, 0), (-1, 0), 1, colors.black),
    ]))
    elementos.append(total_tabla)

    if firma:
        elementos.append(Spacer(1, 18 * mm))
        firma_tabla = Table([["Firma del cliente", "Aclaración"]], colWidths=[85 * mm, 85 * mm])
        firma_tabla.setStyle(TableStyle([
            ("LINEABOVE", (0, 0), (-1, 0), 0.6, colors.black),
            ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ALIGN", (0, 0), (-1, 0), "CENTER"),
            ("TOPPADDING", (0, 0), (-1, 0), 20),
        ]))
        elementos.append(firma_tabla)

    return elementos


def _documento(titulo_doc, numero, entidad, filas, total, firma=True, extra=None, descuento=0.0) -> bytes:
    _asegurar_reportlab()
    elementos = _story_documento(
        titulo_doc,
        f"N° {numero:06d} · {_ahora().strftime('%d/%m/%Y %H:%M')}",
        entidad, filas, total, firma=firma, extra=extra, descuento=descuento,
    )
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    doc.build(elementos)
    return buffer.getvalue()


def boleta_venta_pdf(pedido, numero, filas=None, descuento=None) -> bytes:
    filas = filas if filas is not None else _items_boleta(pedido)
    total = sum(f["subtotal"] for f in filas)
    if descuento is None:
        descuento = getattr(pedido, "descuento", 0)
    return _documento(
        "BOLETA DE VENTA", numero, pedido, filas, total,
        extra=[["Pedido", pedido.numero or "—"]],
        descuento=float(descuento or 0),
    )


def remito_pdf(pedido, numero, filas=None) -> bytes:
    filas = filas if filas is not None else _items_boleta(pedido)
    total = sum(f["subtotal"] for f in filas)
    return _documento(
        "REMITO / BOLETA DE ENTREGA", numero, pedido, filas, total,
        extra=[["Pedido", pedido.numero or "—"]],
    )


CONDICIONES_PAGO_PDF = {
    "CONTRA_ENTREGA": "Contra entrega",
    "CUENTA_CORRIENTE": "Cuenta corriente",
    "ANTICIPADO": "Anticipado",
}


def _pago_label(valor) -> str:
    if not valor:
        return "—"
    return CONDICIONES_PAGO_PDF.get(str(valor).upper(), str(valor))


# ── Dos A5 por hoja A4 ───────────────────────────────────────────────────
# Remitos y resumen se imprimen en A4 apaisada con dos medias hojas, para
# cortar al medio y gastar la mitad de papel.
ANCHO_A5 = 128  # mm útiles: 148,5 menos los márgenes


class _Documento(Flowable):
    """Marca invisible: desde acá las medias hojas son de este documento."""

    def __init__(self, nombre):
        super().__init__()
        self.nombre = nombre

    def wrap(self, *_):
        return 0, 0

    def draw(self):
        pass


class _DosPorHoja(BaseDocTemplate):
    """A4 apaisada con dos A5, línea de corte y "hoja 1 de 2" si no entra en una."""

    def __init__(self, archivo, totales=None, **kw):
        super().__init__(archivo, pagesize=landscape(A4), **kw)
        ancho, alto = landscape(A4)
        margen = 10 * mm
        medias = [
            Frame(x + margen, margen, ancho / 2 - 2 * margen, alto - 2 * margen,
                  leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
            for x in (0, ancho / 2)
        ]
        self.addPageTemplates(PageTemplate(id="a5x2", frames=medias, onPage=self._linea_de_corte))
        self.totales = totales or {}
        self.hojas = {}
        self.actual = None

    @staticmethod
    def _linea_de_corte(canvas, _doc):
        ancho, alto = landscape(A4)
        canvas.saveState()
        canvas.setDash(2, 4)
        canvas.setLineWidth(0.4)
        canvas.setStrokeColor(colors.HexColor("#AAAAAA"))
        canvas.line(ancho / 2, 0, ancho / 2, alto)
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, _Documento):
            self.actual = flowable.nombre

    def handle_frameEnd(self, resume=0):
        if self.actual:
            hoja = self.hojas[self.actual] = self.hojas.get(self.actual, 0) + 1
            total = self.totales.get(self.actual, 1)
            if total > 1:
                self.canv.saveState()
                self.canv.setFont("Helvetica", 7.5)
                self.canv.drawRightString(
                    self.frame._x1 + self.frame._width, 5 * mm,
                    f"{self.actual} · hoja {hoja} de {total}",
                )
                self.canv.restoreState()
        super().handle_frameEnd(resume)


def _tabla_a5(filas, anchos, *estilo):
    tabla = Table(filas, colWidths=[a * mm for a in anchos], repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3),
        ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
        *estilo,
    ]))
    return tabla


def _dato(etiqueta, valor) -> "Paragraph":
    texto = escape(str(valor or "—")).replace("\n", "<br/>")
    return Paragraph(f'<font color="#555555">{etiqueta}:</font> {texto}', _estilos()["a5"])


def _story_pedido_entrega(pedido):
    """Remito de un pedido en media hoja A4 (A5)."""
    estilos = _estilos()
    filas = _items_boleta(pedido)
    bruto = sum(f["subtotal"] for f in filas)
    descuento = max(0.0, float(getattr(pedido, "descuento", 0) or 0))
    cliente = getattr(pedido, "cliente", None)
    fecha_entrega = (
        pedido.fecha_entrega.strftime("%d/%m/%Y")
        if getattr(pedido, "fecha_entrega", None) else "Sin fecha"
    )
    numero = pedido.numero or "—"

    cabecera = Table([[
        Paragraph("REMITO / BOLETA DE ENTREGA", estilos["a5_titulo"]),
        Paragraph(
            f"<b>Pedido {escape(numero)}</b><br/>{_ahora().strftime('%d/%m/%Y %H:%M')}",
            estilos["a5_derecha"],
        ),
    ]], colWidths=[88 * mm, 40 * mm])
    cabecera.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 0.8, colors.black),
    ]))
    datos = [
        [_dato("Cliente", cliente.nombre if cliente else None), ""],
        [_dato("Dirección", cliente.direccion if cliente else None), ""],
        [_dato("Documento", cliente.numero_documento if cliente else None),
         _dato("Teléfono", cliente.telefono if cliente else None)],
        [_dato("Zona", getattr(getattr(cliente, "zona", None), "nombre", None)),
         _dato("Vendedor", getattr(getattr(pedido, "preventista", None), "nombre", None))],
        [_dato("Pago", _pago_label(getattr(pedido, "condicion_pago", None))),
         _dato("Entrega", fecha_entrega)],
    ]
    anchas = [0, 1]
    if (getattr(pedido, "observaciones", None) or "").strip():
        anchas.append(len(datos))
        datos.append([_dato("Observaciones", pedido.observaciones.strip()), ""])
    info = Table(datos, colWidths=[ANCHO_A5 / 2 * mm] * 2)
    info.setStyle(TableStyle([
        ("LEFTPADDING", (0, 0), (-1, -1), 0), ("RIGHTPADDING", (0, 0), (-1, -1), 2),
        ("TOPPADDING", (0, 0), (-1, -1), 0.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 1),
        ("FONTSIZE", (0, 0), (-1, -1), 6), ("LEADING", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        *[("SPAN", (0, n), (1, n)) for n in anchas],
    ]))

    cuerpo = [["Cant.", "Unidad", "Producto", "P. Unit.", "Subtotal"]]
    for f in filas:
        nombre = f["producto"] + (" (bonificación)" if f.get("bonificacion") else "")
        cuerpo.append([
            _cantidad(f["cantidad"]), f["unidad"], Paragraph(escape(nombre), estilos["a5"]),
            _money(f["precio"]), _money(f["subtotal"]),
        ])
    tabla = _tabla_a5(
        cuerpo, [11, 17, 54, 22, 24],
        ("ALIGN", (0, 0), (1, -1), "CENTER"), ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
    )

    totales = []
    if descuento > 0:
        totales.append(["Descuento", "-" + _money(descuento)])
    totales.append(["TOTAL", _money(max(0.0, bruto - descuento))])
    total_tabla = Table(totales, colWidths=[88 * mm, 40 * mm])
    total_tabla.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 8.5), ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ("FONTSIZE", (0, -1), (-1, -1), 11), ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, colors.black),
    ]))
    firma = Table([["Firma del cliente", "", "Aclaración"]], colWidths=[60 * mm, 8 * mm, 60 * mm])
    firma.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (0, 0), 0.6, colors.black), ("LINEABOVE", (2, 0), (2, 0), 0.6, colors.black),
        ("FONTSIZE", (0, 0), (-1, -1), 7.5), ("ALIGN", (0, 0), (-1, 0), "CENTER"),
    ]))
    return [
        _Documento(f"Pedido {numero}"),
        cabecera, Spacer(1, 2 * mm), info, Spacer(1, 2 * mm), tabla, Spacer(1, 2 * mm),
        # El total y la firma nunca quedan separados.
        KeepTogether([total_tabla, Spacer(1, 13 * mm), firma]),
    ]


def _story_resumen_pedidos(pedidos):
    """Resumen: listado de pedidos + totales por producto."""
    estilos = _estilos()
    total_general = sum(float(getattr(p, "total", 0) or 0) for p in pedidos)
    elementos = [
        _Documento("Resumen"),
        Paragraph("RESUMEN DE PEDIDOS CONFIRMADOS", estilos["a5_titulo"]),
        Paragraph(
            f"{len(pedidos)} pedido(s) · Total {_money(total_general)} · "
            f"{_ahora().strftime('%d/%m/%Y %H:%M')}",
            estilos["a5"],
        ),
        Spacer(1, 3 * mm),
    ]

    cuerpo = [["Pedido", "Cliente", "Zona", "Pago", "Ítems", "Total"]]
    for pedido in pedidos:
        cliente = getattr(pedido, "cliente", None)
        zona = getattr(getattr(cliente, "zona", None), "nombre", None)
        cuerpo.append([
            pedido.numero or "—",
            Paragraph(escape((cliente.nombre if cliente else None) or "—"), estilos["a5"]),
            Paragraph(escape(zona or "—"), estilos["a5"]),
            Paragraph(_pago_label(getattr(pedido, "condicion_pago", None)), estilos["a5"]),
            str(len(pedido.items or [])),
            _money(getattr(pedido, "total", 0)),
        ])
    cuerpo.append(["", "", "", "", "TOTAL", _money(total_general)])
    elementos.append(_tabla_a5(
        cuerpo, [16, 38, 19, 17, 12, 26],
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#F5F5F5")),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("ALIGN", (4, 0), (-1, -1), "RIGHT"),
    ))

    # Totales por producto para preparar la mercadería de todos los pedidos.
    totales = {}
    for pedido in pedidos:
        for item in (pedido.items or []):
            producto = getattr(item, "producto", None)
            nombre = producto.nombre if producto else f"Producto {item.producto_id}"
            if item.es_bonificacion:
                nombre += " (bonificación)"
            clave = (nombre, item.producto_id, _unidad_label(item))
            totales[clave] = totales.get(clave, 0.0) + float(item.cantidad or 0)
    if totales:
        cuerpo_prod = [["Producto", "Cantidad", "Unidad"]]
        for clave in sorted(totales, key=lambda k: (k[0].casefold(), k[1], k[2])):
            cuerpo_prod.append([
                Paragraph(escape(clave[0]), estilos["a5"]), _cantidad(totales[clave]), clave[2],
            ])
        elementos += [
            Spacer(1, 4 * mm),
            Paragraph("Productos a preparar", estilos["subtitulo"]),
            Spacer(1, 1 * mm),
            _tabla_a5(cuerpo_prod, [90, 18, 20], ("ALIGN", (1, 0), (-1, -1), "RIGHT")),
        ]
    return elementos


def pedidos_confirmados_pdf(pedidos, incluir_resumen: bool = False) -> bytes:
    """PDF único con el remito de cada pedido, dos por hoja A4 (A5 cada uno).

    Con ``incluir_resumen`` agrega primero el resumen (listado de pedidos con
    totales y productos a preparar). Cada documento empieza en su media hoja.
    """
    _asegurar_reportlab()
    if not pedidos:
        raise ValueError("No hay pedidos para incluir en el PDF")

    def armar(totales):
        documentos = [_story_resumen_pedidos(pedidos)] if incluir_resumen else []
        documentos += [_story_pedido_entrega(p) for p in pedidos]
        elementos = []
        for i, documento in enumerate(documentos):
            if i > 0:
                elementos.append(FrameBreak())
            elementos.extend(documento)
        buffer = BytesIO()
        doc = _DosPorHoja(buffer, totales=totales, title="Pedidos confirmados")
        doc.build(elementos)
        return doc.hojas, buffer.getvalue()

    hojas, pdf = armar(None)
    if any(n > 1 for n in hojas.values()):
        pdf = armar(hojas)[1]  # segunda pasada: ya se sabe el "de cuántas"
    return pdf


def consolidado_carga_pdf(reparto, filas) -> bytes:
    _asegurar_reportlab()
    estilos = _estilos()
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4,
        leftMargin=15 * mm, rightMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
    )
    elementos = [Paragraph("CONSOLIDADO DE CARGA", estilos["titulo"])]
    fecha = reparto.fecha.strftime("%d/%m/%Y") if reparto.fecha else "—"
    zona = reparto.zona.nombre if reparto.zona else "Sin zona"
    repartidor = reparto.repartidor.nombre if reparto.repartidor else "Sin repartidor"
    elementos.append(Paragraph(
        f"Reparto #{reparto.id} · {fecha} · {zona} · {repartidor}", estilos["normal"]
    ))
    elementos.append(Spacer(1, 5 * mm))

    es_rubro = bool(filas) and "rubro" in filas[0] and "producto_nombre" not in filas[0]
    if es_rubro:
        encabezado = ["Rubro", "Productos", "Unidades"]
        cuerpo = [encabezado]
        for f in filas:
            cuerpo.append([f.get("rubro") or "—", str(len(f.get("productos") or [])), _cantidad(f.get("cantidad_unidades"))])
        widths = [80 * mm, 40 * mm, 40 * mm]
    else:
        encabezado = ["Producto", "Rubro", "Unidades", "Bultos", "Stock", "Falta"]
        cuerpo = [encabezado]
        for f in filas:
            bultos = f"{f.get('cantidad_bultos', 0)} b + {_cantidad(f.get('unidades_sueltas'))} u"
            cuerpo.append([
                _celda(f.get("producto_nombre")),
                _celda(f.get("rubro")),
                _cantidad(f.get("cantidad_unidades")),
                bultos,
                _cantidad(f.get("stock_actual")),
                _cantidad(f.get("faltante")),
            ])
        widths = [60 * mm, 35 * mm, 22 * mm, 28 * mm, 18 * mm, 18 * mm]

    tabla = Table(cuerpo, colWidths=widths, repeatRows=1)
    tabla.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EEEEEE")),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CCCCCC")),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    elementos.append(tabla)
    doc.build(elementos)
    return buffer.getvalue()
