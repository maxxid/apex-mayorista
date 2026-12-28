"""Servicio de Compras: crear, agregar items, recibir, anular.

Reglas de negocio:
- Una compra empieza en estado "pendiente".
- Al recibir: crea un lote con la cantidad y fecha_vencimiento informadas,
  ingresa stock, actualiza precio_costo del producto.
- Al anular: ver `anular_compra` (pendiente, parcial y recibida se deshacen distinto).
- Número autoincremental: C-00000001.
"""

from typing import Optional, List, Tuple
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.compra import Compra, CompraItem
from app.models.lote import Lote
from app.models.movimiento_stock import MovimientoStock
from app.models.producto import Producto, producto_proveedor
from app.models.proveedor_pago import DeudaProveedor
from app.services import lote_service
from app.services.proveedor_pago_service import sincronizar_deuda_compra


def _asegurar_vinculo_proveedor(db: Session, producto_id: int, proveedor_id: int) -> None:
    """Vincula el producto con el proveedor de la compra si todavía no existe.

    El `costo` es el precio de lista manual: no se toca al recibir. Si es el
    primer vínculo activo del producto, queda como principal.
    """
    existe = db.execute(
        select(producto_proveedor.c.producto_id).where(
            producto_proveedor.c.producto_id == producto_id,
            producto_proveedor.c.proveedor_id == proveedor_id,
        )
    ).first()
    if existe:
        return
    ya_tiene_activo = db.execute(
        select(producto_proveedor.c.producto_id).where(
            producto_proveedor.c.producto_id == producto_id,
            producto_proveedor.c.activo == 1,
        ).limit(1)
    ).first()
    db.execute(producto_proveedor.insert().values(
        producto_id=producto_id,
        proveedor_id=proveedor_id,
        activo=1,
        es_principal=0 if ya_tiene_activo else 1,
    ))


def generar_numero_compra(db: Session) -> str:
    ultima = db.query(Compra).order_by(Compra.id.desc()).first()
    if ultima:
        try:
            num = int(ultima.numero.split("-")[-1]) + 1
        except (ValueError, IndexError):
            num = ultima.id + 1
    else:
        num = 1
    return f"C-{num:08d}"


def crear_compra(
    db: Session,
    usuario_id: int,
    proveedor_id: int,
    sucursal_id: int = 1,
    notas: Optional[str] = None,
) -> Compra:
    numero = generar_numero_compra(db)
    compra = Compra(
        numero=numero,
        proveedor_id=proveedor_id,
        usuario_id=usuario_id,
        sucursal_id=sucursal_id,
        estado="pendiente",
        notas=notas,
    )
    db.add(compra)
    db.commit()
    db.refresh(compra)
    return compra


def agregar_item(
    db: Session,
    compra: Compra,
    producto_id: int,
    cantidad: float,
    precio_unitario: float,
) -> CompraItem:
    if compra.estado != "pendiente":
        raise ValueError("Solo se pueden modificar compras pendientes")

    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise ValueError(f"Producto {producto_id} no encontrado")

    subtotal = cantidad * precio_unitario
    item = CompraItem(
        compra_id=compra.id,
        producto_id=producto_id,
        cantidad=cantidad,
        precio_unitario=precio_unitario,
        subtotal=subtotal,
    )
    db.add(item)
    db.flush()
    _recalcular_totales(db, compra)
    # Incrementar stock en tránsito
    producto.stock_transito = (producto.stock_transito or 0) + cantidad
    # La deuda sigue al total: al agregar un ítem, lo que se le debe al
    # proveedor crece con la compra.
    sincronizar_deuda_compra(db, compra)
    db.commit()
    db.refresh(item)
    return item


def quitar_item(db: Session, compra: Compra, item_id: int):
    if compra.estado != "pendiente":
        raise ValueError("Solo se pueden modificar compras pendientes")
    item = db.query(CompraItem).filter(CompraItem.id == item_id, CompraItem.compra_id == compra.id).first()
    if not item:
        raise ValueError("Ítem no encontrado en esta compra")
    # Decrementar stock en tránsito
    producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
    if producto:
        producto.stock_transito = max(0, (producto.stock_transito or 0) - item.cantidad)
    db.delete(item)
    db.flush()
    _recalcular_totales(db, compra)
    sincronizar_deuda_compra(db, compra)
    db.commit()


