"""Servicio de Repartos (hoja de ruta).

Un reparto organiza pedidos confirmados. **No entrega**: entregar (generar la
Venta, descontar stock, cobrar) es M5. Acá solo se arma, se ordena, se cambia
de estado y se calcula el consolidado de carga.
"""

from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.pedido import Pedido
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.services import recorrido_service

ESTADOS = ("PLANIFICADO", "EN_PREPARACION", "CARGADO", "EN_RUTA", "CERRADO")
ESTADOS_ACTIVOS = ("PLANIFICADO", "EN_PREPARACION", "CARGADO", "EN_RUTA")
ESTADOS_ENTREGA_FINALES = ("ENTREGADO", "PARCIAL", "RECHAZADO", "REPROGRAMADO")

TRANSICIONES = {
    "PLANIFICADO": {"EN_PREPARACION"},
    "EN_PREPARACION": {"CARGADO", "PLANIFICADO"},
    "CARGADO": {"EN_RUTA"},
    "EN_RUTA": {"CERRADO"},
    "CERRADO": set(),
}


def _a_datetime(fecha) -> datetime:
    if isinstance(fecha, datetime):
        return fecha
    return datetime(fecha.year, fecha.month, fecha.day, tzinfo=timezone.utc)


def _pedidos_en_repartos_activos(db: Session, pedido_ids=None) -> set:
    # Solo cuenta paradas todavía pendientes: una vez entregada/rechazada, el
    # pedido puede volver a entrar a otro reparto (reprogramación).
    query = (
        db.query(RepartoPedido.pedido_id)
        .join(Reparto, Reparto.id == RepartoPedido.reparto_id)
        .filter(
            Reparto.estado.in_(ESTADOS_ACTIVOS),
            RepartoPedido.estado_entrega == "PENDIENTE",
        )
    )
    if pedido_ids:
        query = query.filter(RepartoPedido.pedido_id.in_(pedido_ids))
    return {row[0] for row in query.all()}


def reparto_activo_de_pedido(db: Session, pedido_id: int) -> Optional[RepartoPedido]:
    """Parada pendiente del pedido en un reparto activo (si la hay)."""
    return (
        db.query(RepartoPedido)
        .join(Reparto, Reparto.id == RepartoPedido.reparto_id)
        .filter(
            RepartoPedido.pedido_id == pedido_id,
            Reparto.estado.in_(ESTADOS_ACTIVOS),
            RepartoPedido.estado_entrega == "PENDIENTE",
        )
        .first()
    )


def crear(
    db: Session,
    fecha,
    zona: Optional[Zona] = None,
    repartidor: Optional[Usuario] = None,
    vehiculo: Optional[str] = None,
    notas: Optional[str] = None,
    sucursal_id: int = 1,
) -> Reparto:
    reparto = Reparto(
        fecha=_a_datetime(fecha),
        zona_id=zona.id if zona else None,
        repartidor_id=repartidor.id if repartidor else None,
        vehiculo=vehiculo,
        notas=notas,
        estado="PLANIFICADO",
        sucursal_id=sucursal_id,
    )
    db.add(reparto)
    db.commit()
    db.refresh(reparto)
    return reparto


def repartidores_activos(db: Session) -> List[Usuario]:
    return (
        db.query(Usuario)
        .filter(Usuario.rol == "repartidor", Usuario.activo == True)
        .order_by(Usuario.nombre)
        .all()
    )


def asignar_repartidor(db: Session, reparto: Reparto, repartidor_id: Optional[int]) -> Reparto:
    """Cambia quién lleva el reparto. En la calle solo se puede completar si faltaba."""
    if reparto.estado == "CERRADO":
        raise ValueError("El reparto ya está cerrado")
    if reparto.estado == "EN_RUTA" and reparto.repartidor_id and reparto.repartidor_id != repartidor_id:
        raise ValueError("El reparto ya salió con otro repartidor")
    if repartidor_id is not None:
        existe = (
            db.query(Usuario.id)
            .filter(Usuario.id == repartidor_id, Usuario.rol == "repartidor", Usuario.activo == True)
            .first()
        )
        if not existe:
            raise ValueError("El repartidor elegido no existe o está inactivo")
    reparto.repartidor_id = repartidor_id
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    if caja is not None:
        caja.repartidor_id = repartidor_id
    db.commit()
    db.refresh(reparto)
    return reparto


def _siguiente_orden(reparto: Reparto) -> int:
    return max((rp.orden or 0) for rp in reparto.pedidos) + 1 if reparto.pedidos else 1


def agregar_pedido(
    db: Session, reparto: Reparto, pedido: Pedido, orden: Optional[int] = None
) -> RepartoPedido:
    existente = (
        db.query(RepartoPedido)
        .filter(RepartoPedido.reparto_id == reparto.id, RepartoPedido.pedido_id == pedido.id)
        .first()
    )
    if existente:
        return existente

    if pedido.estado not in ("CONFIRMADO", "PREPARADO", "REPROGRAMADO"):
        raise ValueError(f"El pedido {pedido.numero} está en {pedido.estado} y no se puede cargar")
    if pedido.id in _pedidos_en_repartos_activos(db, [pedido.id]):
        raise ValueError(f"El pedido {pedido.numero} ya está en otro reparto activo")

    rp = RepartoPedido(
        reparto_id=reparto.id,
        pedido_id=pedido.id,
        orden=orden if orden is not None else _siguiente_orden(reparto),
        estado_entrega="PENDIENTE",
    )
    db.add(rp)
    db.commit()
    db.refresh(rp)
    return rp


