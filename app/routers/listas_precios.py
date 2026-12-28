"""Router de Listas de Precios: ABM mínimo y actualización masiva +X%.

El piloto usa una sola lista (la default). La infraestructura multi-lista queda
para otros clientes: crear, renombrar y activar listas, y aplicar un aumento
porcentual con vista previa antes de persistir.
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import auditoria_service, precio_service

router = APIRouter(prefix="/api/listas-precios", tags=["Listas de Precios"])


class ListaPrecioCreate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    es_default: bool = False
    activo: bool = True


class ListaPrecioUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    es_default: Optional[bool] = None
    activo: Optional[bool] = None


class AumentoRequest(BaseModel):
    porcentaje: float = Field(..., gt=-100, le=1000)
    # Decimales: 2 = centavos, 0 = pesos, -1 = de a $10, -2 = de a $100.
    redondeo: int = Field(2, ge=-2, le=4)


def _serializar(lista: ListaPrecio) -> dict:
    return {
        "id": lista.id,
        "nombre": lista.nombre,
        "es_default": bool(lista.es_default),
        "activo": bool(lista.activo),
    }


def _marcar_default_exclusiva(db: Session, lista_id: int) -> None:
    db.query(ListaPrecio).filter(ListaPrecio.id != lista_id).update(
        {"es_default": False}, synchronize_session=False
    )


@router.get("", response_model=RespuestaLista)
def listar(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    listas = db.query(ListaPrecio).order_by(ListaPrecio.es_default.desc(), ListaPrecio.nombre).all()
    data = [_serializar(lista) for lista in listas]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} lista(s)")


@router.post("", response_model=RespuestaData)
def crear(
    data: ListaPrecioCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin")),
):
    lista = ListaPrecio(
        nombre=data.nombre.strip(),
        es_default=data.es_default,
        activo=data.activo,
    )
    db.add(lista)
    db.flush()
    if lista.es_default:
        _marcar_default_exclusiva(db, lista.id)
    db.commit()
    db.refresh(lista)
    auditoria_service.registrar(db, user.id, "lista_precio_creada", None, None, _serializar(lista))
    return RespuestaData(data=_serializar(lista), message="Lista creada")


@router.put("/{lista_id}", response_model=RespuestaData)
def actualizar(
    lista_id: int,
    data: ListaPrecioUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin")),
):
    lista = db.query(ListaPrecio).filter(ListaPrecio.id == lista_id).first()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")

    if data.nombre is not None:
        lista.nombre = data.nombre.strip()
    if data.activo is False and lista.es_default:
        raise HTTPException(status_code=400, detail="La lista general no se puede desactivar")
    if data.activo is not None:
        lista.activo = data.activo
    if data.es_default is True:
        lista.es_default = True
        _marcar_default_exclusiva(db, lista.id)
    db.commit()
    db.refresh(lista)
    auditoria_service.registrar(db, user.id, "lista_precio_actualizada", None, None, _serializar(lista))
    return RespuestaData(data=_serializar(lista), message="Lista actualizada")


@router.post("/{lista_id}/aumento/preview", response_model=RespuestaData)
def previsualizar_aumento(
    lista_id: int,
    data: AumentoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin")),
):
    lista = db.query(ListaPrecio).filter(ListaPrecio.id == lista_id).first()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    filas = precio_service.previsualizar_aumento(
        db, lista_id, data.porcentaje, data.redondeo
    )
    return RespuestaData(
        data={"lista": _serializar(lista), "filas": filas, "total": len(filas)},
        message=f"{len(filas)} precio(s) a actualizar",
    )


@router.post("/{lista_id}/aumento", response_model=RespuestaData)
def aplicar_aumento(
    lista_id: int,
    data: AumentoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin")),
):
    lista = db.query(ListaPrecio).filter(ListaPrecio.id == lista_id).first()
    if not lista:
        raise HTTPException(status_code=404, detail="Lista no encontrada")
    afectados = precio_service.aplicar_aumento(
        db, lista_id, data.porcentaje, data.redondeo
    )
    auditoria_service.registrar(db, user.id, "lista_precio_aumento", None, None, {
        "lista_id": lista_id,
        "porcentaje": data.porcentaje,
        "redondeo": data.redondeo,
        "afectados": afectados,
    })
    return RespuestaData(
        data={"afectados": afectados},
        message=f"{afectados} precio(s) actualizados",
    )
