"""Autoventa: venta directa desde la calle con entrega inmediata.

El dueño llega con la camioneta cargada, hace la venta en el momento, entrega
la mercadería y deja un ticket. Esto comprime el flujo pedido → entrega en una
sola operación: crea el Pedido(AUTOVENTA), lo confirma, genera la Venta con
precio congelado, descuenta stock FEFO, cobra en la caja de reparto y genera la
boleta.

La caja flotante del día es un Reparto(origen=AUTOVENTA) con su CajaReparto.
Al cerrar la ruta, se rinde contra la caja de sucursal.
"""

import functools
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.cobro_saldo import CobroSaldo
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.models.venta import Venta
from app.models.visita_cliente import VisitaCliente
from app.services import (
    auditoria_service,
    bulto_service,
    caja_reparto_service,
    comprobante_service,
    numero_service,
    pedido_service,
    precio_service,
    promo_service,
    stock_service,
    venta_service,
)

logger = logging.getLogger(__name__)

TZ_AR = timezone(timedelta(hours=-3))

MEDIOS_PAGO = {
    "efectivo",
    "transferencia",
    "debito",
    "credito",
    "mercadopago_qr",
    "mercadopago_pos",
    "cta_corriente",
}

CONDICION_MEDIO = {
    "CONTRA_ENTREGA": "efectivo",
    "EFECTIVO": "efectivo",
    "CONTADO": "efectivo",
    "TRANSFERENCIA": "transferencia",
    "DEBITO": "debito",
    "TARJETA_DEBITO": "debito",
    "CREDITO": "credito",
    "TARJETA_CREDITO": "credito",
    "MERCADOPAGO_QR": "mercadopago_qr",
    "MERCADOPAGO_POS": "mercadopago_pos",
}

CONDICIONES_CTA_CORRIENTE = {"CUENTA_CORRIENTE", "CTA_CORRIENTE"}

# Medios con los que se puede cobrar un saldo pendiente en la ruta.
# Cuenta corriente no: es justamente la deuda que se está cobrando.
MEDIOS_COBRO_SALDO = MEDIOS_PAGO - {"cta_corriente"}


class RequiereConfirmacionStock(Exception):
    """La venta tiene faltantes de stock y el cliente debe confirmarla."""

    def __init__(self, warnings: List[str]):
        super().__init__("Hay productos con stock insuficiente")
        self.warnings = warnings


class RutaAjena(Exception):
    """La ruta es de otro usuario."""


def _todo_o_nada(fn):
    """Si algo falla no queda nada a medias ni la base tomada."""
    @functools.wraps(fn)
    def envuelta(db, *args, **kwargs):
        try:
            return fn(db, *args, **kwargs)
        except Exception:
            db.rollback()
            raise
    return envuelta


def _fecha_real(fecha_visita, offline_sync: bool) -> datetime:
    """Cuándo se hizo la operación.

    Una venta sin señal vale el día en que se entregó, no el que se
    sincronizó. Si el reloj del teléfono está mal, vale la hora del servidor.
    """
    ahora = datetime.now(timezone.utc)
    if not offline_sync or fecha_visita is None:
        return ahora
    if ahora - timedelta(days=7) <= fecha_visita <= ahora:
        return fecha_visita
    return ahora


def _iso_local(fecha: Optional[datetime]) -> str:
    if fecha is None:
        return ""
    if fecha.tzinfo is None:
        fecha = fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(TZ_AR).isoformat()


def _asegurar_visita_compra(
    db: Session,
    pedido: Pedido,
    reparto_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    fecha_visita=None,
) -> Optional[VisitaCliente]:
    """Registra la visita COMPRO del pedido de autoventa una sola vez.

    La venta y el pedido pueden venir de un reintento idempotente o de un
    conflicto de clave: en ese caso la visita ya existe y no se duplica.
    ``fecha_visita`` preserva la hora real capturada en el teléfono cuando la
    venta o el pedido se registraron offline.
    """
    if pedido is None or not pedido.cliente_id:
        return None
    existente = db.query(VisitaCliente).filter(VisitaCliente.pedido_id == pedido.id).first()
    if existente is not None:
        return existente
    cliente = db.query(Cliente).filter(Cliente.id == pedido.cliente_id).first()
    if cliente is None:
        return None
    visita = VisitaCliente(
        cliente_id=cliente.id,
        usuario_id=pedido.preventista_id or 1,
        fecha=pedido_service.normalizar_fecha_visita(fecha_visita),
        resultado="COMPRO",
        pedido_id=pedido.id,
        reparto_id=reparto_id,
        idempotency_key=f"autoventa-pedido-{pedido.id}",
        lat=lat if lat is not None else pedido.lat_captura,
        lng=lng if lng is not None else pedido.lng_captura,
    )
    db.add(visita)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return db.query(VisitaCliente).filter(VisitaCliente.pedido_id == pedido.id).first()
    db.refresh(visita)
    return visita


def _resultado_existente(
    db: Session,
    pedido: Pedido,
    venta: Venta,
    reparto_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    fecha_visita=None,
) -> dict:
    _asegurar_visita_compra(db, pedido, reparto_id, lat, lng, fecha_visita)
    return {
        "venta": {"id": venta.id, "numero": venta.numero, "total": float(venta.total)},
        "pedido": {
            "id": pedido.id,
            "numero": pedido.numero,
            "estado": pedido.estado,
            "total_pedido": float(pedido.total),
            "total_entregado": float(venta.total),
        },
        "ticket": _datos_ticket(db, venta, pedido),
        "warnings": [],
        "solo_pedido": False,
        "idempotente": True,
    }


