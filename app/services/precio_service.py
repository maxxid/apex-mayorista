"""Servicio central de resolución de precios de venta.

Todo el sistema (POS, pedidos, etiquetas) usa `resolver_precio` para saber
cuánto sale un producto, en unidades o en bultos, según la lista de precios del
cliente. Si la lista no tiene el precio cargado, cae al `precio_venta` del
producto: la operación nunca se bloquea por falta de precio.
"""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.producto import Producto


def obtener_lista_default(db: Session) -> Optional[ListaPrecio]:
    """Lista marcada como default (la única que usa el piloto)."""
    lista = (
        db.query(ListaPrecio)
        .filter(ListaPrecio.es_default == True, ListaPrecio.activo == True)
        .first()
    )
    if lista is None:
        lista = db.query(ListaPrecio).filter(ListaPrecio.es_default == True).first()
    return lista


def _resolver_lista_id(
    db: Session, cliente=None, lista_precio_id: Optional[int] = None
) -> Optional[int]:
    if lista_precio_id:
        return lista_precio_id
    if cliente is not None and getattr(cliente, "lista_precio_id", None):
        return cliente.lista_precio_id
    lista = obtener_lista_default(db)
    return lista.id if lista else None


def _unidades_por_bulto(producto: Producto) -> float:
    try:
        factor = float(producto.unidades_por_bulto or 1)
    except (TypeError, ValueError):
        factor = 1.0
    return factor if factor > 0 else 1.0


def resolver_precio(
    db: Session,
    producto: Producto,
    unidad_pedido: str = "unidad",
    cliente=None,
    lista_precio_id: Optional[int] = None,
) -> float:
    """Devuelve el precio de un producto para la lista y la unidad pedidas."""
    unidad = (unidad_pedido or "unidad").lower()
    factor = _unidades_por_bulto(producto)
    lista_id = _resolver_lista_id(db, cliente, lista_precio_id)

    precio_lista = None
    if lista_id is not None:
        precio_lista = (
            db.query(PrecioProducto)
            .filter(
                PrecioProducto.producto_id == producto.id,
                PrecioProducto.lista_precio_id == lista_id,
                PrecioProducto.activo == True,
            )
            .first()
        )

    if precio_lista is not None:
        if unidad == "bulto":
            if precio_lista.precio_bulto is not None:
                return float(precio_lista.precio_bulto)
            return float(precio_lista.precio_unidad or 0) * factor
        return float(precio_lista.precio_unidad or 0)

    base = float(producto.precio_venta or 0)
    return base * factor if unidad == "bulto" else base


def precios_de_lista(db: Session, producto_ids, lista_precio_id: Optional[int] = None) -> dict:
    """Mapa producto_id -> (precio_unidad, precio_bulto) para una lista concreta."""
    ids = [pid for pid in (producto_ids or []) if pid is not None]
    if not ids:
        return {}
    if lista_precio_id is None:
        lista = obtener_lista_default(db)
        lista_precio_id = lista.id if lista else None
    if lista_precio_id is None:
        return {}
    filas = (
        db.query(
            PrecioProducto.producto_id,
            PrecioProducto.precio_unidad,
            PrecioProducto.precio_bulto,
        )
        .filter(
            PrecioProducto.lista_precio_id == lista_precio_id,
            PrecioProducto.producto_id.in_(ids),
            PrecioProducto.activo == True,
        )
        .all()
    )
    return {fila[0]: (fila[1], fila[2]) for fila in filas}


def precios_default_por_producto(db: Session, producto_ids) -> dict:
    """Mapa producto_id -> (precio_unidad, precio_bulto) de la lista default."""
    lista = obtener_lista_default(db)
    if lista is None:
        return {}
    return precios_de_lista(db, producto_ids, lista.id)


def adjuntar_precios_default(db: Session, productos) -> None:
    """Carga precio_unidad/precio_bulto de la lista default en los productos."""
    if not productos:
        return
    mapa = precios_default_por_producto(db, [p.id for p in productos])
    for p in productos:
        precio_unidad, precio_bulto = mapa.get(p.id, (None, None))
        p.precio_unidad = precio_unidad if precio_unidad is not None else p.precio_venta
        p.precio_bulto = precio_bulto


def guardar_precio(
    db: Session,
    producto: Producto,
    precio_unidad=None,
    precio_bulto=None,
    lista_precio_id: Optional[int] = None,
) -> Optional[PrecioProducto]:
    """Crea o actualiza el PrecioProducto de la lista indicada (default si no)."""
    lista_id = lista_precio_id
    if lista_id is None:
        lista = obtener_lista_default(db)
        lista_id = lista.id if lista else None
    if lista_id is None:
        return None

    precio = (
        db.query(PrecioProducto)
        .filter(
            PrecioProducto.producto_id == producto.id,
            PrecioProducto.lista_precio_id == lista_id,
        )
        .first()
    )
    if precio is None:
        precio = PrecioProducto(producto_id=producto.id, lista_precio_id=lista_id)
        db.add(precio)
        if precio_unidad is None:
            precio.precio_unidad = float(producto.precio_venta or 0)

    if precio_unidad is not None:
        precio.precio_unidad = float(precio_unidad)
    if precio_bulto in (None, ""):
        precio.precio_bulto = None
    else:
        precio.precio_bulto = float(precio_bulto)
    precio.activo = True
    return precio


def _nuevo_valor(valor, porcentaje: float, decimales: int):
    if valor is None:
        return None
    return round(float(valor) * (1 + float(porcentaje) / 100.0), decimales)


def previsualizar_aumento(
    db: Session, lista_precio_id: int, porcentaje: float, decimales: int = 2
) -> list:
    """Filas viejo -> nuevo para aplicar un aumento porcentual a una lista."""
    filas = []
    consulta = (
        db.query(PrecioProducto, Producto)
        .join(Producto, Producto.id == PrecioProducto.producto_id)
        .filter(PrecioProducto.lista_precio_id == lista_precio_id)
        .order_by(Producto.nombre)
    )
    for precio, producto in consulta.all():
        filas.append({
            "producto_id": producto.id,
            "nombre": producto.nombre,
            "precio_unidad_viejo": precio.precio_unidad,
            "precio_unidad_nuevo": _nuevo_valor(precio.precio_unidad, porcentaje, decimales),
            "precio_bulto_viejo": precio.precio_bulto,
            "precio_bulto_nuevo": _nuevo_valor(precio.precio_bulto, porcentaje, decimales),
        })
    return filas


def aplicar_aumento(
    db: Session, lista_precio_id: int, porcentaje: float, decimales: int = 2
) -> int:
    """Aplica el aumento a todos los precios de la lista. Devuelve las filas tocadas."""
    filas = previsualizar_aumento(db, lista_precio_id, porcentaje, decimales)
    for fila in filas:
        precio = (
            db.query(PrecioProducto)
            .filter(
                PrecioProducto.producto_id == fila["producto_id"],
                PrecioProducto.lista_precio_id == lista_precio_id,
            )
            .first()
        )
        if precio is None:
            continue
        if fila["precio_unidad_nuevo"] is not None:
            precio.precio_unidad = fila["precio_unidad_nuevo"]
        if fila["precio_bulto_nuevo"] is not None:
            precio.precio_bulto = fila["precio_bulto_nuevo"]
    db.commit()
    return len(filas)
