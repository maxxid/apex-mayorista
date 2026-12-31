"""Router de Despacho: del pedido tomado a la entrega, en una sola pantalla.

Acá cualquiera de los que trabajan ve y mueve los pedidos de todos. En las
demás pantallas el preventista sigue viendo solo los suyos.
"""

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload, selectinload

from app.auth.dependencies import require_role
from app.database import get_db
from app.models.cliente import Cliente
from app.models.pedido import Pedido, PedidoItem
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Usuario
from app.models.zona import Zona
from app.routers.pedidos import _pedido_to_dict
from app.schemas.common import RespuestaData, RespuestaLista
from app.services import (
    auditoria_service, caja_reparto_service, consolidado_service, despacho_service,
    documentos_pdf, entrega_service, pedido_service, recorrido_service, reparto_service,
)

router = APIRouter(prefix="/api/despacho", tags=["Despacho"])

ROLES = ("admin", "encargado", "preventista", "repartidor")
ROLES_LIBERAN = ("admin", "encargado")
# Un borrador tocado hace menos que esto lo está cargando alguien.
MINUTOS_CARGANDO = 10
DIAS_CAIDOS = 7


class IdsRequest(BaseModel):
    pedido_ids: List[int] = Field(..., min_length=1, max_length=500)


class ConfirmarRequest(IdsRequest):
    solo_con_stock: bool = False


class HojaRutaRequest(IdsRequest):
    repartidor_id: Optional[int] = None


class DescartarRequest(BaseModel):
    motivo: Optional[str] = None


class RecorridoRequest(IdsRequest):
    inicio_lat: Optional[float] = None
    inicio_lng: Optional[float] = None


def _inicio_recorrido(data) -> Optional[Tuple[float, float]]:
    lat = getattr(data, "inicio_lat", None)
    lng = getattr(data, "inicio_lng", None)
    if lat is None and lng is None:
        return None
    if lat is None or lng is None:
        raise HTTPException(status_code=400, detail="Indicá latitud y longitud del punto de partida")
    lat, lng = float(lat), float(lng)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180):
        raise HTTPException(status_code=400, detail="Coordenadas del punto de partida inválidas")
    return lat, lng


def _dia_ar(fecha: Optional[datetime]) -> Optional[str]:
    return (fecha - timedelta(hours=3)).date().isoformat() if fecha else None


def _tarjeta(p: Pedido, parada: Optional[RepartoPedido], user: Usuario, ahora: datetime) -> dict:
    data = _pedido_to_dict(p)
    descuentos = entrega_service.descuentos_unitarios(p)
    precios = {i.id: round(float(i.precio_unitario or 0) - descuentos.get(i.id, 0), 6) for i in p.items}
    for item in data["items"]:
        item["precio_neto"] = precios[item["id"]]
        item["pendiente"] = max(0.0, float(item["cantidad"] or 0) - float(item["cantidad_entregada"] or 0))
    reparto = parada.reparto if parada else None
    data.update({
        # Si ya se entregó una parte, cuenta solo lo que falta.
        "por_entregar": entrega_service.total_por_entregar(p),
        "a_cobrar": entrega_service.por_cobrar(p),
        "cliente_lat": p.cliente.lat if p.cliente else None,
        "cliente_lng": p.cliente.lng if p.cliente else None,
        "dia_pedido": _dia_ar(p.fecha_pedido),
        # La fecha prometida se guarda sin hora: no se corre de huso.
        "dia_entrega": p.fecha_entrega.date().isoformat() if p.fecha_entrega else None,
        "cargandose": bool(
            p.estado == "BORRADOR" and p.updated_at
            and ahora - p.updated_at < timedelta(minutes=MINUTOS_CARGANDO)
        ),
        "reparto": {
            "id": reparto.id,
            "reparto_pedido_id": parada.id,
            "estado": reparto.estado,
            "repartidor_nombre": reparto.repartidor.nombre if reparto.repartidor else None,
            "mio": reparto.repartidor_id == user.id,
        } if reparto else None,
    })
    return data


def _mi_reparto(db: Session, reparto: Reparto) -> dict:
    hechas = [rp for rp in reparto.pedidos if rp.estado_entrega != "PENDIENTE"]
    return {
        "id": reparto.id,
        "faltan": len(reparto.pedidos) - len(hechas),
        "caja": caja_reparto_service.resumen(db, reparto),
        "hechas": [{
            "pedido_id": rp.pedido_id,
            "numero": rp.pedido.numero if rp.pedido else None,
            "cliente_nombre": rp.pedido.cliente.nombre if rp.pedido and rp.pedido.cliente else None,
            "estado_entrega": rp.estado_entrega,
            "cobrado": rp.cobrado or 0,
        } for rp in hechas],
    }