def _resultado_solo_pedido(
    db: Session,
    pedido: Pedido,
    reparto_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    idempotente: bool = False,
    fecha_visita=None,
) -> dict:
    _asegurar_visita_compra(db, pedido, reparto_id, lat, lng, fecha_visita)
    resultado = {
        "venta": None,
        "pedido": {
            "id": pedido.id,
            "numero": pedido.numero,
            "estado": pedido.estado,
            "total_pedido": float(pedido.total),
            "total_entregado": 0.0,
        },
        "ticket": None,
        "warnings": [],
        "solo_pedido": True,
    }
    if idempotente:
        resultado["idempotente"] = True
    return resultado


def _resultado_existente_por_clave(
    db: Session,
    clave: Optional[str],
    reparto_id: Optional[int],
    lat: Optional[float],
    lng: Optional[float],
    fecha_visita=None,
    *,
    exigir_venta: bool = False,
) -> Optional[dict]:
    """Resultado de un pedido ya registrado con ``clave`` (venta o solo
    pedido), o ``None`` si la clave no existe. Se usa tanto en el reintento
    idempotente como en las carreras de unicidad."""
    if not clave:
        return None
    existente = db.query(Pedido).filter(Pedido.idempotency_key == clave).first()
    if existente is None:
        return None
    if existente.venta_id:
        venta_existente = db.query(Venta).filter(Venta.id == existente.venta_id).first()
        if venta_existente is None:
            if exigir_venta:
                raise ValueError("La venta asociada a esa clave no existe")
            return None
        return _resultado_existente(
            db, existente, venta_existente, reparto_id, lat, lng, fecha_visita
        )
    return _resultado_solo_pedido(
        db, existente, reparto_id, lat, lng, idempotente=True, fecha_visita=fecha_visita
    )


def iniciar_ruta(db: Session, repartidor_id: int, monto_inicial: float = 0) -> dict:
    """Crea un Reparto(AUTOVENTA, EN_RUTA) + su CajaReparto abierta.

    Hay una sola ruta abierta por persona: si ya tiene una, devuelve esa.
    """
    # Escribir primero hace esperar al segundo toque de "Iniciar".
    db.query(Usuario).filter(Usuario.id == repartidor_id).update(
        {"rol": Usuario.rol}, synchronize_session=False
    )
    existente = obtener_ruta_activa(db, repartidor_id)
    if existente:
        db.rollback()
        return existente

    notas = "Autoventa del día"
    if monto_inicial and float(monto_inicial) > 0:
        notas = f"Autoventa del día — cambio inicial ${float(monto_inicial):,.2f}"

    reparto = Reparto(
        fecha=datetime.now(timezone.utc),
        sucursal_id=1,
        zona_id=None,
        repartidor_id=repartidor_id,
        origen="AUTOVENTA",
        estado="EN_RUTA",
        vehiculo=None,
        notas=notas,
    )
    db.add(reparto)
    db.commit()
    db.refresh(reparto)

    caja_reparto_service.asegurar_abierta(db, reparto, monto_inicial=monto_inicial or 0)
    return _ruta_dict(db, reparto)


def obtener_ruta_activa(db: Session, repartidor_id: int) -> Optional[dict]:
    """La ruta de autoventa sin cerrar, aunque sea de otro día.

    Antes solo contaba la de hoy: pasada la medianoche desaparecía de la
    pantalla y quedaba con la plata sin rendir.
    """
    reparto = (
        db.query(Reparto)
        .filter(
            Reparto.origen == "AUTOVENTA",
            Reparto.repartidor_id == repartidor_id,
            Reparto.estado == "EN_RUTA",
        )
        .order_by(Reparto.id.desc())
        .first()
    )
    if reparto is None:
        return None
    return _ruta_dict(db, reparto)


def resolver_ruta(db: Session, usuario: Usuario, reparto_id: Optional[int]) -> int:
    """Ruta donde registrar una operación que mandó el teléfono.

    Si esa ruta ya se rindió (la cerraron en la oficina con ventas todavía en
    el teléfono), va a la que la misma persona tenga abierta ahora.
    """
    persona_id = usuario.id
    if reparto_id is not None:
        reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
        if reparto is None or reparto.origen != "AUTOVENTA":
            raise ValueError("Esa ruta de autoventa no existe")
        if (usuario.rol or "").lower() != "admin" and reparto.repartidor_id != usuario.id:
            raise RutaAjena("La ruta no te pertenece")
        if reparto.estado == "EN_RUTA":
            return reparto.id
        persona_id = reparto.repartidor_id
    ruta = obtener_ruta_activa(db, persona_id)
    if ruta is None:
        raise ValueError(
            "La ruta ya está cerrada. Iniciá una ruta nueva y volvé a intentar."
            if reparto_id is not None else
            "No hay una ruta de autoventa activa. Iniciá una ruta primero."
        )
    return ruta["reparto_id"]


def venta_registrada(db: Session, clave: Optional[str]) -> bool:
    clave = (clave or "").strip()
    return bool(clave) and db.query(Pedido.id).filter(
        Pedido.idempotency_key == clave
    ).first() is not None


