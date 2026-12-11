"""Router de autoventa: venta directa desde la calle con entrega inmediata."""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData
from app.services import autoventa_service

router = APIRouter(prefix="/api/autoventa", tags=["Autoventa"])

ROLES = ("admin", "preventista")


class ItemAutoventa(BaseModel):
    producto_id: int
    cantidad: float
    unidad_pedido: str = "unidad"


class CobroAutoventa(BaseModel):
    medio_pago: Optional[str] = None
    monto: float


class AutoventaRequest(BaseModel):
    cliente_id: int
    items: List[ItemAutoventa]
    condicion_pago: str = "CONTRA_ENTREGA"
    cobros: Optional[List[CobroAutoventa]] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    idempotency_key: Optional[str] = Field(None, max_length=64)
    forzar_stock: bool = False


class IniciarRutaRequest(BaseModel):
    monto_inicial: float = 0


@router.get("/ruta", response_model=RespuestaData)
def ruta_activa(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    ruta = autoventa_service.obtener_ruta_activa(db, user.id)
    return RespuestaData(data=ruta)


@router.post("/ruta/iniciar", response_model=RespuestaData)
def iniciar(
    body: IniciarRutaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    existente = autoventa_service.obtener_ruta_activa(db, user.id)
    if existente:
        return RespuestaData(data=existente, message="Ya tenés una ruta activa")
    ruta = autoventa_service.iniciar_ruta(db, user.id, body.monto_inicial)
    return RespuestaData(data=ruta, message="Ruta iniciada")


@router.post("/ruta/cerrar", response_model=RespuestaData)
def cerrar(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    ruta = autoventa_service.obtener_ruta_activa(db, user.id)
    if ruta is None:
        raise HTTPException(status_code=400, detail="No hay ruta activa para cerrar")
    try:
        resumen = autoventa_service.cerrar_ruta(db, ruta["reparto_id"], user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=resumen, message="Ruta cerrada y rendida")


@router.post("", response_model=RespuestaData)
def crear(
    body: AutoventaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    ruta = autoventa_service.obtener_ruta_activa(db, user.id)
    if ruta is None:
        raise HTTPException(
            status_code=400,
            detail="No hay una ruta de autoventa activa. Iniciá una ruta primero.",
        )
    try:
        resultado = autoventa_service.crear_autoventa(
            db,
            cliente_id=body.cliente_id,
            items=[it.model_dump() for it in body.items],
            condicion_pago=body.condicion_pago,
            cobros=[c.model_dump() for c in body.cobros] if body.cobros else None,
            preventista_id=user.id,
            reparto_id=ruta["reparto_id"],
            lat=body.lat,
            lng=body.lng,
            idempotency_key=body.idempotency_key,
            forzar_stock=body.forzar_stock,
        )
    except autoventa_service.RequiereConfirmacionStock as e:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Hay productos con stock insuficiente",
                "warnings": e.warnings,
                "requiere_confirmacion": True,
            },
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=resultado, message="Venta registrada")


@router.get("/{venta_id}/ticket", response_model=RespuestaData)
def ticket(
    venta_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    try:
        ticket = autoventa_service.datos_ticket(db, venta_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    return RespuestaData(data=ticket)
