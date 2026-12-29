"""Servicio de Stock: movimientos y consultas de inventario.

Regla de negocio: el stock nunca se modifica directamente.
Siempre se registra un MovimientoStock que actualiza el saldo.

A partir de Lotes/FEFO, el stock del producto se mantiene como cache derivado
de la suma de `lotes.cantidad_actual`. Ver `lote_service` para las operaciones
que crean/consumen stock de manera FEFO.
"""

from typing import Optional, List, Tuple
from sqlalchemy import and_, or_, func, case
from sqlalchemy.orm import Session
from app.models.producto import Producto
from app.models.movimiento_stock import MovimientoStock
from app.models.pedido import Pedido, PedidoItem


# Estados de pedido que reservan stock (ATP): confirmados y todavía no entregados.
ESTADOS_COMPROMETIDOS = ("CONFIRMADO", "PREPARADO", "EN_RUTA")


def _query_comprometido(db: Session, producto_ids=None):
    factor = func.coalesce(Producto.unidades_por_bulto, 1)
    pendiente = PedidoItem.cantidad - func.coalesce(PedidoItem.cantidad_entregada, 0)
    en_base = case(
        (PedidoItem.unidad_pedido == "bulto", pendiente * factor),
        else_=pendiente,
    )
    query = (
        db.query(PedidoItem.producto_id, func.sum(en_base).label("comprometido"))
        .join(Pedido, Pedido.id == PedidoItem.pedido_id)
        .join(Producto, Producto.id == PedidoItem.producto_id)
        .filter(Pedido.estado.in_(ESTADOS_COMPROMETIDOS))
    )
    if producto_ids:
        query = query.filter(PedidoItem.producto_id.in_(producto_ids))
    return query.group_by(PedidoItem.producto_id)


def comprometido(db: Session, producto_id: int) -> float:
    """Unidades base comprometidas en pedidos confirmados y no entregados."""
    valor = _query_comprometido(db, [producto_id]).first()
    return float(valor[1]) if valor else 0.0


def disponible(db: Session, producto_id: int) -> float:
    """Stock en mano menos lo comprometido en pedidos."""
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        return 0.0
    return float(producto.stock_actual or 0) - comprometido(db, producto_id)


def proyectado(db: Session, producto_id: int) -> float:
    """Disponible más el stock en tránsito (mercadería comprada, no recibida)."""
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if producto is None:
        return 0.0
    return disponible(db, producto_id) + float(producto.stock_transito or 0)


def disponible_bulk(db: Session, producto_ids) -> dict:
    """Mapa producto_id -> (disponible, proyectado) en dos queries, sin N+1."""
    ids = [pid for pid in (producto_ids or []) if pid is not None]
    if not ids:
        return {}
    comprometidos = {
        pid: float(total or 0)
        for pid, total in _query_comprometido(db, ids).all()
    }
    filas = (
        db.query(Producto.id, Producto.stock_actual, Producto.stock_transito)
        .filter(Producto.id.in_(ids))
        .all()
    )
    resultado = {}
    for pid, stock_actual, stock_transito in filas:
        disp = float(stock_actual or 0) - comprometidos.get(pid, 0.0)
        resultado[pid] = (disp, disp + float(stock_transito or 0))
    return resultado


def ajustar_stock(
    db: Session,
    producto_id: int,
    cantidad: float,
    tipo: str,
    usuario_id: int,
    referencia_tipo: str = "ajuste_manual",
    referencia_id: Optional[int] = None,
    notas: Optional[str] = None,
    permitir_negativo: bool = False,
) -> MovimientoStock:
    """Ajusta el stock directo (sin pasar por lotes). Reservado para migraciones
    y casos donde aún no hay sistema de lotes. En operación normal usar
    `ajustar_stock_por_lote` o `lote_service`.
    """
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise ValueError(f"Producto {producto_id} no encontrado")

    stock_anterior = producto.stock_actual
    stock_resultante = stock_anterior + cantidad

    if stock_resultante < 0 and not permitir_negativo:
        raise ValueError(
            f"Stock insuficiente: actual={stock_anterior}, "
            f"intentando descontar={abs(cantidad)}"
        )

    movimiento = MovimientoStock(
        producto_id=producto_id,
        tipo=tipo,
        cantidad=abs(cantidad) if cantidad < 0 else cantidad,
        stock_anterior=stock_anterior,
        stock_resultante=stock_resultante,
        referencia_tipo=referencia_tipo,
        referencia_id=referencia_id,
        usuario_id=usuario_id,
        notas=notas,
    )
    db.add(movimiento)

    producto.stock_actual = stock_resultante

    db.commit()
    db.refresh(movimiento)

    return movimiento


def ajustar_stock_por_lote(
    db: Session,
    producto_id: int,
    cantidad_delta: float,
    tipo: str,
    usuario_id: int,
    referencia_tipo: str = "ajuste_manual",
    referencia_id: Optional[int] = None,
    notas: Optional[str] = None,
    commit: bool = True,
) -> Tuple[MovimientoStock, List[Tuple[int, float]]]:
    """Ajusta stock usando el sistema de lotes (FEFO para salidas).

    - cantidad_delta > 0: crea un nuevo lote 'AJUSTE' con esa cantidad.
    - cantidad_delta < 0: descuenta vía FEFO de los lotes existentes.

    Retorna el MovimientoStock creado y la lista de (lote_id, cantidad) afectada.
    """
    from app.services import lote_service

    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise ValueError(f"Producto {producto_id} no encontrado")

    stock_anterior = producto.stock_actual

    if cantidad_delta > 0:
        consumos = lote_service.ajustar_lote(
            db, producto_id, cantidad_delta, notas=notas, commit=commit
        )
        cantidad_real = cantidad_delta
    else:
        consumos = lote_service.ajustar_lote(
            db, producto_id, cantidad_delta, notas=notas
        )
        cantidad_real = abs(cantidad_delta)

    stock_resultante = producto.stock_actual

    lote_principal = consumos[0][0] if consumos else None
    movimiento = MovimientoStock(
        producto_id=producto_id,
        lote_id=lote_principal,
        tipo=tipo,
        cantidad=cantidad_real,
        stock_anterior=stock_anterior,
        stock_resultante=stock_resultante,
        referencia_tipo=referencia_tipo,
        referencia_id=referencia_id,
        usuario_id=usuario_id,
        notas=notas,
    )
    db.add(movimiento)
    db.commit() if commit else db.flush()
    db.refresh(movimiento)
    return movimiento, consumos