def cobro_registrado(db: Session, clave: Optional[str]) -> bool:
    clave = (clave or "").strip()
    return bool(clave) and db.query(CobroSaldo.id).filter(
        CobroSaldo.idempotency_key == clave
    ).first() is not None


def cerrar_ruta(db: Session, reparto_id: int, usuario_id: int) -> dict:
    """Rinde la caja de reparto contra la caja de sucursal."""
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if reparto is None:
        raise ValueError("No se encontró el reparto")
    if reparto.origen != "AUTOVENTA":
        raise ValueError("Este reparto no es de autoventa")
    return caja_reparto_service.cerrar(db, reparto, usuario_id)


def _cobro_existente(db: Session, clave: Optional[str]) -> Optional[dict]:
    if not clave:
        return None
    cobro = db.query(CobroSaldo).filter(CobroSaldo.idempotency_key == clave).first()
    if cobro is None:
        return None
    reparto = db.query(Reparto).filter(Reparto.id == cobro.reparto_id).first()
    cliente = db.query(Cliente).filter(Cliente.id == cobro.cliente_id).first()
    if reparto is None or cliente is None:
        return None
    return _resultado_cobro_saldo(db, cobro, reparto, cliente, True)


def _resultado_cobro_saldo(db: Session, cobro: CobroSaldo, reparto: Reparto, cliente: Cliente, idempotente: bool) -> dict:
    return {
        "cobro": {
            "id": cobro.id,
            "cliente_id": cliente.id,
            "cliente_nombre": cliente.nombre,
            "monto": float(cobro.monto or 0),
            "medio_pago": cobro.medio_pago,
            "saldo_anterior": float(cobro.saldo_anterior or 0),
            "saldo_nuevo": float(cobro.saldo_nuevo or 0),
            "descripcion": cobro.descripcion,
            "fecha": cobro.created_at.isoformat() if cobro.created_at else None,
        },
        "cliente": {
            "id": cliente.id,
            "nombre": cliente.nombre,
            "saldo_cta_corriente": round(float(cliente.saldo_cta_corriente or 0), 2),
        },
        "caja": caja_reparto_service.resumen(db, reparto),
        "idempotente": idempotente,
    }


@_todo_o_nada
def cobrar_saldo(
    db: Session,
    *,
    cliente_id: int,
    monto: float,
    medio_pago: str = "efectivo",
    preventista_id: Optional[int] = None,
    reparto_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    idempotency_key: Optional[str] = None,
) -> dict:
    """Cobra un saldo pendiente (cuenta corriente) en la ruta de Autoventa.

    - Baja `Cliente.saldo_cta_corriente` por el monto cobrado.
    - Suma el cobro a la `CajaReparto` de la ruta (se rinde al cerrar).
    - Registra el detalle en `CobroSaldo` y en Auditoría.
    - Es idempotente por `idempotency_key`: reintentar no cobra dos veces.
    """
    clave = (idempotency_key or "").strip() or None
    existente = _cobro_existente(db, clave)
    if existente is not None:
        return existente

    medio = (medio_pago or "efectivo").strip().lower()
    if medio not in MEDIOS_COBRO_SALDO:
        raise ValueError(f"Medio de pago inválido: {medio_pago}")
    monto_num = round(float(monto or 0), 2)
    if monto_num <= 0:
        raise ValueError("El monto a cobrar debe ser mayor a 0")

    reparto = None
    if reparto_id:
        reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    else:
        ruta = obtener_ruta_activa(db, preventista_id) if preventista_id else None
        if ruta:
            reparto = db.query(Reparto).filter(Reparto.id == ruta["reparto_id"]).first()
    if reparto is None or reparto.origen != "AUTOVENTA" or reparto.estado != "EN_RUTA":
        raise ValueError("No hay una ruta de autoventa activa. Iniciá una ruta primero.")

    # Desde acá las demás operaciones esperan: el saldo leído es el vigente.
    caja = caja_reparto_service.tomar(db, reparto)
    existente = _cobro_existente(db, clave)
    if existente is not None:
        db.rollback()
        return existente
    if caja.estado != "ABIERTA":
        raise ValueError("La caja de la ruta ya está cerrada. Iniciá una nueva ruta.")
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if cliente is None:
        raise ValueError("Cliente no encontrado")

    saldo_anterior = round(float(cliente.saldo_cta_corriente or 0), 2)
    if monto_num > saldo_anterior + 0.005:
        raise ValueError(
            f"El monto (${monto_num:,.2f}) no puede superar el saldo pendiente "
            f"(${saldo_anterior:,.2f})"
        )
    saldo_nuevo = round(max(0.0, saldo_anterior - monto_num), 2)

    cobro = CobroSaldo(
        cliente_id=cliente.id,
        reparto_id=reparto.id,
        preventista_id=preventista_id,
        sucursal_id=reparto.sucursal_id,
        monto=monto_num,
        medio_pago=medio,
        saldo_anterior=saldo_anterior,
        saldo_nuevo=saldo_nuevo,
        descripcion=f"Cobro saldo cuenta corriente - {cliente.nombre}",
        lat=lat,
        lng=lng,
        idempotency_key=clave,
    )
    db.add(cobro)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existente = _cobro_existente(db, clave)
        if existente is not None:
            return existente
        raise ValueError("No se pudo registrar el cobro; reintentá")

    cliente.saldo_cta_corriente = saldo_nuevo

    # registrar_cobro comitea: persiste el cobro, el nuevo saldo y el total de
    # la caja de la ruta en la misma transacción.
    caja_reparto_service.registrar_cobro(db, reparto, medio, monto_num)
    db.refresh(cobro)
    db.refresh(cliente)

    try:
        auditoria_service.registrar(db, preventista_id or 1, "cobro_saldo_ruta", None, None, {
            "cobro_id": cobro.id,
            "cliente_id": cliente.id,
            "reparto_id": reparto.id,
            "monto": monto_num,
            "medio_pago": medio,
            "saldo_anterior": saldo_anterior,
            "saldo_nuevo": saldo_nuevo,
        })
    except Exception as e:
        logger.warning(f"No se pudo auditar el cobro de saldo {cobro.id}: {e}")

    return _resultado_cobro_saldo(db, cobro, reparto, cliente, False)


