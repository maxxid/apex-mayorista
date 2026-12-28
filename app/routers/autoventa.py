"""Router de autoventa: venta directa desde la calle con entrega inmediata."""

from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData
from app.services import autoventa_service

router = APIRouter(prefix="/api/autoventa", tags=["Autoventa"])

ROLES = ("admin", "preventista")


class ItemAutoventa(BaseModel):
    producto_id: int
    cantidad: float
    cantidad_entregada: Optional[float] = None
    unidad_pedido: str = "unidad"
    precio_unitario: Optional[float] = None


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
    reparto_id: Optional[int] = None
    offline_sync: bool = False
    descuento_bulto: Optional[float] = None
    descuento_detalle: Optional[List[dict]] = None
    descuento_pedido: Optional[float] = None
    descuento_pedido_detalle: Optional[List[dict]] = None
    # Unidades sin cargo que ya entregó el teléfono sin señal (solo offline).
    bonificaciones: Optional[List[dict]] = None
    # Hora real de la visita capturada en el teléfono (ventas/pedidos offline).
    fecha_visita: Optional[datetime] = None


class IniciarRutaRequest(BaseModel):
    monto_inicial: float = 0


class CobroSaldoRequest(BaseModel):
    cliente_id: int
    monto: float = Field(..., gt=0)
    medio_pago: str = "efectivo"
    idempotency_key: Optional[str] = Field(None, max_length=64)
    reparto_id: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None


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


@router.post("/cobro-saldo", response_model=RespuestaData)
def cobrar_saldo(
    body: CobroSaldoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    """Cobra en la ruta un saldo pendiente (cuenta corriente) del cliente."""
    if body.reparto_id is not None:
        reparto = db.query(Reparto).filter(Reparto.id == body.reparto_id).first()
        if reparto is None or reparto.origen != "AUTOVENTA" or reparto.estado != "EN_RUTA":
            raise HTTPException(
                status_code=400,
                detail="La ruta del cobro ya no está activa. Iniciá una ruta para cobrar el saldo.",
            )
        if (user.rol or "").lower() != "admin" and reparto.repartidor_id != user.id:
            raise HTTPException(status_code=403, detail="La ruta no te pertenece")

    try:
        resultado = autoventa_service.cobrar_saldo(
            db,
            cliente_id=body.cliente_id,
            monto=body.monto,
            medio_pago=body.medio_pago,
            preventista_id=user.id,
            reparto_id=body.reparto_id,
            lat=body.lat,
            lng=body.lng,
            idempotency_key=body.idempotency_key,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=resultado, message="Cobro de saldo registrado")


@router.post("", response_model=RespuestaData)
def crear(
    body: AutoventaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    # Las ventas offline mandan el reparto con el que se vendieron: puede ser
    # el mismo aunque ya haya cambiado el día. Se valida que siga en ruta.
    reparto_id = body.reparto_id
    if reparto_id is not None:
        reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
        if reparto is None or reparto.origen != "AUTOVENTA" or reparto.estado != "EN_RUTA":
            raise HTTPException(
                status_code=400,
                detail="La ruta de la venta ya no está activa. Reabrí o iniciá una ruta para sincronizar.",
            )
        if (user.rol or "").lower() != "admin" and reparto.repartidor_id != user.id:
            raise HTTPException(status_code=403, detail="La ruta no te pertenece")
    else:
        ruta = autoventa_service.obtener_ruta_activa(db, user.id)
        if ruta is None:
            raise HTTPException(
                status_code=400,
                detail="No hay una ruta de autoventa activa. Iniciá una ruta primero.",
            )
        reparto_id = ruta["reparto_id"]

    try:
        resultado = autoventa_service.crear_autoventa(
            db,
            cliente_id=body.cliente_id,
            items=[it.model_dump() for it in body.items],
            condicion_pago=body.condicion_pago,
            cobros=[c.model_dump() for c in body.cobros] if body.cobros else None,
            preventista_id=user.id,
            reparto_id=reparto_id,
            lat=body.lat,
            lng=body.lng,
            idempotency_key=body.idempotency_key,
            forzar_stock=body.forzar_stock,
            offline_sync=body.offline_sync,
            descuento_bulto=body.descuento_bulto,
            descuento_detalle=body.descuento_detalle,
            descuento_pedido=body.descuento_pedido,
            descuento_pedido_detalle=body.descuento_pedido_detalle,
            bonificaciones=body.bonificaciones,
            fecha_visita=body.fecha_visita,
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
    mensaje = "Pedido registrado" if resultado.get("solo_pedido") else "Venta registrada"
    return RespuestaData(data=resultado, message=mensaje)


@router.get("/ticket-config", response_model=RespuestaData)
def ticket_config(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES)),
):
    """Datos del negocio para armar tickets offline."""
    return RespuestaData(data=autoventa_service.datos_negocio(db))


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