def _preview_hoja_ruta(
    db: Session, pedidos: List[Pedido], zona_id: Optional[int] = None,
    excluir_reparto_id: Optional[int] = None, inferir_zona: bool = True,
    inicio: Optional[Tuple[float, float]] = None,
) -> dict:
    """Paradas ordenadas con el mejor recorrido, agrupadas por cliente."""
    if inferir_zona and zona_id is None:
        zonas = {p.cliente.zona_id if p.cliente else None for p in pedidos}
        zona_id = next(iter(zonas)) if len(zonas) == 1 else None
    plan = recorrido_service.planificar(
        db, [p.cliente_id for p in pedidos if p.cliente_id is not None], zona_id=zona_id,
        excluir_reparto_id=excluir_reparto_id, inicio=inicio,
    )
    grupos: dict = {}
    for pedido in pedidos:
        if pedido.cliente_id is not None:
            grupos.setdefault(pedido.cliente_id, []).append(pedido)
    ubicados = set(plan["ubicados"])
    paradas = []
    for i, cliente_id in enumerate(plan["clientes"], start=1):
        grupo = grupos.get(cliente_id, [])
        cliente = grupo[0].cliente if grupo else None
        paradas.append({
            "orden": i,
            "cliente_id": cliente_id,
            "cliente_nombre": cliente.nombre if cliente else "Sin cliente",
            "direccion": cliente.direccion if cliente else None,
            "telefono": cliente.telefono if cliente else None,
            "pedidos_count": len(grupo),
            "pedidos": [{"id": p.id, "numero": p.numero} for p in grupo],
            "total": round(sum(float(p.total or 0) for p in grupo), 2),
            "con_ubicacion": cliente_id in ubicados,
            "origen_recorrido": plan["origen"].get(cliente_id),
        })
    return {
        "zona_id": zona_id,
        "paradas": paradas,
        "paradas_count": len(paradas),
        "pedidos_count": sum(len(g) for g in grupos.values()),
        "metodo": plan["metodo"],
        "recorridos": plan["recorridos"],
        "distancia_km": plan["distancia_km"],
        "con_ubicacion": plan["con_ubicacion"],
        "sin_ubicacion": plan["sin_ubicacion"],
        "con_deposito": plan["con_deposito"],
    }


@router.get("", response_model=RespuestaData)
def tablero(db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Todos los pedidos abiertos, con su detalle, y lo que lleva quien consulta."""
    pedidos = (
        db.query(Pedido)
        .options(
            joinedload(Pedido.cliente).joinedload(Cliente.zona),
            joinedload(Pedido.preventista),
            selectinload(Pedido.items).joinedload(PedidoItem.producto),
        )
        .filter(Pedido.estado.in_(pedido_service.ESTADOS_ABIERTOS))
        .order_by(Pedido.fecha_pedido, Pedido.id)
        .all()
    )
    paradas = {
        rp.pedido_id: rp
        for rp in db.query(RepartoPedido)
        .join(Reparto, Reparto.id == RepartoPedido.reparto_id)
        .options(joinedload(RepartoPedido.reparto).joinedload(Reparto.repartidor))
        .filter(
            Reparto.estado.in_(reparto_service.ESTADOS_ACTIVOS),
            RepartoPedido.estado_entrega == "PENDIENTE",
        )
    }
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    return RespuestaData(data={
        "hoy": _dia_ar(ahora),
        "zonas": [
            {"id": z.id, "nombre": z.nombre}
            for z in db.query(Zona).filter(Zona.activo == True).order_by(Zona.nombre).all()
        ],
        # Un borrador sin productos todavía no es un pedido.
        "pedidos": [_tarjeta(p, paradas.get(p.id), user, ahora) for p in pedidos
                    if p.items or p.estado != "BORRADOR"],
        "mis_repartos": [_mi_reparto(db, r) for r in despacho_service.repartos_en_la_calle(db, user.id)],
    })


@router.get("/caidos", response_model=RespuestaLista)
def caidos(db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Rechazados y anulados de los últimos días: no generan venta, así que solo se ven acá."""
    desde = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=DIAS_CAIDOS)
    pedidos = (
        db.query(Pedido).options(joinedload(Pedido.cliente))
        .filter(Pedido.estado.in_(("RECHAZADO", "ANULADO")), Pedido.updated_at >= desde)
        .order_by(Pedido.updated_at.desc()).limit(100).all()
    )
    return RespuestaLista(data=[{
        "id": p.id, "numero": p.numero, "estado": p.estado, "total": p.total,
        "cliente_nombre": p.cliente.nombre if p.cliente else None,
        "dia": _dia_ar(p.updated_at), "observaciones": p.observaciones,
    } for p in pedidos], total=len(pedidos))