def _normalizar_cobros(cobros: Optional[List[dict]], medio_default: str) -> List[dict]:
    normalizados = []
    for cobro in cobros or []:
        medio = (cobro.get("medio_pago") or medio_default or "efectivo").strip().lower()
        if medio == "cta_corriente":
            raise ValueError("Una venta cobrada no puede llevar un cobro a cuenta corriente")
        if medio not in MEDIOS_PAGO:
            raise ValueError(f"Medio de pago inválido: {medio}")
        monto = round(float(cobro.get("monto") or 0), 2)
        if monto <= 0:
            raise ValueError("El monto de cada cobro debe ser mayor a 0")
        normalizados.append({"medio_pago": medio, "monto": monto})
    return normalizados


def _promos_de(resueltos, campo_cantidad, campo_subtotal, calculo_bulto, ofertas) -> dict:
    """Ofertas sobre el carrito, después del descuento por bulto combinado."""
    lineas = []
    for idx, r in enumerate(resueltos):
        producto = r["producto"]
        en_bulto = calculo_bulto["lineas"].get(idx) or {}
        lineas.append({
            "linea_id": idx,
            "producto_id": producto.id,
            "nombre": producto.nombre,
            "unidad": r["unidad"],
            "cantidad": r[campo_cantidad],
            "factor": producto.unidades_por_bulto,
            "solo_bulto": not precio_service.venta_unidad_habilitada(producto),
            "neto": r[campo_subtotal] - float(en_bulto.get("descuento") or 0),
        })
    return promo_service.calcular(lineas, ofertas)


def _renglon_gratis(producto, unidad, cantidad, entregada, info) -> dict:
    return {
        "producto": producto,
        "unidad": unidad,
        "cantidad": cantidad,
        "cantidad_entregada": min(entregada, cantidad),
        "precio": 0.0,
        "subtotal": 0.0,
        "subtotal_entrega": 0.0,
        "bonificacion": True,
        "oferta_info": info,
    }


def _bonificaciones_de(resueltos, promos_pedido, promos_entrega) -> List[dict]:
    """Unidades sin cargo: lo prometido por el pedido y lo que se entrega ahora."""
    productos = {r["producto"].id: r["producto"] for r in resueltos}
    ahora = {b["producto_id"]: b for b in promos_entrega["bonificaciones"]}
    salida = []
    for b in promos_pedido["bonificaciones"]:
        entrega = ahora.get(b["producto_id"])
        salida.append(_renglon_gratis(
            productos[b["producto_id"]], b["unidad"], b["cantidad"],
            entrega["cantidad"] if entrega else 0, b["info"],
        ))
    return salida


def _bonificaciones_offline(db: Session, bonificaciones) -> List[dict]:
    salida = []
    for b in bonificaciones or []:
        producto = db.query(Producto).filter(Producto.id == b.get("producto_id")).first()
        cantidad = float(b.get("cantidad") or 0)
        if producto is None or cantidad <= 0:
            continue
        salida.append(_renglon_gratis(
            producto,
            "bulto" if b.get("unidad") == "bulto" else "unidad",
            cantidad,
            max(0.0, float(b.get("cantidad_entregada") or 0)),
            str(b.get("info") or "Bonificación")[:200],
        ))
    return salida


def _avisar_stock_regalo(db: Session, regalo: dict, resueltos, warnings: List[str]) -> None:
    producto = regalo["producto"]
    if regalo["cantidad_entregada"] <= 0:
        return

    def base(r):
        factor = float(producto.unidades_por_bulto or 1) if r["unidad"] == "bulto" else 1.0
        return r["cantidad_entregada"] * factor

    disponible = stock_service.disponible(db, producto.id)
    if disponible is None:
        return
    vendidas = sum(base(r) for r in resueltos if r["producto"].id == producto.id)
    # Si ya no alcanzaba para lo vendido, ese aviso salió con el renglón.
    if disponible >= vendidas and disponible < vendidas + base(regalo):
        warnings.append(
            f"Stock de {producto.nombre} insuficiente para la bonificación: "
            f"disponible {disponible:g}, salen {vendidas + base(regalo):g} u."
        )


