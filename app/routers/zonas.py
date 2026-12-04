"""Router de Zonas: ABM de zonas de reparto.

`dias_reparto` se guarda como JSON: lista de enteros 0-6 (lunes=0 ... domingo=6).
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import auditoria_service

router = APIRouter(prefix="/api/zonas", tags=["Zonas"])


class ZonaBase(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    codigo: Optional[str] = Field(None, max_length=3)
    dias_reparto: Optional[List[int]] = None
    color: Optional[str] = Field(None, max_length=7)
    activo: bool = True


class ZonaCreate(ZonaBase):
    pass


class ZonaUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    codigo: Optional[str] = Field(None, max_length=3)
    dias_reparto: Optional[List[int]] = None
    color: Optional[str] = Field(None, max_length=7)
    activo: Optional[bool] = None


def _normalizar_codigo(db: Session, codigo, excluir_id: Optional[int] = None):
    if codigo in (None, ""):
        return None
    valor = str(codigo).strip().upper()[:3]
    query = db.query(Zona).filter(func.upper(Zona.codigo) == valor)
    if excluir_id is not None:
        query = query.filter(Zona.id != excluir_id)
    if query.first():
        raise HTTPException(status_code=400, detail=f"Ya existe una zona con el código '{valor}'")
    return valor


def _normalizar_dias(dias) -> Optional[List[int]]:
    if dias is None:
        return None
    limpios = sorted({int(d) for d in dias})
    if any(d < 0 or d > 6 for d in limpios):
        raise HTTPException(status_code=400, detail="Los días deben estar entre 0 (lunes) y 6 (domingo)")
    return limpios


def _normalizar_color(color) -> Optional[str]:
    if color in (None, ""):
        return None
    valor = str(color).strip()
    if not valor.startswith("#") or len(valor) not in (4, 7):
        raise HTTPException(status_code=400, detail="El color debe ser un hex como #RRGGBB")
    return valor


def _zona_to_dict(z: Zona) -> dict:
    return {
        "id": z.id,
        "nombre": z.nombre,
        "codigo": z.codigo,
        "dias_reparto": z.dias_reparto or [],
        "color": z.color,
        "activo": bool(z.activo),
    }


@router.get("", response_model=RespuestaLista)
def listar(
    solo_activas: bool = False,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    query = db.query(Zona)
    if solo_activas:
        query = query.filter(Zona.activo == True)
    zonas = query.order_by(Zona.nombre).all()
    data = [_zona_to_dict(z) for z in zonas]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} zona(s)")


@router.post("", response_model=RespuestaData)
def crear(
    data: ZonaCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    zona = Zona(
        nombre=data.nombre.strip(),
        codigo=_normalizar_codigo(db, data.codigo),
        dias_reparto=_normalizar_dias(data.dias_reparto),
        color=_normalizar_color(data.color),
        activo=data.activo,
    )
    db.add(zona)
    db.commit()
    db.refresh(zona)
    auditoria_service.registrar(db, user.id, "zona_creada", None, None, _zona_to_dict(zona))
    return RespuestaData(data=_zona_to_dict(zona), message="Zona creada")


@router.put("/{zona_id}", response_model=RespuestaData)
def actualizar(
    zona_id: int,
    data: ZonaUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    zona = db.query(Zona).filter(Zona.id == zona_id).first()
    if not zona:
        raise HTTPException(status_code=404, detail="Zona no encontrada")

    if data.nombre is not None:
        zona.nombre = data.nombre.strip()
    if data.codigo is not None:
        zona.codigo = _normalizar_codigo(db, data.codigo, excluir_id=zona.id)
    if data.dias_reparto is not None:
        zona.dias_reparto = _normalizar_dias(data.dias_reparto)
    if data.color is not None:
        zona.color = _normalizar_color(data.color)
    if data.activo is not None:
        zona.activo = data.activo

    db.commit()
    db.refresh(zona)
    auditoria_service.registrar(db, user.id, "zona_actualizada", None, None, _zona_to_dict(zona))
    return RespuestaData(data=_zona_to_dict(zona), message="Zona actualizada")
