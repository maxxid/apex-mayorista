"""Servicio de Ventas: crear, modificar, confirmar, anular.

Reglas de negocio:
- Una venta empieza en estado "pendiente".
- Se agregan items (productos) con cantidad y precio.
- Al confirmar: descuenta stock, registra ingreso en caja.
- Al anular: revierte stock.
- Si medio_pago es "cta_corriente": actualiza saldo del cliente.
- Número de venta autoincremental: V-00000001, V-00000002...
"""

from typing import Optional, List, Tuple
from datetime import datetime, timezone
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session
from app.models.venta import Venta, VentaItem, VentaItemLote
from app.models.movimiento_stock import MovimientoStock
from app.models.producto import Producto
from app.models.cliente import Cliente
from app.models.movimiento_caja import MovimientoCaja
from app.services import caja_service, oferta_service, lote_service, recarga_service


def unidades_base():
    """Expresión SQL: unidades vendidas de un VentaItem.

    Un ítem por bulto guarda `cantidad` en bultos y `precio_costo` por unidad,
    así que para sumar cantidades o costos hay que convertirlo.
    """
    por_bulto = (
        select(Producto.unidades_por_bulto)
        .where(Producto.id == VentaItem.producto_id)
        .correlate(VentaItem)
        .scalar_subquery()
    )
    return VentaItem.cantidad * case(
        (VentaItem.unidad_pedido == "bulto",
         func.coalesce(VentaItem.unidades_por_bulto, por_bulto, 1)),
        else_=1,
    )


def costo_vendido():
    """Expresión SQL: costo total de un VentaItem."""
    return unidades_base() * func.coalesce(VentaItem.precio_costo, 0)


def generar_numero(db: Session, prefijo: str = "V") -> str:
    """Genera un número único autoincremental."""
    ultima = (
        db.query(Venta)
        .order_by(Venta.id.desc())
        .first()
    )
    if ultima:
        # Extraer el número de la última venta
        try:
            num = int(ultima.numero.split("-")[-1]) + 1
        except (ValueError, IndexError):
            num = ultima.id + 1
    else:
        num = 1
    return f"{prefijo}-{num:08d}"


def _cantidad_base(item: VentaItem, producto: Optional[Producto] = None) -> float:
    """Unidades base que mueve un ítem: por kilo el peso, por bulto el factor."""
    if item.por_kilo:
        return float(item.peso or 0)
    cantidad = float(item.cantidad or 0)
    if (item.unidad_pedido or "unidad").lower() == "bulto":
        factor = item.unidades_por_bulto
        if factor is None and producto is not None:
            factor = producto.unidades_por_bulto
        cantidad *= float(factor or 1)
    return cantidad


def _registrar_movimiento_stock(
    db: Session,
    *,
    producto_id: int,
    lote_id: Optional[int],
    tipo: str,
    cantidad: float,
    stock_anterior: float,
    stock_resultante: float,
    usuario_id: int,
    referencia_tipo: str,
    referencia_id: int,
    notas: Optional[str] = None,
):
    """Asienta el movimiento sin tocar el stock: el llamador ya lo actualizó."""
    db.add(MovimientoStock(
        producto_id=producto_id,
        lote_id=lote_id,
        tipo=tipo,
        cantidad=cantidad,
        stock_anterior=stock_anterior,
        stock_resultante=stock_resultante,
        usuario_id=usuario_id,
        referencia_tipo=referencia_tipo,
        referencia_id=referencia_id,
        notas=notas,
    ))


def crear_venta(
    db: Session,
    usuario_id: int,
    cliente_id: Optional[int] = None,
    sucursal_id: int = 1,
    notas: Optional[str] = None,
    commit: bool = True,
) -> Venta:
    """Crea una venta vacía en estado pendiente.

    Con ``commit=False`` (también en `agregar_item` y `confirmar_venta`) quien
    llama guarda todo junto al final: si algo falla no queda nada a medias.
    """
    numero = generar_numero(db)
    venta = Venta(
        numero=numero,
        cliente_id=cliente_id,
        usuario_id=usuario_id,
        sucursal_id=sucursal_id,
        estado="pendiente",
        notas=notas,
    )
    db.add(venta)
    db.commit() if commit else db.flush()
    db.refresh(venta)
    return venta