@_todo_o_nada
def crear_autoventa(
    db: Session,
    *,
    cliente_id: int,
    items: List[dict],
    condicion_pago: str = "CONTRA_ENTREGA",
    cobros: Optional[List[dict]] = None,
    preventista_id: Optional[int] = None,
    reparto_id: Optional[int] = None,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    idempotency_key: Optional[str] = None,
    forzar_stock: bool = False,
    offline_sync: bool = False,
    descuento_bulto: Optional[float] = None,
    descuento_detalle: Optional[list] = None,
    descuento_pedido: Optional[float] = None,
    descuento_pedido_detalle: Optional[list] = None,
    bonificaciones: Optional[List[dict]] = None,
    fecha_visita=None,
) -> dict:
    """Crea pedido + venta + descuento de stock + cobro.

    Soporta entrega parcial: cada ítem puede traer ``cantidad_entregada``
    (por defecto se entrega la cantidad pedida completa). El pedido guarda lo
    pedido y lo pendiente; la venta, el stock, la caja y los cobros se mueven
    solo por la cantidad entregada ahora.

    Si nada se entrega ahora (todas las líneas con ``cantidad_entregada = 0``)
    se registra **solo el pedido** (``CONFIRMADO``: reserva stock y sigue el
    camino normal; sin venta, caja, cobros, boleta ni ticket). En todos los casos exitosos se registra la
    visita del cliente como ``COMPRO`` asociada al pedido.

    Pedido, venta, stock y cobros se guardan juntos: o queda todo o no queda
    nada, y el reintento con la misma clave la registra completa. La boleta y
    la visita van después porque se pueden rehacer.

    Args:
        items: [{producto_id, cantidad, cantidad_entregada, unidad_pedido}]
        cobros: [{medio_pago, monto}] — obligatorio salvo cuenta corriente y
            debe sumar el total entregado ahora. Se ignora si no hay entrega.
        forzar_stock: confirma la venta aunque falte stock (el frontend lo
            manda después de mostrar los warnings).
        fecha_visita: hora real de la visita capturada en el teléfono (ventas
            y pedidos offline). Si falta, se usa el momento actual.

    Returns:
        {venta, pedido, ticket, warnings, solo_pedido}
    """
    if not items:
        raise ValueError("Agregá al menos un producto")
    if fecha_visita is not None:
        # Validar antes de tocar la base: una fecha inválida no debe dejar el pedido a medias.
        fecha_visita = pedido_service.normalizar_fecha_visita(fecha_visita)

    clave = (idempotency_key or "").strip() or None
    existente = _resultado_existente_por_clave(
        db, clave, reparto_id, lat, lng, fecha_visita, exigir_venta=True
    )
    if existente is not None:
        return existente

    reparto = None
    if reparto_id:
        reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if reparto is None or reparto.origen != "AUTOVENTA":
        raise ValueError("No hay una ruta de autoventa activa. Iniciá una ruta primero.")
    # Desde acá las demás operaciones esperan: stock, saldo, numeración y caja
    # se leen vigentes.
    caja_reparto_service.tomar(db, reparto)
    if venta_registrada(db, clave):
        db.rollback()
        return _resultado_existente_por_clave(db, clave, reparto_id, lat, lng, fecha_visita)
    if reparto.estado != "EN_RUTA":
        raise ValueError("No hay una ruta de autoventa activa. Iniciá una ruta primero.")
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if cliente is None:
        raise ValueError("Cliente no encontrado")
    # Lo ya entregado sin señal se registra igual: la plata está cobrada.
    if cliente.activo is False and not offline_sync:
        raise ValueError(f"{cliente.nombre} está dado de baja")
    fecha_real = _fecha_real(fecha_visita, offline_sync)

    lista_precio_id = getattr(cliente, "lista_precio_id", None)
    warnings = []
    resueltos = []
    lineas_bulto_pedido = []
    lineas_bulto_entrega = []
    subtotal_pedido = 0.0
    subtotal_entrega = 0.0
    hay_entrega = False
    hay_pendiente = False
    salen = {}  # producto -> unidades sueltas que se entregan ahora

    # Resolver precios, grupos y stock antes de tocar la base.
    for idx, it in enumerate(items):
        producto = db.query(Producto).filter(Producto.id == it["producto_id"]).first()
        if producto is None:
            raise ValueError(f"Producto {it['producto_id']} no encontrado")
        if producto.activo is False and not offline_sync:
            raise ValueError(f"{producto.nombre} ya no está a la venta")

        unidad_solicitada = "bulto" if (it.get("unidad_pedido") or "unidad").lower() == "bulto" else "unidad"
        cantidad_pedida = float(it["cantidad"])
        if cantidad_pedida <= 0:
            raise ValueError("La cantidad debe ser mayor a 0")

        entregada_raw = it.get("cantidad_entregada")
        if entregada_raw is None:
            cantidad_entrega = cantidad_pedida
        else:
            try:
                cantidad_entrega = float(entregada_raw)
            except (TypeError, ValueError):
                raise ValueError("La cantidad entregada es inválida")
        if cantidad_entrega < -1e-9:
            raise ValueError("La cantidad entregada no puede ser negativa")
        if cantidad_entrega > cantidad_pedida + 1e-9:
            raise ValueError("La cantidad entregada no puede superar la cantidad pedida")
        cantidad_entrega = round(max(0.0, min(cantidad_pedida, cantidad_entrega)), 3)
        if cantidad_entrega > 0:
            hay_entrega = True
        if cantidad_entrega < cantidad_pedida - 1e-9:
            hay_pendiente = True

        precio_service.validar_tipo_venta(producto, unidad_solicitada)
        factor = float(producto.unidades_por_bulto or 1) or 1.0
        base_pedida = cantidad_pedida * factor if unidad_solicitada == "bulto" else cantidad_pedida
        base_entrega = cantidad_entrega * factor if unidad_solicitada == "bulto" else cantidad_entrega
        venta_bulto_ok = precio_service.venta_bulto_habilitada(producto)
        grupo = producto.grupo_bulto if (
            venta_bulto_ok and producto.grupo_bulto and producto.grupo_bulto.activo
        ) else None
        es_grupo = grupo is not None
        precio_congelado = it.get("precio_unitario") if offline_sync else None

        if es_grupo:
            # Los productos agrupados se venden por unidad; el bulto es una
            # regla de precio sobre la suma de unidades del grupo.
            unidad = "unidad"
            cantidad_linea_pedida = base_pedida
            cantidad_linea_entrega = base_entrega
            if precio_congelado is not None:
                precio = float(precio_congelado)
            else:
                precio = precio_service.precio_para_vender(
                    db, producto, "unidad", cliente=cliente,
                    lista_precio_id=lista_precio_id,
                )
            precio_bulto_ref = float(
                precio_service.resolver_precio(
                    db, producto, "bulto", cliente=cliente,
                    lista_precio_id=lista_precio_id,
                ) or precio * factor
            )
            precio_unidad_ref = precio
            precio_bulto_unidad = precio_bulto_ref / factor if factor else precio
        else:
            unidad = unidad_solicitada
            cantidad_linea_pedida = cantidad_pedida
            cantidad_linea_entrega = cantidad_entrega
            if precio_congelado is not None:
                precio = float(precio_congelado)
            else:
                precio = precio_service.precio_para_vender(
                    db, producto, unidad, cliente=cliente,
                    lista_precio_id=lista_precio_id,
                )
            precio_unidad_ref = float(
                precio_service.resolver_precio(
                    db, producto, "unidad", cliente=cliente,
                    lista_precio_id=lista_precio_id,
                ) or 0
            )
            precio_bulto_ref = float(
                precio_service.resolver_precio(
                    db, producto, "bulto", cliente=cliente,
                    lista_precio_id=lista_precio_id,
                ) or precio_unidad_ref * factor
            )
            precio_bulto_unidad = precio_bulto_ref / factor if factor else precio_unidad_ref

        if precio < 0:
            raise ValueError("El precio no puede ser negativo")
        precio = round(float(precio), 2)
        precio_unidad_ref = round(float(precio_unidad_ref), 2)
        precio_bulto_unidad = round(float(precio_bulto_unidad), 6)

        if base_entrega > 0:
            salen[producto] = salen.get(producto, 0) + base_entrega

        subtotal_item = round(cantidad_linea_pedida * precio, 2)
        subtotal_item_entrega = round(cantidad_linea_entrega * precio, 2)
        subtotal_pedido = round(subtotal_pedido + subtotal_item, 2)
        subtotal_entrega = round(subtotal_entrega + subtotal_item_entrega, 2)
        grupo_nombre = grupo.nombre if grupo else None
        grupo_unidades = int(grupo.unidades_por_bulto) if grupo else None
        resueltos.append({
            "producto": producto,
            "unidad": unidad,
            "cantidad": cantidad_linea_pedida,
            "cantidad_entregada": cantidad_linea_entrega,
            "precio": precio,
            "subtotal": subtotal_item,
            "subtotal_entrega": subtotal_item_entrega,
            "bonificacion": False,
            "oferta_info": None,
        })
        base_linea = {
            "linea_id": idx,
            "producto_id": producto.id,
            "grupo_bulto_id": producto.grupo_bulto_id if venta_bulto_ok else None,
            "grupo_bulto_nombre": grupo_nombre,
            "grupo_unidades": grupo_unidades,
            "precio_unidad": precio_unidad_ref,
            "precio_bulto_unidad": precio_bulto_unidad,
        }
        lineas_bulto_pedido.append({**base_linea, "cantidad_base": base_pedida})
        lineas_bulto_entrega.append({**base_linea, "cantidad_base": base_entrega})

    for producto, unidades in salen.items():
        disp = stock_service.disponible(db, producto.id)
        if producto.controla_stock is not False and disp < unidades:
            warnings.append(
                f"Stock de {producto.nombre} insuficiente: disponible {disp:g}, "
                f"se venden {unidades:g} u."
            )

    if hay_entrega:
        caja = caja_reparto_service.asegurar_abierta(db, reparto)
        if caja.estado != "ABIERTA":
            raise ValueError("La caja de la ruta ya está cerrada. Iniciá una nueva ruta.")

    calculo_pedido = bulto_service.calcular(lineas_bulto_pedido)
    calculo_entrega = bulto_service.calcular(lineas_bulto_entrega)
    ofertas = promo_service.ofertas_por_producto(db, [r["producto"].id for r in resueltos])
    promos_pedido = _promos_de(resueltos, "cantidad", "subtotal", calculo_pedido, ofertas)
    promos_entrega = _promos_de(
        resueltos, "cantidad_entregada", "subtotal_entrega", calculo_entrega, ofertas
    )
    if offline_sync:
        # Vendido sin señal: vale lo que mostró el teléfono, también los regalos.
        gratis = _bonificaciones_offline(db, bonificaciones)
    else:
        gratis = _bonificaciones_de(resueltos, promos_pedido, promos_entrega)
    for idx, r in enumerate(resueltos):
        linea = promos_pedido["lineas"].get(idx) or promos_entrega["lineas"].get(idx)
        r["oferta_info"] = linea["info"] if linea else None
    for g in gratis:
        if g["cantidad_entregada"] < g["cantidad"] - 1e-9:
            hay_pendiente = True
        _avisar_stock_regalo(db, g, resueltos, warnings)
    resueltos.extend(gratis)

    if offline_sync and descuento_pedido is not None:
        descuento_pedido_val = round(max(0.0, min(float(descuento_pedido), subtotal_pedido)), 2)
        detalle_pedido = descuento_pedido_detalle or calculo_pedido["detalle"]
    else:
        descuento_pedido_val = round(calculo_pedido["descuento"] + promos_pedido["descuento"], 2)
        detalle_pedido = calculo_pedido["detalle"] + promos_pedido["detalle"]
    if offline_sync and descuento_bulto is not None:
        descuento_entrega = round(max(0.0, min(float(descuento_bulto), subtotal_entrega)), 2)
        detalle_entrega = descuento_detalle or calculo_entrega["detalle"]
    else:
        descuento_entrega = round(calculo_entrega["descuento"] + promos_entrega["descuento"], 2)
        detalle_entrega = calculo_entrega["detalle"] + promos_entrega["detalle"]
    total_pedido = round(subtotal_pedido - descuento_pedido_val, 2)
    total_entrega = round(subtotal_entrega - descuento_entrega, 2)

    condicion = (condicion_pago or "CONTRA_ENTREGA").strip().upper()
    if not hay_entrega:
        # Solo pedido: no hay entrega, cobro, caja ni boleta. Se ignora
        # cualquier cobro que haya mandado el cliente.
        medio_venta = None
        cobros_norm = []
    elif condicion in CONDICIONES_CTA_CORRIENTE:
        if cobros:
            raise ValueError("Una venta a cuenta corriente no lleva cobros")
        medio_venta = "cta_corriente"
        cobros_norm = []
    else:
        medio_default = CONDICION_MEDIO.get(condicion)
        if medio_default is None:
            medio_default = condicion.lower()
            if medio_default not in MEDIOS_PAGO:
                medio_default = "efectivo"
        cobros_norm = _normalizar_cobros(cobros, medio_default)
        if not cobros_norm:
            raise ValueError("Registrá al menos un cobro para la venta")
        suma_cobros = round(sum(c["monto"] for c in cobros_norm), 2)
        if abs(suma_cobros - total_entrega) > 0.01:
            raise ValueError(
                f"Los cobros suman ${suma_cobros:,.2f} y el total entregado es ${total_entrega:,.2f}"
            )
        medios = {c["medio_pago"] for c in cobros_norm}
        medio_venta = next(iter(medios)) if len(medios) == 1 else "mixto"

    if warnings and not forzar_stock:
        raise RequiereConfirmacionStock(warnings)

    pedido = Pedido(
        numero=numero_service.siguiente_numero(db, Pedido, prefijo="P"),
        cliente_id=cliente.id,
        sucursal_id=reparto.sucursal_id,
        preventista_id=preventista_id,
        lista_precio_id=lista_precio_id,
        origen="AUTOVENTA",
        estado="CONFIRMADO",
        condicion_pago=condicion,
        fecha_pedido=fecha_real,
        lat_captura=lat,
        lng_captura=lng,
        idempotency_key=clave,
    )
    db.add(pedido)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existente = _resultado_existente_por_clave(
            db, clave, reparto.id, lat, lng, fecha_visita
        )
        if existente is not None:
            return existente
        raise ValueError("No se pudo registrar la venta; reintentá")

    for r in resueltos:
        db.add(PedidoItem(
            pedido_id=pedido.id,
            producto_id=r["producto"].id,
            unidad_pedido=r["unidad"],
            cantidad=r["cantidad"],
            precio_unitario=r["precio"],
            descuento=0.0,
            subtotal=r["subtotal"],
            es_bonificacion=r["bonificacion"],
            oferta_info=r["oferta_info"],
            cantidad_entregada=r["cantidad_entregada"],
        ))

    pedido.subtotal = subtotal_pedido
    pedido.descuento = descuento_pedido_val
    pedido.descuento_detalle = detalle_pedido
    pedido.total = total_pedido

    if not hay_entrega:
        # Solo pedido: queda confirmado, como uno de Nuevo Pedido. No hay
        # venta, movimiento de stock, caja, cobro, boleta ni ticket.
        pedido.fecha_entrega = None
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existente = _resultado_existente_por_clave(
                db, clave, reparto.id, lat, lng, fecha_visita
            )
            if existente is not None:
                return existente
            raise ValueError("No se pudo registrar el pedido; reintentá")
        db.refresh(pedido)
        return _resultado_solo_pedido(db, pedido, reparto.id, lat, lng, fecha_visita=fecha_visita)

    venta = venta_service.crear_venta(
        db,
        usuario_id=preventista_id or 1,
        cliente_id=cliente.id,
        sucursal_id=reparto.sucursal_id,
        notas=f"Autoventa - Pedido {pedido.numero}",
        commit=False,
    )
    venta.fecha = fecha_real

    for r in resueltos:
        if r["cantidad_entregada"] <= 0:
            continue
        venta_service.agregar_item(
            db, venta, r["producto"].id, r["cantidad_entregada"],
            precio_unitario=r["precio"],
            unidad_pedido=r["unidad"],
            oferta_tipo=(
                "bonificacion" if r["bonificacion"] else "oferta" if r["oferta_info"] else None
            ),
            oferta_info=r["oferta_info"],
            commit=False,
        )

    venta = venta_service.confirmar_venta(
        db, venta,
        medio_pago=medio_venta,
        usuario_id=preventista_id or 1,
        verificar_caja=False,
        registrar_caja=False,
        emitir_afip=False,
        verificar_credito=False,
        descuento=descuento_entrega,
        descuento_detalle=detalle_entrega,
        commit=False,
    )

    pedido.venta_id = venta.id
    if hay_pendiente:
        pedido.estado = "REPROGRAMADO"
        pedido.fecha_entrega = None
    else:
        pedido.estado = "ENTREGADO"
        pedido.fecha_entrega = fecha_real

    for cobro in cobros_norm:
        caja_reparto_service.registrar_cobro(
            db, reparto, cobro["medio_pago"], cobro["monto"], commit=False
        )
    db.commit()

    try:
        comprobante_service.generar_boleta(db, pedido, descuento=descuento_entrega)
    except Exception as e:
        logger.warning(f"No se pudo generar la boleta del pedido {pedido.numero}: {e}")

    db.refresh(pedido)
    db.refresh(venta)
    _asegurar_visita_compra(db, pedido, reparto.id, lat, lng, fecha_visita)

    return {
        "venta": {"id": venta.id, "numero": venta.numero, "total": float(venta.total)},
        "pedido": {
            "id": pedido.id,
            "numero": pedido.numero,
            "estado": pedido.estado,
            "total_pedido": float(pedido.total),
            "total_entregado": float(venta.total),
        },
        "ticket": _datos_ticket(db, venta, pedido),
        "warnings": warnings,
        "solo_pedido": False,
    }


