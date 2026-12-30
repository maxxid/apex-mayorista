"""Router de Grupos de bulto combinables.

Cada producto pertenece a un solo grupo (muchos-a-uno). Los productos del
mismo grupo suman unidades para completar un bulto mixto y acceder al precio
de bulto por unidad.
"""

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.grupo_bulto import GrupoBulto
from app.models.producto import Producto
from app.models.usuario import Usuario
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import precio_service

router = APIRouter(prefix="/api/grupos-bulto", tags=["Grupos de Bulto"])

ROLES_GESTION = ("admin", "encargado")


class GrupoBultoCreate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=100)
    unidades_por_bulto: int = Field(..., ge=1, le=10000)
    activo: bool = True


class GrupoBultoUpdate(BaseModel):
    nombre: Optional[str] = Field(None, min_length=1, max_length=100)
    unidades_por_bulto: Optional[int] = Field(None, ge=1, le=10000)
    activo: Optional[bool] = None


class AsignarProductosRequest(BaseModel):
    producto_ids: List[int]


def _to_dict(g: GrupoBulto) -> dict:
    return {
        "id": g.id,
        "nombre": g.nombre,
        "unidades_por_bulto": g.unidades_por_bulto,
        "activo": g.activo,
        "cantidad_productos": len(g.productos or []),
    }


def _grupo_o_404(db: Session, grupo_id: int) -> GrupoBulto:
    grupo = db.query(GrupoBulto).filter(GrupoBulto.id == grupo_id).first()
    if not grupo:
        raise HTTPException(status_code=404, detail="Grupo de bulto no encontrado")
    return grupo


def _validar_nombre(db: Session, nombre: str, excluir_id: Optional[int] = None):
    limpio = nombre.strip()
    if not limpio:
        raise HTTPException(status_code=400, detail="El nombre es obligatorio")
    query = db.query(GrupoBulto).filter(func.lower(GrupoBulto.nombre) == limpio.lower())
    if excluir_id is not None:
        query = query.filter(GrupoBulto.id != excluir_id)
    if query.first():
        raise HTTPException(status_code=409, detail="Ya existe un grupo con ese nombre")
    return limpio


@router.get("", response_model=RespuestaLista)
def listar(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    grupos = db.query(GrupoBulto).order_by(GrupoBulto.nombre.asc()).all()
    data = [_to_dict(g) for g in grupos]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} grupo(s)")


@router.post("", response_model=RespuestaData)
def crear(
    data: GrupoBultoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    nombre = _validar_nombre(db, data.nombre)
    grupo = GrupoBulto(
        nombre=nombre,
        unidades_por_bulto=data.unidades_por_bulto,
        activo=data.activo,
    )
    db.add(grupo)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise HTTPException(status_code=409, detail="No se pudo crear el grupo")
    db.refresh(grupo)
    return RespuestaData(data=_to_dict(grupo), message="Grupo creado")


@router.put("/{grupo_id}", response_model=RespuestaData)
def actualizar(
    grupo_id: int,
    data: GrupoBultoUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    grupo = _grupo_o_404(db, grupo_id)
    if data.nombre is not None:
        grupo.nombre = _validar_nombre(db, data.nombre, excluir_id=grupo.id)
    if data.unidades_por_bulto is not None:
        grupo.unidades_por_bulto = data.unidades_por_bulto
    if data.activo is not None:
        grupo.activo = data.activo
    db.commit()
    db.refresh(grupo)
    return RespuestaData(data=_to_dict(grupo), message="Grupo actualizado")


@router.delete("/{grupo_id}", response_model=RespuestaData)
def eliminar(
    grupo_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    grupo = _grupo_o_404(db, grupo_id)
    if grupo.productos:
        raise HTTPException(
            status_code=400,
            detail=f"El grupo tiene {len(grupo.productos)} producto(s). Quitálos antes de eliminarlo.",
        )
    db.delete(grupo)
    db.commit()
    return RespuestaData(data={"id": grupo_id}, message="Grupo eliminado")


@router.get("/{grupo_id}/productos", response_model=RespuestaLista)
def productos_del_grupo(
    grupo_id: int,
    search: Optional[str] = None,
    page: int = 1,
    page_size: int = 200,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    _grupo_o_404(db, grupo_id)
    query = db.query(Producto).filter(Producto.grupo_bulto_id == grupo_id)
    if search:
        like = f"%{search.strip()}%"
        query = query.filter(
            Producto.nombre.ilike(like)
            | Producto.codigo_barras.ilike(like)
            | Producto.codigo_interno.ilike(like)
        )
    total = query.count()
    productos = (
        query.order_by(Producto.nombre.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    data = [{
        "id": p.id,
        "nombre": p.nombre,
        "marca": p.marca,
        "codigo_barras": p.codigo_barras,
        "stock_actual": p.stock_actual,
        "grupo_bulto_id": p.grupo_bulto_id,
    } for p in productos]
    return RespuestaLista(
        data=data, total=total, page=page, page_size=page_size,
        message=f"{total} producto(s)",
    )


@router.post("/{grupo_id}/productos", response_model=RespuestaData)
def asignar_productos(
    grupo_id: int,
    data: AsignarProductosRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    grupo = _grupo_o_404(db, grupo_id)
    ids = list({int(i) for i in data.producto_ids if i})
    if not ids:
        raise HTTPException(status_code=400, detail="No se indicaron productos")
    productos = db.query(Producto).filter(Producto.id.in_(ids)).all()
    if len(productos) != len(ids):
        raise HTTPException(status_code=404, detail="Alguno de los productos no existe")
    for producto in productos:
        producto.grupo_bulto_id = grupo.id
    db.commit()
    # Sin precio de bulto menor al de unidad, completar el grupo no descuenta.
    precios = precio_service.precios_de_lista(db, ids)
    sin_descuento = []
    for producto in productos:
        unidad, bulto = precios.get(producto.id, (producto.precio_venta, None))
        factor = float(producto.unidades_por_bulto or 1) or 1.0
        if bulto is None or bulto / factor >= float(unidad or 0) - 0.005:
            sin_descuento.append(producto.nombre)
    return RespuestaData(
        data={
            "asignados": len(productos),
            "grupo_id": grupo.id,
            "sin_descuento": sorted(sin_descuento),
        },
        message=f"{len(productos)} producto(s) asignados a {grupo.nombre}",
    )


@router.delete("/{grupo_id}/productos/{producto_id}", response_model=RespuestaData)
def quitar_producto(
    grupo_id: int,
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    grupo = _grupo_o_404(db, grupo_id)
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    if producto.grupo_bulto_id == grupo.id:
        producto.grupo_bulto_id = None
        db.commit()
    return RespuestaData(
        data={"producto_id": producto_id, "grupo_id": grupo.id},
        message="Producto quitado del grupo",
    )
