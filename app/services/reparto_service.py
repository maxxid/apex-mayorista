"""Servicio de Repartos (hoja de ruta).

Un reparto organiza pedidos confirmados. **No entrega**: entregar (generar la
Venta, descontar stock, cobrar) es M5. Acá solo se arma, se ordena, se cambia
de estado y se calcula el consolidado de carga.
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session, joinedload

from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.comprobante import Comprobante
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
    "CARGADO": {"EN_RUTA", "EN_PREPARACION"},
    "EN_RUTA": {"CERRADO"},
    "CERRADO": set(),
}


# Mientras no se cargó el camión se pueden agregar y quitar pedidos.
ESTADOS_EDITABLES = ("PLANIFICADO", "EN_PREPARACION")
ESTADOS_SIN_SALIR = ("PLANIFICADO", "EN_PREPARACION", "CARGADO")
ESTADOS_CARGABLES = ("CONFIRMADO", "PREPARADO", "REPROGRAMADO")

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def _tomar(db: Session, reparto: Reparto) -> None:
    """Toma el reparto para modificarlo y relee todo: otro cambio simultáneo espera."""
    db.flush()
    db.query(Reparto).filter(Reparto.id == reparto.id).update(
        {"estado": Reparto.estado}, synchronize_session=False
    )
    db.expire_all()


def _estado_fuera_de_preparacion(pedido: Pedido) -> str:
    """Estado al que vuelve un pedido que deja de estar en preparación."""
    if any(float(i.cantidad_entregada or 0) > 0 for i in pedido.items):
        # Ya se entregó una parte: en Confirmado se podría modificar lo cobrado.
        return "REPROGRAMADO"
    return "PREPARADO" if pedido.remito_impreso else "CONFIRMADO"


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
    commit: bool = True,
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
    if commit:
        db.commit()
        db.refresh(reparto)
    else:
        db.flush()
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
    db: Session, reparto: Reparto, pedido: Pedido, orden: Optional[int] = None,
    commit: bool = True,
) -> RepartoPedido:
    _tomar(db, reparto)
    existente = (
        db.query(RepartoPedido)
        .filter(RepartoPedido.reparto_id == reparto.id, RepartoPedido.pedido_id == pedido.id)
        .first()
    )
    if existente:
        return existente

    if reparto.estado not in ESTADOS_EDITABLES:
        raise ValueError(
            "El camión ya está cargado: volvelo a preparación para agregar pedidos"
            if reparto.estado == "CARGADO"
            else "El reparto ya salió: agregá el pedido a otro reparto"
        )
    if pedido.estado not in ESTADOS_CARGABLES:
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
    if reparto.estado == "EN_PREPARACION":
        pedido.estado = "PREPARADO"
    if commit:
        db.commit()
        db.refresh(rp)
    else:
        db.flush()
        db.expire(reparto, ["pedidos"])
    return rp


def agregar_pedidos(db: Session, reparto: Reparto, pedidos: List[Pedido]) -> None:
    """Agrega paradas y las ubica en el recorrido, salvo que alguien lo haya
    acomodado a mano: en ese caso van al final y no se mueve nada."""
    _tomar(db, reparto)
    acomodar = recorrido_service.sigue_lo_sugerido(db, reparto)
    try:
        for pedido in pedidos:
            agregar_pedido(db, reparto, pedido, commit=False)
        db.commit()
    except Exception:
        db.rollback()  # o entran todos o ninguno
        raise
    db.refresh(reparto)
    if acomodar:
        recorrido_service.ordenar(db, reparto)


def quitar_pedido(db: Session, reparto: Reparto, pedido_id: int) -> bool:
    _tomar(db, reparto)
    if reparto.estado not in ESTADOS_EDITABLES:
        raise ValueError("Solo se pueden quitar pedidos en PLANIFICADO o EN_PREPARACION")
    rp = (
        db.query(RepartoPedido)
        .filter(RepartoPedido.reparto_id == reparto.id, RepartoPedido.pedido_id == pedido_id)
        .first()
    )
    if not rp:
        return False
    _soltar(reparto, rp)
    db.delete(rp)
    db.commit()
    return True


def _soltar(reparto: Reparto, rp: RepartoPedido) -> None:
    if reparto.estado != "PLANIFICADO" and rp.pedido and rp.pedido.estado == "PREPARADO":
        rp.pedido.estado = _estado_fuera_de_preparacion(rp.pedido)


def descartar(db: Session, reparto: Reparto) -> None:
    """Borra un reparto que no salió. Los pedidos quedan libres para otro."""
    _tomar(db, reparto)
    if reparto.estado not in ESTADOS_SIN_SALIR:
        raise ValueError("El reparto ya salió: no se puede descartar")
    for rp in reparto.pedidos:
        _soltar(reparto, rp)
    db.query(Comprobante).filter(Comprobante.reparto_id == reparto.id).update(
        {"reparto_id": None}, synchronize_session=False
    )
    db.delete(reparto)
    db.commit()


def cambiar_fecha(db: Session, reparto: Reparto, fecha) -> Reparto:
    _tomar(db, reparto)
    if reparto.estado not in ESTADOS_SIN_SALIR:
        raise ValueError("El reparto ya salió: no se puede cambiar la fecha")
    reparto.fecha = _a_datetime(fecha)
    db.commit()
    db.refresh(reparto)
    return reparto


def reordenar(db: Session, reparto: Reparto, orden_dict: Dict[int, int]) -> List[RepartoPedido]:
    _tomar(db, reparto)
    if reparto.estado == "CERRADO":
        raise ValueError("El reparto ya está cerrado")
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
    - Si el pedido tiene fecha de entrega manda esa fecha: entra ese día (o
      después, si quedó atrasado) y nunca antes.
    """
    dia = _a_datetime(fecha).weekday()
    dia_siguiente = datetime.combine(_a_datetime(fecha).date(), datetime.min.time()) + timedelta(days=1)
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
    condiciones.append(and_(
        Pedido.estado.in_(ESTADOS_CARGABLES),
        Pedido.fecha_entrega.isnot(None),
    ))
    query = db.query(Pedido).filter(
        Pedido.cliente_id.in_(clientes_zona),
        or_(*condiciones),
        or_(Pedido.fecha_entrega.is_(None), Pedido.fecha_entrega < dia_siguiente),
    )
    if asignados:
        query = query.filter(Pedido.id.notin_(list(asignados)))
    return query.order_by(Pedido.fecha_pedido).all()


