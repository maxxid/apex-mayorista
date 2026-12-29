"""Entrega de pedidos: convierte el pedido en Venta.

- Usa los `precio_unitario` congelados del pedido (no recalcula).
- Descuenta stock vía `venta_service.confirmar_venta` (FEFO por lote).
- Cobra en la caja de reparto, no en la caja central.
- Lo pagado por adelantado (`Pedido.anticipo`) se descuenta de lo que se cobra.
- Entrega parcial deja el pedido en REPROGRAMADO sin duplicar venta.
- REPROGRAMADO y RECHAZADO no entregan nada: ni venta, ni stock, ni cobro.
- Lo entregado y no cobrado (contra entrega) queda como deuda del cliente.
"""

import base64
import logging
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.devolucion import Devolucion
from app.models.pedido import Pedido
from app.models.producto import Producto
from app.models.reparto import RepartoPedido
from app.services import (
    caja_reparto_service,
    caja_service,
    comprobante_service,
    pedido_service,
    precio_service,
    stock_service,
    venta_service,
)

logger = logging.getLogger(__name__)

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
ESTADOS_ENTREGA = ("ENTREGADO", "PARCIAL", "RECHAZADO", "REPROGRAMADO")
# Diferencia de redondeo que no se considera deuda ni cobro de más.
TOLERANCIA = 0.02
MEDIOS_COBRO = set(caja_service.MEDIOS_INGRESO) | {"cheque"}
# En estos estados el total ya está firme y todavía falta entregar.
ESTADOS_CON_PAGO_PREVIO = ("CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO")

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
    if not str(data_url).startswith("data:image/"):
        return None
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
    if estado in ("RECHAZADO", "REPROGRAMADO"):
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


def descuentos_unitarios(pedido: Pedido) -> dict:
    """Descuento por cada unidad pedida de cada ítem.

    Suma el descuento propio del ítem (promos) y la parte que le toca del
    descuento general del pedido (descuento por bulto de Autoventa).
    """
    brutos = {
        i.id: float(i.cantidad or 0) * float(i.precio_unitario or 0) for i in pedido.items
    }
    bruto_total = sum(brutos.values())
    en_items = sum(float(i.descuento or 0) for i in pedido.items)
    general = max(0.0, float(pedido.descuento or 0) - en_items)
    salida = {}
    for item in pedido.items:
        cantidad = float(item.cantidad or 0)
        parte = general * brutos[item.id] / bruto_total if bruto_total > 0 else 0.0
        salida[item.id] = (float(item.descuento or 0) + parte) / cantidad if cantidad > 0 else 0.0
    return salida


def _importes(pedido: Pedido, entregas: dict) -> tuple:
    """(descuento, total) de lo que se entrega ahora."""
    unitarios = descuentos_unitarios(pedido)
    bruto = sum(
        entregas.get(i.id, 0) * float(i.precio_unitario or 0) for i in pedido.items
    )
    descuento = round(sum(entregas.get(i.id, 0) * unitarios[i.id] for i in pedido.items), 2)
    descuento = min(descuento, round(bruto, 2))
    return descuento, round(bruto - descuento, 2)


def total_por_entregar(pedido: Pedido) -> float:
    """Valor de lo que todavía falta entregar, con sus descuentos."""
    return _importes(pedido, {i.id: _restante(i) for i in pedido.items})[1]


def por_cobrar(pedido: Pedido) -> float:
    """Lo que falta entregar menos lo que el cliente ya pagó por adelantado."""
    return round(max(0.0, total_por_entregar(pedido) - float(pedido.anticipo or 0)), 2)


def registrar_anticipo(
    db: Session, pedido: Pedido, monto: float, medio_pago: str, usuario_id: int
) -> Pedido:
    """Registra en la caja central un pago del cliente antes de la entrega."""
    try:
        pedido_service._tomar_pedido(db, pedido)
        monto = round(float(monto or 0), 2)
        medio = (medio_pago or "").strip().lower()
        if monto <= 0:
            raise ValueError("El monto debe ser mayor a 0")
        if medio not in caja_service.MEDIOS_INGRESO:
            raise ValueError(f"Medio de pago inválido: {medio_pago}")
        if pedido.estado == "BORRADOR":
            raise ValueError("Confirmá el pedido antes de registrar el pago")
        if pedido.estado not in ESTADOS_CON_PAGO_PREVIO:
            raise ValueError("Este pedido ya no espera un pago")
        if pedido.cliente_id is None:
            raise ValueError("El pedido no tiene cliente")
        falta = por_cobrar(pedido)
        if monto > falta + TOLERANCIA:
            raise ValueError(f"El pago supera lo que falta cobrar del pedido (${falta:,.2f})")
        if not caja_service.caja_abierta(db, pedido.sucursal_id):
            raise ValueError("La caja central está cerrada: abrila para registrar el pago")
        caja_service.registrar_ingreso(
            db, monto=monto,
            descripcion=f"Pago anticipado pedido {pedido.numero}",
            usuario_id=usuario_id,
            referencia_tipo="anticipo_pedido", referencia_id=pedido.id,
            sucursal_id=pedido.sucursal_id, medio_pago=medio, commit=False,
        )
        pedido.anticipo = round(float(pedido.anticipo or 0) + monto, 2)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(pedido)
    return pedido