def _ingresar_mercaderia(
    db: Session, compra: Compra, item: CompraItem, cantidad: float,
    fecha_vto: Optional[datetime], usuario_id: int,
) -> None:
    """Crea el lote y anota la entrada. El stock sale de los lotes: no se suma aparte."""
    anterior = lote_service._recalcular_stock_producto(db, item.producto_id)
    lote = Lote(
        producto_id=item.producto_id,
        codigo_lote=f"C-{compra.numero}-I{item.id}",
        fecha_vencimiento=fecha_vto,
        cantidad_inicial=cantidad,
        cantidad_actual=cantidad,
        costo=item.precio_unitario,
        notas=f"Lote creado al recibir compra {compra.numero}",
        activo=True,
        compra_id=compra.id,
        compra_item_id=item.id,
    )
    db.add(lote)
    db.flush()
    resultante = lote_service._recalcular_stock_producto(db, item.producto_id)
    db.add(MovimientoStock(
        producto_id=item.producto_id, lote_id=lote.id, tipo="entrada",
        cantidad=cantidad, stock_anterior=anterior, stock_resultante=resultante,
        referencia_tipo="compra", referencia_id=compra.id, usuario_id=usuario_id,
    ))


def _cantidades_a_recibir(compra: Compra, cantidades: Optional[dict]) -> dict:
    """Valida todo antes de mover stock: {item_id: cantidad que entra ahora}."""
    resultado = {}
    for item in compra.items:
        pendiente = item.pendiente_recibir
        cantidad = pendiente
        if cantidades and str(item.id) in cantidades:
            try:
                cantidad = float(cantidades[str(item.id)] or 0)
            except (TypeError, ValueError):
                cantidad = -1
            if not 0 <= cantidad <= pendiente:
                nombre = item.producto.nombre if item.producto else f"ítem {item.id}"
                raise ValueError(
                    f"Cantidad inválida para {nombre}: faltan recibir {pendiente:g} unidades"
                )
        resultado[item.id] = cantidad
    if not any(c > 0 for c in resultado.values()):
        raise ValueError("Ingresá al menos una cantidad a recibir")
    return resultado


def recibir_compra(
    db: Session,
    compra: Compra,
    usuario_id: Optional[int] = None,
    cantidades: Optional[dict] = None,
    vencimientos: Optional[dict] = None,
) -> Compra:
    """Recibe la mercadería total o parcialmente: crea lote, ingresa stock, actualiza costo.

    Una compra parcial se puede volver a recibir hasta completarla.

    Args:
        cantidades: Dict opcional {item_id: cantidad_a_recibir}.
                    Si es None, recibe el pendiente completo de cada item.
        vencimientos: Dict opcional {item_id: fecha_vencimiento_iso}.
                      Si no se provee, el lote queda sin fecha.

    Raises:
        ValueError: Si ya está cerrada o cantidad > pendiente recibir.
    """
    if compra.estado not in ("pendiente", "parcial"):
        raise ValueError("Esta compra ya no tiene mercadería por recibir")

    uid = usuario_id or compra.usuario_id
    a_recibir = _cantidades_a_recibir(compra, cantidades)

    for item in compra.items:
        cantidad = a_recibir[item.id]
        if cantidad > 0:
            fecha_vto = None
            raw = (vencimientos or {}).get(str(item.id))
            if raw:
                try:
                    fecha_vto = datetime.fromisoformat(raw)
                except (TypeError, ValueError):
                    fecha_vto = None

            item.cantidad_recibida = (item.cantidad_recibida or 0) + cantidad
            _ingresar_mercaderia(db, compra, item, cantidad, fecha_vto, uid)
            producto = item.producto
            if item.precio_unitario:
                producto.precio_costo = item.precio_unitario
            _asegurar_vinculo_proveedor(db, producto.id, compra.proveedor_id)
            producto.stock_transito = max(0, (producto.stock_transito or 0) - cantidad)
        item.subtotal = (item.cantidad_recibida or 0) * item.precio_unitario

    completa = all(item.pendiente_recibir <= 0 for item in compra.items)
    compra.estado = "recibida" if completa else "parcial"
    _recalcular_totales(db, compra)
    # El total se recalcula sobre lo recibido, así que la deuda se ajusta con la
    # mercadería que efectivamente entró. Si algo se pagó antes, sólo se mueve la
    # diferencia.
    sincronizar_deuda_compra(db, compra)
    db.commit()
    db.refresh(compra)
    return compra


def _anotar(compra: Compra, texto: str) -> None:
    compra.notas = f"{compra.notas}\n{texto}" if compra.notas else texto


