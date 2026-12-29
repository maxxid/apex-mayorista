"""Consolidado de carga de un reparto.

Es un **cálculo**, no una tabla: suma las unidades base de todos los pedidos del
reparto (incluidas las bonificaciones, que salen del depósito igual) y las
presenta agrupadas por producto, por producto+lote o por rubro.

Regla de oro: nunca se suman bultos entre productos distintos. Todo se agrega en
unidades base y, por producto, se deriva cuántos bultos y unidades sueltas son.
"""

from typing import Dict, List

from sqlalchemy.orm import Session

from app.models.lote import Lote
from app.models.pedido import PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido


# Repartos que ya tienen mercadería separada, por qué tan adelantados van.
AVANCE = {"EN_PREPARACION": 1, "CARGADO": 2, "EN_RUTA": 3}


def _unidades_por_bulto(producto: Producto) -> float:
    try:
        factor = float(producto.unidades_por_bulto or 1)
    except (TypeError, ValueError):
        factor = 1.0
    return factor if factor > 0 else 1.0


def _a_base(item: PedidoItem, producto: Producto) -> float:
    # Lo que falta cargar: descuenta lo ya entregado (remanente de una entrega
    # parcial). Antes de entregar, cantidad_entregada es 0.
    pendiente = float(item.cantidad or 0) - float(item.cantidad_entregada or 0)
    if pendiente <= 0:
        return 0.0
    if (item.unidad_pedido or "unidad") == "bulto":
        pendiente *= _unidades_por_bulto(producto)
    return pendiente


