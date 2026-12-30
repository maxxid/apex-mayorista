"""Router de Pedidos (preventa).

Un pedido no toca stock ni caja; se confirma y queda reservando ATP hasta que
se entregue (M5). Los preventistas solo ven y editan sus propios pedidos.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.dependencies import get_current_user, require_role
from app.database import get_db
from app.models.cliente import Cliente
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.usuario import Usuario
from app.models.visita_cliente import VisitaCliente
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import auditoria_service, autoventa_service, documentos_pdf, entrega_service, pedido_service, reparto_service

router = APIRouter(prefix="/api/pedidos", tags=["Pedidos"])

MAX_CERRADOS_PIPELINE = 50

ROLES_PEDIDO = ("admin", "encargado", "preventista", "administrativo")


def _es_preventista(user: Usuario) -> bool:
    return (user.rol or "").lower() == "preventista"


def _autorizar_pedido(user: Usuario, pedido: Pedido) -> None:
    if _es_preventista(user) and pedido.preventista_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés ver tus propios pedidos")


def _item_to_dict(i: PedidoItem) -> dict:
    return {
        "id": i.id,
        "producto_id": i.producto_id,
        "producto_nombre": i.producto.nombre if i.producto else None,
        "unidad_pedido": i.unidad_pedido or "unidad",
        "cantidad": i.cantidad,
        "precio_unitario": i.precio_unitario,
        "descuento": i.descuento or 0,
        "subtotal": i.subtotal,
        "es_bonificacion": bool(i.es_bonificacion),
        "oferta_info": i.oferta_info,
        "cantidad_entregada": i.cantidad_entregada or 0,
    }


def _pedido_to_dict(p: Pedido, incluir_items: bool = True) -> dict:
    return {
        "id": p.id,
        "numero": p.numero,
        "cliente_id": p.cliente_id,
        "cliente_nombre": p.cliente.nombre if p.cliente else None,
        "cliente_direccion": p.cliente.direccion if p.cliente else None,
        "cliente_telefono": p.cliente.telefono if p.cliente else None,
        "cliente_zona_id": p.cliente.zona_id if p.cliente else None,
        "cliente_zona_nombre": (
            p.cliente.zona.nombre if (p.cliente and p.cliente.zona) else None
        ),
        "sucursal_id": p.sucursal_id,
        "preventista_id": p.preventista_id,
        "preventista_nombre": p.preventista.nombre if p.preventista else None,
        "lista_precio_id": p.lista_precio_id,
        "origen": p.origen,
        "estado": p.estado,
        "condicion_pago": p.condicion_pago,
        "fecha_pedido": p.fecha_pedido.isoformat() if p.fecha_pedido else None,
        "fecha_entrega": p.fecha_entrega.isoformat() if p.fecha_entrega else None,
        "subtotal": p.subtotal,
        "descuento": p.descuento,
        "descuento_detalle": p.descuento_detalle or [],
        "total": p.total,
        "observaciones": p.observaciones,
        "venta_id": p.venta_id,
        "remito_impreso": bool(p.remito_impreso),
        "anticipo": round(float(p.anticipo or 0), 2),
        "a_cobrar": entrega_service.por_cobrar(p) if incluir_items else None,
        "lat_captura": p.lat_captura,
        "lng_captura": p.lng_captura,
        "items": [_item_to_dict(i) for i in p.items] if incluir_items else [],
        "created_at": p.created_at.isoformat() if p.created_at else None,
        "updated_at": p.updated_at.isoformat() if p.updated_at else None,
    }


def _reparto_activo_dict(db: Session, pedido_id: int) -> Optional[dict]:
    """Reparto activo donde está la parada pendiente del pedido, si la hay."""
    rp = reparto_service.reparto_activo_de_pedido(db, pedido_id)
    if not rp:
        return None
    reparto = rp.reparto
    return {
        "reparto_pedido_id": rp.id,
        "id": reparto.id,
        "estado": reparto.estado,
        "zona_nombre": reparto.zona.nombre if reparto.zona else None,
        "fecha": reparto.fecha.date().isoformat() if reparto.fecha else None,
    }


def _parse_fecha(valor: Optional[str]) -> Optional[datetime]:
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Fecha inválida: '{valor}'. Usar YYYY-MM-DD")


class PedidoItemIn(BaseModel):
    producto_id: int
    cantidad: float = Field(..., gt=0)
    unidad_pedido: str = "unidad"


class PedidoCreate(BaseModel):
    cliente_id: int
    preventista_id: Optional[int] = None
    origen: str = "PREVENTA"
    condicion_pago: Optional[str] = None
    observaciones: Optional[str] = None
    fecha_entrega: Optional[datetime] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    items: List[PedidoItemIn] = []


class PedidoOfflineItem(BaseModel):
    producto_id: int
    cantidad: float = Field(..., gt=0)
    unidad_pedido: str = "unidad"
    # Precio congelado en el teléfono sin señal; el servidor lo respeta.
    precio_unitario: Optional[float] = Field(None, ge=0)


class PedidoOfflineCreate(BaseModel):
    idempotency_key: str = Field(..., min_length=8, max_length=64)
    cliente_id: int
    items: List[PedidoOfflineItem] = []
    condicion_pago: Optional[str] = None
    observaciones: Optional[str] = None
    fecha_entrega: Optional[datetime] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    # Hora real de la confirmación tomada en el teléfono (se conserva hasta 7 días).
    fecha_visita: Optional[datetime] = None
    preventista_id: Optional[int] = None
    # Si el preventista ya había creado el borrador online antes de cortarse la señal.
    pedido_id: Optional[int] = None


class PedidoUpdate(BaseModel):
    condicion_pago: Optional[str] = None
    observaciones: Optional[str] = None
    fecha_entrega: Optional[datetime] = None
    lat_captura: Optional[float] = None
    lng_captura: Optional[float] = None
    items: Optional[List[PedidoItemIn]] = None


class ConfirmarRequest(BaseModel):
    lat: Optional[float] = None
    lng: Optional[float] = None


class EstadoPipelineRequest(BaseModel):
    estado: str
    motivo: Optional[str] = None


class AnularRequest(BaseModel):
    motivo: Optional[str] = None


class LotePipelineRequest(BaseModel):
    accion: str
    pedido_ids: List[int] = []
    motivo: Optional[str] = None


class PipelinePdfRequest(BaseModel):
    pedido_ids: List[int] = []
    incluir_resumen: bool = False
    # Vuelve a imprimir pedidos ya preparados, sin cambiarles el estado.
    reimprimir: bool = False


class RemitoImpresoRequest(BaseModel):
    impreso: bool = True


class RemitosImpresosRequest(BaseModel):
    pedido_ids: List[int]
    impreso: bool = True


class ItemUpdate(BaseModel):
    cantidad: Optional[float] = Field(None, gt=0)
    unidad_pedido: Optional[str] = None


class VisitaRequest(BaseModel):
    cliente_id: int
    resultado: str
    motivo_no_compra: Optional[str] = None
    pedido_id: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    fecha: Optional[datetime] = None
    idempotency_key: Optional[str] = Field(None, max_length=64)
    reparto_id: Optional[int] = None


class ColgadosAnularRequest(BaseModel):
    ids: List[int]
    motivo: str = "vencido por antigüedad"


def _producto_o_404(db: Session, producto_id: int) -> Producto:
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise HTTPException(status_code=404, detail=f"Producto {producto_id} no encontrado")
    return producto


def _cliente_o_404(db: Session, cliente_id: int) -> Cliente:
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return cliente


@router.get("/catalogo", response_model=RespuestaLista)
def catalogo(
    cliente_id: Optional[int] = Query(None),
    search: Optional[str] = None,
    categoria_id: Optional[int] = None,
    marca: Optional[str] = None,
    solo_stock: bool = False,
    stock_bajo: bool = False,
    orden: str = "nombre_asc",
    page: int = 1,
    page_size: int = 200,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Catálogo paginado con precios de la lista del cliente y stock.

    ``cliente_id`` es opcional: sin cliente devuelve el catálogo con la lista
    de precios default para que la UI muestre productos antes de elegirlo.
    """
    cliente = _cliente_o_404(db, cliente_id) if cliente_id is not None else None
    filas, total = pedido_service.catalogo_para_cliente(
        db,
        cliente,
        search=search,
        categoria_id=categoria_id,
        marca=marca,
        solo_stock=solo_stock,
        stock_bajo=stock_bajo,
        orden=orden,
        page=page,
        page_size=page_size,
    )
    return RespuestaLista(
        data=filas, total=total, page=page, page_size=page_size,
        message=f"{total} producto(s)",
    )


