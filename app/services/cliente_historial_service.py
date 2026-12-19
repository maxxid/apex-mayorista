"""Historial de pedidos de un cliente para la ficha de Autoventa.

Devuelve los pedidos del cliente (excepto borradores) con sus ítems, más un
resumen útil para el preventista: cantidad de pedidos, importe total, ticket
promedio, último pedido y productos más pedidos.
"""

from typing import Any

from sqlalchemy.orm import Session, selectinload

from app.models.cliente import Cliente
from app.models.pedido import Pedido
from app.models.producto import Producto


ESTADOS_ANULADOS = {"ANULADO"}


def _r2(valor) -> float:
    return round(float(valor or 0), 2)


def _iso(fecha) -> str | None:
    if fecha is None:
        return None
    return fecha.isoformat() if hasattr(fecha, "isoformat") else str(fecha)


def historial_cliente(
    db: Session,
    cliente: Cliente,
    limite: int = 50,
) -> dict[str, Any]:
    pedidos = (
        db.query(Pedido)
        .options(selectinload(Pedido.items))
        .filter(
            Pedido.cliente_id == cliente.id,
            Pedido.estado != "BORRADOR",
        )
        .order_by(Pedido.fecha_pedido.desc(), Pedido.id.desc())
        .all()
    )

    producto_ids: set[int] = set()
    for p in pedidos:
        for it in p.items:
            producto_ids.add(it.producto_id)
    nombres: dict[int, str] = {}
    if producto_ids:
        filas = (
            db.query(Producto.id, Producto.nombre)
            .filter(Producto.id.in_(producto_ids))
            .all()
        )
        nombres = {int(pid): nombre for pid, nombre in filas}

    validos = [p for p in pedidos if (p.estado or "").upper() not in ESTADOS_ANULADOS]
    importe_total = _r2(sum(float(p.total or 0) for p in validos))
    ticket_promedio = _r2(importe_total / len(validos)) if validos else 0.0
    ultimo = validos[0] if validos else None

    # Productos más pedidos: en cuántos pedidos válidos aparece y cuánto facturó.
    por_producto: dict[int, dict[str, Any]] = {}
    for p in validos:
        vistos_en_pedido: set[int] = set()
        for it in p.items:
            if it.es_bonificacion:
                continue
            pid = int(it.producto_id)
            fila = por_producto.setdefault(pid, {
                "producto_id": pid,
                "producto_nombre": nombres.get(pid, f"Producto {pid}"),
                "pedidos": 0,
                "importe": 0.0,
            })
            if pid not in vistos_en_pedido:
                fila["pedidos"] += 1
                vistos_en_pedido.add(pid)
            fila["importe"] = _r2(fila["importe"] + float(it.subtotal or 0))
    top_productos = sorted(
        por_producto.values(),
        key=lambda x: (-x["pedidos"], -x["importe"], (x["producto_nombre"] or "").lower()),
    )[:5]

    salida_pedidos = []
    for p in pedidos[:limite]:
        items = []
        for it in p.items:
            items.append({
                "producto_id": it.producto_id,
                "producto_nombre": nombres.get(it.producto_id, f"Producto {it.producto_id}"),
                "cantidad": float(it.cantidad or 0),
                "unidad_pedido": it.unidad_pedido or "unidad",
                "precio_unitario": _r2(it.precio_unitario),
                "descuento": _r2(it.descuento),
                "subtotal": _r2(it.subtotal),
                "es_bonificacion": bool(it.es_bonificacion),
                "oferta_info": it.oferta_info,
            })
        salida_pedidos.append({
            "id": p.id,
            "numero": p.numero,
            "fecha": _iso(p.fecha_entrega or p.fecha_pedido),
            "fecha_pedido": _iso(p.fecha_pedido),
            "fecha_entrega": _iso(p.fecha_entrega),
            "estado": p.estado,
            "origen": p.origen,
            "condicion_pago": p.condicion_pago,
            "subtotal": _r2(p.subtotal),
            "descuento": _r2(p.descuento),
            "total": _r2(p.total),
            "items": items,
        })

    return {
        "cliente_id": cliente.id,
        "cliente_nombre": cliente.nombre,
        "resumen": {
            "pedidos": len(validos),
            "importe_total": importe_total,
            "ticket_promedio": ticket_promedio,
            "ultimo_pedido": _iso((ultimo.fecha_entrega or ultimo.fecha_pedido) if ultimo else None),
        },
        "top_productos": top_productos,
        "pedidos": salida_pedidos,
        "total_historial": len(pedidos),
        "hay_mas": len(pedidos) > len(salida_pedidos),
    }