def _bultos_y_sueltas(total: float, factor: float):
    if factor > 1:
        bultos = int(total // factor)
        sueltas = round(total - bultos * factor, 2)
        return bultos, sueltas
    return 0, round(total, 2)


def _items_del_reparto(db: Session, reparto_id: int):
    filas = (
        db.query(PedidoItem, Producto, RepartoPedido.pedido_id)
        .join(RepartoPedido, RepartoPedido.pedido_id == PedidoItem.pedido_id)
        .join(Producto, Producto.id == PedidoItem.producto_id)
        .filter(RepartoPedido.reparto_id == reparto_id)
        .all()
    )
    return filas


def _base_por_producto(db: Session, reparto_id: int):
    """producto_id -> {unidades, pedidos: set, producto}"""
    acumulado: Dict[int, dict] = {}
    for item, producto, pedido_id in _items_del_reparto(db, reparto_id):
        dato = acumulado.setdefault(producto.id, {
            "unidades": 0.0,
            "pedidos": set(),
            "producto": producto,
        })
        dato["unidades"] += _a_base(item, producto)
        dato["pedidos"].add(pedido_id)
    return acumulado


def _en_otros_repartos(db: Session, reparto_id: int) -> Dict[int, float]:
    """Unidades base que ya se separaron para otros repartos.

    El stock baja recién al entregar: mientras tanto figura en el depósito, pero
    está en otro camión. Tiene prioridad el que va más adelantado y, si están
    igual, el que se armó primero.
    """
    propio = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if propio is None:
        return {}
    turno = (-AVANCE.get(propio.estado, 0), propio.id)
    filas = (
        db.query(PedidoItem, Producto, Reparto)
        .join(RepartoPedido, RepartoPedido.pedido_id == PedidoItem.pedido_id)
        .join(Reparto, Reparto.id == RepartoPedido.reparto_id)
        .join(Producto, Producto.id == PedidoItem.producto_id)
        .filter(
            Reparto.id != reparto_id,
            Reparto.origen != "AUTOVENTA",
            Reparto.estado.in_(tuple(AVANCE)),
            RepartoPedido.estado_entrega == "PENDIENTE",
        )
        .all()
    )
    total: Dict[int, float] = {}
    for item, producto, otro in filas:
        if (-AVANCE[otro.estado], otro.id) > turno:
            continue
        total[producto.id] = total.get(producto.id, 0.0) + _a_base(item, producto)
    return total


def _fila_producto(producto: Producto, unidades: float, pedidos: int, en_otros: float = 0.0) -> dict:
    factor = _unidades_por_bulto(producto)
    bultos, sueltas = _bultos_y_sueltas(unidades, factor)
    stock = float(producto.stock_actual or 0)
    controla = producto.controla_stock is not False
    faltante = round(max(0.0, unidades - max(0.0, stock - en_otros)), 2) if controla else 0.0
    return {
        "producto_id": producto.id,
        "producto_nombre": producto.nombre,
        "marca": producto.marca,
        "rubro": producto.categoria.nombre if producto.categoria else "Sin rubro",
        "unidad_venta": producto.tipo_venta,
        "cantidad_unidades": round(unidades, 2),
        "cantidad_bultos": bultos,
        "unidades_sueltas": sueltas,
        "unidades_por_bulto": factor,
        "stock_actual": round(stock, 2),
        "en_otros_repartos": round(en_otros, 2),
        "faltante": faltante,
        "pedidos_count": pedidos,
    }


def _por_producto(db: Session, reparto_id: int) -> List[dict]:
    acumulado = _base_por_producto(db, reparto_id)
    otros = _en_otros_repartos(db, reparto_id)
    filas = [
        _fila_producto(dato["producto"], dato["unidades"], len(dato["pedidos"]),
                       otros.get(dato["producto"].id, 0.0))
        for dato in acumulado.values()
    ]
    return sorted(filas, key=lambda f: (f["producto_nombre"] or "").lower())


def _por_rubro(db: Session, reparto_id: int) -> List[dict]:
    productos = _por_producto(db, reparto_id)
    rubros: Dict[str, dict] = {}
    for fila in productos:
        rubro = fila["rubro"] or "Sin rubro"
        grupo = rubros.setdefault(rubro, {
            "rubro": rubro,
            "cantidad_unidades": 0.0,
            "pedidos_count": 0,
            "productos": [],
        })
        grupo["cantidad_unidades"] += fila["cantidad_unidades"]
        grupo["pedidos_count"] = max(grupo["pedidos_count"], fila["pedidos_count"])
        grupo["productos"].append(fila)
    salida = []
    for grupo in rubros.values():
        grupo["cantidad_unidades"] = round(grupo["cantidad_unidades"], 2)
        salida.append(grupo)
    return sorted(salida, key=lambda g: (g["rubro"] or "").lower())


def _por_producto_lote(db: Session, reparto_id: int) -> List[dict]:
    acumulado = _base_por_producto(db, reparto_id)
    otros = _en_otros_repartos(db, reparto_id)
    filas: List[dict] = []
    for dato in acumulado.values():
        producto = dato["producto"]
        en_otros = otros.get(producto.id, 0.0)
        faltante = _fila_producto(producto, dato["unidades"], 0, en_otros)["faltante"]
        propias = len(filas)
        restante = round(dato["unidades"], 2)
        lotes = (
            db.query(Lote)
            .filter(Lote.producto_id == producto.id, Lote.activo == True)
            .order_by(Lote.fecha_vencimiento.is_(None), Lote.fecha_vencimiento.asc(), Lote.id.asc())
            .all()
        )
        for lote in lotes:
            if restante <= 0:
                break
            disponible_lote = float(lote.cantidad_actual or 0)
            tomar = min(disponible_lote, restante)
            if tomar <= 0:
                continue
            fila = _fila_producto(producto, tomar, len(dato["pedidos"]))
            fila["lote_id"] = lote.id
            fila["lote_codigo"] = lote.codigo_lote
            fila["fecha_vencimiento"] = (
                lote.fecha_vencimiento.isoformat() if lote.fecha_vencimiento else None
            )
            filas.append(fila)
            restante = round(restante - tomar, 2)
        if restante > 0:
            fila = _fila_producto(producto, restante, len(dato["pedidos"]))
            fila["lote_id"] = None
            fila["lote_codigo"] = None
            fila["fecha_vencimiento"] = None
            filas.append(fila)
        # Lo que falta es del producto, no de cada lote: va una sola vez.
        for i, fila in enumerate(filas[propias:]):
            fila["en_otros_repartos"] = round(en_otros, 2)
            fila["faltante"] = faltante if i == len(filas) - propias - 1 else 0.0
    return sorted(filas, key=lambda f: (f["producto_nombre"] or "").lower())


def calcular(db: Session, reparto_id: int, agrupar_por: str = "producto") -> List[dict]:
    """Filas del consolidado de carga del reparto."""
    agrupamiento = (agrupar_por or "producto").lower()
    if agrupamiento == "rubro":
        return _por_rubro(db, reparto_id)
    if agrupamiento == "producto_lote":
        return _por_producto_lote(db, reparto_id)
    return _por_producto(db, reparto_id)


def faltantes(db: Session, reparto_id: int) -> List[dict]:
    """Productos cuyo total a cargar supera el stock en mano."""
    return [f for f in _por_producto(db, reparto_id) if (f.get("faltante") or 0) > 0]
