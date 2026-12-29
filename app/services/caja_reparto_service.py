"""Caja de reparto: cobros en la calle y rendición contra la caja de sucursal.

El repartidor cobra sin que la caja central esté abierta. Al cerrar el reparto,
sus cobros se vuelcan a la caja de la sucursal en un `MovimientoCaja` por medio.
"""

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.caja_reparto import CajaReparto
from app.models.reparto import Reparto
from app.services import caja_service

ESTADOS_ENTREGA_FINALES = ("ENTREGADO", "PARCIAL", "RECHAZADO", "REPROGRAMADO")


def asegurar_abierta(db: Session, reparto: Reparto, monto_inicial: float = 0.0) -> CajaReparto:
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    if caja is None:
        caja = CajaReparto(
            reparto_id=reparto.id,
            repartidor_id=reparto.repartidor_id,
            estado="ABIERTA",
            monto_inicial=round(float(monto_inicial or 0), 2),
            totales_por_medio={},
        )
        db.add(caja)
        db.commit()
        db.refresh(caja)
    return caja


def tomar(db: Session, reparto: Reparto) -> CajaReparto:
    """Toma la caja de la ruta para modificarla y relee todo lo cargado.

    La escritura inicial hace esperar a cualquier otra operación simultánea:
    sin esto dos cobros a la vez leían el mismo total y se perdía uno, y dos
    rendiciones a la vez ingresaban la plata dos veces.
    """
    caja = asegurar_abierta(db, reparto)
    db.flush()
    db.query(CajaReparto).filter(CajaReparto.id == caja.id).update(
        {"estado": CajaReparto.estado}, synchronize_session=False
    )
    db.expire_all()
    return caja


def registrar_cobro(
    db: Session, reparto: Reparto, medio_pago: str, monto: float, commit: bool = True
) -> CajaReparto:
    monto = round(float(monto or 0), 2)
    if monto <= 0:
        return asegurar_abierta(db, reparto)
    caja = tomar(db, reparto)
    if caja.estado != "ABIERTA":
        raise ValueError("La caja del reparto ya está cerrada")
    medio = medio_pago or "efectivo"
    totales = dict(caja.totales_por_medio or {})
    totales[medio] = round(float(totales.get(medio, 0)) + monto, 2)
    caja.totales_por_medio = totales
    db.commit() if commit else db.flush()
    db.refresh(caja)
    return caja


def resumen(db: Session, reparto: Reparto) -> dict:
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    totales = dict(caja.totales_por_medio or {}) if caja else {}
    return {
        "reparto_id": reparto.id,
        "estado": caja.estado if caja else "SIN_CAJA",
        "monto_inicial": float(caja.monto_inicial or 0) if caja else 0.0,
        "totales_por_medio": totales,
        "total": round(sum(float(v or 0) for v in totales.values()), 2),
        "cerrado_at": caja.cerrado_at.isoformat() if caja and caja.cerrado_at else None,
        "rendicion_movimiento_caja_id": caja.rendicion_movimiento_caja_id if caja else None,
    }


def listar_abiertas(db: Session, sucursal_id: int = 1) -> list:
    """Cajas de ruta (preventistas y repartidores) todavía sin rendir.

    Son las que tienen plata cobrada en la calle y fondo de cambio afuera.
    La caja central las muestra para poder rendirlas antes de cerrar.
    """
    filas = (
        db.query(CajaReparto, Reparto)
        .join(Reparto, CajaReparto.reparto_id == Reparto.id)
        .filter(
            CajaReparto.estado == "ABIERTA",
            Reparto.sucursal_id == sucursal_id,
        )
        .order_by(Reparto.fecha.asc(), Reparto.id.asc())
        .all()
    )
    salida = []
    for caja, reparto in filas:
        datos = resumen(db, reparto)
        datos.update({
            "origen": reparto.origen,
            "estado_reparto": reparto.estado,
            "repartidor_id": reparto.repartidor_id,
            "repartidor_nombre": reparto.repartidor.nombre if reparto.repartidor else None,
            "fecha": reparto.fecha.isoformat() if reparto.fecha else None,
            "abierta_desde": caja.created_at.isoformat() if caja.created_at else None,
        })
        salida.append(datos)
    return salida


def cerrar(db: Session, reparto: Reparto, usuario_id: int) -> dict:
    """Rinde la caja de reparto contra la caja de la sucursal, una sola vez."""
    try:
        return _cerrar(db, reparto, usuario_id)
    except Exception:
        db.rollback()
        raise


def _cerrar(db: Session, reparto: Reparto, usuario_id: int) -> dict:
    if db.query(CajaReparto.id).filter(CajaReparto.reparto_id == reparto.id).first():
        tomar(db, reparto)
    if reparto.estado != "EN_RUTA":
        # Repartos cerrados sin rendir (versiones anteriores lo permitían): se
        # dejan rendir, porque si no trababan el cierre de la caja central.
        pendiente = db.query(CajaReparto).filter(
            CajaReparto.reparto_id == reparto.id, CajaReparto.estado == "ABIERTA"
        ).first()
        if reparto.estado != "CERRADO" or pendiente is None:
            raise ValueError("Solo se puede cerrar la caja de un reparto EN_RUTA")

    pendientes = [
        rp for rp in reparto.pedidos
        if (rp.estado_entrega or "PENDIENTE") not in ESTADOS_ENTREGA_FINALES
    ]
    if pendientes:
        raise ValueError("Hay paradas sin confirmar entrega; no se puede rendir")

    caja = tomar(db, reparto)
    if caja.estado == "CERRADA":
        return resumen(db, reparto)

    totales = dict(caja.totales_por_medio or {})
    total = round(sum(float(v or 0) for v in totales.values()), 2)
    if total > 0 and not caja_service.caja_abierta(db, reparto.sucursal_id):
        raise ValueError(
            "La caja de la sucursal está cerrada. Pedile al encargado que la abra para rendir."
        )

    nombre_rep = reparto.repartidor.nombre if reparto.repartidor else "sin repartidor"
    ultimo_movimiento = None
    for medio, monto in totales.items():
        if float(monto or 0) <= 0:
            continue
        movimiento = caja_service.registrar_ingreso(
            db,
            monto=float(monto),
            descripcion=f"Rendición reparto #{reparto.id} - {nombre_rep}",
            usuario_id=usuario_id,
            referencia_tipo="rendicion_reparto",
            referencia_id=reparto.id,
            sucursal_id=reparto.sucursal_id,
            medio_pago=medio,
            commit=False,
        )
        if ultimo_movimiento is None:
            ultimo_movimiento = movimiento

    caja.estado = "CERRADA"
    caja.cerrado_at = datetime.now(timezone.utc)
    caja.rendicion_movimiento_caja_id = ultimo_movimiento.id if ultimo_movimiento else None
    reparto.estado = "CERRADO"
    db.commit()
    return resumen(db, reparto)