def agregar_item(
    db: Session,
    venta: Venta,
    producto_id: int,
    cantidad: float,
    precio_unitario: Optional[float] = None,
    oferta_tipo: Optional[str] = None,
    oferta_valor: Optional[float] = None,
    oferta_info: Optional[str] = None,
    por_kilo: bool = False,
    peso: Optional[float] = None,
    importe: Optional[float] = None,
    medio_pago_carga: Optional[str] = None,
    unidad_pedido: str = "unidad",
    commit: bool = True,
) -> VentaItem:
    """Agrega un producto a la venta.

    Si no se especifica precio_unitario, usa el precio_venta del producto.

    En productos por kilo se puede pasar `importe` (lo que realmente se cobra):
    el subtotal queda exacto y el peso se recalcula como importe / precio_unitario
    para no perder centavos por el redondeo del peso.

    Raises:
        ValueError: Si la venta no está pendiente o no hay stock.
    """
    if venta.estado != "pendiente":
        raise ValueError("Solo se pueden modificar ventas pendientes")

    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise ValueError(f"Producto {producto_id} no encontrado")

    from app.services import precio_service
    unidad = "bulto" if (unidad_pedido or "").lower() == "bulto" else "unidad"
    precio_service.validar_tipo_venta(producto, unidad)

    if precio_unitario is None:
        if por_kilo and producto.precio_por_kilo:
            precio_unitario = producto.precio_por_kilo
        else:
            precio_unitario = (
                precio_service.resolver_precio(db, producto, unidad, cliente=venta.cliente)
                or producto.precio_venta
                or producto.precio_referencia
                or 0
            )

    if por_kilo and importe and importe > 0 and precio_unitario:
        peso = round(importe / precio_unitario, 3)
        subtotal = importe
    else:
        cantidad_final = peso if por_kilo else cantidad
        subtotal = cantidad_final * precio_unitario

    item = VentaItem(
        venta_id=venta.id,
        producto_id=producto_id,
        cantidad=cantidad,
        precio_unitario=precio_unitario,
        precio_costo=producto.precio_costo,
        subtotal=subtotal,
        oferta_tipo=oferta_tipo,
        oferta_valor=oferta_valor,
        oferta_info=oferta_info,
        por_kilo=por_kilo,
        peso=peso if por_kilo else None,
        medio_pago_carga=medio_pago_carga,
        unidad_pedido="bulto" if (unidad_pedido or "").lower() == "bulto" else "unidad",
        unidades_por_bulto=(
            float(producto.unidades_por_bulto or 1)
            if (unidad_pedido or "").lower() == "bulto" else None
        ),
    )
    db.add(item)

    # Recalcular totales de la venta
    _recalcular_totales(db, venta)

    if commit:
        db.commit()
    else:
        db.flush()
        db.expire(venta, ["items"])
    db.refresh(item)
    return item


def quitar_item(db: Session, venta: Venta, item_id: int):
    """Quita un ítem de la venta pendiente."""
    if venta.estado != "pendiente":
        raise ValueError("Solo se pueden modificar ventas pendientes")

    item = (
        db.query(VentaItem)
        .filter(VentaItem.id == item_id, VentaItem.venta_id == venta.id)
        .first()
    )
    if not item:
        raise ValueError("Ítem no encontrado en esta venta")

    db.delete(item)
    _recalcular_totales(db, venta)
    db.commit()