def _resolver_cobros(pedido: Pedido, cobros, total: float) -> List[tuple]:
    """Cobros válidos como [(medio, monto)]; `total` es lo que falta cobrar.

    `None` significa "no informado": en contra entrega se asume que pagó todo en
    efectivo. Una lista vacía significa que no pagó.
    """
    if cobros is None:
        if pedido.condicion_pago in ("ANTICIPADO", "CUENTA_CORRIENTE") or total <= 0:
            return []
        return [("efectivo", total)]
    validos = []
    for cobro in cobros:
        monto = round(float(cobro.get("monto") or 0), 2)
        if monto <= 0:
            continue
        medio = (cobro.get("medio_pago") or "efectivo").strip().lower()
        if medio not in MEDIOS_COBRO:
            raise ValueError(f"Medio de pago inválido: {medio}")
        validos.append((medio, monto))
    cobrado = round(sum(monto for _, monto in validos), 2)
    if cobrado > total + TOLERANCIA:
        raise ValueError(
            f"Lo cobrado (${cobrado:,.2f}) supera lo que hay que cobrar (${total:,.2f})"
        )
    return validos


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


def _crear_venta(db: Session, pedido: Pedido, entregas: dict, usuario_id: int, medio: str, descuento: float):
    hay_algo = any(cantidad > 0 for cantidad in entregas.values())
    if not hay_algo:
        return None

    venta = venta_service.crear_venta(
        db,
        usuario_id=usuario_id,
        cliente_id=pedido.cliente_id,
        sucursal_id=pedido.sucursal_id,
        notas=f"Pedido {pedido.numero}",
        commit=False,
    )
    for item in pedido.items:
        cantidad = entregas.get(item.id, 0)
        if cantidad <= 0:
            continue
        venta_service.agregar_item(
            db, venta, item.producto_id, cantidad,
            precio_unitario=float(item.precio_unitario or 0),
            unidad_pedido=item.unidad_pedido,
            oferta_tipo=(
                "bonificacion" if item.es_bonificacion
                else "oferta" if item.oferta_info else None
            ),
            oferta_info=item.oferta_info,
            commit=False,
        )

    venta = venta_service.confirmar_venta(
        db, venta, medio_pago=medio, usuario_id=usuario_id, descuento=descuento,
        verificar_caja=False, registrar_caja=False, emitir_afip=False,
        verificar_credito=False, commit=False,
    )
    return venta


def _validar_parada(reparto_pedido: RepartoPedido) -> None:
    reparto = reparto_pedido.reparto
    if reparto is None or reparto.estado != "EN_RUTA":
        raise ValueError("Solo se puede entregar durante un reparto EN_RUTA")
    if (reparto_pedido.estado_entrega or "PENDIENTE") != "PENDIENTE":
        raise ValueError("Esta parada ya tiene una entrega registrada")


def entregar(db: Session, *args, **kwargs):
    """Confirma la entrega de una parada. Devuelve (venta, warnings).

    Venta, stock, cobro, deuda y devoluciones se guardan juntos: si algo falla
    la parada sigue pendiente y se puede volver a confirmar.
    """
    try:
        venta, warnings, pedido = _entregar(db, *args, **kwargs)
        db.commit()
    except Exception:
        db.rollback()
        raise

    if venta is not None:
        try:
            comprobante_service.generar_boleta(db, pedido)
            comprobante_service.generar_remito(db, pedido)
        except Exception as e:  # los documentos no deben romper la entrega
            db.rollback()
            logger.warning(f"No se pudieron generar los comprobantes del pedido {pedido.numero}: {e}")

    return venta, warnings


