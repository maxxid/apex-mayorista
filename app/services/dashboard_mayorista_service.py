"""Resumen del dashboard mayorista: venta, preventa, reparto, cobranza y stock.

Reglas que valen para todo el módulo:

- El "día" de negocio es argentino (UTC-3); la base guarda UTC.
- Las cantidades se expresan en unidades base: un ítem vendido por bulto guarda
  `cantidad` en bultos y `precio_costo` por unidad, así que siempre se multiplica
  por `unidades_por_bulto`.
- El período se compara contra el anterior con el mismo tiempo transcurrido
  (hoy a las 11 contra ayer hasta las 11), no contra el período completo.
- El preventista y el repartidor ven solo lo propio; costos y márgenes son solo
  para admin y encargado.
"""

import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto
from app.models.usuario import Usuario
from app.models.venta import Venta, VentaItem
from app.models.visita_cliente import VisitaCliente
from app.models.zona import Zona
from app.services import pedido_service, stock_service, venta_service

TZ_AR = timezone(timedelta(hours=-3))
PERIODOS = ("hoy", "7dias", "30dias", "mes")
DIAS_ES = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
DIAS_COLGADO = 7
DIAS_DORMIDO = 30
DIAS_RITMO = 30
DIAS_COBERTURA = 7

ROLES_MARGEN = ("admin", "encargado")
ROLES_CUENTAS = ("admin", "encargado", "administrativo", "cajero")
ROLES_PROPIO = ("preventista", "repartidor")
ESTADOS_SIN_TOMAR = ("BORRADOR", "ANULADO")
ESTADOS_ENTREGA_FINALES = ("ENTREGADO", "PARCIAL", "RECHAZADO", "REPROGRAMADO")

MOTIVOS = {
    "sin_plata": "Sin plata",
    "sin_stock": "Le faltaba un producto nuestro",
    "sin_espacio": "Sin espacio / tiene stock",
    "precio_alto": "Precio alto",
    "cerrado": "Cerrado",
    "ausente": "Ausente",
    "otro": "Otro motivo",
}


def _r(valor) -> float:
    return round(float(valor or 0), 2)


def _var_pct(actual, anterior) -> Optional[float]:
    if not anterior:
        return None
    return round((actual - anterior) / anterior * 100, 1)


