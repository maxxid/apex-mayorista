"""Router de Subzonas: ABM de subdivisiones por zona."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.subzona import Subzona
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import auditoria_service

router = APIRouter(prefix="/api/subzonas", tags=["Subzonas"])


class SubzonaCreate(BaseModel):
    zona_id: int
    codigo: Optional[str] = Field(None, max_length=3)
    nombre: str = Field(..., min_length=1, max_length=100)
    activo: bool = True


class SubzonaUpdate(BaseModel):
    codigo: Optional[str] = Field(None, max_length=3)
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    activo: Optional[bool] = None


def _codigo_normalizado(codigo) -> Optional[str]:
    if codigo in (None, ""):
        return None
    return str(codigo).strip().lower()[:3]


def _validar_unico(db: Session, zona_id: int, codigo, excluir_id: Optional[int] = None):
    codigo = _codigo_normalizado(codigo)
    if codigo is None:
        return None
    query = db.query(Subzona).filter(
        Subzona.zona_id == zona_id,
        func.lower(Subzona.codigo) == codigo,
    )
    if excluir_id is not None:
        query = query.filter(Subzona.id != excluir_id)
    if query.first():
        raise HTTPException(
            status_code=400,
            detail=f"La zona ya tiene una subzona con el código '{codigo}'",
        )
    return codigo


def _to_dict(s: Subzona) -> dict:
    return {
        "id": s.id,
        "zona_id": s.zona_id,
        "codigo": s.codigo,
        "nombre": s.nombre,
        "activo": bool(s.activo),
    }


@router.get("", response_model=RespuestaLista)
def listar(
    zona_id: Optional[int] = Query(None),
    solo_activas: bool = Query(False),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    query = db.query(Subzona)
    if zona_id is not None:
        query = query.filter(Subzona.zona_id == zona_id)
    if solo_activas:
        query = query.filter(Subzona.activo == True)
    subzonas = query.order_by(Subzona.zona_id, Subzona.codigo, Subzona.nombre).all()
    data = [_to_dict(s) for s in subzonas]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} subzona(s)")


@router.post("", response_model=RespuestaData)
def crear(
    data: SubzonaCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    zona = db.query(Zona).filter(Zona.id == data.zona_id).first()
    if not zona:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    codigo = _validar_unico(db, data.zona_id, data.codigo)
    subzona = Subzona(
        zona_id=data.zona_id,
        codigo=codigo,
        nombre=data.nombre.strip(),
        activo=data.activo,
    )
    db.add(subzona)
    db.commit()
    db.refresh(subzona)
    auditoria_service.registrar(db, user.id, "subzona_creada", None, None, _to_dict(subzona))
    return RespuestaData(data=_to_dict(subzona), message="Subzona creada")


@router.put("/{subzona_id}", response_model=RespuestaData)
def actualizar(
    subzona_id: int,
    data: SubzonaUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    subzona = db.query(Subzona).filter(Subzona.id == subzona_id).first()
    if not subzona:
        raise HTTPException(status_code=404, detail="Subzona no encontrada")
    if data.nombre is not None:
        subzona.nombre = data.nombre.strip()
    if data.codigo is not None:
        subzona.codigo = _validar_unico(db, subzona.zona_id, data.codigo, excluir_id=subzona.id)
    if data.activo is not None:
        subzona.activo = data.activo
    db.commit()
    db.refresh(subzona)
    return RespuestaData(data=_to_dict(subzona), message="Subzona actualizada")


@router.post("/{subzona_id}/activar", response_model=RespuestaData)
def activar(
    subzona_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    subzona = db.query(Subzona).filter(Subzona.id == subzona_id).first()
    if not subzona:
        raise HTTPException(status_code=404, detail="Subzona no encontrada")
    subzona.activo = True
    db.commit()
    return RespuestaData(data=_to_dict(subzona), message="Subzona activada")


@router.post("/{subzona_id}/desactivar", response_model=RespuestaData)
def desactivar(
    subzona_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    subzona = db.query(Subzona).filter(Subzona.id == subzona_id).first()
    if not subzona:
        raise HTTPException(status_code=404, detail="Subzona no encontrada")
    subzona.activo = False
    db.commit()
    return RespuestaData(data=_to_dict(subzona), message="Subzona desactivada")