def _visitado_ese_dia(cliente: Optional[Cliente], dia: int) -> bool:
    return cliente is not None and cliente.dia_visita == dia


def pedidos_para_elegir(
    db: Session, fecha, zona_id: Optional[int] = None, otras_zonas: bool = False
) -> List[dict]:
    """Todo lo que se puede cargar a mano, con el motivo de lo que no se arma solo.

    Trae los de la zona y los de clientes sin zona, que si no nadie los vería.
    """
    if zona_id is None:
        otras_zonas = True
    asignados = _pedidos_en_repartos_activos(db)
    sugeridos = (
        {p.id for p in pedidos_pendientes_para_zona(db, fecha, zona_id)} if zona_id else set()
    )
    query = (
        db.query(Pedido).join(Cliente, Cliente.id == Pedido.cliente_id)
        .options(joinedload(Pedido.cliente).joinedload(Cliente.zona))
        .filter(Pedido.estado.in_(ESTADOS_CARGABLES))
    )
    if not otras_zonas:
        query = query.filter(or_(Cliente.zona_id == zona_id, Cliente.zona_id.is_(None)))
    salida = []
    for pedido in query.order_by(Pedido.fecha_pedido).all():
        if pedido.id in asignados:
            continue
        cliente = pedido.cliente
        motivo = None
        if pedido.id not in sugeridos:
            if pedido.fecha_entrega and pedido.fecha_entrega.date() > _a_datetime(fecha).date():
                motivo = f"Pidió entrega el {pedido.fecha_entrega.strftime('%d/%m')}"
            elif cliente.zona_id is None:
                motivo = "Cliente sin zona"
            elif cliente.zona_id != zona_id:
                motivo = f"Zona {cliente.zona.nombre}" if cliente.zona else "Otra zona"
            elif cliente.activo is False:
                motivo = "Cliente dado de baja"
            elif cliente.dia_visita is None:
                motivo = "Sin día de visita"
            else:
                motivo = f"Se visita los {DIAS[cliente.dia_visita % 7]}"
        salida.append({"pedido": pedido, "sugerido": pedido.id in sugeridos, "motivo": motivo})
    return sorted(salida, key=lambda f: not f["sugerido"])


def armar_por_zona_y_dia(
    db: Session,
    fecha,
    zona: Zona,
    repartidor: Optional[Usuario] = None,
    vehiculo: Optional[str] = None,
) -> Reparto:
    try:
        # Al crear el reparto se toma el turno: otro armado simultáneo espera y
        # ya no encuentra estos pedidos.
        reparto = crear(db, fecha, zona=zona, repartidor=repartidor, vehiculo=vehiculo, commit=False)
        pedidos = pedidos_pendientes_para_zona(db, fecha, zona.id)
        if not pedidos:
            raise ValueError(
                f"No hay pedidos de {zona.nombre} listos para esa fecha. "
                "Con 'Vacío' podés elegirlos a mano."
            )
        # Los pedidos del mismo cliente van juntos: es una sola parada en la calle.
        clientes = list(dict.fromkeys(p.cliente_id for p in pedidos))
        for pedido in sorted(pedidos, key=lambda p: clientes.index(p.cliente_id)):
            agregar_pedido(db, reparto, pedido, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(reparto)
    recorrido_service.ordenar(db, reparto)
    return reparto


def validar_transicion(actual: str, nuevo: str) -> None:
    if nuevo not in TRANSICIONES.get(actual, set()):
        raise ValueError(f"Transición de reparto inválida: {actual} → {nuevo}")


def cambiar_estado(db: Session, reparto: Reparto, nuevo: str) -> Reparto:
    _tomar(db, reparto)
    if nuevo == reparto.estado:
        return reparto
    validar_transicion(reparto.estado, nuevo)
    if nuevo in ("EN_PREPARACION", "CARGADO", "EN_RUTA") and not reparto.pedidos:
        raise ValueError("El reparto no tiene pedidos: agregá alguno o descartalo")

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
                pedido.estado = _estado_fuera_de_preparacion(pedido)
    else:
        objetivo = {
            "EN_PREPARACION": "PREPARADO",
            "EN_RUTA": "EN_RUTA",
        }.get(nuevo)
        if objetivo:
            for rp in reparto.pedidos:
                if rp.pedido and rp.pedido.estado in ESTADOS_CARGABLES:
                    rp.pedido.estado = objetivo

    if nuevo == "EN_RUTA":
        # Guarda todo junto: no puede quedar en la calle sin caja.
        from app.services import caja_reparto_service
        caja_reparto_service.asegurar_abierta(db, reparto)
    db.commit()
    db.refresh(reparto)
    return reparto