def confirmar_venta(
    db: Session,
    venta: Venta,
    medio_pago: str = "efectivo",
    efectivo_pagado: float = 0.0,
    descuento: float = 0.0,
    usuario_id: Optional[int] = None,
    verificar_caja: bool = True,
    registrar_caja: bool = True,
    emitir_afip: bool = True,
    verificar_credito: bool = True,
    descuento_detalle: Optional[list] = None,
    commit: bool = True,
) -> Venta:
    """Confirma una venta pendiente.

    1. Descarta stock (FEFO) y genera MovimientoStock por cada ítem.
       No bloquea por stock insuficiente: si el stock físico real supera lo
       registrado en lotes, vende igual y marca el producto con bandera de
       revisión (flag_revision_stock + deficit_stock).
    2. Aplica descuento
    3. Registra ingreso en caja si la caja está abierta
    4. Si es cta_corriente, actualiza saldo del cliente
    5. Cambia estado a "confirmada"

    Args:
        efectivo_pagado: Parte de la venta abonada en efectivo (pago mixto).
            Solo aplica cuando medio_pago != "efectivo". Ese monto se registra
            en caja como efectivo y el resto bajo el medio_pago indicado.

    Raises:
        ValueError: Si no hay stock, la caja no está abierta, o excede límite crédito.
    """
    if venta.estado != "pendiente":
        raise ValueError("La venta ya fue procesada")

    # Verificar caja abierta (el reparto cobra en su propia caja, no acá)
    if verificar_caja and not caja_service.caja_abierta(db, venta.sucursal_id):
        raise ValueError("La caja no está abierta. Ábrala para poder vender.")

    # Verificar límite de crédito si es cta_corriente
    if verificar_credito and medio_pago == "cta_corriente" and venta.cliente_id:
        cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first()
        if cliente:
            nuevo_saldo = cliente.saldo_cta_corriente + venta.subtotal - descuento
            if cliente.limite_credito > 0 and nuevo_saldo > cliente.limite_credito:
                raise ValueError(
                    f"Excede límite de crédito de {cliente.nombre}: "
                    f"límite=${cliente.limite_credito:,.2f}, "
                    f"adeudaría=${nuevo_saldo:,.2f}"
                )

    uid = usuario_id or venta.usuario_id

    # Descontar stock con FEFO y registrar trazabilidad por lote.
    # NO se bloquea la venta por stock insuficiente: si el stock físico real
    # supera lo registrado (error humano al cargar lotes), se vende igual y el
    # producto queda marcado con bandera de revisión (flag_revision_stock).
    # Productos con controla_stock=False no mueven stock en absoluto.
    for item in venta.items:
        producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
        if producto is not None and producto.controla_stock is False:
            continue

        stock_anterior = float(producto.stock_actual or 0) if producto is not None else 0.0
        cantidad_a_descontar = _cantidad_base(item, producto)
        consumos, deficit = lote_service.descontar_fefo_detallado(
            db, item.producto_id, cantidad_a_descontar
        )
        for lote_id, cant in consumos:
            db.add(VentaItemLote(
                venta_item_id=item.id,
                lote_id=lote_id,
                cantidad=cant,
            ))

        if deficit > 0 and producto is not None:
            producto.flag_revision_stock = True
            producto.deficit_stock = (producto.deficit_stock or 0) + deficit

        # descontar_fefo_detallado ya recalculó el stock desde los lotes; volver
        # a descontar acá duplicaba la salida. Se usa el maestro como referencia.
        if producto is not None:
            producto.stock_actual = round(stock_anterior - cantidad_a_descontar, 6)
        _registrar_movimiento_stock(
            db,
            producto_id=item.producto_id,
            lote_id=consumos[0][0] if consumos else None,
            tipo="salida",
            cantidad=cantidad_a_descontar,
            stock_anterior=stock_anterior,
            stock_resultante=float(producto.stock_actual or 0) if producto is not None else 0.0,
            usuario_id=uid,
            referencia_tipo="venta",
            referencia_id=venta.id,
            notas=f"Déficit de lote: {deficit}" if deficit > 0 else None,
        )

    # Actualizar contadores de ofertas vendidas
    for item in venta.items:
        oferta_service.incrementar_vendidas(db, item)

    # Aplicar descuento y actualizar total
    venta.descuento = descuento
    venta.descuento_detalle = descuento_detalle
    venta.total = venta.subtotal - descuento
    venta.medio_pago = medio_pago
    venta.estado = "confirmada"

    # Cta corriente
    if medio_pago == "cta_corriente" and venta.cliente_id:
        cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first()
        if cliente:
            cliente.saldo_cta_corriente += venta.total

    # Emitir factura electrónica AFIP solo si está habilitado para este medio de pago
    from app.services import config_service
    if emitir_afip and config_service.get_factura_auto_por_medio(db, medio_pago):
        try:
            from app.services import afip_service
            afip_service.emitir_factura(db, venta)
        except Exception as e:
            logger = __import__("logging").getLogger(__name__)
            logger.warning(f"AFIP no disponible para venta {venta.numero}: {e}")

    # Registrar ingreso en caja (solo si no es cta_corriente, porque la plata
    # no entra físicamente en ese caso)
    if registrar_caja and medio_pago != "cta_corriente":
        efectivo_parte = min(max(float(efectivo_pagado or 0), 0.0), venta.total) if medio_pago != "efectivo" else 0.0
        resto_parte = venta.total - efectivo_parte
        if efectivo_parte > 0:
            caja_service.registrar_ingreso(
                db,
                monto=efectivo_parte,
                descripcion=f"Venta {venta.numero} (efectivo)",
                usuario_id=uid,
                referencia_tipo="venta",
                referencia_id=venta.id,
                sucursal_id=venta.sucursal_id,
                medio_pago="efectivo",
            )
        if resto_parte > 0:
            caja_service.registrar_ingreso(
                db,
                monto=resto_parte,
                descripcion=f"Venta {venta.numero}",
                usuario_id=uid,
                referencia_tipo="venta",
                referencia_id=venta.id,
                sucursal_id=venta.sucursal_id,
                medio_pago=medio_pago,
            )

    # Recargas de dinero digital: el costo real es lo cargado y sale un EGRESO
    # de caja por la cuenta digital configurada (MercadoPago / SmartPoint / ...).
    # Si el item tiene medio_pago_carga explícito, usarlo; si es 'manual' o null, no genera egreso.
    cfg_recarga = recarga_service.get_config(db)
    for item in venta.items:
        producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
        if producto is not None and producto.es_recarga:
            medio_carga = item.medio_pago_carga or cfg_recarga.get("medio_pago_carga")
            if medio_carga and medio_carga.lower() != "manual":
                # Crear config temporal con el medio_pago_carga elegido
                cfg_item = {**cfg_recarga, "medio_pago_carga": medio_carga}
                recarga_service.registrar_venta_recarga(db, venta, item, producto, uid, cfg_item)

    db.commit() if commit else db.flush()
    db.refresh(venta)
    return venta


