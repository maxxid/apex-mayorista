"""Router de Repartos y consolidado de carga."""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session, object_session

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.pedido import Pedido
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import consolidado_service, entrega_service, recorrido_service, reparto_service

router = APIRouter(prefix="/api/repartos", tags=["Repartos"])

ROLES_LECTURA = ("admin", "encargado", "repartidor")
ROLES_GESTION = ("admin", "encargado")


def _es_repartidor(user: Usuario) -> bool:
    return (user.rol or "").lower() == "repartidor"


def _fecha(valor: Optional[str]) -> datetime:
    if not valor:
        ahora = datetime.now(timezone.utc)
        return ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    try:
        return datetime.strptime(valor, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Fecha inválida: '{valor}'. Usar YYYY-MM-DD")


def _rp_to_dict(rp: RepartoPedido, origen_recorrido: Optional[str] = None) -> dict:
    pedido = rp.pedido
    descuentos = entrega_service.descuentos_unitarios(pedido) if pedido else {}
    cliente = pedido.cliente if pedido else None
    return {
        "reparto_pedido_id": rp.id,
        "pedido_id": rp.pedido_id,
        "numero": pedido.numero if pedido else None,
        "orden": rp.orden,
        "estado_entrega": rp.estado_entrega,
        "entregado_en": rp.entregado_en.isoformat() if rp.entregado_en else None,
        # APRENDIDO | UBICADO | SIN_DATO (ver recorrido_service)
        "origen_recorrido": origen_recorrido,
        "estado_pedido": pedido.estado if pedido else None,
        "cliente_id": cliente.id if cliente else None,
        "cliente_nombre": cliente.nombre if cliente else None,
        "direccion": cliente.direccion if cliente else None,
        "telefono": cliente.telefono if cliente else None,
        "lat": cliente.lat if cliente else None,
        "lng": cliente.lng if cliente else None,
        "total": pedido.total if pedido else 0,
        "condicion_pago": pedido.condicion_pago if pedido else None,
        "observaciones": rp.observaciones,
        "nota_pedido": pedido.observaciones if pedido else None,
        "cobrado": rp.cobrado or 0,
        "medio_cobro": rp.medio_cobro,
        "items": [{
            "id": i.id,
            "producto_id": i.producto_id,
            "producto_nombre": i.producto.nombre if i.producto else None,
            "unidad_pedido": i.unidad_pedido or "unidad",
            "cantidad": i.cantidad,
            "cantidad_entregada": i.cantidad_entregada or 0,
            "precio_unitario": i.precio_unitario,
            # Lo que se cobra por unidad, con promos y descuentos aplicados.
            "precio_neto": round(float(i.precio_unitario or 0) - descuentos.get(i.id, 0), 6),
            "es_bonificacion": bool(i.es_bonificacion),
        } for i in (pedido.items if pedido else [])],
    }


def _reparto_to_dict(r: Reparto, incluir_pedidos: bool = True) -> dict:
    sugerido = recorrido_service.sugerir(object_session(r), r) if incluir_pedidos else None
    origen = sugerido["origen"] if sugerido else {}
    return {
        "id": r.id,
        "fecha": r.fecha.isoformat() if r.fecha else None,
        "sucursal_id": r.sucursal_id,
        "zona_id": r.zona_id,
        "zona_nombre": r.zona.nombre if r.zona else None,
        "repartidor_id": r.repartidor_id,
        "repartidor_nombre": r.repartidor.nombre if r.repartidor else None,
        "estado": r.estado,
        "vehiculo": r.vehiculo,
        "notas": r.notas,
        "paradas": len(r.pedidos),
        # De cuántos repartos se aprendió el recorrido (None: el reparto no tiene zona).
        "recorridos_aprendidos": sugerido["recorridos"] if sugerido else None,
        "pedidos": [
            _rp_to_dict(rp, origen.get(rp.pedido.cliente_id) if rp.pedido else None) for rp in sorted(r.pedidos, key=lambda x: (x.orden or 0, x.id))
        ] if incluir_pedidos else [],
    }


class RepartoCreate(BaseModel):
    fecha: Optional[str] = None
    zona_id: Optional[int] = None
    repartidor_id: Optional[int] = None
    vehiculo: Optional[str] = None
    notas: Optional[str] = None
    pedido_ids: List[int] = []
    armar_por_zona: bool = False


class AgregarPedidos(BaseModel):
    pedido_ids: List[int]


class ReordenarRequest(BaseModel):
    orden: Dict[int, int]


class RepartidorRequest(BaseModel):
    repartidor_id: Optional[int] = None


class EstadoRequest(BaseModel):
    estado: str


class ArmarZonaRequest(BaseModel):
    fecha: Optional[str] = None
    zona_id: Optional[int] = None


@router.get("/pendientes", response_model=RespuestaLista)
def pendientes(
    fecha: Optional[str] = Query(None),
    zona_id: int = Query(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    """Pedidos confirmados de la zona/día que todavía no están en un reparto."""
    pedidos = reparto_service.pedidos_pendientes_para_zona(db, _fecha(fecha), zona_id)
    data = [{
        "id": p.id,
        "numero": p.numero,
        "cliente_id": p.cliente_id,
        "cliente_nombre": p.cliente.nombre if p.cliente else None,
        "direccion": p.cliente.direccion if p.cliente else None,
        "total": p.total,
        "estado": p.estado,
    } for p in pedidos]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} pedido(s) pendientes")


@router.get("/repartidores", response_model=RespuestaLista)
def repartidores(
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    """Repartidores activos para asignar (solo id y nombre: /api/usuarios es de admin)."""
    data = [{"id": u.id, "nombre": u.nombre} for u in reparto_service.repartidores_activos(db)]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} repartidor(es)")


@router.post("", response_model=RespuestaData)
def crear(
    data: RepartoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    zona = db.query(Zona).filter(Zona.id == data.zona_id).first() if data.zona_id else None
    repartidor = db.query(Usuario).filter(Usuario.id == data.repartidor_id).first() if data.repartidor_id else None
    if data.armar_por_zona:
        if not zona:
            raise HTTPException(status_code=400, detail="Se requiere zona para armar automático")
        reparto = reparto_service.armar_por_zona_y_dia(
            db, _fecha(data.fecha), zona, repartidor=repartidor, vehiculo=data.vehiculo,
        )
    else:
        reparto = reparto_service.crear(
            db, _fecha(data.fecha), zona=zona, repartidor=repartidor,
            vehiculo=data.vehiculo, notas=data.notas,
        )
    if data.pedido_ids:
        pedidos = [db.query(Pedido).filter(Pedido.id == pid).first() for pid in data.pedido_ids]
        try:
            reparto_service.agregar_pedidos(db, reparto, [p for p in pedidos if p])
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
    db.refresh(reparto)
    return RespuestaData(data=_reparto_to_dict(reparto), message="Reparto creado")


@router.get("", response_model=RespuestaLista)
def listar(
    fecha: Optional[str] = Query(None),
    zona_id: Optional[int] = Query(None),
    repartidor_id: Optional[int] = Query(None),
    estado: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    query = db.query(Reparto).filter(
        or_(Reparto.origen.is_(None), Reparto.origen != "AUTOVENTA")
    )
    if fecha:
        desde = _fecha(fecha)
        query = query.filter(Reparto.fecha >= desde, Reparto.fecha < desde + timedelta(days=1))
    if zona_id is not None:
        query = query.filter(Reparto.zona_id == zona_id)
    if _es_repartidor(user):
        query = query.filter(Reparto.repartidor_id == user.id)
    elif repartidor_id is not None:
        query = query.filter(Reparto.repartidor_id == repartidor_id)
    if estado:
        query = query.filter(Reparto.estado == estado.upper())
    repartos = query.order_by(Reparto.fecha.desc(), Reparto.id.desc()).all()
    data = [_reparto_to_dict(r, incluir_pedidos=False) for r in repartos]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} reparto(s)")


@router.get("/{reparto_id}", response_model=RespuestaData)
def obtener(
    reparto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    if _es_repartidor(user) and reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés ver tus repartos")
    return RespuestaData(data=_reparto_to_dict(reparto))


@router.post("/{reparto_id}/pedidos", response_model=RespuestaData)
def agregar_pedidos(
    reparto_id: int,
    data: AgregarPedidos,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    pedidos = []
    for pedido_id in data.pedido_ids:
        pedido = db.query(Pedido).filter(Pedido.id == pedido_id).first()
        if not pedido:
            raise HTTPException(status_code=404, detail=f"Pedido {pedido_id} no encontrado")
        pedidos.append(pedido)
    try:
        reparto_service.agregar_pedidos(db, reparto, pedidos)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.refresh(reparto)
    return RespuestaData(data=_reparto_to_dict(reparto), message="Pedidos agregados")


@router.delete("/{reparto_id}/pedidos/{pedido_id}", response_model=RespuestaData)
def quitar_pedido(
    reparto_id: int,
    pedido_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    try:
        quitado = reparto_service.quitar_pedido(db, reparto, pedido_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.refresh(reparto)
    return RespuestaData(
        data=_reparto_to_dict(reparto),
        message="Pedido quitado" if quitado else "El pedido no estaba en el reparto",
    )


@router.put("/{reparto_id}/repartidor", response_model=RespuestaData)
def asignar_repartidor(
    reparto_id: int,
    data: RepartidorRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    try:
        reparto = reparto_service.asignar_repartidor(db, reparto, data.repartidor_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(data=_reparto_to_dict(reparto), message="Repartidor actualizado")


@router.put("/{reparto_id}/orden", response_model=RespuestaData)
def reordenar(
    reparto_id: int,
    data: ReordenarRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    try:
        reparto_service.reordenar(db, reparto, data.orden)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    db.refresh(reparto)
    return RespuestaData(data=_reparto_to_dict(reparto), message="Orden actualizado")


@router.post("/{reparto_id}/ordenar-recorrido", response_model=RespuestaData)
def ordenar_recorrido(
    reparto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    """Acomoda las paradas según el recorrido aprendido de la zona."""
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    if reparto.estado in ("EN_RUTA", "CERRADO"):
        raise HTTPException(status_code=400, detail="El reparto ya salió: no se cambia el orden")
    sugerido = recorrido_service.ordenar(db, reparto)
    if not sugerido:
        raise HTTPException(status_code=400, detail="El reparto no tiene zona")
    if not sugerido["recorridos"]:
        raise HTTPException(
            status_code=400,
            detail="Todavía no hay un recorrido aprendido en esta zona. Se aprende con el primer reparto.",
        )
    return RespuestaData(data=_reparto_to_dict(reparto), message="Recorrido ordenado")


@router.post("/{reparto_id}/armar-por-zona", response_model=RespuestaData)
def armar_por_zona(
    reparto_id: int,
    data: ArmarZonaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    zona_id = data.zona_id or reparto.zona_id
    if not zona_id:
        raise HTTPException(status_code=400, detail="El reparto no tiene zona")
    zona = db.query(Zona).filter(Zona.id == zona_id).first()
    if not zona:
        raise HTTPException(status_code=404, detail="Zona no encontrada")
    fecha = _fecha(data.fecha) if data.fecha else reparto.fecha
    agregados = 0
    acomodar = recorrido_service.sigue_lo_sugerido(db, reparto)
    for pedido in reparto_service.pedidos_pendientes_para_zona(db, fecha, zona.id):
        try:
            reparto_service.agregar_pedido(db, reparto, pedido)
            agregados += 1
        except ValueError:
            continue
    db.refresh(reparto)
    if acomodar:
        recorrido_service.ordenar(db, reparto)
    return RespuestaData(
        data=_reparto_to_dict(reparto),
        message=f"{agregados} pedido(s) agregados a la hoja de ruta",
    )


@router.post("/{reparto_id}/estado", response_model=RespuestaData)
def cambiar_estado(
    reparto_id: int,
    data: EstadoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_GESTION)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")

    warnings = []
    if data.estado.upper() == "EN_PREPARACION":
        for fila in consolidado_service.faltantes(db, reparto.id):
            warnings.append(
                f"Falta stock de {fila['producto_nombre']}: se cargan "
                f"{fila['cantidad_unidades']} y hay {fila['stock_actual']} "
                f"(faltan {fila['faltante']})."
            )
    try:
        reparto = reparto_service.cambiar_estado(db, reparto, data.estado.upper())
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RespuestaData(
        data={"reparto": _reparto_to_dict(reparto), "warnings": warnings},
        message=f"Reparto en {reparto.estado}",
    )


@router.get("/{reparto_id}/consolidado", response_model=RespuestaLista)
def consolidado(
    reparto_id: int,
    agrupar_por: str = Query("producto"),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LECTURA)),
):
    reparto = db.query(Reparto).filter(Reparto.id == reparto_id).first()
    if not reparto:
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    if _es_repartidor(user) and reparto.repartidor_id != user.id:
        raise HTTPException(status_code=403, detail="Solo podés ver tus repartos")
    if agrupar_por not in ("producto", "producto_lote", "rubro"):
        raise HTTPException(status_code=400, detail="Agrupamiento inválido")
    filas = consolidado_service.calcular(db, reparto_id, agrupar_por)
    return RespuestaLista(
        data=filas, total=len(filas),
        message=f"Consolidado por {agrupar_por}: {len(filas)} fila(s)",
    )