def _local(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(TZ_AR)


def _inicio_dia(dt: datetime) -> datetime:
    return _local(dt).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


def ventana(periodo: str, ahora: datetime):
    """(desde, hasta, desde_anterior, hasta_anterior) en UTC."""
    hoy = _inicio_dia(ahora)
    if periodo == "mes":
        inicio = _local(ahora).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        anterior = (inicio - timedelta(days=1)).replace(day=1)
        desde = inicio.astimezone(timezone.utc)
        desde_ant = anterior.astimezone(timezone.utc)
        return desde, ahora, desde_ant, min(desde_ant + (ahora - desde), desde)
    dias = {"hoy": 1, "7dias": 7, "30dias": 30}[periodo]
    desde = hoy - timedelta(days=dias - 1)
    corrimiento = timedelta(days=dias)
    return desde, ahora, desde - corrimiento, ahora - corrimiento


def _ventas(db: Session, desde, hasta, propio: Optional[Usuario]):
    query = db.query(Venta).filter(
        Venta.estado == "confirmada", Venta.fecha >= desde, Venta.fecha <= hasta
    )
    return _filtrar_ventas(query, propio)


def _filtrar_ventas(query, propio: Optional[Usuario]):
    """Las ventas del preventista son las que hizo o las que salieron de sus pedidos.

    Una entrega parcial genera varias ventas y `Pedido.venta_id` guarda solo la
    última; las anteriores se reconocen por la nota "Pedido P-xxxx".
    """
    if propio is None:
        return query
    if (propio.rol or "").lower() == "repartidor":
        return query.filter(Venta.usuario_id == propio.id)
    return query.filter(or_(
        Venta.usuario_id == propio.id,
        Venta.id.in_(select(Pedido.venta_id).where(
            Pedido.preventista_id == propio.id, Pedido.venta_id.isnot(None))),
        Venta.notas.in_(select("Pedido " + Pedido.numero).where(
            Pedido.preventista_id == propio.id)),
    ))


def _pedidos_tomados(db: Session, desde, hasta, propio: Optional[Usuario]):
    query = db.query(Pedido).filter(
        Pedido.estado.notin_(ESTADOS_SIN_TOMAR),
        Pedido.fecha_pedido >= desde, Pedido.fecha_pedido <= hasta,
    )
    if propio is not None:
        query = query.filter(Pedido.preventista_id == propio.id)
    return query


def _visitas(db: Session, desde, hasta, propio: Optional[Usuario]):
    query = db.query(VisitaCliente).filter(
        VisitaCliente.fecha >= desde, VisitaCliente.fecha <= hasta
    )
    if propio is not None:
        query = query.filter(VisitaCliente.usuario_id == propio.id)
    return query


def _metricas(db: Session, desde, hasta, propio) -> dict:
    ventas = _ventas(db, desde, hasta, propio)
    total, cantidad, compradores = ventas.with_entities(
        func.coalesce(func.sum(Venta.total), 0),
        func.count(Venta.id),
        func.count(func.distinct(Venta.cliente_id)),
    ).one()
    costo, sin_costo = (
        ventas.join(VentaItem, VentaItem.venta_id == Venta.id)
        .with_entities(
            func.coalesce(func.sum(venta_service.costo_vendido()), 0),
            func.coalesce(func.sum(case(
                (func.coalesce(VentaItem.precio_costo, 0) <= 0, VentaItem.subtotal), else_=0)), 0),
        ).one()
    )
    ped_total, ped_cant = _pedidos_tomados(db, desde, hasta, propio).with_entities(
        func.coalesce(func.sum(Pedido.total), 0), func.count(Pedido.id)
    ).one()
    vis_total, vis_compro = _visitas(db, desde, hasta, propio).with_entities(
        func.count(VisitaCliente.id),
        func.coalesce(func.sum(case((VisitaCliente.resultado == "COMPRO", 1), else_=0)), 0),
    ).one()
    total = float(total or 0)
    return {
        "facturado": _r(total),
        "ventas": int(cantidad or 0),
        "compradores": int(compradores or 0),
        "margen": _r(total - float(costo or 0)),
        "margen_pct": round((total - float(costo or 0)) / total * 100, 1) if total else 0.0,
        "sin_costo": _r(sin_costo),
        "pedidos_monto": _r(ped_total),
        "pedidos": int(ped_cant or 0),
        "pedido_promedio": _r(float(ped_total or 0) / ped_cant) if ped_cant else 0.0,
        "visitas": int(vis_total or 0),
        "visitas_compro": int(vis_compro or 0),
        "efectividad": round(vis_compro / vis_total * 100, 1) if vis_total else 0.0,
    }


def _serie(db: Session, desde, hasta, propio) -> dict:
    """Pedidos tomados y facturación por día. Mínimo 7 días, para que haya curva."""
    inicio = min(desde, _inicio_dia(hasta) - timedelta(days=6))
    facturado, tomado = defaultdict(float), defaultdict(float)
    for fecha, total in _ventas(db, inicio, hasta, propio).with_entities(Venta.fecha, Venta.total):
        facturado[_local(fecha).date()] += float(total or 0)
    for fecha, total in _pedidos_tomados(db, inicio, hasta, propio).with_entities(
            Pedido.fecha_pedido, Pedido.total):
        tomado[_local(fecha).date()] += float(total or 0)

    puntos, dia, ultimo = [], _local(inicio).date(), _local(hasta).date()
    while dia <= ultimo:
        puntos.append({
            "fecha": dia.isoformat(),
            "label": f"{DIAS_ES[dia.weekday()]} {dia.day:02d}/{dia.month:02d}",
            "tomado": _r(tomado[dia]),
            "facturado": _r(facturado[dia]),
        })
        dia += timedelta(days=1)
    return {"puntos": puntos}


def _pipeline(db: Session, propio) -> list:
    """Pedidos abiertos por estado, valorizados por lo que falta entregar."""
    pendiente = PedidoItem.cantidad - func.coalesce(PedidoItem.cantidad_entregada, 0)
    query = (
        db.query(
            Pedido.id, Pedido.estado, Pedido.total,
            func.coalesce(func.sum(pendiente * PedidoItem.precio_unitario), 0),
            func.coalesce(func.sum(PedidoItem.cantidad * PedidoItem.precio_unitario), 0),
        )
        .outerjoin(PedidoItem, PedidoItem.pedido_id == Pedido.id)
        .filter(Pedido.estado.in_(pedido_service.ESTADOS_ABIERTOS))
    )
    if propio is not None:
        query = query.filter(Pedido.preventista_id == propio.id)
    acumulado = {e: {"cantidad": 0, "monto": 0.0} for e in pedido_service.ESTADOS_ABIERTOS}
    for _, estado, total, falta, bruto in query.group_by(Pedido.id, Pedido.estado, Pedido.total):
        proporcion = float(falta) / float(bruto) if bruto else 0.0
        acumulado[estado]["cantidad"] += 1
        acumulado[estado]["monto"] += float(total or 0) * proporcion
    etiquetas = dict(pedido_service.ESTADOS_PIPELINE)
    return [
        {"estado": e, "label": etiquetas[e], "cantidad": v["cantidad"], "monto": _r(v["monto"])}
        for e, v in acumulado.items()
    ]


def _rutas(db: Session, ahora, propio) -> list:
    query = (
        db.query(Reparto)
        .options(
            joinedload(Reparto.zona), joinedload(Reparto.repartidor), joinedload(Reparto.pedidos)
        )
        .filter(Reparto.estado != "CERRADO")
    )
    if propio is not None:
        query = query.filter(Reparto.repartidor_id == propio.id)
    repartos = query.order_by(Reparto.fecha, Reparto.id).all()
    cajas = {
        c.reparto_id: c for c in db.query(CajaReparto).filter(
            CajaReparto.reparto_id.in_([r.id for r in repartos]), CajaReparto.estado == "ABIERTA")
    } if repartos else {}
    hoy = _local(ahora).date()
    salida = []
    for r in repartos:
        caja = cajas.get(r.id)
        finales = [p for p in r.pedidos if p.estado_entrega in ESTADOS_ENTREGA_FINALES]
        abierta = _local(caja.created_at).date() if caja and caja.created_at else None
        salida.append({
            "id": r.id,
            "origen": r.origen,
            "estado": r.estado,
            "zona": r.zona.nombre if r.zona else None,
            "responsable": r.repartidor.nombre if r.repartidor else None,
            "paradas": len(r.pedidos),
            "visitadas": len(finales),
            "rechazadas": sum(1 for p in finales if p.estado_entrega == "RECHAZADO"),
            "cobrado": _r(sum(float(v or 0) for v in ((caja.totales_por_medio or {}).values() if caja else []))),
            "caja_abierta": caja is not None,
            "dias_sin_rendir": (hoy - abierta).days if abierta else 0,
        })
    return salida


def _zonas(db: Session, desde, hasta, propio) -> list:
    """Venta y cobertura por zona: cuántos clientes de la cartera compraron."""
    ventas = {
        zona_id: (float(total or 0), int(compradores or 0))
        for zona_id, total, compradores in _ventas(db, desde, hasta, propio)
        .outerjoin(Cliente, Cliente.id == Venta.cliente_id)
        .with_entities(Cliente.zona_id, func.sum(Venta.total), func.count(func.distinct(Venta.cliente_id)))
        .group_by(Cliente.zona_id)
    }
    cartera = dict(
        db.query(Cliente.zona_id, func.count(Cliente.id))
        .filter(Cliente.activo == True)  # noqa: E712
        .group_by(Cliente.zona_id)
    )
    nombres = dict(db.query(Zona.id, Zona.nombre))
    filas = [
        {
            "id": zid,
            "nombre": nombres.get(zid, "Sin zona"),
            "monto": _r(ventas.get(zid, (0, 0))[0]),
            "compradores": ventas.get(zid, (0, 0))[1],
            "clientes": int(cartera.get(zid, 0)),
        }
        for zid in set(ventas) | set(cartera)
    ]
    return sorted(filas, key=lambda f: (-f["monto"], f["nombre"]))[:8]


def _preventistas(db: Session, desde, hasta) -> list:
    filas = {}

    def fila(uid):
        return filas.setdefault(uid, {"pedidos": 0, "monto": 0.0, "visitas": 0, "compro": 0})

    for uid, cantidad, monto in (
        _pedidos_tomados(db, desde, hasta, None)
        .with_entities(Pedido.preventista_id, func.count(Pedido.id), func.sum(Pedido.total))
        .group_by(Pedido.preventista_id)
    ):
        fila(uid).update(pedidos=int(cantidad), monto=_r(monto))
    for uid, total, compro in (
        _visitas(db, desde, hasta, None)
        .with_entities(
            VisitaCliente.usuario_id, func.count(VisitaCliente.id),
            func.sum(case((VisitaCliente.resultado == "COMPRO", 1), else_=0)))
        .group_by(VisitaCliente.usuario_id)
    ):
        fila(uid).update(visitas=int(total), compro=int(compro or 0))
    nombres = dict(db.query(Usuario.id, Usuario.nombre))
    salida = [
        {
            "id": uid,
            "nombre": nombres.get(uid) or "Sin asignar",
            **v,
            "efectividad": round(v["compro"] / v["visitas"] * 100) if v["visitas"] else None,
        }
        for uid, v in filas.items()
    ]
    return sorted(salida, key=lambda f: -f["monto"])[:8]


def _motivos(db: Session, desde, hasta, propio) -> list:
    conteo = defaultdict(int)
    for resultado, motivo in (
        _visitas(db, desde, hasta, propio)
        .filter(VisitaCliente.resultado != "COMPRO")
        .with_entities(VisitaCliente.resultado, VisitaCliente.motivo_no_compra)
    ):
        clave = re.match(r"[a-z_]*", (motivo or "").strip().lower()).group(0)
        if clave not in MOTIVOS:
            clave = {"CERRADO": "cerrado", "AUSENTE": "ausente"}.get(resultado, "otro")
        conteo[clave] += 1
    return [
        {"clave": k, "nombre": MOTIVOS[k], "cantidad": n}
        for k, n in sorted(conteo.items(), key=lambda x: -x[1])
    ]


def _productos_top(db: Session, desde, hasta, propio) -> list:
    unidades = func.sum(venta_service.unidades_base())
    filas = (
        _ventas(db, desde, hasta, propio)
        .join(VentaItem, VentaItem.venta_id == Venta.id)
        .join(Producto, Producto.id == VentaItem.producto_id)
        .with_entities(
            Producto.id, Producto.nombre, Producto.unidades_por_bulto,
            unidades, func.sum(VentaItem.subtotal))
        .group_by(Producto.id, Producto.nombre, Producto.unidades_por_bulto)
        .order_by(func.sum(VentaItem.subtotal).desc())
        .limit(6)
    )
    return [
        {"id": pid, "nombre": nombre, "unidades_por_bulto": int(upb or 1),
         "unidades": round(float(u or 0), 2), "monto": _r(monto)}
        for pid, nombre, upb, u, monto in filas
    ]


def _reposicion(db: Session, ahora) -> dict:
    """Qué falta para cumplir lo ya vendido y qué se agota al ritmo actual."""
    comprometido = {pid: float(t or 0) for pid, t in stock_service._query_comprometido(db)}
    vendido = dict(
        _ventas(db, _inicio_dia(ahora) - timedelta(days=DIAS_RITMO - 1), ahora, None)
        .join(VentaItem, VentaItem.venta_id == Venta.id)
        .with_entities(VentaItem.producto_id, func.sum(venta_service.unidades_base()))
        .group_by(VentaItem.producto_id)
    )
    ids = set(comprometido) | set(vendido)
    productos = db.query(Producto).filter(
        Producto.id.in_(ids), Producto.controla_stock == True, Producto.activo == True,  # noqa: E712
    ).all() if ids else []
    filas = []
    for p in productos:
        stock = float(p.stock_actual or 0)
        reservado = comprometido.get(p.id, 0.0)
        disponible = stock - reservado
        por_dia = float(vendido.get(p.id) or 0) / DIAS_RITMO
        dias = max(disponible, 0) / por_dia if por_dia else None
        if disponible >= 0 and (dias is None or dias > DIAS_COBERTURA):
            continue
        filas.append({
            "id": p.id,
            "nombre": p.nombre,
            "unidades_por_bulto": int(p.unidades_por_bulto or 1),
            "stock": round(stock, 2),
            "comprometido": round(reservado, 2),
            "faltante": round(max(-disponible, 0), 2),
            "en_transito": round(float(p.stock_transito or 0), 2),
            "dias": round(dias, 1) if dias is not None else None,
        })
    filas.sort(key=lambda f: (-f["faltante"], f["dias"] if f["dias"] is not None else 999))
    return {
        "productos": filas[:8],
        "total": len(filas),
        "con_faltante": sum(1 for f in filas if f["faltante"] > 0),
    }


def _cuentas(db: Session) -> dict:
    deudores = db.query(Cliente).filter(Cliente.saldo_cta_corriente > 0)
    total, cantidad = deudores.with_entities(
        func.coalesce(func.sum(Cliente.saldo_cta_corriente), 0), func.count(Cliente.id)).one()
    excedidos = deudores.filter(
        Cliente.limite_credito > 0, Cliente.saldo_cta_corriente > Cliente.limite_credito).count()
    return {
        "total": _r(total),
        "deudores": int(cantidad),
        "excedidos": excedidos,
        "top": [
            {"id": c.id, "nombre": c.nombre, "saldo": _r(c.saldo_cta_corriente),
             "limite": _r(c.limite_credito)}
            for c in deudores.order_by(Cliente.saldo_cta_corriente.desc()).limit(6)
        ],
    }


def _dormidos(db: Session, ahora, propio) -> dict:
    """Clientes que compraban y hace más de DIAS_DORMIDO días que no compran."""
    ultima = func.max(Venta.fecha)
    query = (
        _filtrar_ventas(db.query(Venta).filter(Venta.estado == "confirmada"), propio)
        .join(Cliente, Cliente.id == Venta.cliente_id)
        .filter(Cliente.activo == True)  # noqa: E712
        .with_entities(Cliente.id, Cliente.nombre, ultima, func.sum(Venta.total))
        .group_by(Cliente.id, Cliente.nombre)
        .having(ultima < _inicio_dia(ahora) - timedelta(days=DIAS_DORMIDO))
    )
    hoy = _local(ahora).date()
    filas = [
        {"id": cid, "nombre": nombre, "dias": (hoy - _local(fecha).date()).days, "comprado": _r(total)}
        for cid, nombre, fecha, total in query
    ]
    filas.sort(key=lambda f: -f["comprado"])
    return {"dias": DIAS_DORMIDO, "total": len(filas), "top": filas[:6]}


def _agenda(db: Session, ahora) -> dict:
    """Clientes con visita fijada para hoy y cuántos ya se visitaron."""
    dia = _local(ahora).weekday()
    planificados = {
        cid for (cid,) in db.query(Cliente.id).filter(
            Cliente.activo == True, Cliente.dia_visita == dia)  # noqa: E712
    }
    visitados = {
        cid for (cid,) in _visitas(db, _inicio_dia(ahora), ahora, None)
        .with_entities(VisitaCliente.cliente_id).distinct()
    }
    return {
        "planificados": len(planificados),
        "visitados": len(planificados & visitados),
        "fuera_de_agenda": len(visitados - planificados),
    }


def _alertas(db: Session, ahora, rol: str, propio, pipeline, rutas, reposicion, cuentas) -> list:
    alertas = []

    def sumar(clave, nivel, cantidad, uno, varios, ruta):
        if cantidad:
            alertas.append({"clave": clave, "nivel": nivel, "cantidad": cantidad,
                            "texto": uno if cantidad == 1 else varios, "ruta": ruta})

    gestion = rol in ("admin", "encargado")
    ve_pipeline = rol in ("admin", "encargado", "preventista", "administrativo")
    por_estado = {p["estado"]: p["cantidad"] for p in pipeline or []}

    if reposicion:
        sumar("faltante", "danger", reposicion["con_faltante"],
              "producto no alcanza para los pedidos confirmados",
              "productos no alcanzan para los pedidos confirmados",
              "/compras" if gestion or rol == "repositor" else None)
    sumar("rendir", "danger", sum(1 for r in rutas or [] if r["caja_abierta"] and r["dias_sin_rendir"] > 0),
          "caja de ruta de días anteriores sin rendir",
          "cajas de ruta de días anteriores sin rendir",
          "/caja" if rol in ("admin", "encargado", "cajero") else None)
    if cuentas:
        sumar("credito", "warning", cuentas["excedidos"], "cliente pasado de su límite de crédito",
              "clientes pasados de su límite de crédito",
              "/clientes" if gestion else None)
    if ve_pipeline:
        corte = ahora - timedelta(days=DIAS_COLGADO)
        colgados = db.query(func.count(Pedido.id)).filter(
            Pedido.estado.in_(("CONFIRMADO", "PREPARADO")), Pedido.fecha_pedido < corte)
        if propio is not None:
            colgados = colgados.filter(Pedido.preventista_id == propio.id)
        sumar("colgados", "warning", colgados.scalar(),
              f"pedido confirmado hace más de {DIAS_COLGADO} días sin entregar",
              f"pedidos confirmados hace más de {DIAS_COLGADO} días sin entregar",
              "/pedidos/colgados" if gestion else "/pipeline")
        sumar("nuevos", "info", por_estado.get("BORRADOR", 0),
              "pedido nuevo para confirmar", "pedidos nuevos para confirmar", "/pipeline")
        sumar("reprogramados", "info", por_estado.get("REPROGRAMADO", 0),
              "pedido reprogramado espera reparto", "pedidos reprogramados esperan reparto",
              "/repartos" if gestion else "/pipeline")
    if gestion:
        con_precio = (
            select(PrecioProducto.producto_id)
            .join(ListaPrecio, ListaPrecio.id == PrecioProducto.lista_precio_id)
            .where(ListaPrecio.es_default == True, PrecioProducto.precio_unidad > 0)  # noqa: E712
        )
        sin_precio = db.query(func.count(Producto.id)).filter(
            Producto.activo == True, Producto.es_recarga == False,  # noqa: E712
            func.coalesce(Producto.precio_venta, 0) <= 0, Producto.id.notin_(con_precio)).scalar()
        sumar("sin_precio", "warning", sin_precio, "producto activo sin precio de venta",
              "productos activos sin precio de venta", "/products")
    return alertas


def resumen(db: Session, usuario: Usuario, periodo: str = "7dias", ahora: Optional[datetime] = None) -> dict:
    if periodo not in PERIODOS:
        raise ValueError(f"Período inválido: usar {', '.join(PERIODOS)}")
    ahora = ahora or datetime.now(timezone.utc)
    rol = (usuario.rol or "").lower()
    propio = usuario if rol in ROLES_PROPIO else None
    es_repartidor = rol == "repartidor"
    desde, hasta, desde_ant, hasta_ant = ventana(periodo, ahora)

    actual = _metricas(db, desde, hasta, propio)
    anterior = _metricas(db, desde_ant, hasta_ant, propio)
    if rol not in ROLES_MARGEN:
        for clave in ("margen", "margen_pct", "sin_costo"):
            actual.pop(clave)
            anterior.pop(clave)
    actual["clientes_activos"] = db.query(func.count(Cliente.id)).filter(
        Cliente.activo == True).scalar()  # noqa: E712

    pipeline = None if es_repartidor else _pipeline(db, propio)
    rutas = _rutas(db, ahora, propio)
    reposicion = None if propio is not None else _reposicion(db, ahora)
    cuentas = _cuentas(db) if rol in ROLES_CUENTAS else None

    return {
        "periodo": periodo,
        "desde": _local(desde).date().isoformat(),
        "hasta": _local(hasta).date().isoformat(),
        "alcance": "propio" if propio is not None else "global",
        "kpis": actual,
        "variacion": {k: _var_pct(actual[k], v) for k, v in anterior.items()},
        "serie": _serie(db, desde, hasta, propio),
        "pipeline": pipeline,
        "rutas": rutas,
        "agenda": None if es_repartidor else _agenda(db, ahora),
        "zonas": _zonas(db, desde, hasta, propio),
        "preventistas": None if propio is not None else _preventistas(db, desde, hasta),
        "motivos": None if es_repartidor else _motivos(db, desde, hasta, propio),
        "productos": _productos_top(db, desde, hasta, propio),
        "reposicion": reposicion,
        "cuentas": cuentas,
        "dormidos": None if es_repartidor else _dormidos(db, ahora, propio),
        "alertas": _alertas(db, ahora, rol, propio, pipeline, rutas, reposicion, cuentas),
    }