def _cancelar_faltante(db: Session, compra: Compra) -> None:
    """Cierra una compra parcial: lo que entró se queda (y se debe), lo demás se cae."""
    faltantes = []
    for item in compra.items:
        pendiente = item.pendiente_recibir
        if pendiente <= 0:
            continue
        producto = item.producto
        producto.stock_transito = max(0, (producto.stock_transito or 0) - pendiente)
        faltantes.append(f"{producto.nombre}: {pendiente:g} u de {item.cantidad:g}")
        item.cantidad = item.cantidad_recibida or 0
    _anotar(compra, "No se recibió: " + "; ".join(faltantes))
    compra.estado = "recibida"


def _devolver_mercaderia(db: Session, compra: Compra, usuario_id: int) -> None:
    """Saca del stock lo que entró con una compra mal cargada."""
    lotes = db.query(Lote).filter(Lote.compra_id == compra.id).all()
    for lote in lotes:
        if not lote.activo or abs(lote.cantidad_actual - lote.cantidad_inicial) > 0.001:
            raise ValueError(
                f"Ya se movió mercadería de esta compra ({lote.producto.nombre}): no se puede "
                "anular. Corregí la cantidad desde Productos."
            )
    for lote in lotes:
        cantidad = lote.cantidad_actual
        anterior = lote_service._recalcular_stock_producto(db, lote.producto_id)
        lote.cantidad_actual = 0
        lote.activo = False
        db.flush()
        resultante = lote_service._recalcular_stock_producto(db, lote.producto_id)
        db.add(MovimientoStock(
            producto_id=lote.producto_id, lote_id=lote.id, tipo="salida",
            cantidad=cantidad, stock_anterior=anterior, stock_resultante=resultante,
            referencia_tipo="compra", referencia_id=compra.id, usuario_id=usuario_id,
            notas=f"Compra {compra.numero} anulada",
        ))
    # El costo vuelve al de la última compra que sigue en pie, si hay una.
    for item in compra.items:
        previo = (
            db.query(CompraItem.precio_unitario)
            .join(Compra, Compra.id == CompraItem.compra_id)
            .filter(
                CompraItem.producto_id == item.producto_id,
                CompraItem.cantidad_recibida > 0,
                CompraItem.precio_unitario > 0,
                Compra.id != compra.id,
                Compra.estado.in_(("recibida", "parcial")),
            )
            .order_by(Compra.id.desc())
            .first()
        )
        if previo and item.producto.precio_costo == item.precio_unitario:
            item.producto.precio_costo = previo[0]


def anular_compra(db: Session, compra: Compra, usuario_id: Optional[int] = None) -> Compra:
    """Deshace una compra según en qué punto esté.

    - pendiente: se anula, no había entrado nada.
    - parcial: se cancela lo que falta; lo recibido queda en stock y se debe.
    - recibida: se saca la mercadería del stock, solo si no se vendió nada de
      esos lotes y no tiene pagos.
    """
    if compra.estado == "anulada":
        raise ValueError("La compra ya está anulada")
    if compra.estado == "parcial":
        _cancelar_faltante(db, compra)
    else:
        deuda = db.query(DeudaProveedor).filter(DeudaProveedor.compra_id == compra.id).first()
        if deuda is not None and deuda.pagada > 0:
            raise ValueError(
                f"La compra {compra.numero} ya tiene pagos aplicados "
                f"(${deuda.pagada:,.2f}). Anulá el pago desde Proveedores antes de anular la compra."
            )
        if compra.estado == "recibida":
            _devolver_mercaderia(db, compra, usuario_id or compra.usuario_id)
        else:
            for item in compra.items:
                item.producto.stock_transito = max(
                    0, (item.producto.stock_transito or 0) - item.pendiente_recibir
                )
        compra.estado = "anulada"
    _recalcular_totales(db, compra)
    sincronizar_deuda_compra(db, compra)
    db.commit()
    db.refresh(compra)
    return compra


def listar_compras(
    db: Session,
    estado: Optional[str] = None,
    proveedor_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 50,
) -> Tuple[List[Compra], int]:
    query = db.query(Compra)
    if estado: query = query.filter(Compra.estado == estado)
    if proveedor_id: query = query.filter(Compra.proveedor_id == proveedor_id)
    total = query.count()
    compras = query.order_by(Compra.fecha.desc()).offset((page - 1) * page_size).limit(page_size).all()
    return compras, total


def obtener_compra(db: Session, compra_id: int) -> Optional[Compra]:
    return db.query(Compra).filter(Compra.id == compra_id).first()


def _recalcular_totales(db: Session, compra: Compra):
    db.flush()
    subtotal = sum(item.subtotal for item in compra.items)
    compra.subtotal = subtotal
    compra.total = subtotal + (compra.iva or 0)
