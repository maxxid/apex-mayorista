"""Entrega de pedidos: convierte el pedido en Venta.

- Usa los `precio_unitario` congelados del pedido (no recalcula).
- Descuenta stock vía `venta_service.confirmar_venta` (FEFO por lote).
- Cobra en la caja de reparto, no en la caja central.
- Entrega parcial deja el pedido en REPROGRAMADO sin duplicar venta.
"""

import base64
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.devolucion import Devolucion
from app.models.pedido import Pedido
from app.models.producto import Producto
from app.models.reparto import RepartoPedido
from app.services import (
    caja_reparto_service,
    comprobante_service,
    precio_service,
    stock_service,
    venta_service,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
ESTADOS_ENTREGA = ("ENTREGADO", "PARCIAL", "RECHAZADO", "REPROGRAMADO")
DESTINO_POR_MOTIVO = {
    "vencido": "MERMA",
    "roto": "MERMA",
    "error_carga": "STOCK",
    "no_roto": "STOCK",
    "otro": "STOCK",
}


def guardar_data_url(data_url: Optional[str], carpeta: str, prefijo: str) -> Optional[str]:
    """Guarda una imagen data:URL en data/<carpeta> y devuelve la ruta."""
    if not data_url:
        return None
    if not str(data_url).startswith("data:"):
        return data_url
    try:
        header, contenido = data_url.split(",", 1)
        extension = "png" if "png" in header else "jpg"
        datos = base64.b64decode(contenido)
        directorio = os.path.join(PROJECT_ROOT, "data", carpeta)
        os.makedirs(directorio, exist_ok=True)
        nombre = f"{prefijo}_{uuid.uuid4().hex[:12]}.{extension}"
        ruta = os.path.join(directorio, nombre)
        with open(ruta, "wb") as archivo:
            archivo.write(datos)
        return ruta
    except Exception as e:  # pragma: no cover - entrada inválida
        logger.warning(f"No se pudo guardar {prefijo}: {e}")
        return None


def _restante(item) -> float:
    return max(0.0, float(item.cantidad or 0) - float(item.cantidad_entregada or 0))


def _normalizar_entregas(items: List, items_entregados, estado: str) -> dict:
    pedidas = {item.id: _restante(item) for item in items}
    if estado == "RECHAZADO":
        return {item_id: 0.0 for item_id in pedidas}

    if items_entregados is None:
        if estado == "ENTREGADO":
            return dict(pedidas)
        raise ValueError("Para una entrega parcial hay que indicar los ítems entregados")

    entregas = {}
    if isinstance(items_entregados, dict):
        crudo = items_entregados.items()
    else:
        crudo = [(fila.get("item_id") or fila.get("pedido_item_id"), fila.get("cantidad"))
                 for fila in items_entregados]

    for item_id, cantidad in crudo:
        item_id = int(item_id)
        if item_id not in pedidas:
            continue
        entregas[item_id] = min(max(float(cantidad or 0), 0.0), pedidas[item_id])
    for item_id, restante in pedidas.items():
        entregas.setdefault(item_id, 0.0)
    return entregas


def _advertencias_precio(db: Session, pedido: Pedido, entregas: dict) -> List[str]:
    warnings = []
    for item in pedido.items:
        if item.es_bonificacion or entregas.get(item.id, 0) <= 0:
            continue
        producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
        if not producto:
            continue
        actual = precio_service.resolver_precio(
            db, producto, item.unidad_pedido, lista_precio_id=pedido.lista_precio_id
        )
        if abs(float(actual) - float(item.precio_unitario or 0)) > 0.005:
            warnings.append(
                f"El precio de {producto.nombre} cambió en la lista "
                f"(${float(item.precio_unitario or 0):.2f} → ${float(actual):.2f}). "
                "Se respeta el precio del pedido."
            )
    return warnings


def _crear_venta(db: Session, pedido: Pedido, entregas: dict, usuario_id: int):
    hay_algo = any(cantidad > 0 for cantidad in entregas.values())
    if not hay_algo:
        return None

    venta = venta_service.crear_venta(
        db,
        usuario_id=usuario_id,
        cliente_id=pedido.cliente_id,
        sucursal_id=pedido.sucursal_id,
        notas=f"Pedido {pedido.numero}",
    )
    for item in pedido.items:
        cantidad = entregas.get(item.id, 0)
        if cantidad <= 0:
            continue
        venta_service.agregar_item(
            db, venta, item.producto_id, cantidad,
            precio_unitario=float(item.precio_unitario or 0),
            unidad_pedido=item.unidad_pedido,
        )

    medio = "cta_corriente" if pedido.condicion_pago == "CUENTA_CORRIENTE" else "efectivo"
    venta = venta_service.confirmar_venta(
        db, venta, medio_pago=medio, usuario_id=usuario_id,
        verificar_caja=False, registrar_caja=False, emitir_afip=False,
        verificar_credito=False,
    )
    return venta


def entregar(
    db: Session,
    reparto_pedido: RepartoPedido,
    estado_entrega: str,
    items_entregados=None,
    cobros=None,
    devoluciones=None,
    firma_path: Optional[str] = None,
    foto_path: Optional[str] = None,
    lat=None,
    lng=None,
    usuario_id: Optional[int] = None,
):
    """Confirma la entrega de una parada. Devuelve (venta, warnings)."""
    estado = (estado_entrega or "").upper()
    if estado not in ESTADOS_ENTREGA:
        raise ValueError(f"Estado de entrega inválido: {estado_entrega}")

    reparto = reparto_pedido.reparto
    if reparto is None or reparto.estado != "EN_RUTA":
        raise ValueError("Solo se puede entregar durante un reparto EN_RUTA")
    if (reparto_pedido.estado_entrega or "PENDIENTE") != "PENDIENTE":
        raise ValueError("Esta parada ya tiene una entrega registrada")

    pedido = reparto_pedido.pedido
    if pedido is None:
        raise ValueError("La parada no tiene pedido")
    if pedido.estado not in ("CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO"):
        raise ValueError(f"El pedido está en {pedido.estado} y no se puede entregar")

    items = list(pedido.items)
    entregas = _normalizar_entregas(items, items_entregados, estado)
    if estado in ("PARCIAL", "REPROGRAMADO") and not any(c > 0 for c in entregas.values()):
        raise ValueError("Una entrega parcial tiene que tener al menos un ítem entregado")

    warnings = _advertencias_precio(db, pedido, entregas)

    for item in items:
        item.cantidad_entregada = round(
            float(item.cantidad_entregada or 0) + entregas.get(item.id, 0), 3
        )

    venta = _crear_venta(db, pedido, entregas, usuario_id or reparto.repartidor_id or pedido.preventista_id)

    reparto_pedido.estado_entrega = estado
    reparto_pedido.firma_path = firma_path
    reparto_pedido.foto_path = foto_path
    reparto_pedido.lat_entrega = lat
    reparto_pedido.lng_entrega = lng

    if pedido.condicion_pago == "CUENTA_CORRIENTE":
        reparto_pedido.cobrado = 0.0
        reparto_pedido.medio_cobro = "CUENTA_CORRIENTE"
    elif venta is not None:
        lista_cobros = cobros or [{"medio_pago": "efectivo", "monto": venta.total}]
        total_cobrado = 0.0
        medios = set()
        for cobro in lista_cobros:
            medio = (cobro.get("medio_pago") or "efectivo").lower()
            monto = round(float(cobro.get("monto") or 0), 2)
            if monto <= 0:
                continue
            caja_reparto_service.registrar_cobro(db, reparto, medio, monto)
            total_cobrado += monto
            medios.add(medio)
        reparto_pedido.cobrado = round(total_cobrado, 2)
        reparto_pedido.medio_cobro = next(iter(medios)) if len(medios) == 1 else ("MIXTO" if medios else None)

    if venta is not None:
        pedido.venta_id = venta.id

    todas_entregadas = all(
        float(item.cantidad_entregada or 0) >= float(item.cantidad or 0) - 1e-6
        for item in items
    )
    if estado == "RECHAZADO":
        pedido.estado = "RECHAZADO"
    elif estado == "ENTREGADO" and todas_entregadas:
        pedido.estado = "ENTREGADO"
    else:
        pedido.estado = "REPROGRAMADO"

    db.commit()
    db.refresh(reparto_pedido)

    for dev in (devoluciones or []):
        registrar_devolucion(
            db, reparto_pedido,
            producto_id=dev.get("producto_id"),
            cantidad=dev.get("cantidad"),
            motivo=dev.get("motivo") or "otro",
            destino=dev.get("destino"),
            lote_id=dev.get("lote_id"),
            usuario_id=usuario_id,
        )

    if venta is not None:
        try:
            comprobante_service.generar_boleta(db, pedido)
            comprobante_service.generar_remito(db, pedido)
        except Exception as e:  # los documentos no deben romper la entrega
            logger.warning(f"No se pudieron generar los comprobantes del pedido {pedido.numero}: {e}")

    return venta, warnings


def registrar_devolucion(
    db: Session,
    reparto_pedido: Optional[RepartoPedido],
    producto_id: int,
    cantidad: float,
    motivo: str = "otro",
    destino: Optional[str] = None,
    lote_id: Optional[int] = None,
    usuario_id: Optional[int] = None,
    cliente_id: Optional[int] = None,
) -> Devolucion:
    cantidad = float(cantidad or 0)
    if cantidad <= 0:
        raise ValueError("La cantidad devuelta debe ser mayor a 0")
    motivo = (motivo or "otro").lower()
    destino = (destino or DESTINO_POR_MOTIVO.get(motivo, "STOCK")).upper()
    if destino not in ("STOCK", "MERMA"):
        raise ValueError("Destino inválido: usar STOCK o MERMA")

    if cliente_id is None and reparto_pedido is not None and reparto_pedido.pedido is not None:
        cliente_id = reparto_pedido.pedido.cliente_id
    if cliente_id is None:
        raise ValueError("La devolución necesita cliente")

    devolucion = Devolucion(
        cliente_id=cliente_id,
        reparto_pedido_id=reparto_pedido.id if reparto_pedido else None,
        producto_id=producto_id,
        lote_id=lote_id,
        cantidad=cantidad,
        motivo=motivo,
        destino=destino,
        fecha=datetime.now(timezone.utc),
        usuario_id=usuario_id,
    )
    db.add(devolucion)
    db.commit()
    db.refresh(devolucion)

    if destino == "STOCK":
        stock_service.ajustar_stock_por_lote(
            db, producto_id, cantidad, "entrada",
            usuario_id=usuario_id,
            referencia_tipo="devolucion",
            referencia_id=devolucion.id,
            notas=f"Devolución {motivo} reparto #{reparto_pedido.reparto_id if reparto_pedido else '-'}",
        )

    return devolucion