def anular_venta(
    db: Session,
    venta: Venta,
    usuario_id: Optional[int] = None,
) -> Venta:
    """Anula una venta confirmada, revirtiendo stock y movimientos.

    Raises:
        ValueError: Si la venta no está confirmada.
    """
    if venta.estado != "confirmada":
        raise ValueError("Solo se pueden anular ventas confirmadas")

    uid = usuario_id or venta.usuario_id

    # Revertir stock: volver a ingresar en cada lote del que se había descontado.
    # Los productos con controla_stock=False nunca descontaron, no hay que reingresar.
    for item in venta.items:
        producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
        if producto is not None and producto.controla_stock is False:
            continue

        cantidad_vendida = _cantidad_base(item, producto)
        stock_anterior = float(producto.stock_actual or 0) if producto is not None else 0.0
        reingresado = 0.0
        for consumo in item.lote_consumos:
            lote_service.reingresar_en_lote(
                db, item.producto_id, consumo.lote_id, consumo.cantidad
            )
            reingresado += consumo.cantidad or 0
        # reingresar_en_lote ya recalculó el stock desde los lotes; no se suma
        # otra vez para no duplicar la entrada.
        if producto is not None:
            producto.stock_actual = round(stock_anterior + cantidad_vendida, 6)
        _registrar_movimiento_stock(
            db,
            producto_id=item.producto_id,
            lote_id=item.lote_consumos[0].lote_id if item.lote_consumos else None,
            tipo="entrada",
            cantidad=cantidad_vendida,
            stock_anterior=stock_anterior,
            stock_resultante=float(producto.stock_actual or 0) if producto is not None else 0.0,
            usuario_id=uid,
            referencia_tipo="venta_anulada",
            referencia_id=venta.id,
        )

        # Revertir el déficit registrado (unidades vendidas sin cobertura de lote)
        deficit_anulado = cantidad_vendida - reingresado
        if deficit_anulado > 0 and producto is not None:
            producto.deficit_stock = max(
                0.0, (producto.deficit_stock or 0) - deficit_anulado
            )
            if producto.deficit_stock <= 0:
                producto.flag_revision_stock = False

    # Revertir cta corriente
    if venta.medio_pago == "cta_corriente" and venta.cliente_id:
        cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first()
        if cliente:
            cliente.saldo_cta_corriente -= venta.total

    # Registrar egreso en caja por devolución
    if venta.medio_pago != "cta_corriente":
        caja_service.registrar_egreso(
            db,
            monto=venta.total,
            descripcion=f"Anulación venta {venta.numero}",
            usuario_id=uid,
            referencia_tipo="venta_anulada",
            referencia_id=venta.id,
            sucursal_id=venta.sucursal_id,
            medio_pago=venta.medio_pago,
        )

    # Revertir recargas: el dinero cargado vuelve a la cuenta digital de origen.
    recarga_service.anular_recargas(db, venta, uid)

    venta.estado = "anulada"
    db.commit()
    db.refresh(venta)
    return venta