@router.get("/catalogo/marcas", response_model=RespuestaLista)
def catalogo_marcas(
    cliente_id: Optional[int] = Query(None),
    search: Optional[str] = None,
    categoria_id: Optional[int] = None,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Marcas distintas para el filtro del catálogo."""
    if cliente_id is not None:
        _cliente_o_404(db, cliente_id)
    marcas = pedido_service.marcas_catalogo(
        db, search=search, categoria_id=categoria_id
    )
    return RespuestaLista(data=marcas, total=len(marcas), message=f"{len(marcas)} marca(s)")


@router.get("/catalogo/precios", response_model=RespuestaLista)
def catalogo_precios(
    cliente_id: Optional[int] = Query(None),
    producto_ids: str = Query(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Precios puntuales de un conjunto de productos (reprecio del carrito)."""
    cliente = _cliente_o_404(db, cliente_id) if cliente_id is not None else None
    ids = [int(p.strip()) for p in producto_ids.split(",") if p.strip().isdigit()]
    filas = pedido_service.catalogo_por_ids(db, cliente, ids)
    return RespuestaLista(data=filas, total=len(filas), message=f"{len(filas)} producto(s)")


@router.get("/colgados", response_model=RespuestaLista)
def colgados(
    dias: int = Query(7, ge=1),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Pedidos confirmados/preparados con más de N días sin entregar."""
    pedidos = pedido_service.pedidos_colgados(db, dias=dias)
    data = [_pedido_to_dict(p, incluir_items=False) for p in pedidos]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} pedido(s) colgado(s)")


@router.post("/colgados/anular", response_model=RespuestaData)
def anular_colgados(
    data: ColgadosAnularRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    afectados = 0
    for pedido_id in data.ids:
        pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
        if not pedido:
            continue
        try:
            pedido_service.anular(db, pedido, data.motivo)
            afectados += 1
        except ValueError:
            continue
    return RespuestaData(data={"anulados": afectados}, message=f"{afectados} pedido(s) anulados")


@router.post("/visitas", response_model=RespuestaData)
def registrar_visita(
    data: VisitaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    # Reintento idempotente (sincronización offline): si la visita ya se había
    # registrado, devolverla aunque la ruta se haya cerrado después.
    clave = (data.idempotency_key or "").strip()
    if clave:
        existente = (
            db.query(VisitaCliente)
            .filter(VisitaCliente.idempotency_key == clave)
            .first()
        )
        if existente is not None:
            return RespuestaData(
                data={"id": existente.id, "resultado": existente.resultado, "idempotente": True},
                message="Visita registrada",
            )

    cliente = _cliente_o_404(db, data.cliente_id)
    pedido = None
    if data.pedido_id:
        pedido = db.query(Pedido).filter(Pedido.id == data.pedido_id).first()
        if not pedido:
            raise HTTPException(status_code=404, detail="Pedido no encontrado")
        _autorizar_pedido(user, pedido)

    # Visitas de la ruta de autoventa (sincronización offline): la ruta debe
    # seguir activa y pertenecer al usuario, igual que una venta de autoventa.
    reparto_id = data.reparto_id
    if reparto_id is not None:
        try:
            reparto_id = autoventa_service.resolver_ruta(db, user, reparto_id)
        except autoventa_service.RutaAjena as e:
            raise HTTPException(status_code=403, detail=str(e))
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    try:
        visita = pedido_service.registrar_visita(
            db, cliente, user, data.resultado,
            motivo_no_compra=data.motivo_no_compra, pedido=pedido,
            lat=data.lat, lng=data.lng,
            fecha=data.fecha,
            idempotency_key=data.idempotency_key,
            reparto_id=reparto_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(
        data={"id": visita.id, "resultado": visita.resultado},
        message="Visita registrada",
    )


@router.post("", response_model=RespuestaData)
def crear(
    data: PedidoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    cliente = _cliente_o_404(db, data.cliente_id)
    preventista_id = user.id if _es_preventista(user) else (data.preventista_id or user.id)
    preventista = db.query(Usuario).filter(Usuario.id == preventista_id).first()
    productos = [_producto_o_404(db, item.producto_id) for item in data.items]
    pedido = None
    try:
        pedido = pedido_service.crear_borrador(
            db, cliente, preventista,
            origen=data.origen, condicion_pago=data.condicion_pago,
            observaciones=data.observaciones,
        )
        if data.fecha_entrega is not None:
            pedido.fecha_entrega = data.fecha_entrega
        if data.lat is not None:
            pedido.lat_captura = data.lat
        if data.lng is not None:
            pedido.lng_captura = data.lng
        for producto, item in zip(productos, data.items):
            pedido_service.agregar_item(
                db, pedido, producto, item.cantidad, item.unidad_pedido, commit=False
            )
        db.commit()
        db.refresh(pedido)
    except ValueError as e:
        db.rollback()
        if pedido is not None:  # que no quede un pedido vacío
            db.delete(pedido)
            db.commit()
        raise HTTPException(status_code=400, detail=str(e))
    auditoria_service.registrar(db, user.id, "pedido_creado", None, pedido.numero, {
        "pedido_id": pedido.id, "cliente_id": cliente.id, "estado": pedido.estado,
    })
    return RespuestaData(data=_pedido_to_dict(pedido), message=f"Pedido {pedido.numero} creado")


def _fecha_visita_offline(valor: Optional[datetime]) -> Optional[datetime]:
    """Hora real de la visita capturada en el teléfono, si es razonable."""
    if valor is None:
        return None
    try:
        fecha = pedido_service.normalizar_fecha_visita(valor)
    except ValueError:
        return None
    ahora = datetime.now(timezone.utc)
    if ahora - timedelta(days=7) <= fecha <= ahora:
        return fecha
    return None


@router.post("/offline", response_model=RespuestaData)
def crear_offline(
    data: PedidoOfflineCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Crea (o retoma) y confirma un pedido de preventa tomado sin señal.

    Todo o nada: si falla un ítem no queda ningún borrador suelto. Es
    idempotente por ``idempotency_key``: el reintento devuelve el mismo pedido
    sin duplicarlo ni crear otra visita. Respeta los precios congelados que
    trae el teléfono (``precio_unitario``) y la hora real de la visita.
    """
    clave = (data.idempotency_key or "").strip()
    if not clave:
        raise HTTPException(status_code=400, detail="Falta la clave de sincronización del pedido")

    existente = db.query(Pedido).filter(Pedido.idempotency_key == clave).first()
    if existente is not None:
        _autorizar_pedido(user, existente)
        return RespuestaData(
            data={"pedido": _pedido_to_dict(existente), "warnings": [], "idempotente": True},
            message=f"Pedido {existente.numero} ya registrado",
        )

    if not data.items:
        raise HTTPException(status_code=400, detail="El pedido no tiene ítems")

    cliente = _cliente_o_404(db, data.cliente_id)
    productos = [_producto_o_404(db, item.producto_id) for item in data.items]
    if data.condicion_pago is not None and data.condicion_pago not in pedido_service.CONDICIONES_PAGO:
        raise HTTPException(status_code=400, detail="Condición de pago inválida")
    preventista_id = user.id if _es_preventista(user) else (data.preventista_id or user.id)
    preventista = db.query(Usuario).filter(Usuario.id == preventista_id).first()
    fecha_visita = _fecha_visita_offline(data.fecha_visita)
    pedido = None
    warnings: List[str] = []

    try:
        if data.pedido_id is not None:
            pedido = db.query(Pedido).filter(Pedido.id == data.pedido_id).first()
            if not pedido:
                raise HTTPException(status_code=404, detail="Pedido no encontrado")
            _autorizar_pedido(user, pedido)
            if pedido.estado != "BORRADOR":
                raise ValueError(f"El pedido {pedido.numero} ya no se puede modificar")
            if pedido.idempotency_key not in (None, "", clave):
                raise ValueError("El pedido ya tiene otra clave de sincronización")
            for item in list(pedido.items):
                db.delete(item)
            db.flush()
            db.expire(pedido, ["items"])
            pedido.idempotency_key = clave
            pedido.cliente_id = cliente.id
            pedido.lista_precio_id = cliente.lista_precio_id if cliente else None
            pedido.preventista_id = preventista.id if preventista else pedido.preventista_id
            pedido.condicion_pago = data.condicion_pago
            pedido.observaciones = data.observaciones
        else:
            pedido = pedido_service.crear_borrador(
                db, cliente, preventista,
                origen="PREVENTA",
                condicion_pago=data.condicion_pago,
                observaciones=data.observaciones,
                idempotency_key=clave,
                commit=False,
                permitir_inactivos=True,
            )
        if fecha_visita is not None:
            pedido.fecha_pedido = fecha_visita
        if data.fecha_entrega is not None:
            pedido.fecha_entrega = data.fecha_entrega
        if data.lat is not None:
            pedido.lat_captura = data.lat
        if data.lng is not None:
            pedido.lng_captura = data.lng
        db.flush()
        for producto, item in zip(productos, data.items):
            pedido_service.agregar_item(
                db, pedido, producto, item.cantidad, item.unidad_pedido,
                precio_unitario=item.precio_unitario,
                commit=False,
                permitir_inactivos=True,
            )
        pedido, warnings = pedido_service.confirmar(
            db, pedido, lat=data.lat, lng=data.lng, fecha_visita=fecha_visita
        )
    except HTTPException:
        db.rollback()
        raise
    except (ValueError, IntegrityError) as e:
        db.rollback()
        existente = db.query(Pedido).filter(Pedido.idempotency_key == clave).first()
        if existente is not None:
            _autorizar_pedido(user, existente)
            return RespuestaData(
                data={"pedido": _pedido_to_dict(existente), "warnings": [], "idempotente": True},
                message=f"Pedido {existente.numero} ya registrado",
            )
        if isinstance(e, IntegrityError):
            raise HTTPException(status_code=409, detail="No se pudo guardar el pedido; reintentá")
        raise HTTPException(status_code=400, detail=str(e))

    auditoria_service.registrar(db, user.id, "pedido_creado", None, pedido.numero, {
        "pedido_id": pedido.id, "cliente_id": cliente.id, "estado": "BORRADOR", "offline": True,
    })
    auditoria_service.registrar(db, user.id, "pedido_confirmado", None, pedido.numero, {
        "pedido_id": pedido.id, "total": pedido.total, "warnings": warnings, "offline": True,
    })
    return RespuestaData(
        data={"pedido": _pedido_to_dict(pedido), "warnings": warnings, "idempotente": False},
        message=f"Pedido {pedido.numero} confirmado",
    )


@router.get("", response_model=RespuestaLista)
def listar(
    cliente_id: Optional[int] = Query(None),
    preventista_id: Optional[int] = Query(None),
    estado: Optional[str] = Query(None),
    fecha_desde: Optional[str] = Query(None),
    fecha_hasta: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    query = db.query(Pedido).options(
        joinedload(Pedido.cliente).joinedload(Cliente.zona),
        joinedload(Pedido.preventista),
    )
    if _es_preventista(user):
        query = query.filter(Pedido.preventista_id == user.id)
    elif preventista_id is not None:
        query = query.filter(Pedido.preventista_id == preventista_id)
    if cliente_id is not None:
        query = query.filter(Pedido.cliente_id == cliente_id)
    if estado:
        query = query.filter(Pedido.estado == estado.upper())
    desde = _parse_fecha(fecha_desde)
    hasta = _parse_fecha(fecha_hasta)
    if desde:
        query = query.filter(Pedido.fecha_pedido >= desde)
    if hasta:
        query = query.filter(Pedido.fecha_pedido < hasta + timedelta(days=1))

    total = query.count()
    pedidos = (
        query.order_by(Pedido.fecha_pedido.desc(), Pedido.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return RespuestaLista(
        data=[_pedido_to_dict(p, incluir_items=False) for p in pedidos],
        total=total, page=page, page_size=page_size,
        message=f"{total} pedido(s)",
    )


def _hoy_ar() -> str:
    """Fecha local argentina (YYYY-MM-DD) para marcar entregas vencidas."""
    return (datetime.now(timezone.utc) - timedelta(hours=3)).date().isoformat()


def _pipeline_card(p: Pedido, hoy_ar: str) -> dict:
    card = _pedido_to_dict(p, incluir_items=False)
    fecha_entrega = p.fecha_entrega.isoformat() if p.fecha_entrega else None
    dia_entrega = fecha_entrega[:10] if fecha_entrega else None
    abierto = p.estado in pedido_service.ESTADOS_ABIERTOS
    ahora_utc = datetime.now(timezone.utc).replace(tzinfo=None)
    dias = None
    if p.fecha_pedido:
        dias = max(0, (ahora_utc - p.fecha_pedido).days)
    card.update({
        "items_count": len(p.items or []),
        "fecha_entrega_dia": dia_entrega,
        "vencido": bool(abierto and dia_entrega and dia_entrega < hoy_ar),
        "dias_sin_entrega": dias,
        "abierto": abierto,
    })
    return card


@router.get("/pipeline", response_model=RespuestaData)
def pipeline(
    filtro: str = Query("all"),
    zona_id: Optional[int] = Query(None),
    preventista_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Tablero de pedidos agrupados por estado, con resumen para la cabecera.

    Un preventista solo ve sus pedidos. El filtro ``filtro`` puede ser
    ``all``, ``mine``, ``atrasados`` o ``colgados`` (confirmados/preparados
    con 7 o más días sin entregar).
    """
    filtro = (filtro or "all").strip().lower()
    termino = (search or "").strip()
    query = db.query(Pedido)
    if _es_preventista(user):
        query = query.filter(Pedido.preventista_id == user.id)
    elif filtro == "mine":
        query = query.filter(Pedido.preventista_id == user.id)
    if preventista_id is not None and not _es_preventista(user):
        query = query.filter(Pedido.preventista_id == preventista_id)
    if zona_id is not None or termino:
        query = query.join(Cliente, Pedido.cliente_id == Cliente.id)
    if zona_id is not None:
        query = query.filter(Cliente.zona_id == zona_id)
    if termino:
        like = f"%{termino}%"
        query = query.filter(or_(
            Pedido.numero.ilike(like),
            Cliente.nombre.ilike(like),
            Pedido.observaciones.ilike(like),
        ))

    con_datos = query.options(
        joinedload(Pedido.cliente).joinedload(Cliente.zona),
        joinedload(Pedido.preventista),
        selectinload(Pedido.items),
    ).order_by(Pedido.fecha_pedido.desc(), Pedido.id.desc())
    pedidos = con_datos.filter(Pedido.estado.in_(pedido_service.ESTADOS_ABIERTOS)).all()
    # Los terminados se acumulan para siempre: van los últimos de cada estado,
    # con la cantidad y el importe de todos.
    cerrados = {}
    if filtro not in ("atrasados", "colgados"):
        cerrados = {
            estado: (cantidad, round(float(total or 0), 2))
            for estado, cantidad, total in query.filter(
                Pedido.estado.notin_(pedido_service.ESTADOS_ABIERTOS)
            ).with_entities(Pedido.estado, func.count(Pedido.id), func.sum(Pedido.total))
            .group_by(Pedido.estado).all()
        }
        for estado in cerrados:
            pedidos += con_datos.filter(Pedido.estado == estado).limit(MAX_CERRADOS_PIPELINE).all()
    hoy_ar = _hoy_ar()
    cards = [_pipeline_card(p, hoy_ar) for p in pedidos]

    if filtro == "atrasados":
        cards = [c for c in cards if c["vencido"]]
    elif filtro == "colgados":
        cards = [
            c for c in cards
            if c["estado"] in ("CONFIRMADO", "PREPARADO")
            and (c["dias_sin_entrega"] or 0) >= 7
        ]

    por_estado = {estado: [] for estado, _ in pedido_service.ESTADOS_PIPELINE}
    for card in cards:
        por_estado.setdefault(card["estado"], []).append(card)

    columnas = []
    for estado, label in pedido_service.ESTADOS_PIPELINE:
        lista = por_estado.get(estado, [])
        if estado in pedido_service.ESTADOS_ABIERTOS:
            # Primero lo que vence antes; sin fecha de entrega, al final.
            lista.sort(key=lambda c: (
                0, c["fecha_entrega_dia"] or "9999-12-31"
            ) if c["fecha_entrega_dia"] else (1, ""))
        cantidad, total = cerrados.get(
            estado, (len(lista), round(sum(float(c["total"] or 0) for c in lista), 2))
        )
        columnas.append({
            "estado": estado,
            "label": label,
            "pedidos": lista,
            "cantidad": cantidad,
            "total": total,
        })

    abiertos = [c for c in cards if c["abierto"]]
    en_ruta = [c for c in cards if c["estado"] == "EN_RUTA"]
    entregados, monto_entregado = cerrados.get("ENTREGADO", (0, 0))
    total_pedidos = sum(c["cantidad"] for c in columnas)
    resumen = {
        "total": total_pedidos,
        "abiertos": len(abiertos),
        "monto_abierto": round(sum(float(c["total"] or 0) for c in abiertos), 2),
        "atrasados": len([c for c in abiertos if c["vencido"]]),
        "en_ruta": len(en_ruta),
        "monto_en_ruta": round(sum(float(c["total"] or 0) for c in en_ruta), 2),
        "entregados": entregados,
        "monto_entregado": monto_entregado,
        "anulados": cerrados.get("ANULADO", (0, 0))[0],
    }
    return RespuestaData(
        data={"columnas": columnas, "resumen": resumen, "filtro": filtro},
        message=f"{total_pedidos} pedido(s)",
    )


@router.post("/{pedido_id}/estado", response_model=RespuestaData)
def mover_estado_pipeline(
    pedido_id: int,
    data: EstadoPipelineRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Mueve un pedido en el Pipeline (confirmar, preparar, volver, anular)."""
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    estado_anterior = pedido.estado
    try:
        pedido, warnings = pedido_service.mover_en_pipeline(
            db, pedido, data.estado, motivo=data.motivo
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if pedido.estado != estado_anterior:
        auditoria_service.registrar(db, user.id, "pedido_estado_pipeline", None, pedido.numero, {
            "pedido_id": pedido.id,
            "desde": estado_anterior,
            "hasta": pedido.estado,
            "motivo": data.motivo,
        })
    return RespuestaData(
        data={"pedido": _pedido_to_dict(pedido), "warnings": warnings},
        message=f"Pedido {pedido.numero}: {pedido.estado}",
    )


@router.post("/pipeline/lote", response_model=RespuestaData)
def lote_pipeline(
    data: LotePipelineRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Acciones masivas desde la columna Nuevos del Pipeline.

    - ``confirmar_todos``: confirma todos los pedidos indicados (con o sin avisos).
    - ``confirmar_con_stock``: confirma solo los que tienen stock suficiente.
    - ``descartar_todos``: anula los pedidos indicados.
    """
    accion = (data.accion or "").strip().lower()
    if accion not in pedido_service.ACCIONES_LOTE_PIPELINE:
        raise HTTPException(status_code=400, detail="Acción de lote inválida")
    ids: List[int] = []
    for pid in data.pedido_ids or []:
        if pid not in ids:
            ids.append(pid)
    if not ids:
        raise HTTPException(status_code=400, detail="No hay pedidos para procesar")

    pedidos_bd = (
        db.query(Pedido)
        .options(joinedload(Pedido.cliente), selectinload(Pedido.items))
        .filter(Pedido.id.in_(ids))
        .all()
    )
    por_id = {p.id: p for p in pedidos_bd}
    pedidos: List[Pedido] = []
    faltantes = []
    for pid in ids:
        pedido = por_id.get(pid)
        if pedido is None:
            faltantes.append({"pedido_id": pid, "numero": None, "motivo": "Pedido no encontrado"})
            continue
        _autorizar_pedido(user, pedido)
        pedidos.append(pedido)

    try:
        resumen = pedido_service.aplicar_lote_pipeline(db, pedidos, accion, motivo=data.motivo)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    cambios = resumen.pop("cambios", [])
    for cambio in cambios:
        auditoria_service.registrar(db, user.id, "pedido_estado_pipeline", None, cambio["numero"], {
            "pedido_id": cambio["pedido_id"],
            "desde": cambio["desde"],
            "hasta": cambio["hasta"],
            "motivo": data.motivo,
            "lote": accion,
        })
    resumen["omitidos"] = faltantes + resumen.get("omitidos", [])
    hechos = resumen["confirmados"] + resumen["descartados"]
    return RespuestaData(
        data=resumen,
        message=f"{hechos} pedido(s) procesado(s)",
    )


@router.post("/pipeline/pdf")
def pipeline_pdf(
    data: PipelinePdfRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """PDF con los tickets/remitos de los pedidos confirmados indicados.

    Al generarlo, esos pedidos pasan automáticamente de CONFIRMADO a PREPARADO
    y quedan marcados con el remito impreso. Con ``incluir_resumen`` el PDF
    arranca con una página de resumen (listado + totales + productos a preparar).
    Con ``reimprimir`` toma los que ya están preparados o en ruta y no los mueve.
    """
    estados = ("PREPARADO", "EN_RUTA") if data.reimprimir else ("CONFIRMADO",)
    sin_pedidos = (
        "No hay pedidos preparados para volver a imprimir"
        if data.reimprimir else "No hay pedidos confirmados para generar el PDF"
    )
    ids: List[int] = []
    for pid in data.pedido_ids or []:
        if pid not in ids:
            ids.append(pid)
    if not ids:
        raise HTTPException(status_code=400, detail=sin_pedidos)

    if not data.reimprimir:
        # Nadie los modifica mientras se imprimen: el papel sale igual al pedido.
        db.query(Pedido).filter(Pedido.id.in_(ids)).update(
            {"updated_at": datetime.now(timezone.utc)}, synchronize_session=False
        )
    pedidos_bd = (
        db.query(Pedido)
        .options(
            joinedload(Pedido.cliente).joinedload(Cliente.zona),
            joinedload(Pedido.preventista),
            selectinload(Pedido.items).joinedload(PedidoItem.producto),
        )
        .filter(Pedido.id.in_(ids))
        .populate_existing()
        .all()
    )
    por_id = {p.id: p for p in pedidos_bd}
    pedidos: List[Pedido] = []
    omitidos = 0
    for pid in ids:
        pedido = por_id.get(pid)
        if pedido is None:
            omitidos += 1
            continue
        _autorizar_pedido(user, pedido)
        if pedido.estado not in estados:
            omitidos += 1
            continue
        pedidos.append(pedido)
    if not pedidos:
        raise HTTPException(status_code=400, detail=sin_pedidos)

    try:
        pdf = documentos_pdf.pedidos_confirmados_pdf(
            pedidos, incluir_resumen=bool(data.incluir_resumen)
        )
    except documentos_pdf.ReportlabNoDisponible as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    # El PDF se generó bien: pasan a Preparado con el remito marcado impreso.
    for pedido in pedidos:
        if not data.reimprimir:
            pedido.estado = "PREPARADO"
        pedido.remito_impreso = True
    db.commit()
    for pedido in pedidos:
        if data.reimprimir:
            auditoria_service.registrar(db, user.id, "pedido_remito_impreso", None, pedido.numero, {
                "pedido_id": pedido.id,
                "impreso": True,
                "reimpresion": True,
            })
            continue
        auditoria_service.registrar(db, user.id, "pedido_estado_pipeline", None, pedido.numero, {
            "pedido_id": pedido.id,
            "desde": "CONFIRMADO",
            "hasta": "PREPARADO",
            "motivo": "PDF de pedidos",
            "lote": "pdf_pedidos",
        })
        auditoria_service.registrar(db, user.id, "pedido_remito_impreso", None, pedido.numero, {
            "pedido_id": pedido.id,
            "impreso": True,
            "lote": True,
        })

    marca = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%Y%m%d_%H%M")
    prefijo = "pedidos_confirmados_resumen" if data.incluir_resumen else "pedidos_confirmados"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{prefijo}_{marca}.pdf"',
            "X-Pedidos-Incluidos": str(len(pedidos)),
            "X-Pedidos-Omitidos": str(omitidos),
        },
    )


@router.post("/remitos-impresos", response_model=RespuestaData)
def marcar_remitos_impresos(
    data: RemitosImpresosRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Marca (o desmarca) el remito impreso de varios pedidos (lote diario)."""
    ids: List[int] = []
    for pid in data.pedido_ids or []:
        if pid not in ids:
            ids.append(pid)
    if not ids:
        raise HTTPException(status_code=400, detail="No hay pedidos para marcar")
    pedidos_bd = db.query(Pedido).filter(Pedido.id.in_(ids)).all()
    por_id = {p.id: p for p in pedidos_bd}
    for pid in ids:
        pedido = por_id.get(pid)
        if pedido is None:
            raise HTTPException(status_code=404, detail=f"Pedido {pid} no encontrado")
        _autorizar_pedido(user, pedido)
    pedidos = [por_id[pid] for pid in ids]
    try:
        cambiados = pedido_service.marcar_remitos_impresos(db, pedidos, data.impreso)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    for pedido in cambiados:
        auditoria_service.registrar(db, user.id, "pedido_remito_impreso", None, pedido.numero, {
            "pedido_id": pedido.id,
            "impreso": bool(data.impreso),
            "lote": True,
        })
    return RespuestaData(
        data={
            "actualizados": len(cambiados),
            "impreso": bool(data.impreso),
            "pedidos": [
                {"id": p.id, "numero": p.numero, "remito_impreso": bool(p.remito_impreso)}
                for p in pedidos
            ],
        },
        message="Remitos actualizados",
    )


@router.get("/{pedido_id}", response_model=RespuestaData)
def obtener(
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    data = _pedido_to_dict(pedido)
    data["reparto_activo"] = _reparto_activo_dict(db, pedido.id)
    return RespuestaData(data=data)


@router.get("/{pedido_id}/previsualizar", response_model=RespuestaData)
def previsualizar(
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Warnings de ATP/crédito que aparecerían al confirmar (sin confirmar)."""
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    if pedido.estado != "BORRADOR":
        return RespuestaData(data={"warnings": []}, message="El pedido ya no está en Nuevo")
    warnings = pedido_service.previsualizar_confirmacion(db, pedido)
    return RespuestaData(data={"warnings": warnings}, message="Previsualización lista")


@router.put("/{pedido_id}", response_model=RespuestaData)
def actualizar(
    pedido_id: int,
    data: PedidoUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    try:
        pedido_service._exigir_borrador(pedido)
        if data.condicion_pago is not None:
            if data.condicion_pago not in pedido_service.CONDICIONES_PAGO:
                raise ValueError("Condición de pago inválida")
            pedido.condicion_pago = data.condicion_pago
        if data.observaciones is not None:
            pedido.observaciones = data.observaciones.strip() or None
        if "fecha_entrega" in data.model_fields_set:  # null la borra
            pedido.fecha_entrega = data.fecha_entrega
        if data.lat_captura is not None:
            pedido.lat_captura = data.lat_captura
        if data.lng_captura is not None:
            pedido.lng_captura = data.lng_captura
        if data.items is not None:
            productos = [_producto_o_404(db, item.producto_id) for item in data.items]
            for item in list(pedido.items):
                db.delete(item)
            db.flush()
            db.expire(pedido, ["items"])
            for producto, item in zip(productos, data.items):
                pedido_service.agregar_item(
                    db, pedido, producto, item.cantidad, item.unidad_pedido, commit=False
                )
        pedido_service.recalcular_totales(db, pedido)
        db.commit()
        db.refresh(pedido)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=_pedido_to_dict(pedido), message="Pedido actualizado")


@router.post("/{pedido_id}/reabrir", response_model=RespuestaData)
def reabrir(
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Vuelve a Nuevos un pedido confirmado, para modificarlo."""
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    estaba_confirmado = pedido.estado == "CONFIRMADO"
    try:
        pedido = pedido_service.reabrir(db, pedido)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    if estaba_confirmado:
        auditoria_service.registrar(db, user.id, "pedido_reabierto", None, pedido.numero, {
            "pedido_id": pedido.id,
        })
    return RespuestaData(data=_pedido_to_dict(pedido), message=f"Pedido {pedido.numero} abierto para modificar")


@router.post("/{pedido_id}/confirmar", response_model=RespuestaData)
def confirmar(
    pedido_id: int,
    data: ConfirmarRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    try:
        pedido, warnings = pedido_service.confirmar(db, pedido, lat=data.lat, lng=data.lng)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auditoria_service.registrar(db, user.id, "pedido_confirmado", None, pedido.numero, {
        "pedido_id": pedido.id, "total": pedido.total, "warnings": warnings,
    })
    return RespuestaData(
        data={"pedido": _pedido_to_dict(pedido), "warnings": warnings},
        message=f"Pedido {pedido.numero} confirmado",
    )


class PagoPedidoRequest(BaseModel):
    monto: float = Field(..., gt=0)
    medio_pago: str = "transferencia"


@router.post("/{pedido_id}/pago", response_model=RespuestaData)
def registrar_pago(
    pedido_id: int,
    data: PagoPedidoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "cajero")),
):
    """Pago del cliente antes de la entrega: entra a la caja central."""
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    try:
        pedido = entrega_service.registrar_anticipo(db, pedido, data.monto, data.medio_pago, user.id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auditoria_service.registrar(db, user.id, "pedido_pago_anticipado", None, pedido.numero, {
        "pedido_id": pedido.id,
        "monto": data.monto, "medio_pago": data.medio_pago,
    })
    return RespuestaData(data=_pedido_to_dict(pedido), message="Pago registrado en caja")


@router.post("/{pedido_id}/anular", response_model=RespuestaData)
def anular(
    pedido_id: int,
    data: AnularRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    try:
        pedido = pedido_service.anular(db, pedido, data.motivo)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    auditoria_service.registrar(db, user.id, "pedido_anulado", None, pedido.numero, {
        "pedido_id": pedido.id, "motivo": data.motivo,
    })
    return RespuestaData(data=_pedido_to_dict(pedido), message="Pedido anulado")


@router.post("/{pedido_id}/remito-impreso", response_model=RespuestaData)
def marcar_remito_impreso(
    pedido_id: int,
    data: RemitoImpresoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    """Marca o desmarca que el remito de este pedido ya se imprimió."""
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    cambiado = bool(pedido.remito_impreso) != bool(data.impreso)
    pedido_service.marcar_remitos_impresos(db, [pedido], data.impreso)
    if cambiado:
        auditoria_service.registrar(db, user.id, "pedido_remito_impreso", None, pedido.numero, {
            "pedido_id": pedido.id, "impreso": bool(data.impreso),
        })
    return RespuestaData(
        data=_pedido_to_dict(pedido),
        message="Remito marcado como impreso" if data.impreso else "Remito marcado como pendiente",
    )


@router.post("/{pedido_id}/items", response_model=RespuestaData)
def agregar_item(
    pedido_id: int,
    data: PedidoItemIn,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
    if not pedido:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")
    _autorizar_pedido(user, pedido)
    producto = _producto_o_404(db, data.producto_id)
    try:
        pedido_service.agregar_item(db, pedido, producto, data.cantidad, data.unidad_pedido)
        db.refresh(pedido)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=_pedido_to_dict(pedido), message="Ítem agregado")


@router.put("/items/{item_id}", response_model=RespuestaData)
def editar_item(
    item_id: int,
    data: ItemUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    item = db.query(PedidoItem).filter(PedidoItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Ítem no encontrado")
    pedido = db.query(Pedido).filter(Pedido.id == item.pedido_id).first()
    _autorizar_pedido(user, pedido)
    try:
        pedido_service.editar_item(
            db, pedido, item, cantidad=data.cantidad, unidad_pedido=data.unidad_pedido
        )
        db.refresh(pedido)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=_pedido_to_dict(pedido), message="Ítem actualizado")


@router.delete("/items/{item_id}", response_model=RespuestaData)
def eliminar_item(
    item_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_PEDIDO)),
):
    item = db.query(PedidoItem).filter(PedidoItem.id == item_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Ítem no encontrado")
    pedido = db.query(Pedido).filter(Pedido.id == item.pedido_id).first()
    _autorizar_pedido(user, pedido)
    try:
        pedido_service.eliminar_item(db, pedido, item)
        db.refresh(pedido)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=_pedido_to_dict(pedido), message="Ítem eliminado")
