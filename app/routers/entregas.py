"""Router de Entregas: convierte una parada del reparto en Venta."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.reparto import RepartoPedido
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData
from app.services import entrega_service

router = APIRouter(prefix="/api/entregas", tags=["Entregas"])

ROLES_ENTREGA = ("admin", "encargado", "repartidor", "preventista")


class ItemEntregado(BaseModel):
    item_id: int
    cantidad: float = Field(..., ge=0)


class CobroIn(BaseModel):
    medio_pago: str = "efectivo"
    monto: float = Field(..., ge=0)


class DevolucionIn(BaseModel):
    producto_id: int
    cantidad: float = Field(..., gt=0)
    motivo: str = "otro"
    destino: Optional[str] = None
    lote_id: Optional[int] = None


class EntregaRequest(BaseModel):
    reparto_pedido_id: int
    estado_entrega: str
    items_entregados: Optional[List[ItemEntregado]] = None
    cobros: Optional[List[CobroIn]] = None
    devoluciones: Optional[List[DevolucionIn]] = None
    firma_data: Optional[str] = None
    foto_data: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


class DevolucionSueltaRequest(DevolucionIn):
    cliente_id: int


def _rp_o_404(db: Session, reparto_pedido_id: int) -> RepartoPedido:
    rp = db.query(RepartoPedido).filter(RepartoPedido.id == reparto_pedido_id).first()
    if not rp:
        raise HTTPException(status_code=404, detail="Parada de reparto no encontrada")
    return rp


def _autorizar(user: Usuario, rp: RepartoPedido) -> None:
    if (user.rol or "").lower() in ("repartidor", "preventista") and rp.reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés operar tus repartos")


@router.post("", response_model=RespuestaData)
def entregar(
    data: EntregaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_ENTREGA)),
):
    rp = _rp_o_404(db, data.reparto_pedido_id)
    _autorizar(user, rp)

    firma_path = entrega_service.guardar_data_url(data.firma_data, "firmas", f"rp{rp.id}")
    foto_path = entrega_service.guardar_data_url(data.foto_data, "fotos", f"rp{rp.id}")

    try:
        venta, warnings = entrega_service.entregar(
            db, rp, data.estado_entrega,
            items_entregados=[i.model_dump() for i in data.items_entregados] if data.items_entregados else None,
            # Sin cobros informados = no pagó. Nunca se asume un cobro.
            cobros=[c.model_dump() for c in data.cobros or []],
            devoluciones=[d.model_dump() for d in data.devoluciones] if data.devoluciones else None,
            firma_path=firma_path,
            foto_path=foto_path,
            lat=data.lat,
            lng=data.lng,
            usuario_id=user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return RespuestaData(
        data={
            "estado_entrega": rp.estado_entrega,
            "pedido_id": rp.pedido_id,
            "pedido_estado": rp.pedido.estado if rp.pedido else None,
            "venta_id": venta.id if venta else None,
            "venta_numero": venta.numero if venta else None,
            "venta_total": venta.total if venta else 0,
            "warnings": warnings,
        },
        message="Entrega registrada",
    )


@router.post("/{reparto_pedido_id}/devoluciones", response_model=RespuestaData)
def devolucion_de_entrega(
    reparto_pedido_id: int,
    data: DevolucionIn,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_ENTREGA)),
):
    rp = _rp_o_404(db, reparto_pedido_id)
    _autorizar(user, rp)
    try:
        dev = entrega_service.registrar_devolucion(
            db, rp, data.producto_id, data.cantidad,
            motivo=data.motivo, destino=data.destino, lote_id=data.lote_id,
            usuario_id=user.id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(
        data={"id": dev.id, "destino": dev.destino, "motivo": dev.motivo},
        message="Devolución registrada",
    )


@router.post("/devoluciones", response_model=RespuestaData)
def devolucion_suelta(
    data: DevolucionSueltaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    try:
        dev = entrega_service.registrar_devolucion(
            db, None, data.producto_id, data.cantidad,
            motivo=data.motivo, destino=data.destino, lote_id=data.lote_id,
            usuario_id=user.id, cliente_id=data.cliente_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data={"id": dev.id, "destino": dev.destino}, message="Devolución registrada")