def _pedidos(db: Session, ids: List[int]) -> List[Pedido]:
    por_id = {
        p.id: p for p in db.query(Pedido)
        .options(
            joinedload(Pedido.cliente).joinedload(Cliente.zona),
            joinedload(Pedido.preventista),
            selectinload(Pedido.items).joinedload(PedidoItem.producto),
        )
        .filter(Pedido.id.in_(ids)).populate_existing().all()
    }
    pedidos = [por_id[i] for i in dict.fromkeys(ids) if i in por_id]
    if not pedidos:
        raise HTTPException(status_code=404, detail="Esos pedidos ya no existen")
    return pedidos


def _auditar(db: Session, user: Usuario, pedido_id: int, numero: str, desde: str, hasta: str, motivo=None) -> None:
    auditoria_service.registrar(db, user.id, "pedido_estado_pipeline", None, numero, {
        "pedido_id": pedido_id, "desde": desde, "hasta": hasta, "motivo": motivo, "lote": "despacho",
    })


@router.post("/confirmar", response_model=RespuestaData)
def confirmar(data: ConfirmarRequest, db: Session = Depends(get_db),
              user: Usuario = Depends(require_role(*ROLES))):
    accion = "confirmar_con_stock" if data.solo_con_stock else "confirmar_todos"
    resumen = pedido_service.aplicar_lote_pipeline(db, _pedidos(db, data.pedido_ids), accion)
    cambios = resumen["cambios"]
    for c in cambios:
        _auditar(db, user, c["pedido_id"], c["numero"], c["desde"], c["hasta"])
    return RespuestaData(data={
        "hechos": len(cambios),
        "omitidos": resumen["omitidos"],
        "avisos": [f"{w['numero']}: {texto}" for w in resumen["con_warnings"] for texto in w["warnings"]],
    }, message=f"{len(cambios)} pedido(s) confirmados")


def _mover(db: Session, user: Usuario, ids: List[int], desde: str, hasta: str) -> dict:
    hechos, omitidos = 0, []
    for pedido in _pedidos(db, ids):
        numero, pedido_id = pedido.numero, pedido.id
        try:
            if pedido.estado != desde:
                raise ValueError("Ya no está en esa solapa")
            pedido_service.mover_en_pipeline(db, pedido, hasta)
        except ValueError as e:
            db.rollback()
            omitidos.append({"pedido_id": pedido_id, "numero": numero, "motivo": str(e)})
            continue
        hechos += 1
        _auditar(db, user, pedido_id, numero, desde, hasta)
    return {"hechos": hechos, "omitidos": omitidos, "avisos": []}


