"""Edición rápida: guarda desde la grilla solo lo que se cambió en cada fila."""

from typing import Optional

from sqlalchemy.orm import Session

from app.models.producto import Producto
from app.services import precio_service, producto_service, stock_service

TOLERANCIA = 0.001


class StockCambio(ValueError):
    """El stock se movió (una venta, una entrega) mientras se editaba la fila."""

    def __init__(self, visto: float, actual: float):
        self.stock_actual = actual
        super().__init__(
            f"El stock pasó de {visto:g} a {actual:g} mientras editabas. "
            "Revisá la cantidad y volvé a guardar."
        )


def _completar_precios(db: Session, producto: Producto, campos: dict) -> dict:
    """Traduce el "Precio unit." de la grilla a los precios que guarda el producto.

    La grilla muestra el precio de lista. Si era igual al Precio Venta, se
    mueven juntos; si era un precio de lista distinto, solo cambia ese.
    """
    if campos.get("precio_unidad") is None:
        campos.pop("precio_unidad", None)
        return campos
    nuevo = campos["precio_unidad"]
    if producto.tipo_venta == "kilo":
        campos["precio_por_kilo"] = nuevo
        return campos
    anterior = precio_service.resolver_precio(db, producto)
    if abs(anterior - float(producto.precio_venta or 0)) < TOLERANCIA:
        campos["precio_venta"] = nuevo
    return campos


def guardar_fila(
    db: Session,
    producto: Producto,
    campos: dict,
    usuario_id: int,
    stock_nuevo: Optional[float] = None,
    stock_visto: Optional[float] = None,
) -> Producto:
    """Guarda una fila. Controla el stock antes de tocar cualquier otro campo."""
    diferencia = 0.0
    if stock_nuevo is not None:
        if producto.controla_stock is False:
            raise ValueError("Este producto no controla stock")
        actual = producto_service._suma_lotes_activos(db, producto.id)
        if stock_visto is not None and abs(actual - stock_visto) > TOLERANCIA:
            raise StockCambio(stock_visto, actual)
        diferencia = round(stock_nuevo - actual, 3)

    campos = _completar_precios(db, producto, dict(campos))
    # También recalcula `stock_actual` desde los lotes, así el movimiento de
    # abajo registra el stock anterior correcto.
    producto = producto_service.actualizar_producto(db, producto, campos)

    if abs(diferencia) > TOLERANCIA:
        stock_service.ajustar_stock_por_lote(
            db, producto.id, diferencia,
            "entrada" if diferencia > 0 else "salida",
            usuario_id,
            referencia_tipo="ajuste_manual",
            notas="Edición rápida de productos",
        )
        db.refresh(producto)
    return producto