# Medios con los que una venta puede cobrarse. MEDIOS_INGRESO son los que
# dejan plata en caja (o en una cuenta digital); a eso se le suma la cuenta
# corriente, que es deuda con el cliente y no genera ingreso.
MEDIOS_VENTA = set(caja_service.MEDIOS_INGRESO) | {"cta_corriente"}


def cambiar_medio_pago(
    db: Session,
    venta: Venta,
    medio_pago: str,
    usuario_id: Optional[int] = None,
) -> Venta:
    """Corrige el medio de pago de una venta ya cobrada.

    Caso real (20/10/2026): la cliente dijo que pagaba con SmartPoint, no pudo
    y terminó en transferencia; el cajero ya había registrado la venta porque
    había más gente esperando y no había manera de corregirla.

    Cambiar sólo `Venta.medio_pago` no alcanzaría: la plata ya quedó anotada en
    caja bajo el medio viejo y el arqueo seguiría mostrándola ahí. Por eso los
    ingresos que dejó esa venta pasan al medio nuevo y `modificada_en` queda
    marcada, que es la bandera que se ve en la lista de ventas (el detalle de
    qué cambió y quién lo hizo queda en auditoría).

    Lo que NO toca: la parte pagada en efectivo de una venta mixta (esa plata
    está en el cajón y nadie la tocó), el stock, las recargas digitales ni las
    facturas ya emitidas.

    Raises:
        ValueError: si no es una venta confirmada, si el medio no existe o es
            el que ya tiene, si la caja está cerrada, o si la venta es de otra
            jornada (corregirla reescribiría el arqueo de un día cerrado).
    """
    if venta.estado != "confirmada":
        raise ValueError("Sólo se corrigen ventas ya cobradas")
    if medio_pago not in MEDIOS_VENTA:
        raise ValueError("Medio de pago inválido")
    if medio_pago == venta.medio_pago:
        raise ValueError("Esa venta ya tiene ese medio de pago")
    if medio_pago == "cta_corriente" and not venta.cliente_id:
        raise ValueError("Esa venta no tiene cliente: no se puede pasar a cuenta corriente")

    if not caja_service.caja_abierta(db, venta.sucursal_id):
        raise ValueError("La caja está cerrada: abrila para corregir una venta")

    # Los ingresos que dejó la venta en caja (uno solo, o dos si fue mixta:
    # una parte en efectivo y el resto en el medio que se eligió).
    movimientos = (
        db.query(MovimientoCaja)
        .filter(
            MovimientoCaja.tipo == "ingreso",
            MovimientoCaja.referencia_tipo == "venta",
            MovimientoCaja.referencia_id == venta.id,
        )
        .all()
    )

    # Tiene que ser de la jornada abierta: los ingresos de un día ya cerrado
    # informan el arqueo de ese día y moverlos reescribiría la historia.
    apertura = caja_service._apertura_sesion_actual(db, venta.sucursal_id)
    if apertura is None:
        raise ValueError("La caja está cerrada: abrila para corregir una venta")
    de_esta_jornada = (
        all(m.created_at >= apertura.created_at for m in movimientos)
        if movimientos
        else venta.created_at >= apertura.created_at
    )
    if not de_esta_jornada:
        raise ValueError("Esa venta es de otra jornada: no se puede corregir en esta caja")

    uid = usuario_id or venta.usuario_id
    anterior = venta.medio_pago

    if anterior == "cta_corriente":
        # Nunca entró plata en caja (sólo se le anotó al cliente): ahora sí
        # entra, en el medio nuevo.
        if venta.cliente_id:
            cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first()
            if cliente:
                cliente.saldo_cta_corriente -= venta.total
        caja_service.registrar_ingreso(
            db,
            monto=venta.total,
            descripcion=f"Venta {venta.numero}",
            usuario_id=uid,
            referencia_tipo="venta",
            referencia_id=venta.id,
            sucursal_id=venta.sucursal_id,
            medio_pago=medio_pago,
        )
    elif medio_pago == "cta_corriente":
        # La plata no va a entrar: pasa a ser deuda con el cliente.
        for m in movimientos:
            db.delete(m)
        cliente = db.query(Cliente).filter(Cliente.id == venta.cliente_id).first()
        if cliente:
            cliente.saldo_cta_corriente += venta.total
    else:
        # Sólo se mueve el renglón del medio que estaba mal: si la venta era
        # mixta, la parte en efectivo sigue en efectivo.
        movidos = 0
        for m in movimientos:
            if m.medio_pago == anterior:
                m.medio_pago = medio_pago
                movidos += 1
        if movimientos and not movidos:
            raise ValueError("Los ingresos de esa venta no coinciden con su medio de pago")

    venta.medio_pago = medio_pago
    venta.modificada_en = datetime.now(timezone.utc)
    db.commit()
    db.refresh(venta)
    return venta


