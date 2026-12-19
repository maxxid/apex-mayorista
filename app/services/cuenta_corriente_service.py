"""Desglose de la deuda de cuenta corriente de un cliente.

El saldo del cliente es un total acumulado (ventas en cuenta corriente menos
cobros/abonos). No hay una tabla que ate cada pago a un pedido, así que para
mostrar de qué está armada la deuda se listan las ventas confirmadas en cuenta
corriente (con su pedido asociado, si lo tienen) y se imputan los pagos a los
documentos más antiguos (FIFO). El saldo real sigue siendo siempre
`Cliente.saldo_cta_corriente`; lo que devuelve este servicio es una apertura
explicativa del mismo.
"""

from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.models.cliente import Cliente
from app.models.pedido import Pedido
from app.models.producto import Producto
from app.models.venta import Venta


def _r2(valor) -> float:
    return round(float(valor or 0), 2)


def _iso(fecha) -> str | None:
    if fecha is None:
        return None
    return fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)


def _items_pedido(pedido: Pedido, nombres: dict[int, str]) -> list[dict[str, Any]]:
    items = []
    for i in pedido.items:
        items.append({
            "producto_id": i.producto_id,
            "producto_nombre": nombres.get(i.producto_id, f"Producto {i.producto_id}"),
            "cantidad": float(i.cantidad or 0),
            "unidad_pedido": i.unidad_pedido or "unidad",
            "precio_unitario": _r2(i.precio_unitario),
            "descuento": _r2(i.descuento),
            "subtotal": _r2(i.subtotal),
            "es_bonificacion": bool(i.es_bonificacion),
            "oferta_info": i.oferta_info,
        })
    return items


def _items_venta(venta: Venta, nombres: dict[int, str]) -> list[dict[str, Any]]:
    items = []
    for i in venta.items:
        items.append({
            "producto_id": i.producto_id,
            "producto_nombre": nombres.get(i.producto_id, f"Producto {i.producto_id}"),
            "cantidad": float(i.cantidad or 0),
            "unidad_pedido": i.unidad_pedido or "unidad",
            "precio_unitario": _r2(i.precio_unitario),
            "descuento": 0.0,
            "subtotal": _r2(i.subtotal),
            "es_bonificacion": False,
            "oferta_info": i.oferta_info,
        })
    return items


def desglose_deuda(db: Session, cliente: Cliente) -> dict[str, Any]:
    """Apertura de la deuda en cuenta corriente por pedidos/ventas."""
    ventas = (
        db.query(Venta)
        .options(selectinload(Venta.items))
        .filter(
            Venta.cliente_id == cliente.id,
            Venta.estado == "confirmada",
            Venta.medio_pago == "cta_corriente",
        )
        .order_by(Venta.fecha.asc(), Venta.id.asc())
        .all()
    )

    venta_ids = [v.id for v in ventas]
    pedidos = []
    if venta_ids:
        pedidos = (
            db.query(Pedido)
            .options(selectinload(Pedido.items))
            .filter(Pedido.venta_id.in_(venta_ids), Pedido.cliente_id == cliente.id)
            .all()
        )
    pedido_por_venta: dict[int, Pedido] = {}
    for p in pedidos:
        if p.venta_id is not None:
            pedido_por_venta.setdefault(int(p.venta_id), p)

    producto_ids: set[int] = set()
    for v in ventas:
        for i in v.items:
            producto_ids.add(i.producto_id)
    for p in pedidos:
        for i in p.items:
            producto_ids.add(i.producto_id)
    nombres: dict[int, str] = {}
    if producto_ids:
        filas = (
            db.query(Producto.id, Producto.nombre)
            .filter(Producto.id.in_(producto_ids))
            .all()
        )
        nombres = {int(pid): nombre for pid, nombre in filas}

    documentos: list[dict[str, Any]] = []
    for venta in ventas:
        total_venta = _r2(venta.total)
        pedido = pedido_por_venta.get(int(venta.id))
        # Un pedido con entrega parcial puede tener un total distinto a la venta
        # que lo originó; en ese caso los ítems confiables son los de la venta.
        pedido_coincide = (
            pedido is not None and abs(_r2(pedido.total) - total_venta) < 0.01
        )
        if pedido_coincide:
            items = _items_pedido(pedido, nombres)
            numero = pedido.numero
            tipo_documento = "PEDIDO"
            pedido_id = pedido.id
            fecha = pedido.fecha_entrega or pedido.fecha_pedido or venta.fecha
            origen = pedido.origen
            subtotal = _r2(pedido.subtotal)
            descuento = _r2(pedido.descuento)
        else:
            items = _items_venta(venta, nombres)
            numero = pedido.numero if pedido is not None else venta.numero
            tipo_documento = "PEDIDO" if pedido is not None else "VENTA"
            pedido_id = pedido.id if pedido is not None else None
            fecha = (
                (pedido.fecha_entrega or pedido.fecha_pedido)
                if pedido is not None else venta.fecha
            ) or venta.fecha
            origen = pedido.origen if pedido is not None else "VENTA"
            subtotal = _r2(venta.subtotal)
            descuento = _r2(venta.descuento)
        documentos.append({
            "tipo_documento": tipo_documento,
            "pedido_id": pedido_id,
            "venta_id": venta.id,
            "venta_numero": venta.numero,
            "numero": numero,
            "fecha": _iso(fecha),
            "origen": origen,
            "subtotal": subtotal,
            "descuento": descuento,
            "total": total_venta,
            "items": items,
        })

    saldo = _r2(cliente.saldo_cta_corriente)
    total_documentos = _r2(sum(d["total"] for d in documentos))
    pagos_aplicados = _r2(max(0.0, total_documentos - saldo))

    restante_pago = pagos_aplicados
    for doc in documentos:
        total = _r2(doc["total"])
        pagado = _r2(min(total, restante_pago))
        restante_pago = _r2(max(0.0, restante_pago - pagado))
        doc["pagado"] = pagado
        doc["pendiente"] = _r2(max(0.0, total - pagado))

    pendientes = [d for d in documentos if d["pendiente"] > 0.005]
    # Los más recientes primero para la pantalla; la imputación de pagos se
    # hizo desde el más antiguo.
    pendientes.reverse()

    saldo_sin_pedidos = _r2(max(0.0, saldo - total_documentos))
    return {
        "cliente_id": cliente.id,
        "cliente_nombre": cliente.nombre,
        "saldo": saldo,
        "limite_credito": _r2(cliente.limite_credito),
        "total_pedidos": total_documentos,
        "total_pendiente_pedidos": _r2(sum(d["pendiente"] for d in pendientes)),
        "saldo_sin_pedidos": saldo_sin_pedidos,
        "pagos_aplicados": pagos_aplicados,
        "pedidos": pendientes,
    }