@router.post("/armar", response_model=RespuestaData)
def armar(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    r = _mover(db, user, data.pedido_ids, "CONFIRMADO", "PREPARADO")
    return RespuestaData(data=r, message=f"{r['hechos']} pedido(s) armados")


@router.post("/desarmar", response_model=RespuestaData)
def desarmar(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    r = _mover(db, user, data.pedido_ids, "PREPARADO", "CONFIRMADO")
    return RespuestaData(data=r, message=f"{r['hechos']} pedido(s) vuelven a Para armar")


@router.post("/{pedido_id}/descartar", response_model=RespuestaData)
def descartar(pedido_id: int, data: DescartarRequest, db: Session = Depends(get_db),
              user: Usuario = Depends(require_role(*ROLES))):
    pedido = _pedidos(db, [pedido_id])[0]
    desde, numero = pedido.estado, pedido.numero
    if desde == "ANULADO":
        return RespuestaData(data={"hechos": 0}, message="Ya estaba descartado")
    try:
        pedido_service.anular(db, pedido, data.motivo or "Descartado desde Despacho")
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    _auditar(db, user, pedido_id, numero, desde, "ANULADO", data.motivo)
    return RespuestaData(data={"hechos": 1}, message=f"Pedido {numero} descartado")


@router.post("/llevar", response_model=RespuestaData)
def llevar(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """El que toca queda a cargo de esos pedidos y de lo que cobre."""
    antes = {p.id: p.estado for p in _pedidos(db, data.pedido_ids)}
    reparto, tomados, omitidos = despacho_service.llevar(db, user, data.pedido_ids)
    if reparto is None:
        motivos = "; ".join(f"{o['numero']}: {o['motivo']}" for o in omitidos)
        raise HTTPException(status_code=400, detail=f"No se pudo tomar ninguno. {motivos}")
    avisos = [
        f"Falta stock de {f['producto_nombre']}: llevás {f['cantidad_unidades']:g} y "
        f"hay {max(0, f['stock_actual'] - f['en_otros_repartos']):g}."
        for f in consolidado_service.faltantes(db, reparto.id)
    ]
    reparto_id = reparto.id
    for pedido_id, numero in [(p.id, p.numero) for p in tomados]:
        _auditar(db, user, pedido_id, numero, antes[pedido_id], "EN_RUTA", f"Reparto #{reparto_id}")
    return RespuestaData(
        data={"reparto_id": reparto_id, "hechos": len(tomados), "omitidos": omitidos, "avisos": avisos},
        message=f"{len(tomados)} pedido(s) a tu nombre",
    )


@router.post("/hoja-ruta/preview", response_model=RespuestaData)
def hoja_ruta_preview(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Vista previa de la mejor hoja de ruta para los pedidos elegidos."""
    pedidos = _pedidos(db, data.pedido_ids)
    resumen = _preview_hoja_ruta(db, pedidos)
    resumen["repartidores"] = (
        [{"id": u.id, "nombre": u.nombre} for u in reparto_service.repartidores_activos(db)]
        if (user.rol or "").lower() in ROLES_LIBERAN else []
    )
    return RespuestaData(data=resumen)


@router.post("/hoja-ruta", response_model=RespuestaData)
def hoja_ruta(
    data: HojaRutaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role(*ROLES_LIBERAN)),
):
    """Crea una hoja de ruta planificada, ordenada por el mejor recorrido."""
    try:
        reparto, tomados, omitidos, plan = despacho_service.armar_hoja_ruta(
            db, user, data.pedido_ids, data.repartidor_id,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    paradas = len({p.cliente_id for p in tomados if p.cliente_id is not None})
    return RespuestaData(
        data={
            "reparto_id": reparto.id,
            "hechos": len(tomados),
            "paradas": paradas,
            "omitidos": omitidos,
            "metodo": plan["metodo"],
            "distancia_km": plan["distancia_km"],
            "con_ubicacion": plan["con_ubicacion"],
            "sin_ubicacion": plan["sin_ubicacion"],
        },
        message=f"Hoja de ruta #{reparto.id} armada con {paradas} parada(s)",
    )


@router.post("/reparto/{reparto_id}/salir", response_model=RespuestaData)
def salir_reparto(
    reparto_id: int, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES)),
):
    """Pone en la calle un reparto planificado desde Despacho, sin abrir Repartos."""
    reparto = db.get(Reparto, reparto_id)
    if reparto is None or reparto.origen == "AUTOVENTA":
        raise HTTPException(status_code=404, detail="Reparto no encontrado")
    antes = {rp.pedido_id: rp.pedido.estado for rp in reparto.pedidos if rp.pedido}
    try:
        reparto = despacho_service.salir_reparto(
            db, user, reparto_id, de_cualquiera=(user.rol or "").lower() in ROLES_LIBERAN,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    for rp in reparto.pedidos:
        if rp.pedido and antes.get(rp.pedido_id) != rp.pedido.estado:
            _auditar(db, user, rp.pedido_id, rp.pedido.numero, antes.get(rp.pedido_id), rp.pedido.estado, f"Reparto #{reparto.id}")
    return RespuestaData(
        data={"reparto_id": reparto.id, "estado": reparto.estado, "hechos": len(reparto.pedidos)},
        message="Reparto en la calle",
    )


@router.post("/recorrido/preview", response_model=RespuestaData)
def recorrido_preview(data: RecorridoRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Vista previa del mejor orden para las paradas pendientes de mis repartos."""
    inicio = _inicio_recorrido(data)
    try:
        repartos = despacho_service.repartos_de_pedidos_para_recorrido(db, user, data.pedido_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    bloques = []
    for reparto in repartos:
        pendientes = sorted(
            [rp for rp in reparto.pedidos if (rp.estado_entrega or "PENDIENTE") == "PENDIENTE" and rp.pedido],
            key=lambda rp: (rp.orden or 0, rp.id),
        )
        preview = _preview_hoja_ruta(
            db, [rp.pedido for rp in pendientes], zona_id=reparto.zona_id,
            excluir_reparto_id=reparto.id, inferir_zona=False, inicio=inicio,
        )
        bloques.append({"reparto_id": reparto.id, "estado": reparto.estado, **preview})
    return RespuestaData(data={
        "repartos": bloques,
        "paradas_count": sum(b["paradas_count"] for b in bloques),
        "pedidos_count": sum(b["pedidos_count"] for b in bloques),
        "deposito_configurado": recorrido_service.deposito(db) is not None,
    })


@router.post("/recorrido/aplicar", response_model=RespuestaData)
def recorrido_aplicar(data: RecorridoRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Aplica el mejor orden a las paradas pendientes de mis repartos."""
    inicio = _inicio_recorrido(data)
    try:
        repartos = despacho_service.repartos_de_pedidos_para_recorrido(db, user, data.pedido_ids)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    cambio = False
    for reparto in repartos:
        _, movio = recorrido_service.mejorar_pendientes(db, reparto, inicio=inicio)
        cambio = cambio or movio
    return RespuestaData(
        data={"repartos": len(repartos), "cambiado": cambio},
        message="Recorrido ordenado" if cambio else "Las paradas ya estaban en el mejor orden",
    )


@router.post("/soltar", response_model=RespuestaData)
def soltar(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    antes = {p.id: p.estado for p in _pedidos(db, data.pedido_ids)}
    try:
        sueltos = despacho_service.soltar(
            db, user, data.pedido_ids, de_cualquiera=(user.rol or "").lower() in ROLES_LIBERAN
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    for pedido_id, numero, estado in [(p.id, p.numero, p.estado) for p in sueltos]:
        _auditar(db, user, pedido_id, numero, antes.get(pedido_id, "EN_RUTA"), estado, "Soltado")
    return RespuestaData(data={"hechos": len(sueltos)}, message=f"{len(sueltos)} pedido(s) sin tomar")


@router.post("/mercaderia", response_model=RespuestaLista)
def mercaderia(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Total por producto para juntar del depósito. No cambia ningún estado."""
    total = {}
    for pedido in _pedidos(db, data.pedido_ids):
        for item in pedido.items:
            if item.producto is None:
                continue
            dato = total.setdefault(item.producto_id, [item.producto, 0.0, set()])
            dato[1] += consolidado_service._a_base(item, item.producto)
            dato[2].add(pedido.id)
    filas = [consolidado_service._fila_producto(prod, unidades, len(ids))
             for prod, unidades, ids in total.values() if unidades > 0]
    filas.sort(key=lambda f: (f["rubro"].lower(), (f["producto_nombre"] or "").lower()))
    return RespuestaLista(data=filas, total=len(filas))


@router.post("/remitos")
def remitos(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """PDF de los remitos. A diferencia de Pipeline, imprimir no mueve los pedidos."""
    pedidos = [p for p in _pedidos(db, data.pedido_ids)
               if p.estado in ("CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO")]
    if not pedidos:
        raise HTTPException(status_code=400, detail="No hay pedidos confirmados para imprimir")
    try:
        pdf = documentos_pdf.pedidos_confirmados_pdf(pedidos)
    except documentos_pdf.ReportlabNoDisponible as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    pedido_service.marcar_remitos_impresos(db, pedidos, True)
    return Response(content=pdf, media_type="application/pdf",
                    headers={"Content-Disposition": 'attachment; filename="remitos.pdf"'})


@router.post("/remitos/impresos", response_model=RespuestaData)
def remitos_impresos(data: IdsRequest, db: Session = Depends(get_db), user: Usuario = Depends(require_role(*ROLES))):
    """Marca los remitos enviados a la impresora Bluetooth (el PDF ya marca al generarse)."""
    pedidos = _pedidos(db, data.pedido_ids)
    cambiados = pedido_service.marcar_remitos_impresos(db, pedidos, True)
    for pedido in cambiados:
        auditoria_service.registrar(db, user.id, "pedido_remito_impreso", None, pedido.numero, {
            "pedido_id": pedido.id,
            "impreso": True,
            "lote": True,
            "medio": "bluetooth",
        })
    return RespuestaData(
        data={"actualizados": len(cambiados)},
        message="Remitos marcados como impresos",
    )
