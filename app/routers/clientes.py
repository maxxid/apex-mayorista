"""Router de Clientes: CRUD básico, distribución y WhatsApp."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import String, case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session
from pydantic import BaseModel, Field
from app.database import get_db
from app.models.cliente import Cliente
from app.models.oferta import Oferta
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.subzona import Subzona
from app.models.visita_cliente import VisitaCliente
from app.models.zona import Zona
from app.schemas.common import RespuestaData, RespuestaLista
from app.auth.dependencies import get_current_user, require_role
from app.models.usuario import Usuario
from app.services import auditoria_service, caja_service, cliente_historial_service, cuenta_corriente_service, precio_service, promo_service, stock_service, telefono_service, wa_service

router = APIRouter(prefix="/api/clientes", tags=["Clientes"])


def _ultimas_visitas(db: Session, ids) -> dict:
    """Última visita de cada cliente (compró o no), hecha por cualquier usuario."""
    return dict(
        db.query(VisitaCliente.cliente_id, func.max(VisitaCliente.fecha))
        .filter(VisitaCliente.cliente_id.in_(list(ids)))
        .group_by(VisitaCliente.cliente_id)
        .all()
    )


def _cli_to_dict(c, visitas=None):
    if not c: return None
    if visitas is None:
        db = object_session(c)
        visitas = _ultimas_visitas(db, [c.id]) if db is not None else {}
    ultima = visitas.get(c.id)
    return {
        "id": c.id, "nombre": c.nombre, "tipo_documento": c.tipo_documento,
        "numero_documento": c.numero_documento, "telefono": c.telefono,
        "email": c.email, "direccion": c.direccion,
        "saldo_cta_corriente": c.saldo_cta_corriente or 0,
        "limite_credito": c.limite_credito or 0,
        "zona_id": c.zona_id, "zona_nombre": c.zona.nombre if c.zona else None,
        "subzona_id": c.subzona_id,
        "subzona_nombre": c.subzona.nombre if c.subzona else None,
        "orden": c.orden,
        "codigo_cliente": c.codigo_cliente,
        "lista_precio_id": c.lista_precio_id,
        "lista_precio_nombre": c.lista_precio.nombre if c.lista_precio else None,
        "categoria_comercio": c.categoria_comercio,
        "dia_visita": c.dia_visita,
        "frecuencia": c.frecuencia,
        "lat": c.lat, "lng": c.lng, "geo_precision": c.geo_precision,
        # Se guarda en UTC sin zona: la "Z" evita que el teléfono la lea como local.
        "ultima_visita": f"{ultima.isoformat()}Z" if ultima else None,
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
    idempotency_key: Optional[str] = Field(None, max_length=64)
    telefono: Optional[str] = None
    email: Optional[str] = None
    direccion: Optional[str] = None
    limite_credito: float = 0.0
    notas: Optional[str] = None
    zona_id: Optional[int] = None
    subzona_id: Optional[int] = None
    orden: Optional[int] = None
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
    subzona_id: Optional[int] = None
    orden: Optional[int] = None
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
    medio_pago: Optional[str] = None
    registrar_en_caja: bool = False


class RenumerarRequest(BaseModel):
    zona_id: int
    subzona_id: Optional[int] = None
    order: List[int]


class ReasignarClientesRequest(BaseModel):
    cliente_ids: List[int]
    zona_id: int
    subzona_id: Optional[int] = None
    renumerar: bool = True


def _normalizar_telefono(valor):
    """Devuelve (telefono_a_guardar, warning). Nunca pierde lo cargado."""
    if not valor:
        return valor, None
    normalizado = telefono_service.normalizar_telefono_ar(valor)
    if normalizado:
        return normalizado, None
    return valor, f"No se pudo normalizar el teléfono '{valor}'. Se guardó tal cual."


def _documento_normalizado(valor):
    if valor is None:
        return None
    limpio = str(valor).strip()
    return limpio or None


def _documento_duplicado(db: Session, numero, excluir_id=None):
    if not numero:
        return None
    query = db.query(Cliente).filter(Cliente.numero_documento == numero)
    if excluir_id is not None:
        query = query.filter(Cliente.id != excluir_id)
    return query.first()


def _error_documento(existente: Cliente, numero) -> HTTPException:
    return HTTPException(
        status_code=409,
        detail=(
            f"Ya existe un cliente con el documento {numero}: "
            f"{existente.nombre} ({existente.codigo_cliente}). "
            "Editalo desde la lista o usá otro número."
        ),
    )


def _warning_orden_duplicado(db: Session, cliente: Cliente):
    if not cliente.orden or not cliente.zona_id:
        return None
    query = db.query(Cliente).filter(
        Cliente.id != cliente.id,
        Cliente.activo == True,
        Cliente.zona_id == cliente.zona_id,
        Cliente.orden == cliente.orden,
    )
    if cliente.subzona_id:
        query = query.filter(Cliente.subzona_id == cliente.subzona_id)
    else:
        query = query.filter(Cliente.subzona_id.is_(None))
    if query.first():
        return f"El orden {cliente.orden} está duplicado en esta zona. Sugerencia: renumerar."
    return None


def _preventista_nombre(db: Session, preventista_id, user) -> str:
    if preventista_id:
        u = db.query(Usuario).filter(Usuario.id == preventista_id).first()
        if u:
            return u.nombre
    return getattr(user, "nombre", None) or "tu preventista"


def _habitual_data(db: Session, cliente: Cliente, dias: int = 90) -> list:
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=dias)
    filas = (
        db.query(PedidoItem, Pedido)
        .join(Pedido, Pedido.id == PedidoItem.pedido_id)
        .filter(
            Pedido.cliente_id == cliente.id,
            Pedido.venta_id.isnot(None),
            Pedido.fecha_pedido >= cutoff,
            PedidoItem.es_bonificacion == False,
        )
        .order_by(Pedido.fecha_pedido.desc(), PedidoItem.id.desc())
        .all()
    )
    if not filas:
        return []

    agrupado = {}
    for item, pedido in filas:
        dato = agrupado.setdefault(item.producto_id, {
            "pedidos": set(), "ultimo": None, "fecha": None,
        })
        dato["pedidos"].add(pedido.id)
        if dato["ultimo"] is None:
            dato["ultimo"] = item
            dato["fecha"] = pedido.fecha_pedido

    ids = list(agrupado.keys())
    productos = {
        p.id: p for p in db.query(Producto).filter(Producto.id.in_(ids)).all()
    }
    precios = precio_service.precios_de_lista(db, ids, cliente.lista_precio_id)
    disponible = stock_service.disponible_bulk(db, ids)
    ofertas = promo_service.ofertas_por_producto(db, ids)

    filas_salida = []
    for producto_id, dato in agrupado.items():
        producto = productos.get(producto_id)
        if not producto or producto.activo is False:
            continue
        precio_unidad, precio_bulto = precios.get(producto_id, (None, None))
        factor = float(producto.unidades_por_bulto or 1) or 1.0
        if precio_unidad is None:
            precio_unidad = float(producto.precio_venta or 0)
        if precio_bulto is None:
            precio_bulto = float(precio_unidad or 0) * factor
        disp, proy = disponible.get(producto_id, (0.0, 0.0))
        ultimo = dato["ultimo"]
        grupo = (
            producto.grupo_bulto
            if (producto.grupo_bulto and producto.grupo_bulto.activo)
            else None
        )
        filas_salida.append({
            "producto_id": producto_id,
            "producto_nombre": producto.nombre,
            "codigo_interno": producto.codigo_interno,
            "imagen_url": producto.imagen_url,
            "marca": producto.marca,
            "rubro": producto.categoria.nombre if producto.categoria else None,
            "venta_unidad": precio_service.venta_unidad_habilitada(producto),
            "venta_bulto": precio_service.venta_bulto_habilitada(producto),
            "unidades_por_bulto": factor,
            "precio_unidad": round(float(precio_unidad), 2),
            "precio_bulto": round(float(precio_bulto), 2),
            "precio_bulto_unidad": round(float(precio_bulto or 0) / factor, 6),
            "ofertas": ofertas.get(producto_id, []),
            "grupo_bulto_id": grupo.id if grupo else None,
            "grupo_bulto_nombre": grupo.nombre if grupo else None,
            "grupo_bulto_unidades": (
                int(grupo.unidades_por_bulto) if grupo else None
            ),
            "veces_pedido": len(dato["pedidos"]),
            "ultima_cantidad": float(ultimo.cantidad or 0),
            "ultima_unidad": ultimo.unidad_pedido or "unidad",
            "ultima_fecha": dato["fecha"].isoformat() if dato["fecha"] else None,
            "disponible": None if producto.controla_stock is False else round(disp, 2),
            "proyectado": None if producto.controla_stock is False else round(proy, 2),
        })
    filas_salida.sort(key=lambda f: (-f["veces_pedido"], f["ultima_fecha"] or ""))
    return filas_salida


@router.get("", response_model=RespuestaLista)
def listar(
    search: Optional[str] = Query(None),
    zona_id: Optional[int] = Query(None),
    subzona_id: Optional[int] = None,
    sin_zona: bool = False,
    dia_visita: Optional[int] = Query(None),
    lista_precio_id: Optional[int] = Query(None),
    visitado: Optional[bool] = None,
    visitado_desde: Optional[datetime] = None,
    order_by: str = "codigo",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=1000),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista clientes con búsqueda, filtros y orden por código de cliente."""
    query = (
        db.query(Cliente)
        .outerjoin(Zona, Cliente.zona_id == Zona.id)
        .outerjoin(Subzona, Cliente.subzona_id == Subzona.id)
        .filter(Cliente.activo == True)
    )

    if search:
        like = f"%{search}%"
        # El código de cliente se compone (zona + subzona + orden) y no es una
        # columna: se arma en SQL para que la búsqueda del servidor lo cubra.
        orden_txt = case(
            (Cliente.orden.is_(None), ""),
            else_=func.printf("%03d", Cliente.orden),
        )
        codigo = (
            func.coalesce(Zona.codigo, "")
            + func.coalesce(Subzona.codigo, "")
            + orden_txt
        )
        codigo_id = "ID" + func.cast(Cliente.id, String)
        query = query.filter(or_(
            Cliente.nombre.ilike(like),
            Cliente.numero_documento.ilike(like),
            Cliente.telefono.ilike(like),
            Cliente.email.ilike(like),
            codigo.ilike(like),
            codigo_id.ilike(like),
        ))
    if zona_id is not None:
        query = query.filter(Cliente.zona_id == zona_id)
    if subzona_id is not None:
        query = query.filter(Cliente.subzona_id == subzona_id)
    if sin_zona:
        query = query.filter(Cliente.zona_id.is_(None))
    if dia_visita is not None:
        query = query.filter(Cliente.dia_visita == dia_visita)
    if lista_precio_id is not None:
        query = query.filter(Cliente.lista_precio_id == lista_precio_id)

    # Visitados o sin visitar desde una fecha (el teléfono manda el lunes).
    visitas = db.query(
        VisitaCliente.cliente_id, func.max(VisitaCliente.fecha).label("ultima")
    )
    if visitado_desde is not None:
        if visitado_desde.tzinfo is not None:
            visitado_desde = visitado_desde.astimezone(timezone.utc).replace(tzinfo=None)
        visitas = visitas.filter(VisitaCliente.fecha >= visitado_desde)
    visitas = visitas.group_by(VisitaCliente.cliente_id).subquery()
    if visitado is not None or order_by == "visita":
        query = query.outerjoin(visitas, visitas.c.cliente_id == Cliente.id)
    if visitado is not None:
        query = query.filter(
            visitas.c.ultima.isnot(None) if visitado else visitas.c.ultima.is_(None)
        )

    total = query.count()

    if order_by == "visita":
        orden = (visitas.c.ultima.desc().nulls_last(), Cliente.nombre.asc())
    elif order_by == "nombre":
        orden = (Cliente.nombre.asc(),)
    else:
        orden = (
            Zona.codigo.asc().nulls_last(),
            Subzona.codigo.asc().nulls_first(),
            Cliente.orden.asc().nulls_last(),
            Cliente.nombre.asc(),
        )

    clientes = (
        query.order_by(*orden)
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    ultimas = _ultimas_visitas(db, [c.id for c in clientes])
    return RespuestaLista(
        data=[_cli_to_dict(c, ultimas) for c in clientes], total=total, page=page, page_size=page_size,
        message=f"{total} cliente(s)"
    )


@router.get("/proximo-orden", response_model=RespuestaData)
def proximo_orden(
    zona_id: int = Query(...),
    subzona_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    query = db.query(func.max(Cliente.orden)).filter(Cliente.zona_id == zona_id)
    if subzona_id is not None:
        query = query.filter(Cliente.subzona_id == subzona_id)
    maximo = query.scalar()
    return RespuestaData(data={"orden": int(maximo or 0) + 1})


@router.post("/renumerar", response_model=RespuestaData)
def renumerar(
    data: RenumerarRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", permiso="gestionar_clientes")),
):
    afectados = 0
    for indice, cliente_id in enumerate(data.order, start=1):
        query = db.query(Cliente).filter(
            Cliente.id == cliente_id, Cliente.zona_id == data.zona_id
        )
        if data.subzona_id is not None:
            query = query.filter(Cliente.subzona_id == data.subzona_id)
        cliente = query.first()
        if cliente is None:
            continue
        cliente.orden = indice
        afectados += 1
    db.commit()
    return RespuestaData(data={"afectados": afectados}, message=f"{afectados} cliente(s) renumerados")


@router.post("/reasignar", response_model=RespuestaData)
def reasignar(
    data: ReasignarClientesRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", permiso="gestionar_clientes")),
):
    """Mueve varios clientes a otra zona/subzona y opcionalmente los renumera."""
    if not data.cliente_ids:
        raise HTTPException(status_code=400, detail="No se indicaron clientes")
    zona = db.query(Zona).filter(Zona.id == data.zona_id).first()
    if not zona:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    if data.subzona_id is not None:
        subzona = db.query(Subzona).filter(Subzona.id == data.subzona_id).first()
        if not subzona or subzona.zona_id != zona.id:
            raise HTTPException(status_code=400, detail="La subzona no pertenece a la zona")

    clientes = db.query(Cliente).filter(Cliente.id.in_(data.cliente_ids)).all()
    siguiente = 0
    if data.renumerar:
        query = db.query(func.max(Cliente.orden)).filter(Cliente.zona_id == zona.id)
        if data.subzona_id is not None:
            query = query.filter(Cliente.subzona_id == data.subzona_id)
        siguiente = int(query.scalar() or 0)

    for cliente in clientes:
        cliente.zona_id = zona.id
        cliente.subzona_id = data.subzona_id
        if data.renumerar:
            siguiente += 1
            cliente.orden = siguiente
    db.commit()
    return RespuestaData(
        data={"afectados": len(clientes), "zona_id": zona.id, "subzona_id": data.subzona_id},
        message=f"{len(clientes)} cliente(s) movidos a {zona.nombre}",
    )


@router.get("/{cliente_id}/cuenta-corriente", response_model=RespuestaData)
def cuenta_corriente(
    cliente_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Devuelve la deuda del cliente abierta por pedidos/ventas en cuenta corriente."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return RespuestaData(
        data=cuenta_corriente_service.desglose_deuda(db, cliente),
        message="Cuenta corriente del cliente",
    )


@router.get("/{cliente_id}/historial", response_model=RespuestaData)
def historial_cliente(
    cliente_id: int,
    limite: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Historial de pedidos del cliente con fecha, ítems, cantidades e importes."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    return RespuestaData(
        data=cliente_historial_service.historial_cliente(db, cliente, limite=limite),
        message="Historial del cliente",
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
    clave = (data.idempotency_key or "").strip() or None
    if clave:
        existente_key = (
            db.query(Cliente).filter(Cliente.idempotency_key == clave).first()
        )
        if existente_key:
            return RespuestaData(
                data=_cli_to_dict(existente_key),
                message="Cliente ya creado",
            )
    _validar_distribucion(
        data.dia_visita, data.frecuencia, data.categoria_comercio, data.lat, data.lng
    )
    payload = data.model_dump()
    payload["idempotency_key"] = clave
    telefono, telefono_warning = _normalizar_telefono(payload.get("telefono"))
    payload["telefono"] = telefono
    payload["numero_documento"] = _documento_normalizado(payload.get("numero_documento"))
    existente = _documento_duplicado(db, payload["numero_documento"])
    if existente:
        raise _error_documento(existente, payload["numero_documento"])
    cliente = Cliente(**payload)
    db.add(cliente)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento.")
    db.refresh(cliente)
    warnings = []
    if telefono_warning:
        warnings.append(telefono_warning)
    orden_warning = _warning_orden_duplicado(db, cliente)
    if orden_warning:
        warnings.append(orden_warning)
    auditoria_service.registrar(db, user.id, "cliente_creado", None, None, {
        "cliente_id": cliente.id,
        "nombre": cliente.nombre,
        "telefono": cliente.telefono,
        "tipo_documento": cliente.tipo_documento,
        "numero_documento": cliente.numero_documento,
    })
    salida = _cli_to_dict(cliente)
    salida["warnings"] = warnings
    return RespuestaData(data=salida, message="Cliente creado")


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
    telefono_warning = None
    if "telefono" in update:
        telefono, telefono_warning = _normalizar_telefono(update["telefono"])
        update["telefono"] = telefono
    if "numero_documento" in update:
        update["numero_documento"] = _documento_normalizado(update["numero_documento"])
        existente = _documento_duplicado(db, update["numero_documento"], excluir_id=cliente.id)
        if existente:
            raise _error_documento(existente, update["numero_documento"])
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

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Ya existe un cliente con ese documento.")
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

    warnings = []
    if telefono_warning:
        warnings.append(telefono_warning)
    orden_warning = _warning_orden_duplicado(db, cliente)
    if orden_warning:
        warnings.append(orden_warning)
    salida = _cli_to_dict(cliente)
    salida["warnings"] = warnings
    return RespuestaData(data=salida, message="Cliente actualizado")


@router.get("/{cliente_id}/habitual", response_model=RespuestaLista)
def habitual(
    cliente_id: int,
    dias: int = Query(90, ge=1, le=3650),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Productos que el cliente compró (pedidos entregados) en el período."""
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    filas = _habitual_data(db, cliente, dias)
    return RespuestaLista(data=filas, total=len(filas), message=f"{len(filas)} producto(s) habitual(es)")


def _respuesta_wa(cliente, mensaje):
    url = wa_service.construir_url_wa(cliente.telefono, mensaje)
    return RespuestaData(
        data={"telefono": cliente.telefono, "url": url, "mensaje": mensaje},
        message="Mensaje listo" if url else "El cliente no tiene un teléfono válido",
    )


@router.get("/{cliente_id}/wa/habituales", response_model=RespuestaData)
def wa_habituales(
    cliente_id: int,
    preventista_id: Optional[int] = Query(None),
    dias: int = Query(90, ge=1, le=3650),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    items = _habitual_data(db, cliente, dias)
    nombre = _preventista_nombre(db, preventista_id, user)
    mensaje = wa_service.armar_mensaje_habituales(cliente, items, nombre)
    return _respuesta_wa(cliente, mensaje)


@router.get("/{cliente_id}/wa/saludo", response_model=RespuestaData)
def wa_saludo(
    cliente_id: int,
    preventista_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    nombre = _preventista_nombre(db, preventista_id, user)
    dia = wa_service.nombre_dia(cliente.dia_visita)
    mensaje = wa_service.armar_mensaje_saludo(cliente, nombre, dia)
    return _respuesta_wa(cliente, mensaje)


@router.get("/{cliente_id}/wa/promo/{oferta_id}", response_model=RespuestaData)
def wa_promo(
    cliente_id: int,
    oferta_id: int,
    preventista_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    oferta = db.query(Oferta).filter(Oferta.id == oferta_id).first()
    if not oferta:
        raise HTTPException(status_code=404, detail="Oferta no encontrada")
    producto = db.query(Producto).filter(Producto.id == oferta.producto_id).first()
    nombre = _preventista_nombre(db, preventista_id, user)
    mensaje = wa_service.armar_mensaje_promo(cliente, oferta, producto, nombre)
    return _respuesta_wa(cliente, mensaje)


@router.post("/{cliente_id}/abonar", response_model=RespuestaData)
def abonar(
    cliente_id: int,
    data: AbonoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Registra un pago/abono a cuenta corriente del cliente. Reduce su deuda.

    Si `registrar_en_caja` es True, además registra el ingreso en la caja
    central con el medio indicado (para que el arqueo no pierda ese dinero).
    """
    cliente = db.query(Cliente).filter(Cliente.id == cliente_id).first()
    if not cliente:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")
    if data.monto > cliente.saldo_cta_corriente:
        raise HTTPException(
            status_code=400,
            detail=f"El monto ({data.monto}) no puede superar el saldo deuda ({cliente.saldo_cta_corriente})"
        )

    medio = (data.medio_pago or "efectivo").strip().lower()
    if data.registrar_en_caja:
        if medio not in caja_service.MEDIOS_INGRESO:
            raise HTTPException(status_code=400, detail=f"Medio de pago inválido: {data.medio_pago}")
        if not caja_service.caja_abierta(db):
            raise HTTPException(
                status_code=400,
                detail="La caja central está cerrada. Abrila para registrar el ingreso o desmarcá 'Registrar en caja central'.",
            )

    cliente.saldo_cta_corriente = round(cliente.saldo_cta_corriente - data.monto, 2)
    mensaje = f"Abono de {data.monto} registrado. Nuevo saldo: {cliente.saldo_cta_corriente}"
    if data.registrar_en_caja:
        desc = f"Abono cuenta corriente - {cliente.nombre}"
        if data.notas:
            desc += f" - {data.notas}"
        caja_service.registrar_ingreso(
            db,
            monto=data.monto,
            descripcion=desc,
            usuario_id=user.id,
            referencia_tipo="abono_cliente",
            referencia_id=cliente.id,
            medio_pago=medio,
        )
        mensaje += " (ingreso registrado en caja central)"
    else:
        db.commit()
    db.refresh(cliente)
    return RespuestaData(data=_cli_to_dict(cliente), message=mensaje)