def listar_ventas(
    db: Session,
    estado: Optional[str] = None,
    cliente_id: Optional[int] = None,
    page: int = 1,
    page_size: int = 50,
    desde: Optional[datetime] = None,
    hasta: Optional[datetime] = None,
) -> Tuple[List[Venta], int]:
    """Lista ventas con filtros y paginación.

    `desde` y `hasta` recortan por `Venta.fecha` (la fecha en que se creó la
    venta, UTC naive como la guarda SQLite): `desde` entra y `hasta` queda
    fuera. El rango de un día argentino lo arma el router, porque un mismo
    día local cae en dos días UTC distintos.
    """
    query = db.query(Venta)

    if estado:
        query = query.filter(Venta.estado == estado)
    if cliente_id:
        query = query.filter(Venta.cliente_id == cliente_id)
    if desde is not None:
        query = query.filter(Venta.fecha >= desde)
    if hasta is not None:
        query = query.filter(Venta.fecha < hasta)

    total = query.count()
    ventas = (
        query.order_by(Venta.fecha.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return ventas, total


def obtener_venta(db: Session, venta_id: int) -> Optional[Venta]:
    """Obtiene una venta con sus items."""
    return db.query(Venta).filter(Venta.id == venta_id).first()


def _recalcular_totales(db: Session, venta: Venta):
    """Recalcula subtotal y total sumando los items de la venta.

    Usa db.flush() si es necesario para que los items nuevos sean visibles
    en la relación. Luego suma desde los objetos en memoria.
    """
    db.flush()  # Persistir items nuevos sin hacer commit
    subtotal = sum(item.subtotal for item in venta.items)
    venta.subtotal = subtotal
    venta.total = subtotal - (venta.descuento or 0)
