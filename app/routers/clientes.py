"""Router de Clientes: CRUD básico."""

from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from app.database import get_db
from app.models.cliente import Cliente
from app.schemas.common import RespuestaData, RespuestaLista
from app.auth.dependencies import get_current_user, require_role
from app.models.usuario import Usuario
from app.services import auditoria_service

router = APIRouter(prefix="/api/clientes", tags=["Clientes"])


def _cli_to_dict(c):
    if not c: return None
    return {
        "id": c.id, "nombre": c.nombre, "tipo_documento": c.tipo_documento,
        "numero_documento": c.numero_documento, "telefono": c.telefono,
        "email": c.email, "direccion": c.direccion,
        "saldo_cta_corriente": c.saldo_cta_corriente or 0,
        "limite_credito": c.limite_credito or 0,
        "zona_id": c.zona_id, "zona_nombre": c.zona.nombre if c.zona else None,
        "lista_precio_id": c.lista_precio_id,
        "lista_precio_nombre": c.lista_precio.nombre if c.lista_precio else None,
        "categoria_comercio": c.categoria_comercio,
        "dia_visita": c.dia_visita,
        "frecuencia": c.frecuencia,
        "lat": c.lat, "lng": c.lng, "geo_precision": c.geo_precision,
        "ultima_visita": c.ultima_visita.isoformat() if c.ultima_visita else None,
        "tiene_geo": c.lat is not None and c.lng is not None,
        "notas": c.notas, "activo": c.activo,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


FRECUENCIAS = {"semanal", "quincenal", "mensual", "a_pedido"}
CATEGORIAS = {"kiosco", "almacen", "supermercado", "bar", "otros"}


def _validar_distribucion(dia_visita, frecuencia, categoria_comercio, lat, lng):
    if dia_visita is not None and (dia_visita < 0 or dia_visita > 6):
        raise HTTPException(status_code=400, detail="El día de visita debe estar entre 0 y 6")
    if frecuencia is not None and frecuencia not in FRECUENCIAS:
        raise HTTPException(status_code=400, detail="Frecuencia inválida")
    if categoria_comercio is not None and categoria_comercio not in CATEGORIAS:
        raise HTTPException(status_code=400, detail="Categoría de comercio inválida")
    if lat is not None and (lat < -90 or lat > 90):
        raise HTTPException(status_code=400, detail="Latitud inválida")
    if lng is not None and (lng < -180 or lng > 180):
        raise HTTPException(status_code=400, detail="Longitud inválida")


class ClienteCreate(BaseModel):
    nombre: str = Field(..., min_length=1, max_length=150)
    tipo_documento: str = "DNI"
    numero_documento: Optional[str] = None
    telefono: Optional[str] = None
    email: Optional[str] = None
    direccion: Optional[str] = None
    limite_credito: float = 0.0
    notas: Optional[str] = None
    zona_id: Optional[int] = None
    lista_precio_id: Optional[int] = None
    categoria_comercio: Optional[str] = None
    dia_visita: Optional[int] = None
    frecuencia: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    geo_precision: Optional[str] = None


class ClienteUpdate(BaseModel):
    nombre: Optional[str] = None
    tipo_documento: Optional[str] = None
    numero_documento: Optional[str] = None
    telefono: Optional[str] = None
    email: Optional[str] = None
    direccion: Optional[str] = None
    limite_credito: Optional[float] = None
    notas: Optional[str] = None
    activo: Optional[bool] = None
    zona_id: Optional[int] = None
    lista_precio_id: Optional[int] = None
    categoria_comercio: Optional[str] = None
    dia_visita: Optional[int] = None
    frecuencia: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    geo_precision: Optional[str] = None


class AbonoCreate(BaseModel):
    monto: float = Field(..., gt=0)
    notas: Optional[str] = None


@router.get("", response_model=RespuestaLista)
def listar(
    search: Optional[str] = Query(None),
    zona_id: Optional[int] = Query(None),
    dia_visita: Optional[int] = Query(None),
    lista_precio_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista clientes con búsqueda, filtros de distribución y paginación."""
    query = db.query(Cliente).filter(Cliente.activo == True)

    if search:
        like = f"%{search}%"
        query = query.filter(
            Cliente.nombre.ilike(like) | Cliente.numero_documento.ilike(like)
        )
    if zona_id is not None:
        query = query.filter(Cliente.zona_id == zona_id)
    if dia_visita is not None:
        query = query.filter(Cliente.dia_visita == dia_visita)
    if lista_precio_id is not None:
        query = query.filter(Cliente.lista_precio_id == lista_precio_id)

    total = query.count()
    clientes = (
        query.order_by(Cliente.nombre)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return RespuestaLista(
        data=[_cli_to_dict(c) for c in clientes], total=total, page=page, page_size=page_size,
        message=f"{total} cliente(s)"
    )


@router.get("/{cliente_id}", response_model=RespuestaData)
def obtener(
    cliente_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Obtiene un cliente por ID."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return RespuestaData(data=_cli_to_dict(cliente))


@router.post("", response_model=RespuestaData)
def crear(
    data: ClienteCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", permiso="gestionar_clientes")),
):
    """Crea un cliente nuevo."""
    _validar_distribucion(
        data.dia_visita, data.frecuencia, data.categoria_comercio, data.lat, data.lng
    )
    cliente = Cliente(**data.model_dump())
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    auditoria_service.registrar(db, user.id, "cliente_creado", None, None, {
        "cliente_id": cliente.id,
        "nombre": cliente.nombre,
        "telefono": cliente.telefono,
        "tipo_documento": cliente.tipo_documento,
        "numero_documento": cliente.numero_documento,
    })
    return RespuestaData(data=_cli_to_dict(cliente), message="Cliente creado")


@router.put("/{cliente_id}", response_model=RespuestaData)
def actualizar(
    cliente_id: int,
    data: ClienteUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", permiso="gestionar_clientes")),
):
    """Actualiza un cliente."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    update = data.model_dump(exclude_unset=True)
    _validar_distribucion(
        update.get("dia_visita", cliente.dia_visita),
        update.get("frecuencia", cliente.frecuencia),
        update.get("categoria_comercio", cliente.categoria_comercio),
        update.get("lat", cliente.lat),
        update.get("lng", cliente.lng),
    )

    telefono_anterior = cliente.telefono
    cambios = {}
    for k, v in update.items():
        valor_anterior = getattr(cliente, k)
        if valor_anterior != v:
            cambios[k] = {"anterior": valor_anterior, "nuevo": v}
        setattr(cliente, k, v)

    db.commit()
    db.refresh(cliente)

    if telefono_anterior != cliente.telefono and cliente.telefono:
        auditoria_service.registrar(db, user.id, "cliente_telefono_editado", None, None, {
            "cliente_id": cliente.id,
            "nombre": cliente.nombre,
            "telefono_anterior": telefono_anterior,
            "telefono_nuevo": cliente.telefono,
        })

    if cambios:
        auditoria_service.registrar(db, user.id, "cliente_actualizado", None, None, {
            "cliente_id": cliente.id,
            "nombre": cliente.nombre,
            "campos": list(update.keys()),
            "detalle_cambios": cambios,
        })

    if "activo" in update and update["activo"] is False and cliente.activo is False:
        auditoria_service.registrar(db, user.id, "cliente_desactivado", None, None, {
            "cliente_id": cliente.id,
            "nombre": cliente.nombre,
        })

    return RespuestaData(data=_cli_to_dict(cliente), message="Cliente actualizado")


@router.post("/{cliente_id}/abonar", response_model=RespuestaData)
def abonar(
    cliente_id: int,
    data: AbonoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Registra un pago/abono a cuenta corriente del cliente. Reduce su deuda."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if data.monto > cliente.saldo_cta_corriente:
        raise HTTPException(
            status_code=400,
            detail=f"El monto ({data.monto}) no puede superar el saldo deuda ({cliente.saldo_cta_corriente})"
        )
    cliente.saldo_cta_corriente = round(cliente.saldo_cta_corriente - data.monto, 2)
    db.commit()
    db.refresh(cliente)
    return RespuestaData(
        data=_cli_to_dict(cliente),
        message=f"Abono de {data.monto} registrado. Nuevo saldo: {cliente.saldo_cta_corriente}"
    )