def datos_ticket(db: Session, venta_id: int) -> dict:
    """Devuelve la data estructurada del ticket para impresión ESC/POS."""
    venta = db.query(Venta).filter(Venta.id == venta_id).first()
    if venta is None:
        raise ValueError("Venta no encontrada")
    pedido = db.query(Pedido).filter(Pedido.venta_id == venta.id).first()
    return _datos_ticket(db, venta, pedido)


def datos_negocio(db: Session) -> dict:
    """Datos del negocio para el encabezado del ticket (cacheables offline)."""
    from app.services import config_service

    def texto(clave: str) -> str:
        return (config_service.get_config(db, clave) or "").strip()

    def hasta_tres(prefijo: str) -> list:
        return [texto(f"{prefijo}_{i}") for i in range(1, 4) if texto(f"{prefijo}_{i}")]

    return {
        # Nombre comercial (Ajustes > Ticket); si falta, la razón social de facturas.
        "negocio_nombre": texto("ticket_nombre") or texto("empresa_nombre") or "Apex Mayorista",
        "negocio_direccion": config_service.get_config(db, "empresa_domicilio") or "",
        "negocio_telefono": (
            config_service.get_config(db, "empresa_telefono")
            or config_service.get_config(db, "telefono")
            or ""
        ),
        "ticket_aliases": hasta_tres("ticket_alias"),
        "ticket_titulares": hasta_tres("ticket_titular"),
        "ticket_telefonos": hasta_tres("ticket_telefono"),
    }