def agregar_pedidos(db: Session, reparto: Reparto, pedidos: List[Pedido]) -> None:
    """Agrega paradas y las ubica en el recorrido, salvo que alguien lo haya
    acomodado a mano: en ese caso van al final y no se mueve nada."""
    acomodar = recorrido_service.sigue_lo_sugerido(db, reparto)
    try:
        for pedido in pedidos:
            agregar_pedido(db, reparto, pedido)
    finally:
        db.refresh(reparto)
        if acomodar:
            recorrido_service.ordenar(db, reparto)


def quitar_pedido(db: Session, reparto: Reparto, pedido_id: int) -> bool:
    if reparto.estado not in ("PLANIFICADO", "EN_PREPARACION"):
        raise ValueError("Solo se pueden quitar pedidos en PLANIFICADO o EN_PREPARACION")
    rp = (
        db.query(RepartoPedido)
        .filter(RepartoPedido.reparto_id == reparto.id, RepartoPedido.pedido_id == pedido_id)
        .first()
    )
    if not rp:
        return False
    db.delete(rp)
    db.commit()
    return True


def reordenar(db: Session, reparto: Reparto, orden_dict: Dict[int, int]) -> List[RepartoPedido]:
    valores = list(orden_dict.values())
    if len(valores) != len(set(valores)):
        raise ValueError("El orden no puede tener valores repetidos")
    rps = {rp.pedido_id: rp for rp in reparto.pedidos}
    for pedido_id, nuevo_orden in orden_dict.items():
        rp = rps.get(int(pedido_id))
        if rp is None:
            raise ValueError(f"El pedido {pedido_id} no pertenece a este reparto")
        rp.orden = int(nuevo_orden)
    db.commit()
    return sorted(reparto.pedidos, key=lambda r: r.orden)


def pedidos_pendientes_para_zona(
    db: Session, fecha, zona_id: int
) -> List[Pedido]:
    """Pedidos de la zona listos para cargar en un reparto, sin reparto activo.

    - ``PREPARADO`` (ticket/remito ya impreso desde Pipeline): entra siempre,
      sea cual sea el día de visita del cliente; ya está listo para despachar.
    - ``CONFIRMADO`` y ``REPROGRAMADO``: entran si el cliente tiene visita ese
      día (regla histórica de armado por zona y día).
    """
    dia = _a_datetime(fecha).weekday()
    clientes_zona = [
        row[0] for row in db.query(Cliente.id).filter(
            Cliente.activo == True,
            Cliente.zona_id == zona_id,
        ).all()
    ]
    if not clientes_zona:
        return []
    clientes_dia = [
        row[0] for row in db.query(Cliente.id).filter(
            Cliente.id.in_(clientes_zona),
            Cliente.dia_visita == dia,
        ).all()
    ]
    asignados = _pedidos_en_repartos_activos(db)
    condiciones = [Pedido.estado == "PREPARADO"]
    if clientes_dia:
        condiciones.append(and_(
            Pedido.estado.in_(("CONFIRMADO", "REPROGRAMADO")),
            Pedido.cliente_id.in_(clientes_dia),
        ))
    query = db.query(Pedido).filter(
        Pedido.cliente_id.in_(clientes_zona),
        or_(*condiciones),
    )
    if asignados:
        query = query.filter(Pedido.id.notin_(list(asignados)))
    return query.order_by(Pedido.fecha_pedido).all()


def armar_por_zona_y_dia(
    db: Session,
    fecha,
    zona: Zona,
    repartidor: Optional[Usuario] = None,
    vehiculo: Optional[str] = None,
) -> Reparto:
    reparto = crear(db, fecha, zona=zona, repartidor=repartidor, vehiculo=vehiculo)
    for pedido in pedidos_pendientes_para_zona(db, fecha, zona.id):
        agregar_pedido(db, reparto, pedido)
    db.refresh(reparto)
    recorrido_service.ordenar(db, reparto)
    return reparto


def validar_transicion(actual: str, nuevo: str) -> None:
    if nuevo not in TRANSICIONES.get(actual, set()):
        raise ValueError(f"Transición de reparto inválida: {actual} → {nuevo}")


def cambiar_estado(db: Session, reparto: Reparto, nuevo: str) -> Reparto:
    if nuevo == reparto.estado:
        return reparto
    validar_transicion(reparto.estado, nuevo)

    if nuevo == "CERRADO":
        pendientes = [rp for rp in reparto.pedidos
                      if (rp.estado_entrega or "PENDIENTE") not in ESTADOS_ENTREGA_FINALES]
        if pendientes:
            raise ValueError(
                "No se puede cerrar el reparto: hay paradas sin estado de entrega final"
            )
        # Cerrar sin rendir dejaría la plata del repartidor fuera de la caja.
        caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
        if caja is not None and caja.estado == "ABIERTA":
            raise ValueError(
                "El reparto se cierra al rendir su caja: hacelo desde Arqueos y Caja, "
                "en 'Cajas en la calle'."
            )

    reparto.estado = nuevo

    if nuevo == "PLANIFICADO":
        # Volver atrás no debe borrar el avance del Pipeline: si el remito ya
        # se imprimió el pedido sigue Preparado; si no, vuelve a Confirmado.
        for rp in reparto.pedidos:
            pedido = rp.pedido
            if pedido and pedido.estado in ("CONFIRMADO", "PREPARADO"):
                pedido.estado = "PREPARADO" if pedido.remito_impreso else "CONFIRMADO"
    else:
        objetivo = {
            "EN_PREPARACION": "PREPARADO",
            "EN_RUTA": "EN_RUTA",
        }.get(nuevo)
        if objetivo:
            for rp in reparto.pedidos:
                if rp.pedido:
                    rp.pedido.estado = objetivo

    db.commit()
    db.refresh(reparto)

    if nuevo == "EN_RUTA":
        from app.services import caja_reparto_service
        caja_reparto_service.asegurar_abierta(db, reparto)

    return reparto