def _entregar(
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
    estado = (estado_entrega or "").upper()
    if estado not in ESTADOS_ENTREGA:
        raise ValueError(f"Estado de entrega inválido: {estado_entrega}")

    _validar_parada(reparto_pedido)
    # Dos toques seguidos: el segundo espera acá y ve la entrega ya registrada.
    caja_reparto_service.tomar(db, reparto_pedido.reparto)
    _validar_parada(reparto_pedido)
    reparto = reparto_pedido.reparto

    pedido = reparto_pedido.pedido
    if pedido is None:
        raise ValueError("La parada no tiene pedido")
    if pedido.estado not in ("CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO"):
        raise ValueError(f"El pedido está en {pedido.estado} y no se puede entregar")

    items = list(pedido.items)
    entregas = _normalizar_entregas(items, items_entregados, estado)
    if estado == "PARCIAL" and not any(c > 0 for c in entregas.values()):
        raise ValueError("Una entrega parcial tiene que tener al menos un ítem entregado")

    descuento, total = _importes(pedido, entregas)
    anticipo = min(float(pedido.anticipo or 0), total)
    cobros_validos = _resolver_cobros(pedido, cobros, round(total - anticipo, 2)) if total > 0 else []
    cobrado = round(sum(monto for _, monto in cobros_validos), 2)
    # Se llevó la mercadería y no pagó todo: la diferencia es deuda. Se registra
    # como venta en cuenta corriente con un pago a cuenta por lo cobrado.
    deuda = round(total - anticipo - cobrado, 2)
    if deuda <= TOLERANCIA:
        deuda = 0.0
    a_cuenta = pedido.condicion_pago == "CUENTA_CORRIENTE" or deuda > 0

    warnings = _advertencias_precio(db, pedido, entregas)
    if deuda > 0 and pedido.condicion_pago != "CUENTA_CORRIENTE":
        warnings.append(f"Quedaron ${deuda:,.2f} como deuda en la cuenta corriente del cliente.")

    for item in items:
        item.cantidad_entregada = round(
            float(item.cantidad_entregada or 0) + entregas.get(item.id, 0), 3
        )

    venta = _crear_venta(
        db, pedido, entregas, usuario_id or reparto.repartidor_id or pedido.preventista_id,
        medio="cta_corriente" if a_cuenta else "efectivo", descuento=descuento,
    )

    reparto_pedido.estado_entrega = estado
    reparto_pedido.firma_path = firma_path
    reparto_pedido.foto_path = foto_path
    reparto_pedido.lat_entrega = lat
    reparto_pedido.lng_entrega = lng
    reparto_pedido.entregado_en = datetime.now(timezone.utc)

    if venta is not None:
        pagado = round(cobrado + anticipo, 2)
        if a_cuenta and pagado > 0:
            cliente = db.query(Cliente).filter(Cliente.id == pedido.cliente_id).first()
            if cliente is not None:
                cliente.saldo_cta_corriente = round(
                    float(cliente.saldo_cta_corriente or 0) - pagado, 2
                )
        for medio, monto in cobros_validos:
            caja_reparto_service.registrar_cobro(db, reparto, medio, monto, commit=False)
        medios = {medio for medio, _ in cobros_validos}
        reparto_pedido.cobrado = cobrado
        if medios:
            reparto_pedido.medio_cobro = medios.pop() if len(medios) == 1 else "MIXTO"
        else:
            reparto_pedido.medio_cobro = (
                "CUENTA_CORRIENTE" if a_cuenta else "ANTICIPADO" if anticipo > 0 else None
            )
        pedido.anticipo = round(float(pedido.anticipo or 0) - anticipo, 2)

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
        # Hasta acá era la fecha prometida; la cuenta del cliente usa la real.
        pedido.fecha_entrega = datetime.now(timezone.utc)
    else:
        pedido.estado = "REPROGRAMADO"

    if pedido.estado in ("ENTREGADO", "RECHAZADO"):
        a_favor = pedido_service.liberar_anticipo(db, pedido)
        if a_favor > 0:
            warnings.append(f"Quedan ${a_favor:,.2f} a favor del cliente en su cuenta corriente.")

    for dev in (devoluciones or []):
        registrar_devolucion(
            db, reparto_pedido,
            producto_id=dev.get("producto_id"),
            cantidad=dev.get("cantidad"),
            motivo=dev.get("motivo") or "otro",
            destino=dev.get("destino"),
            lote_id=dev.get("lote_id"),
            usuario_id=usuario_id,
            commit=False,
        )

    return venta, warnings, pedido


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
    commit: bool = True,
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
    db.flush()

    if destino == "STOCK":
        stock_service.ajustar_stock_por_lote(
            db, producto_id, cantidad, "entrada",
            usuario_id=usuario_id,
            referencia_tipo="devolucion",
            referencia_id=devolucion.id,
            notas=f"Devolución {motivo} reparto #{reparto_pedido.reparto_id if reparto_pedido else '-'}",
            commit=False,
        )
    if commit:
        db.commit()
        db.refresh(devolucion)

    return devolucion
