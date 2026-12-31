"""Despacho del día: el que está trabajando toma pedidos armados y los lleva.

Junta en un solo paso lo que en Repartos son varios (crear, asignar, cargar y
salir). Usa los mismos repartos y la misma caja: entregar y rendir siguen las
reglas de siempre.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.caja_reparto import CajaReparto
from app.models.comprobante import Comprobante
from app.models.pedido import Pedido
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.services import caja_reparto_service, recorrido_service, reparto_service

ESTADOS_PARA_LLEVAR = ("PREPARADO", "REPROGRAMADO")
ESTADOS_PARA_SOLTAR = ("EN_RUTA", "PLANIFICADO", "EN_PREPARACION")
ESTADOS_REPARTO_RECORRIDO = ("PLANIFICADO", "EN_PREPARACION", "CARGADO", "EN_RUTA")


def _hoy_ar() -> datetime:
    ahora = datetime.now(timezone.utc) - timedelta(hours=3)
    return ahora.replace(hour=0, minute=0, second=0, microsecond=0)


def repartos_en_la_calle(db: Session, usuario_id: int) -> List[Reparto]:
    return (
        db.query(Reparto)
        .filter(
            Reparto.repartidor_id == usuario_id,
            Reparto.estado == "EN_RUTA",
            or_(Reparto.origen.is_(None), Reparto.origen != "AUTOVENTA"),
        )
        .order_by(Reparto.id)
        .all()
    )


def _bloquear(db: Session, pedido_ids: List[int]) -> List[Pedido]:
    """Toma los pedidos y los relee: otro que quiera los mismos espera acá."""
    db.query(Pedido).filter(Pedido.id.in_(pedido_ids)).update(
        {"updated_at": datetime.now(timezone.utc)}, synchronize_session=False
    )
    db.expire_all()
    por_id = {p.id: p for p in db.query(Pedido).filter(Pedido.id.in_(pedido_ids)).all()}
    return [por_id[i] for i in pedido_ids if i in por_id]


def _reparto_para(db: Session, usuario: Usuario, pedidos: List[Pedido]) -> Optional[Reparto]:
    """El reparto que la persona ya tiene en la calle, si admite estos pedidos."""
    ids = [p.id for p in pedidos]
    for reparto in repartos_en_la_calle(db, usuario.id):
        # Un pedido entregado a medias ya tiene su cobro anotado en esa parada.
        con_entrega = any(
            rp.pedido_id in ids and rp.estado_entrega != "REPROGRAMADO" for rp in reparto.pedidos
        )
        if not con_entrega:
            return reparto
    return None


def llevar(
    db: Session, usuario: Usuario, pedido_ids: List[int]
) -> Tuple[Optional[Reparto], List[Pedido], List[dict]]:
    """Deja los pedidos a nombre de la persona y en la calle.

    Devuelve (reparto, tomados, omitidos). Los que ya tomó otro se informan y no
    frenan al resto.
    """
    try:
        ids = list(dict.fromkeys(pedido_ids))
        pedidos = _bloquear(db, ids)
        ocupados = reparto_service._pedidos_en_repartos_activos(db, ids)
        tomados, omitidos = [], []
        for pedido in pedidos:
            if pedido.id in ocupados:
                parada = reparto_service.reparto_activo_de_pedido(db, pedido.id)
                quien = parada.reparto.repartidor
                motivo = f"Lo lleva {quien.nombre}" if quien else f"Está en el reparto #{parada.reparto_id}"
            elif pedido.estado not in ESTADOS_PARA_LLEVAR:
                motivo = "Ya no está por entregar"
            else:
                tomados.append(pedido)
                continue
            omitidos.append({"pedido_id": pedido.id, "numero": pedido.numero, "motivo": motivo})
        if not tomados:
            db.rollback()
            return None, [], omitidos

        zonas = {p.cliente.zona_id if p.cliente else None for p in tomados}
        reparto = _reparto_para(db, usuario, tomados)
        nuevo = reparto is None
        if nuevo:
            reparto = reparto_service.crear(db, _hoy_ar(), repartidor=usuario, commit=False)
            reparto.estado = "EN_RUTA"
            reparto.zona_id = next(iter(zonas)) if len(zonas) == 1 else None
        elif zonas != {reparto.zona_id}:
            # Con varias zonas no sirve para aprender el recorrido de ninguna.
            reparto.zona_id = None

        if nuevo:
            # La hoja de ruta nace ordenada: aprendida de la zona o, la primera
            # vez, por cercanía. Si ya venía en la calle no se mueve nada.
            plan = recorrido_service.planificar(
                db, [p.cliente_id for p in tomados], zona_id=reparto.zona_id,
            )
            lugar = {c: i for i, c in enumerate(plan["clientes"])}
            tomados.sort(key=lambda p: lugar.get(p.cliente_id, len(lugar)))

        paradas = {rp.pedido_id: rp for rp in reparto.pedidos}
        orden = max((rp.orden or 0 for rp in reparto.pedidos), default=0)
        for pedido in tomados:
            orden += 1
            parada = paradas.get(pedido.id)
            if parada is None:
                db.add(RepartoPedido(
                    reparto_id=reparto.id, pedido_id=pedido.id, orden=orden,
                    estado_entrega="PENDIENTE",
                ))
            else:  # no se pudo entregar antes y se vuelve a llevar
                parada.estado_entrega = "PENDIENTE"
                parada.entregado_en = None
                parada.orden = orden
            pedido.estado = "EN_RUTA"
        db.flush()
        # Va al final porque guarda: sale todo junto, nunca en la calle sin caja.
        caja_reparto_service.asegurar_abierta(db, reparto)
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(reparto)
    return reparto, tomados, omitidos


def soltar(db: Session, usuario: Usuario, pedido_ids: List[int], de_cualquiera: bool = False) -> List[Pedido]:
    """Devuelve pedidos que se habían tomado o quedaron en una hoja de ruta sin salir."""
    try:
        sueltos, repartos = [], {}
        for pedido in _bloquear(db, list(dict.fromkeys(pedido_ids))):
            parada = reparto_service.reparto_activo_de_pedido(db, pedido.id)
            if parada is None:
                raise ValueError(f"El pedido {pedido.numero} no está en la calle")
            reparto = parada.reparto
            if reparto.estado == "CARGADO":
                raise ValueError(f"El pedido {pedido.numero} está en un reparto cargado: volvelo a preparación en Repartos")
            if reparto.estado not in ESTADOS_PARA_SOLTAR:
                raise ValueError(f"El pedido {pedido.numero} no está en la calle")
            if reparto.repartidor_id != usuario.id and not de_cualquiera:
                raise ValueError(f"El pedido {pedido.numero} lo lleva otra persona")
            repartos[reparto.id] = reparto
            if reparto.estado == "EN_RUTA":
                entregado = any(float(i.cantidad_entregada or 0) > 0 for i in pedido.items)
                pedido.estado = "REPROGRAMADO" if entregado else "PREPARADO"
            else:
                reparto_service._soltar(reparto, parada)
            db.delete(parada)
            sueltos.append(pedido)
        db.flush()
        for reparto in repartos.values():
            db.expire(reparto, ["pedidos"])
            if not reparto.pedidos:
                _borrar_vacio(db, reparto)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return sueltos


def salir_reparto(db: Session, usuario: Usuario, reparto_id: int, de_cualquiera: bool = False) -> Reparto:
    """Pone en la calle un reparto sin salir y abre su caja, sin pasar por Repartos."""
    reparto = db.get(Reparto, reparto_id)
    if reparto is None or reparto.origen == "AUTOVENTA":
        raise ValueError("Reparto no disponible")
    reparto_service._tomar(db, reparto)
    reparto = db.get(Reparto, reparto_id)
    if reparto.estado not in reparto_service.ESTADOS_SIN_SALIR:
        raise ValueError("El reparto ya salió o está cerrado")
    if reparto.repartidor_id != usuario.id and not de_cualquiera:
        raise ValueError("Este reparto no es tuyo")
    pedidos = [rp for rp in reparto.pedidos if rp.pedido]
    if not pedidos:
        raise ValueError("El reparto no tiene pedidos")
    if reparto.repartidor_id is None:
        reparto.repartidor_id = usuario.id
        caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
        if caja is not None:
            caja.repartidor_id = usuario.id
    for rp in pedidos:
        if rp.pedido.estado in reparto_service.ESTADOS_CARGABLES:
            rp.pedido.estado = "EN_RUTA"
    reparto.estado = "EN_RUTA"
    db.flush()
    caja_reparto_service.asegurar_abierta(db, reparto)
    db.commit()
    db.refresh(reparto)
    return reparto


def repartos_de_pedidos_para_recorrido(db: Session, usuario: Usuario, pedido_ids: List[int]) -> List[Reparto]:
    """Repartos activos a nombre del usuario que contienen los pedidos indicados."""
    ids = list(dict.fromkeys(pedido_ids))
    repartos = {}
    for pedido in db.query(Pedido).filter(Pedido.id.in_(ids)).all():
        parada = reparto_service.reparto_activo_de_pedido(db, pedido.id)
        if parada is None:
            continue
        reparto = parada.reparto
        if reparto.origen == "AUTOVENTA" or reparto.estado not in ESTADOS_REPARTO_RECORRIDO:
            continue
        if reparto.repartidor_id != usuario.id:
            raise ValueError(f"El pedido {pedido.numero} no está a tu nombre")
        repartos[reparto.id] = reparto
    if not repartos:
        raise ValueError("No hay paradas tuyas para ordenar")
    return [repartos[k] for k in sorted(repartos)]


def armar_hoja_ruta(
    db: Session, usuario: Usuario, pedido_ids: List[int], repartidor_id: Optional[int] = None,
) -> Tuple[Reparto, List[Pedido], List[dict], dict]:
    """Arma una hoja de ruta planificada con los pedidos indicados.

    Los pedidos quedan en un reparto PLANIFICADO (sin salir a la calle) y
    ordenados con el mejor recorrido disponible. Devuelve (reparto, tomados,
    omitidos, plan del recorrido).
    """
    try:
        ids = list(dict.fromkeys(pedido_ids))
        pedidos = _bloquear(db, ids)
        repartidor = None
        if repartidor_id is not None:
            repartidor = db.get(Usuario, repartidor_id)
            if (
                repartidor is None or not repartidor.activo
                or (repartidor.rol or "").lower() != "repartidor"
            ):
                raise ValueError("El repartidor elegido no existe o está inactivo")

        ocupados = reparto_service._pedidos_en_repartos_activos(db, ids)
        tomados, omitidos = [], []
        for pedido in pedidos:
            if pedido.id in ocupados:
                parada = reparto_service.reparto_activo_de_pedido(db, pedido.id)
                motivo = f"Ya está en el reparto #{parada.reparto_id}" if parada else "Ya está en un reparto"
            elif pedido.estado not in ESTADOS_PARA_LLEVAR:
                motivo = "Ya no está por entregar"
            else:
                tomados.append(pedido)
                continue
            omitidos.append({"pedido_id": pedido.id, "numero": pedido.numero, "motivo": motivo})
        if not tomados:
            db.rollback()
            raise ValueError("No hay pedidos por entregar para armar la hoja de ruta")

        zonas = {p.cliente.zona_id if p.cliente else None for p in tomados}
        zona_id = next(iter(zonas)) if len(zonas) == 1 else None
        zona = db.get(Zona, zona_id) if zona_id else None
        reparto = reparto_service.crear(
            db, _hoy_ar(), zona=zona, repartidor=repartidor,
            notas="Hoja de ruta armada desde Despacho", commit=False,
        )
        for pedido in tomados:
            reparto_service.agregar_pedido(db, reparto, pedido, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise

    db.refresh(reparto)
    plan = recorrido_service.mejorar(db, reparto)
    return reparto, tomados, omitidos, plan


def _borrar_vacio(db: Session, reparto: Reparto) -> None:
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    if caja is not None:
        if caja.monto_inicial or any(float(v or 0) for v in (caja.totales_por_medio or {}).values()):
            return
        db.delete(caja)
    db.query(Comprobante).filter(Comprobante.reparto_id == reparto.id).update(
        {"reparto_id": None}, synchronize_session=False
    )
    db.flush()
    db.delete(reparto)
