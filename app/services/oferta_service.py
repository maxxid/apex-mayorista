"""Servicio de Ofertas: CRUD + lógica de auto-desactivación."""

import re
from typing import Optional, List, Tuple
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from app.models.oferta import Oferta
from app.models.producto import Producto


def listar_ofertas(
    db: Session,
    producto_id: Optional[int] = None,
    solo_activas: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> Tuple[List[Oferta], int]:
    """Lista ofertas con filtros y paginación."""
    query = db.query(Oferta)

    if producto_id:
        query = query.filter(Oferta.producto_id == producto_id)

    if solo_activas:
        ahora = datetime.now(timezone.utc)
        query = query.filter(
            Oferta.activo == True,
            Oferta.fecha_inicio <= ahora,
        ).filter(
            (Oferta.fecha_fin.is_(None)) | (Oferta.fecha_fin > ahora)
        )

    total = query.count()
    ofertas = (
        query.order_by(Oferta.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ofertas, total


def obtener_oferta(db: Session, oferta_id: int) -> Optional[Oferta]:
    """Obtiene una oferta por ID."""
    return db.query(Oferta).filter(Oferta.id == oferta_id).first()


def _utc(fecha):
    """SQLite devuelve las fechas sin zona: se guardan siempre en UTC."""
    if fecha is None or fecha.tzinfo is not None:
        return fecha
    return fecha.replace(tzinfo=timezone.utc)


def _normalizar_fechas(data: dict) -> None:
    for campo in ("fecha_inicio", "fecha_fin"):
        if data.get(campo) is not None:
            data[campo] = _utc(data[campo]).astimezone(timezone.utc)


def _validar(tipo, valor, requiere, fecha_inicio, fecha_fin) -> None:
    valor = float(valor or 0)
    if tipo == "porcentaje" and not 0 < valor <= 100:
        raise ValueError("El porcentaje tiene que ser mayor a 0 y hasta 100")
    if tipo == "monto_fijo" and valor <= 0:
        raise ValueError("El monto del descuento tiene que ser mayor a 0")
    if tipo == "2x1" and int(requiere or 0) < 2:
        raise ValueError("Para una oferta tipo 2x1 la cantidad tiene que ser 2 o más")
    if tipo == "bonificacion" and (valor < 1 or valor != int(valor)):
        raise ValueError("Indicá cuántas unidades van sin cargo (número entero)")
    if fecha_inicio and fecha_fin and _utc(fecha_fin) <= _utc(fecha_inicio):
        raise ValueError("La fecha de fin tiene que ser posterior a la de inicio")


def vigentes(db: Session):
    """Consulta de ofertas activas y dentro de fecha."""
    ahora = datetime.now(timezone.utc)
    return db.query(Oferta).filter(
        Oferta.activo == True,
        Oferta.fecha_inicio <= ahora,
        (Oferta.fecha_fin.is_(None)) | (Oferta.fecha_fin > ahora),
    )


def obtener_oferta_activa_para_producto(db: Session, producto_id: int) -> Optional[Oferta]:
    """Obtiene la oferta activa de un producto (si existe y está vigente)."""
    return vigentes(db).filter(Oferta.producto_id == producto_id).order_by(Oferta.id).first()


def unidades_restantes(db: Session, oferta: Oferta) -> Optional[float]:
    """Cupo que queda: máximo menos lo vendido y lo ya prometido en pedidos.

    None = sin límite. Los pedidos confirmados y todavía no entregados cuentan,
    si no se podría prometer la oferta más veces de lo que alcanza.
    """
    if not oferta.max_unidades:
        return None
    from app.models.pedido import Pedido, PedidoItem

    prometidas = 0.0
    items = (
        db.query(PedidoItem)
        .join(Pedido, Pedido.id == PedidoItem.pedido_id)
        .filter(
            PedidoItem.producto_id == oferta.producto_id,
            PedidoItem.es_bonificacion == False,
            PedidoItem.oferta_info.like(f"%oferta #{oferta.id}"),
            Pedido.estado.in_(("CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO")),
        )
        .all()
    )
    producto = oferta.producto
    for item in items:
        pendiente = max(0.0, float(item.cantidad or 0) - float(item.cantidad_entregada or 0))
        prometidas += pendiente * _factor(producto, item.unidad_pedido)
    return max(0.0, float(oferta.max_unidades) - float(oferta.unidades_vendidas or 0) - prometidas)


def _factor(producto: Optional[Producto], unidad: Optional[str]) -> float:
    """Unidades sueltas que cuenta cada bulto (1 si solo se vende por bulto)."""
    if (unidad or "unidad") != "bulto" or producto is None or producto.venta_unidad is False:
        return 1.0
    return float(producto.unidades_por_bulto or 1) or 1.0


def crear_oferta(db: Session, data: dict) -> Oferta:
    """Crea una oferta nueva."""
    if data.get("fecha_inicio") is None:
        data["fecha_inicio"] = datetime.now(timezone.utc)
    _normalizar_fechas(data)
    _validar(data.get("tipo"), data.get("valor"), data.get("requiere_cantidad", 2),
             data["fecha_inicio"], data.get("fecha_fin"))

    oferta = Oferta(**data)
    db.add(oferta)
    db.commit()
    db.refresh(oferta)
    return oferta


def actualizar_oferta(db: Session, oferta: Oferta, data: dict) -> Oferta:
    """Actualiza campos de una oferta existente."""
    updatable = [
        "tipo", "valor", "requiere_cantidad", "fecha_inicio",
        "fecha_fin", "max_unidades", "descripcion", "activo",
    ]
    # Estos se pueden vaciar: sin fecha de fin, sin tope, sin descripción.
    opcionales = {"fecha_fin", "max_unidades", "descripcion"}
    _normalizar_fechas(data)
    cambios = {
        campo: data[campo] for campo in updatable
        if campo in data and (data[campo] is not None or campo in opcionales)
    }
    if set(cambios) - {"activo"}:
        def final(campo):
            return cambios.get(campo, getattr(oferta, campo))
        _validar(final("tipo"), final("valor"), final("requiere_cantidad"),
                 final("fecha_inicio"), final("fecha_fin"))
    for campo, valor in cambios.items():
        setattr(oferta, campo, valor)

    db.commit()
    db.refresh(oferta)
    return oferta


def eliminar_oferta(db: Session, oferta: Oferta):
    """Elimina una oferta permanentemente."""
    db.delete(oferta)
    db.commit()


def incrementar_vendidas(db: Session, item):
    """Suma al cupo de la oferta lo que se vendió con esa oferta.

    Solo cuentan los renglones que llevaron la promoción, en unidades sueltas.
    La oferta sale del número anotado en el renglón, porque al entregar un
    pedido puede haber otra vigente. No confirma la transacción: eso lo hace la
    venta, así no queda una venta a medio guardar.
    """
    if not item.oferta_tipo or not item.precio_unitario:
        return
    numero = re.search(r"oferta #(\d+)$", item.oferta_info or "")
    oferta = (
        obtener_oferta(db, int(numero.group(1))) if numero
        else obtener_oferta_activa_para_producto(db, item.producto_id)
    )
    if oferta is None or oferta.producto_id != item.producto_id:
        return

    producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
    unidades = float(item.cantidad or 0) * _factor(producto, item.unidad_pedido)
    vendidas = int(oferta.unidades_vendidas or 0) + int(unidades)
    if oferta.max_unidades:
        vendidas = min(vendidas, oferta.max_unidades)
    oferta.unidades_vendidas = vendidas
    if oferta.max_unidades and vendidas >= oferta.max_unidades:
        oferta.activo = False
    db.flush()