def _datos_ticket(db: Session, venta: Venta, pedido: Optional[Pedido]) -> dict:
    cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first() if venta.cliente_id else None

    items_ticket = []
    for vi in venta.items:
        producto = db.query(Producto).filter(Producto.id == vi.producto_id).first()
        items_ticket.append({
            "nombre": producto.nombre if producto else "Producto",
            "cantidad": float(vi.cantidad),
            "unidad": vi.unidad_pedido or "unidad",
            "unidades_por_bulto": float(vi.unidades_por_bulto) if vi.unidades_por_bulto else None,
            "precio_unitario": float(vi.precio_unitario),
            "subtotal": float(vi.subtotal),
            "bonificacion": vi.oferta_tipo == "bonificacion",
        })

    negocio = datos_negocio(db)
    return {
        **negocio,
        "fecha": _iso_local(venta.fecha),
        "venta_numero": venta.numero,
        "pedido_numero": pedido.numero if pedido else "",
        "cliente_nombre": cliente.nombre if cliente else "Consumidor Final",
        "cliente_codigo": getattr(cliente, "codigo_cliente", None) if cliente else None,
        "items": items_ticket,
        "subtotal": float(venta.subtotal),
        "descuento": float(venta.descuento or 0),
        "descuento_detalle": venta.descuento_detalle or [],
        "total": float(venta.total),
        "medio_pago": venta.medio_pago or "efectivo",
    }


def _ruta_dict(db: Session, reparto: Reparto) -> dict:
    caja = caja_reparto_service.resumen(db, reparto)
    return {
        "reparto_id": reparto.id,
        "estado": reparto.estado,
        "fecha": reparto.fecha.isoformat() if reparto.fecha else None,
        "de_otro_dia": _iso_local(reparto.fecha)[:10] != _iso_local(datetime.now(timezone.utc))[:10],
        "caja": caja,
    }