def obtener_movimientos(
    db: Session,
    producto_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 50,
):
    """Lista movimientos de stock, opcionalmente filtrados por producto."""
    query = db.query(MovimientoStock).order_by(MovimientoStock.created_at.desc())

    if producto_id:
        query = query.filter(MovimientoStock.producto_id == producto_id)

    total = query.count()
    movimientos = query.offset((page - 1) * page_size).limit(page_size).all()

    return movimientos, total


def filtro_bajo(query):
    """Filtra productos bajo stock mínimo.

    Es la única definición de "stock bajo" del sistema: el producto está
    activo, controla stock, tiene mínimo definido (minimo > 0) y su stock ya
    lo alcanzó o lo pasó. El Dashboard, /productos/stock-bajo y el chip de
    Productos usan esta misma regla.

    Con mínimo en 0 no hay aviso: significa "no definí mínimo para este
    producto", no "está al límite".
    """
    return query.filter(
        Producto.activo == True,
        Producto.controla_stock == True,
        Producto.stock_minimo > 0,
        Producto.stock_actual <= Producto.stock_minimo,
    )


def filtro_agotado(query):
    """Productos activos que controlan stock y quedaron en cero o menos."""
    return query.filter(
        Producto.activo == True,
        Producto.controla_stock == True,
        Producto.stock_actual <= 0,
    )


def filtro_reposicion(query):
    """Productos a reponer: bajo mínimo o agotados.

    Es el alcance del endpoint /productos/stock-bajo, más ancho que
    filtro_bajo porque un producto agotado conviene comprarlo aunque nunca
    le hayan puesto mínimo.
    """
    return query.filter(
        Producto.activo == True,
        Producto.controla_stock == True,
        or_(
            Producto.stock_actual <= 0,
            and_(Producto.stock_minimo > 0, Producto.stock_actual <= Producto.stock_minimo),
        ),
    )


def productos_stock_bajo(db: Session) -> List[Producto]:
    """Lista los productos bajo stock mínimo, de lo más bajo a lo más alto."""
    return filtro_bajo(db.query(Producto)).order_by(Producto.stock_actual).all()


def detalle_reposicion(db: Session, productos) -> dict:
    """Por producto, de dónde se compró y a qué precio.

    Para avisar "comprá esto" alcanza con el producto y el stock, pero no
    alcanza para salir a comprar: hace falta el proveedor y a qué precio salió
    la última vez. Se toma el proveedor de la última compra no anulada; si el
    producto nunca se compró, el vínculo producto-proveedor (el principal si
    hay más de uno) y por último el `precio_costo` cargado a mano.

    Devuelve {producto_id: {proveedor, precio_compra, precio_venta, origen}}.
    """
    from app.models.compra import Compra, CompraItem
    from app.models.proveedor import Proveedor
    from app.models.producto import producto_proveedor

    ids = [p.id for p in productos]
    if not ids:
        return {}

    detalle = {}
    # Ordenado por producto y por fecha: la primera fila de cada producto es
    # su compra más reciente.
    compras = (
        db.query(CompraItem.producto_id, CompraItem.precio_unitario, Proveedor.nombre)
        .join(Compra, Compra.id == CompraItem.compra_id)
        .join(Proveedor, Proveedor.id == Compra.proveedor_id)
        .filter(CompraItem.producto_id.in_(ids), Compra.estado != "anulada")
        .order_by(CompraItem.producto_id, Compra.fecha.desc())
        .all()
    )
    for producto_id, precio, proveedor in compras:
        if producto_id in detalle:
            continue
        detalle[producto_id] = {
            "proveedor": proveedor,
            "precio_compra": float(precio or 0),
            "origen": "compra",
        }

    faltantes = [pid for pid in ids if pid not in detalle]
    if faltantes:
        vinculos = (
            db.query(
                producto_proveedor.c.producto_id,
                producto_proveedor.c.costo,
                Proveedor.nombre,
            )
            .join(Proveedor, Proveedor.id == producto_proveedor.c.proveedor_id)
            .filter(producto_proveedor.c.producto_id.in_(faltantes))
            .order_by(producto_proveedor.c.producto_id, producto_proveedor.c.es_principal.desc())
            .all()
        )
        for producto_id, costo, nombre in vinculos:
            if producto_id in detalle:
                continue
            detalle[producto_id] = {
                "proveedor": nombre,
                "precio_compra": float(costo or 0),
                "origen": "vinculo",
            }

    for p in productos:
        d = detalle.setdefault(p.id, {"proveedor": None, "precio_compra": 0.0, "origen": None})
        if d["precio_compra"] <= 0:
            costo = float(p.precio_costo or 0)
            if costo > 0:
                d["precio_compra"] = costo
                d["origen"] = "producto"
        d["precio_venta"] = float(p.precio_venta or 0)

    return detalle
