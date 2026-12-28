"""Servicio central de resolución de precios de venta.

Todo el sistema (POS, pedidos, etiquetas) usa `resolver_precio` para saber
cuánto sale un producto, en unidades o en bultos, según la lista de precios del
cliente. Si esa lista no tiene el producto, vale el precio de la lista general
y, si tampoco está ahí, el `precio_venta` del producto.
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
    pedida = lista_precio_id or getattr(cliente, "lista_precio_id", None)
    if pedida:
        # Una lista desactivada no se usa: el cliente vuelve a la general.
        lista = db.query(ListaPrecio).filter(ListaPrecio.id == pedida).first()
        if lista is not None and lista.activo:
            return lista.id
    lista = obtener_lista_default(db)
    return lista.id if lista else None


def _unidades_por_bulto(producto: Producto) -> float:
    try:
        factor = float(producto.unidades_por_bulto or 1)
    except (TypeError, ValueError):
        factor = 1.0
    return factor if factor > 0 else 1.0


def venta_unidad_habilitada(producto: Producto) -> bool:
    return getattr(producto, "venta_unidad", True) is not False


def venta_bulto_habilitada(producto: Producto) -> bool:
    return getattr(producto, "venta_bulto", True) is not False


def validar_tipo_venta(producto: Producto, unidad_pedido: str = "unidad") -> None:
    """Rechaza vender una unidad que el producto tiene deshabilitada."""
    unidad = "bulto" if (unidad_pedido or "unidad").lower() == "bulto" else "unidad"
    if unidad == "bulto" and not venta_bulto_habilitada(producto):
        raise ValueError(f"{producto.nombre} no está habilitado para venta por bulto")
    if unidad == "unidad" and not venta_unidad_habilitada(producto):
        raise ValueError(f"{producto.nombre} no está habilitado para venta unitaria")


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

    fila = precios_de_lista(db, [producto.id], lista_id).get(producto.id)
    if fila is not None:
        precio_unidad, precio_bulto = fila
        if unidad == "bulto":
            if precio_bulto is not None:
                return float(precio_bulto)
            return float(precio_unidad or 0) * factor
        return float(precio_unidad or 0)

    base = float(producto.precio_venta or 0)
    return base * factor if unidad == "bulto" else base


def precio_para_vender(
    db: Session,
    producto: Producto,
    unidad_pedido: str = "unidad",
    cliente=None,
    lista_precio_id: Optional[int] = None,
) -> float:
    """Como `resolver_precio`, pero no deja vender algo sin precio cargado."""
    precio = resolver_precio(db, producto, unidad_pedido, cliente, lista_precio_id)
    if precio <= 0:
        raise ValueError(f"{producto.nombre} no tiene precio cargado")
    return precio


def precios_de_lista(db: Session, producto_ids, lista_precio_id: Optional[int] = None) -> dict:
    """Mapa producto_id -> (precio_unidad, precio_bulto) para una lista.

    Los productos que esa lista no tiene salen con el precio de la general.
    """
    ids = [pid for pid in (producto_ids or []) if pid is not None]
    if not ids:
        return {}
    general = obtener_lista_default(db)
    general_id = general.id if general else None
    lista_id = _resolver_lista_id(db, lista_precio_id=lista_precio_id)
    precios = _filas_de_lista(db, ids, general_id)
    if lista_id != general_id:
        precios.update(_filas_de_lista(db, ids, lista_id))
    return precios


def _filas_de_lista(db: Session, ids, lista_precio_id: Optional[int]) -> dict:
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


SIN_CAMBIO = object()


def guardar_precio(
    db: Session,
    producto: Producto,
    precio_unidad=SIN_CAMBIO,
    precio_bulto=SIN_CAMBIO,
    lista_precio_id: Optional[int] = None,
) -> Optional[PrecioProducto]:
    """Crea o actualiza el PrecioProducto de la lista indicada (default si no).

    Cada precio solo se toca si se pasa explícitamente: ``SIN_CAMBIO`` deja el
    valor anterior intacto. Así actualizar el precio por unidad no borra el
    precio por bulto (y viceversa). Pasar ``None`` o ``""`` en ``precio_bulto``
    sí lo limpia.
    """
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
        if precio_unidad is SIN_CAMBIO or precio_unidad is None:
            precio.precio_unidad = float(producto.precio_venta or 0)

    if precio_unidad is not SIN_CAMBIO and precio_unidad is not None:
        precio.precio_unidad = float(precio_unidad)
    if precio_bulto is not SIN_CAMBIO:
        if precio_bulto in (None, ""):
            precio.precio_bulto = None
        else:
            precio.precio_bulto = float(precio_bulto)
    precio.activo = True
    return precio


def _nuevo_valor(valor, porcentaje: float, decimales: int):
    if valor is None:
        return None
    nuevo = float(valor) * (1 + float(porcentaje) / 100.0)
    # Redondear a $10 o $100 no puede dejar en cero un producto barato.
    return round(nuevo, decimales) or round(nuevo, 2)


def previsualizar_aumento(
    db: Session, lista_precio_id: int, porcentaje: float, decimales: int = 2
) -> list:
    """Filas viejo -> nuevo para aplicar un aumento porcentual a una lista.

    Incluye los productos activos que todavía no tienen fila en la lista: para
    ellos rige el precio de la lista general. Antes solo se veían los que ya
    tenían fila, así que los productos recién cargados quedaban fuera del
    aumento masivo.
    """
    productos = (
        db.query(Producto)
        .filter(Producto.activo == True)
        .order_by(Producto.nombre)
        .all()
    )
    precios = {
        pp.producto_id: pp
        for pp in db.query(PrecioProducto)
        .filter(PrecioProducto.lista_precio_id == lista_precio_id)
        .all()
    }
    generales = precios_default_por_producto(db, [p.id for p in productos])
    filas = []
    for producto in productos:
        precio = precios.get(producto.id)
        if precio is not None and precio.precio_unidad is not None:
            unidad_viejo, bulto_viejo = precio.precio_unidad, precio.precio_bulto
        else:
            unidad_viejo, bulto_viejo = generales.get(
                producto.id, (producto.precio_venta, None)
            )
        # Productos sin precio cargado (todo 0/NULL) no tienen nada que aumentar.
        if not unidad_viejo and not bulto_viejo:
            continue
        filas.append({
            "producto_id": producto.id,
            "nombre": producto.nombre,
            "precio_unidad_viejo": unidad_viejo,
            "precio_unidad_nuevo": _nuevo_valor(unidad_viejo, porcentaje, decimales),
            "precio_bulto_viejo": bulto_viejo,
            "precio_bulto_nuevo": _nuevo_valor(bulto_viejo, porcentaje, decimales),
        })
    return filas


def aplicar_aumento(
    db: Session, lista_precio_id: int, porcentaje: float, decimales: int = 2
) -> int:
    """Aplica el aumento a todos los precios de la lista. Devuelve las filas tocadas."""
    filas = previsualizar_aumento(db, lista_precio_id, porcentaje, decimales)
    general = obtener_lista_default(db)
    productos = {}
    if general is not None and general.id == lista_precio_id:
        productos = {p.id: p for p in db.query(Producto).filter(Producto.activo == True)}
    for fila in filas:
        # El Precio Venta acompaña a la lista general cuando eran iguales: de
        # ahí salen las etiquetas y el aviso de "precio cambiado".
        producto = productos.get(fila["producto_id"])
        if producto is not None and fila["precio_unidad_nuevo"] is not None:
            viejo = float(fila["precio_unidad_viejo"] or 0)
            if abs(viejo - float(producto.precio_venta or 0)) < 0.005:
                producto.precio_venta = fila["precio_unidad_nuevo"]
        precio = (
            db.query(PrecioProducto)
            .filter(
                PrecioProducto.producto_id == fila["producto_id"],
                PrecioProducto.lista_precio_id == lista_precio_id,
            )
            .first()
        )
        if precio is None:
            precio = PrecioProducto(
                producto_id=fila["producto_id"],
                lista_precio_id=lista_precio_id,
                activo=True,
            )
            db.add(precio)
        if fila["precio_unidad_nuevo"] is not None:
            precio.precio_unidad = fila["precio_unidad_nuevo"]
        if fila["precio_bulto_nuevo"] is not None:
            precio.precio_bulto = fila["precio_bulto_nuevo"]
        precio.activo = True
    db.commit()
    return len(filas)
