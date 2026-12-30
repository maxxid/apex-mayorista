"""Servicio de Pedidos (preventa).

Un Pedido **no es una Venta**: vive días, se confirma sin tocar stock ni caja y
recién al entregarse (M5) genera la Venta que descuenta stock y mueve la caja.

Reglas:
- El precio se congela al agregar/editar el ítem (`precio_unitario`) y no se
  recalcula aunque cambie la lista. Es el que vale en la entrega.
- Confirmar reserva stock vía `comprometido` (ATP) sin mover `MovimientoStock`.
- Las promociones descuentan o agregan ítems bonificados (`es_bonificacion`).
"""

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

from sqlalchemy import case, func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.cliente import Cliente
from app.models.lista_precio import PrecioProducto
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.usuario import Usuario
from app.models.visita_cliente import VisitaCliente
from app.services import bulto_service, numero_service, precio_service, promo_service, stock_service


TRANSICIONES = {
    "BORRADOR": {"CONFIRMADO", "ANULADO"},
    "CONFIRMADO": {"PREPARADO", "ANULADO"},
    "PREPARADO": {"EN_RUTA", "ANULADO"},
    "EN_RUTA": {"ENTREGADO", "RECHAZADO"},
    "ENTREGADO": set(),
    "RECHAZADO": set(),
    "ANULADO": set(),
}

# Columnas del tablero Pipeline (orden de izquierda a derecha).
# El estado interno sigue siendo BORRADOR; hacia afuera se muestra como "Nuevos"
# (pedidos tomados por el preventista que todavía no se confirmaron).
ESTADOS_PIPELINE = [
    ("BORRADOR", "Nuevos"),
    ("CONFIRMADO", "Confirmado"),
    ("PREPARADO", "Preparado"),
    ("EN_RUTA", "En ruta"),
    ("REPROGRAMADO", "Reprogramado"),
    ("ENTREGADO", "Entregado"),
    ("RECHAZADO", "Rechazado"),
    ("ANULADO", "Anulado"),
]
ESTADOS_ABIERTOS = ("BORRADOR", "CONFIRMADO", "PREPARADO", "EN_RUTA", "REPROGRAMADO")

# Movimientos directos permitidos desde el Pipeline. El resto del ciclo
# (EN_RUTA / ENTREGADO / RECHAZADO / REPROGRAMADO) se opera desde Repartos y
# Hoja de Ruta, que crean la venta y descuentan stock con las reglas de entrega.
TRANSICIONES_PIPELINE = {
    "BORRADOR": {"CONFIRMADO", "ANULADO"},
    "CONFIRMADO": {"PREPARADO", "ANULADO"},
    "PREPARADO": {"CONFIRMADO", "ANULADO"},
}

ORIGENES = {"PREVENTA", "AUTOVENTA", "ONLINE", "TELEFONO", "MOSTRADOR"}
CONDICIONES_PAGO = {"ANTICIPADO", "CONTRA_ENTREGA", "CUENTA_CORRIENTE"}
RESULTADOS_VISITA = {"COMPRO", "NO_COMPRO", "CERRADO", "AUSENTE"}


def _redondear(valor: float) -> float:
    return round(float(valor or 0), 2)


def _unidad(unidad_pedido) -> str:
    return "bulto" if (unidad_pedido or "unidad").lower() == "bulto" else "unidad"


def _siguiente_numero(db: Session) -> str:
    for _ in range(100):
        numero = numero_service.siguiente_numero(db, Pedido, "P")
        if not db.query(Pedido.id).filter(Pedido.numero == numero).first():
            return numero
    raise ValueError("No se pudo generar un número único para el pedido")


def validar_transicion(actual: str, nuevo: str) -> None:
    permitidas = TRANSICIONES.get(actual, set())
    if nuevo not in permitidas:
        raise ValueError(f"Transición inválida: {actual} → {nuevo}")


def crear_borrador(
    db: Session,
    cliente: Cliente,
    preventista: Optional[Usuario] = None,
    origen: str = "PREVENTA",
    condicion_pago: Optional[str] = None,
    observaciones: Optional[str] = None,
    sucursal_id: int = 1,
    idempotency_key: Optional[str] = None,
    commit: bool = True,
    permitir_inactivos: bool = False,
) -> Pedido:
    """Crea un pedido vacío en BORRADOR, con numeración propia (P-...).

    ``commit=False`` deja el alta en la transacción actual para que un pedido
    offline se cree, llene y confirme todo o nada. ``idempotency_key`` permite
    reconocer reintentos sin duplicar; ``permitir_inactivos`` deja registrar un
    pedido tomado sin señal aunque el cliente o el producto se hayan dado de
    baja antes de sincronizar.
    """
    if origen not in ORIGENES:
        raise ValueError(f"Origen inválido: {origen}")
    if cliente is not None and cliente.activo is False and not permitir_inactivos:
        raise ValueError(f"{cliente.nombre} está dado de baja")
    if condicion_pago is not None and condicion_pago not in CONDICIONES_PAGO:
        raise ValueError(f"Condición de pago inválida: {condicion_pago}")

    pedido = None
    for _ in range(5):
        pedido = Pedido(
            numero=_siguiente_numero(db),
            idempotency_key=(idempotency_key or "").strip() or None,
            cliente_id=cliente.id if cliente else None,
            sucursal_id=sucursal_id,
            preventista_id=preventista.id if preventista else None,
            lista_precio_id=cliente.lista_precio_id if cliente else None,
            origen=origen,
            estado="BORRADOR",
            condicion_pago=condicion_pago,
            observaciones=observaciones,
            fecha_pedido=datetime.now(timezone.utc),
            subtotal=0.0,
            descuento=0.0,
            total=0.0,
        )
        db.add(pedido)
        try:
            if commit:
                db.commit()
                db.refresh(pedido)
            else:
                db.flush()
            break
        except IntegrityError:
            db.rollback()
            pedido = None
            # Si la clave de idempotencia ya existía, no tiene sentido probar
            # otra numeración: el reintento se resuelve en el router.
            if idempotency_key:
                break
    if pedido is None:
        raise ValueError("No se pudo crear el pedido (numeración en conflicto)")
    if not commit:
        db.refresh(pedido)
    return pedido


def _precio_item(db: Session, pedido: Pedido, producto: Producto, unidad_pedido: str) -> float:
    return precio_service.precio_para_vender(
        db, producto, unidad_pedido, lista_precio_id=pedido.lista_precio_id
    )


def _grupo_de_bulto(producto: Optional[Producto]):
    """Grupo de bulto combinable vigente del producto, si tiene."""
    if producto is None or not precio_service.venta_bulto_habilitada(producto):
        return None
    grupo = producto.grupo_bulto
    return grupo if (grupo is not None and grupo.activo) else None


def agregar_item(
    db: Session,
    pedido: Pedido,
    producto: Producto,
    cantidad: float,
    unidad_pedido: str = "unidad",
    es_bonificacion: bool = False,
    oferta_info: Optional[str] = None,
    commit: bool = True,
    precio_unitario: Optional[float] = None,
    permitir_inactivos: bool = False,
) -> PedidoItem:
    """Agrega un ítem al borrador, congela el precio y recalcula promos.

    ``precio_unitario`` congela un precio tomado sin señal (pedido offline);
    si no viene, se usa la lista vigente. ``permitir_inactivos`` acepta un
    producto dado de baja después de haber sido cargado en el teléfono.
    """
    _tomar_borrador(db, pedido)
    if producto.activo is False and not permitir_inactivos:
        raise ValueError(f"{producto.nombre} está dado de baja")
    cantidad = float(cantidad)
    if cantidad <= 0:
        raise ValueError("La cantidad debe ser mayor a 0")
    unidad = _unidad(unidad_pedido)
    if not es_bonificacion:
        precio_service.validar_tipo_venta(producto, unidad)
        if unidad == "bulto" and _grupo_de_bulto(producto):
            # Igual que Autoventa: lo que se combina va en unidades sueltas y el
            # precio de bulto entra como descuento al completar el grupo.
            cantidad *= float(producto.unidades_por_bulto or 1) or 1.0
            unidad = "unidad"
    if es_bonificacion:
        precio = 0.0
    elif precio_unitario is not None:
        precio = float(precio_unitario)
        if not (precio >= 0) or precio != precio or precio == float("inf"):
            raise ValueError("El precio del ítem no es válido")
    else:
        precio = _precio_item(db, pedido, producto, unidad)
        # Tocar "+1" varias veces suma en el mismo renglón.
        repetido = db.query(PedidoItem).filter(
            PedidoItem.pedido_id == pedido.id,
            PedidoItem.producto_id == producto.id,
            PedidoItem.unidad_pedido == unidad,
            PedidoItem.es_bonificacion == False,
            PedidoItem.precio_unitario == precio,
        ).first()
        if repetido is not None:
            return editar_item(db, pedido, repetido, cantidad=float(repetido.cantidad) + cantidad,
                               commit=commit)

    item = PedidoItem(
        pedido_id=pedido.id,
        producto_id=producto.id,
        unidad_pedido=unidad,
        cantidad=cantidad,
        precio_unitario=precio,
        descuento=0.0,
        subtotal=_redondear(cantidad * precio),
        es_bonificacion=es_bonificacion,
        oferta_info=oferta_info,
        cantidad_entregada=0.0,
        created_at=datetime.now(timezone.utc),
    )
    db.add(item)
    db.flush()
    if not es_bonificacion:
        aplicar_promos(db, pedido)
    recalcular_totales(db, pedido)
    if commit:
        db.commit()
        db.refresh(item)
    return item


def _tomar_pedido(db: Session, pedido: Pedido) -> None:
    """Toma el pedido para modificarlo y lo relee.

    La escritura inicial hace esperar a otro cambio simultáneo: sin esto, dos
    toques seguidos en "+1" leían la misma cantidad y se perdía uno.
    """
    db.flush()
    db.query(Pedido).filter(Pedido.id == pedido.id).update(
        {"updated_at": datetime.now(timezone.utc)}, synchronize_session=False
    )
    db.refresh(pedido)
    db.expire(pedido, ["items"])


def _tomar_borrador(db: Session, pedido: Pedido) -> None:
    _tomar_pedido(db, pedido)
    _exigir_borrador(pedido)


def _exigir_borrador(pedido: Pedido) -> None:
    if pedido.estado != "BORRADOR":
        raise ValueError("Solo se puede modificar un pedido en estado Nuevo")


def _descuentos_de_bulto(db: Session, pedido: Pedido, items, productos) -> dict:
    """Descuento por bulto combinado de cada ítem y su detalle."""
    lineas = []
    for item in items:
        producto = productos.get(item.producto_id)
        grupo = _grupo_de_bulto(producto)
        if grupo is None or (item.unidad_pedido or "unidad") != "unidad":
            continue
        factor = float(producto.unidades_por_bulto or 1) or 1.0
        bulto = precio_service.resolver_precio(
            db, producto, "bulto", lista_precio_id=pedido.lista_precio_id
        )
        lineas.append({
            "linea_id": item.id,
            "producto_id": item.producto_id,
            "grupo_bulto_id": grupo.id,
            "grupo_bulto_nombre": grupo.nombre,
            "grupo_unidades": grupo.unidades_por_bulto,
            "cantidad_base": item.cantidad,
            "precio_unidad": item.precio_unitario,
            "precio_bulto_unidad": round(bulto / factor, 6),
        })
    calculo = bulto_service.calcular(lineas)
    partes = {lid: linea["descuento"] for lid, linea in calculo["lineas"].items()}
    # Los centavos del redondeo por renglón van al último, para que la suma dé
    # exactamente el descuento del grupo.
    if partes:
        ultimo = list(partes)[-1]
        partes[ultimo] = _redondear(partes[ultimo] + calculo["descuento"] - sum(partes.values()))
    return {"partes": partes, "detalle": calculo["detalle"]}


def aplicar_promos(db: Session, pedido: Pedido) -> None:
    """Recalcula descuentos y bonificaciones del borrador.

    Primero el bulto combinado (grupos) y sobre ese importe las ofertas, con
    las mismas reglas que Autoventa (`bulto_service` y `promo_service`).
    Idempotente: borra las bonificaciones automáticas y las vuelve a generar.
    """
    if pedido.estado != "BORRADOR":
        return

    # La lista puede venir cargada de antes, sin el renglón recién agregado.
    db.flush()
    db.expire(pedido, ["items"])
    regulares = [i for i in pedido.items if not i.es_bonificacion]
    for item in list(pedido.items):
        if item.es_bonificacion:
            db.delete(item)
    db.flush()

    ids = {i.producto_id for i in regulares}
    productos = {p.id: p for p in db.query(Producto).filter(Producto.id.in_(ids)).all()} if ids else {}
    bulto = _descuentos_de_bulto(db, pedido, regulares, productos)

    lineas = []
    for item in regulares:
        producto = productos.get(item.producto_id)
        bruto = _redondear((item.cantidad or 0) * (item.precio_unitario or 0))
        lineas.append({
            "linea_id": item.id,
            "producto_id": item.producto_id,
            "nombre": producto.nombre if producto else None,
            "unidad": item.unidad_pedido or "unidad",
            "cantidad": item.cantidad,
            "factor": producto.unidades_por_bulto if producto else 1,
            "solo_bulto": bool(producto) and not precio_service.venta_unidad_habilitada(producto),
            "neto": bruto - bulto["partes"].get(item.id, 0.0),
        })
    promos = promo_service.calcular(lineas, promo_service.ofertas_por_producto(db, ids))

    for item in regulares:
        promo = promos["lineas"].get(item.id) or {}
        bruto = _redondear((item.cantidad or 0) * (item.precio_unitario or 0))
        item.descuento = _redondear(bulto["partes"].get(item.id, 0.0) + promo.get("descuento", 0.0))
        item.oferta_info = promo.get("info")
        item.subtotal = _redondear(bruto - item.descuento)
    for bonif in promos["bonificaciones"]:
        db.add(PedidoItem(
            pedido_id=pedido.id,
            producto_id=bonif["producto_id"],
            unidad_pedido=bonif["unidad"],
            cantidad=bonif["cantidad"],
            precio_unitario=0.0,
            descuento=0.0,
            subtotal=0.0,
            es_bonificacion=True,
            oferta_info=bonif["info"],
            cantidad_entregada=0.0,
            created_at=datetime.now(timezone.utc),
        ))
    pedido.descuento_detalle = (bulto["detalle"] + promos["detalle"]) or None
    db.flush()


def recalcular_totales(db: Session, pedido: Pedido) -> None:
    """Subtotal (bruto), descuento y total del pedido."""
    bruto = 0.0
    descuento = 0.0
    for item in pedido.items:
        if item.es_bonificacion:
            continue
        bruto += _redondear((item.cantidad or 0) * (item.precio_unitario or 0))
        descuento += float(item.descuento or 0)
    pedido.subtotal = _redondear(bruto)
    pedido.descuento = _redondear(descuento)
    pedido.total = _redondear(bruto - descuento)
    db.flush()


def editar_item(
    db: Session,
    pedido: Pedido,
    item: PedidoItem,
    cantidad: Optional[float] = None,
    unidad_pedido: Optional[str] = None,
    commit: bool = True,
) -> PedidoItem:
    _tomar_borrador(db, pedido)
    if item.es_bonificacion:
        raise ValueError("No se puede editar un ítem bonificado")
    if cantidad is not None:
        cantidad = float(cantidad)
        if cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a 0")
        item.cantidad = cantidad
    if unidad_pedido is not None:
        nueva_unidad = _unidad(unidad_pedido)
        if nueva_unidad != item.unidad_pedido:
            producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
            precio_service.validar_tipo_venta(producto, nueva_unidad)
            if nueva_unidad == "bulto" and _grupo_de_bulto(producto):
                item.cantidad = float(item.cantidad) * (float(producto.unidades_por_bulto or 1) or 1.0)
                nueva_unidad = "unidad"
            item.unidad_pedido = nueva_unidad
            item.precio_unitario = _precio_item(db, pedido, producto, nueva_unidad)
    aplicar_promos(db, pedido)
    recalcular_totales(db, pedido)
    if commit:
        db.commit()
        db.refresh(item)
    return item


def eliminar_item(db: Session, pedido: Pedido, item: PedidoItem) -> None:
    _tomar_borrador(db, pedido)
    era_regular = not item.es_bonificacion
    db.delete(item)
    db.flush()
    db.expire(pedido, ["items"])
    if era_regular:
        aplicar_promos(db, pedido)
    recalcular_totales(db, pedido)
    db.commit()


def _base_por_producto(db: Session, pedido: Pedido) -> Dict[int, float]:
    """Cantidad en unidades base que suma el pedido, por producto."""
    totales: Dict[int, float] = {}
    for item in pedido.items:
        factor = 1.0
        if (item.unidad_pedido or "unidad") == "bulto":
            producto = db.query(Producto).filter(Producto.id == item.producto_id).first()
            factor = float((producto.unidades_por_bulto if producto else 1) or 1)
        totales[item.producto_id] = totales.get(item.producto_id, 0.0) + float(item.cantidad or 0) * factor
    return totales


def warnings_stock(db: Session, pedido: Pedido) -> List[str]:
    """Faltantes de stock del pedido (sin cambiar estado ni reservar nada)."""
    warnings: List[str] = []
    base = _base_por_producto(db, pedido)
    disp = stock_service.disponible_bulk(db, list(base.keys()))
    for producto_id, cantidad in base.items():
        disponible, _proyectado = disp.get(producto_id, (0.0, 0.0))
        restante = disponible - cantidad
        if restante < -1e-6:
            producto = db.query(Producto).filter(Producto.id == producto_id).first()
            if producto is not None and producto.controla_stock is False:
                continue
            nombre = producto.nombre if producto else f"producto {producto_id}"
            warnings.append(
                f"Stock insuficiente de {nombre}: disponible {disponible:g}, "
                f"el pedido lleva {cantidad:g}. Se puede confirmar igual."
            )
    return warnings


def previsualizar_confirmacion(db: Session, pedido: Pedido) -> List[str]:
    """Warnings que aparecerían al confirmar, sin cambiar el estado ni reservar."""
    recalcular_totales(db, pedido)
    warnings: List[str] = warnings_stock(db, pedido)

    cliente = db.query(Cliente).filter(Cliente.id == pedido.cliente_id).first() if pedido.cliente_id else None
    if cliente and (cliente.limite_credito or 0) > 0:
        saldo = float(cliente.saldo_cta_corriente or 0)
        nuevo_saldo = saldo + float(pedido.total or 0)
        if pedido.condicion_pago != "CUENTA_CORRIENTE":
            # Este pedido se paga: solo importa si ya venía pasado del límite.
            if saldo > float(cliente.limite_credito):
                warnings.append(
                    f"El cliente ya debe {saldo:.2f}, más que su límite de crédito "
                    f"({float(cliente.limite_credito):.2f}). Se puede confirmar igual."
                )
        elif nuevo_saldo > float(cliente.limite_credito):
            warnings.append(
                f"Cuenta corriente: el cliente supera el límite de crédito "
                f"(saldo + pedido = {nuevo_saldo:.2f} > {float(cliente.limite_credito):.2f}). "
                "Se puede confirmar igual."
            )
    return warnings


def confirmar(
    db: Session,
    pedido: Pedido,
    lat=None,
    lng=None,
    fecha_visita=None,
) -> Tuple[Pedido, List[str]]:
    """Confirma el pedido: reserva ATP, controla crédito y crea la visita.

    Idempotente: si ya está CONFIRMADO devuelve el pedido sin volver a transicionar.
    Nunca toca stock ni caja. ``fecha_visita`` conserva la hora real de un
    pedido confirmado sin señal al sincronizarlo.
    """
    _tomar_pedido(db, pedido)
    if pedido.estado == "CONFIRMADO":
        db.commit()
        return pedido, []
    if pedido.estado != "BORRADOR":
        raise ValueError(f"No se puede confirmar un pedido en estado {pedido.estado}")

    recalcular_totales(db, pedido)
    if not pedido.items:
        raise ValueError("El pedido no tiene ítems")

    warnings = previsualizar_confirmacion(db, pedido)

    if lat is not None:
        pedido.lat_captura = lat
    if lng is not None:
        pedido.lng_captura = lng

    validar_transicion(pedido.estado, "CONFIRMADO")
    pedido.estado = "CONFIRMADO"
    db.flush()

    cliente = db.query(Cliente).filter(Cliente.id == pedido.cliente_id).first() if pedido.cliente_id else None
    # Un pedido reabierto y vuelto a confirmar es la misma visita.
    ya_visitado = db.query(VisitaCliente.id).filter(VisitaCliente.pedido_id == pedido.id).first()
    if pedido.preventista_id and cliente and ya_visitado is None:
        db.add(VisitaCliente(
            cliente_id=cliente.id,
            usuario_id=pedido.preventista_id,
            fecha=normalizar_fecha_visita(fecha_visita),
            resultado="COMPRO",
            pedido_id=pedido.id,
            lat=pedido.lat_captura,
            lng=pedido.lng_captura,
        ))

    db.commit()
    db.refresh(pedido)
    return pedido, warnings


def reabrir(db: Session, pedido: Pedido) -> Pedido:
    """Vuelve un pedido confirmado a Nuevos para corregirlo.

    Mientras está abierto no reserva stock; al confirmarlo se reserva de nuevo.
    """
    _tomar_pedido(db, pedido)
    if pedido.estado == "BORRADOR":
        db.commit()
        return pedido
    if pedido.estado != "CONFIRMADO":
        raise ValueError(
            "El pedido ya se preparó: volvelo a Confirmado antes de modificarlo"
            if pedido.estado == "PREPARADO"
            else f"No se puede modificar un pedido en estado {pedido.estado}"
        )
    _validar_sin_reparto_activo(db, pedido, "modificarlo")
    pedido.estado = "BORRADOR"
    pedido.remito_impreso = False  # el que se imprimió ya no va a coincidir
    db.commit()
    db.refresh(pedido)
    return pedido


def _validar_sin_reparto_activo(db: Session, pedido: Pedido, accion: str) -> None:
    """Un pedido en un reparto activo se maneja desde Repartos, no desde Pipeline."""
    from app.services import reparto_service

    parada = reparto_service.reparto_activo_de_pedido(db, pedido.id)
    if parada is None:
        return
    estado_reparto = parada.reparto.estado if parada.reparto else "activo"
    raise ValueError(
        f"El pedido {pedido.numero} está en el reparto #{parada.reparto_id} "
        f"({estado_reparto}). Quitalo desde Repartos antes de {accion}."
    )


def liberar_anticipo(db: Session, pedido: Pedido) -> float:
    """Lo pagado por adelantado que el pedido no usó queda a favor del cliente."""
    sobra = round(float(pedido.anticipo or 0), 2)
    pedido.anticipo = 0.0
    if sobra <= 0:
        return 0.0
    cliente = db.query(Cliente).filter(Cliente.id == pedido.cliente_id).first()
    if cliente is not None:
        cliente.saldo_cta_corriente = round(float(cliente.saldo_cta_corriente or 0) - sobra, 2)
    return sobra


def anular(db: Session, pedido: Pedido, motivo: Optional[str] = None) -> Pedido:
    _tomar_pedido(db, pedido)
    if pedido.estado == "ANULADO":
        db.commit()
        return pedido
    _validar_sin_reparto_activo(db, pedido, "anularlo")
    validar_transicion(pedido.estado, "ANULADO")
    pedido.estado = "ANULADO"
    liberar_anticipo(db, pedido)
    if motivo:
        previo = (pedido.observaciones or "").strip()
        pedido.observaciones = (previo + f"\nAnulado: {motivo}").strip()
    db.commit()
    db.refresh(pedido)
    return pedido


def cambiar_estado(db: Session, pedido: Pedido, nuevo: str) -> Pedido:
    if pedido.estado != nuevo:
        validar_transicion(pedido.estado, nuevo)
        pedido.estado = nuevo
        db.commit()
        db.refresh(pedido)
    return pedido


def mensaje_transicion_pipeline(actual: str, nuevo: str) -> str:
    if nuevo == "EN_RUTA":
        return "El paso a En ruta se gestiona desde Repartos u Hoja de Ruta"
    if nuevo in ("ENTREGADO", "RECHAZADO", "REPROGRAMADO"):
        return f"El paso a {nuevo.title()} se gestiona desde Repartos u Hoja de Ruta"
    if actual in ("ENTREGADO", "RECHAZADO", "ANULADO"):
        return f"El pedido ya está {actual.title()} y no se puede mover"
    return f"Movimiento no permitido en el pipeline: {actual} → {nuevo}"


def mover_en_pipeline(
    db: Session,
    pedido: Pedido,
    nuevo: str,
    motivo: Optional[str] = None,
) -> Tuple[Pedido, List[str]]:
    """Mueve un pedido en el tablero respetando las reglas de negocio.

    - BORRADOR → CONFIRMADO usa `confirmar` (valida ítems, ATP/crédito y crea
      la visita; los warnings se devuelven pero no bloquean).
    - A ANULADO usa `anular` (libera el comprometido ATP).
    - CONFIRMADO → PREPARADO solo cambia el estado; ambos reservan ATP.
    - Si el pedido está en un reparto activo no se puede anular ni bajar de
      Preparado a Confirmado: primero se quita desde Repartos.
    - El resto se gestiona desde Repartos/Hoja de Ruta.
    """
    nuevo = (nuevo or "").strip().upper()
    if not nuevo:
        raise ValueError("Indicá el estado destino")
    # La pantalla puede estar vieja: se decide con el estado real.
    _tomar_pedido(db, pedido)
    actual = pedido.estado
    if nuevo == actual:
        db.commit()
        return pedido, []
    if nuevo not in TRANSICIONES_PIPELINE.get(actual, set()):
        raise ValueError(mensaje_transicion_pipeline(actual, nuevo))
    if actual == "BORRADOR" and nuevo == "CONFIRMADO":
        return confirmar(db, pedido)
    if nuevo == "ANULADO":
        return anular(db, pedido, motivo), []
    if actual == "PREPARADO" and nuevo == "CONFIRMADO":
        _validar_sin_reparto_activo(db, pedido, "volver a confirmado")
    pedido.estado = nuevo
    db.commit()
    db.refresh(pedido)
    return pedido, []


ACCIONES_LOTE_PIPELINE = ("confirmar_todos", "confirmar_con_stock", "descartar_todos")


def aplicar_lote_pipeline(
    db: Session,
    pedidos: List[Pedido],
    accion: str,
    motivo: Optional[str] = None,
) -> dict:
    """Acciones masivas sobre pedidos de la columna Nuevos (BORRADOR).

    - confirmar_todos: confirma todos los que estén en Nuevos (con o sin avisos).
    - confirmar_con_stock: confirma solo los que tienen stock para todos sus
      ítems; el resto queda en Nuevos informado en `omitidos`.
    - descartar_todos: anula los pedidos en Nuevos.

    Los pedidos que ya no están en Nuevos se informan como omitidos y no se
    tocan. Cada pedido es independiente: un error no frena a los demás.
    """
    accion = (accion or "").strip().lower()
    if accion not in ACCIONES_LOTE_PIPELINE:
        raise ValueError(f"Acción de lote inválida: {accion}")
    resumen = {
        "accion": accion,
        "confirmados": 0,
        "descartados": 0,
        "omitidos": [],
        "con_warnings": [],
        "cambios": [],
    }
    # El que entró primero tiene prioridad cuando el stock no alcanza para todos.
    for pedido in sorted(pedidos, key=lambda p: (p.fecha_pedido or datetime.min, p.id)):
        _tomar_pedido(db, pedido)
        if pedido.estado != "BORRADOR":
            db.commit()
            resumen["omitidos"].append({
                "pedido_id": pedido.id,
                "numero": pedido.numero,
                "motivo": "Ya no está en Nuevos",
            })
            continue
        if accion == "descartar_todos":
            try:
                anular(db, pedido, motivo or "Descartado en lote desde Pipeline")
                resumen["descartados"] += 1
                resumen["cambios"].append({
                    "pedido_id": pedido.id, "numero": pedido.numero,
                    "desde": "BORRADOR", "hasta": "ANULADO",
                })
            except ValueError as e:
                db.rollback()
                resumen["omitidos"].append({
                    "pedido_id": pedido.id, "numero": pedido.numero, "motivo": str(e),
                })
            continue
        if not pedido.items:
            resumen["omitidos"].append({
                "pedido_id": pedido.id,
                "numero": pedido.numero,
                "motivo": "El pedido no tiene ítems",
            })
            continue
        if accion == "confirmar_con_stock":
            faltantes = warnings_stock(db, pedido)
            if faltantes:
                resumen["omitidos"].append({
                    "pedido_id": pedido.id,
                    "numero": pedido.numero,
                    "motivo": faltantes[0].replace(" Se puede confirmar igual.", ""),
                })
                continue
        try:
            _pedido, warnings = confirmar(db, pedido)
            resumen["confirmados"] += 1
            resumen["cambios"].append({
                "pedido_id": pedido.id, "numero": pedido.numero,
                "desde": "BORRADOR", "hasta": "CONFIRMADO",
            })
            if warnings:
                resumen["con_warnings"].append({
                    "pedido_id": pedido.id,
                    "numero": pedido.numero,
                    "warnings": warnings,
                })
        except ValueError as e:
            db.rollback()
            resumen["omitidos"].append({
                "pedido_id": pedido.id, "numero": pedido.numero, "motivo": str(e),
            })
    return resumen


def marcar_remitos_impresos(db: Session, pedidos: List[Pedido], impreso: bool = True) -> List[Pedido]:
    """Marca (o desmarca) el remito impreso de los pedidos indicados.

    Devuelve solo los pedidos cuyo flag cambió, para auditar únicamente esos.
    """
    valor = bool(impreso)
    cambiados = [p for p in pedidos if bool(p.remito_impreso) != valor]
    if not cambiados:
        return []
    for p in cambiados:
        p.remito_impreso = valor
    db.commit()
    for p in cambiados:
        db.refresh(p)
    return cambiados


def normalizar_fecha_visita(fecha=None) -> datetime:
    """Normaliza la fecha de la visita a UTC (aware), preservando la hora local
    capturada offline. Si no viene, usa el momento actual."""
    if fecha is None:
        return datetime.now(timezone.utc)
    if isinstance(fecha, str):
        try:
            fecha = datetime.fromisoformat(fecha.strip().replace("Z", "+00:00"))
        except ValueError:
            raise ValueError("La fecha de la visita es inválida")
    if fecha.tzinfo is None:
        return fecha.replace(tzinfo=timezone.utc)
    return fecha.astimezone(timezone.utc)


def registrar_visita(
    db: Session,
    cliente: Cliente,
    usuario: Usuario,
    resultado: str,
    motivo_no_compra: Optional[str] = None,
    pedido: Optional[Pedido] = None,
    lat=None,
    lng=None,
    fecha=None,
    idempotency_key: Optional[str] = None,
    reparto_id: Optional[int] = None,
) -> VisitaCliente:
    if resultado not in RESULTADOS_VISITA:
        raise ValueError(f"Resultado de visita inválido: {resultado}")

    clave = (idempotency_key or "").strip() or None
    if clave:
        existente = db.query(VisitaCliente).filter(VisitaCliente.idempotency_key == clave).first()
        if existente is not None:
            return existente

    visita = VisitaCliente(
        cliente_id=cliente.id,
        usuario_id=usuario.id,
        fecha=normalizar_fecha_visita(fecha),
        resultado=resultado,
        motivo_no_compra=motivo_no_compra,
        pedido_id=pedido.id if pedido else None,
        reparto_id=reparto_id,
        idempotency_key=clave,
        lat=lat,
        lng=lng,
    )
    db.add(visita)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if clave:
            existente = db.query(VisitaCliente).filter(VisitaCliente.idempotency_key == clave).first()
            if existente is not None:
                return existente
        raise ValueError("No se pudo registrar la visita; reintentá")
    db.refresh(visita)
    return visita


def _filtros_catalogo(
    query,
    *,
    search: Optional[str] = None,
    categoria_id: Optional[int] = None,
    marca: Optional[str] = None,
    solo_stock: bool = False,
    stock_bajo: bool = False,
):
    if search:
        like = f"%{search}%"
        query = query.filter(or_(
            Producto.nombre.ilike(like),
            Producto.codigo_barras.ilike(like),
            Producto.codigo_interno.ilike(like),
            Producto.sku.ilike(like),
            Producto.marca.ilike(like),
        ))
    if categoria_id is not None:
        query = query.filter(Producto.categoria_id == categoria_id)
    if marca:
        query = query.filter(Producto.marca == marca)
    if solo_stock:
        query = query.filter(or_(
            Producto.controla_stock == False,
            Producto.stock_actual > 0,
        ))
    elif stock_bajo:
        query = query.filter(
            Producto.controla_stock == True,
            Producto.stock_actual > 0,
            Producto.stock_actual <= 10,
        )
    return query


def _catalogo_filas(db: Session, cliente: Optional[Cliente], productos) -> list:
    if not productos:
        return []

    ids = [p.id for p in productos]
    # Sin cliente (mostrar catálogo antes de elegirlo) usa la lista default.
    lista_id = cliente.lista_precio_id if cliente is not None else None
    precios = precio_service.precios_de_lista(db, ids, lista_id)
    disp = stock_service.disponible_bulk(db, ids)
    ofertas = promo_service.ofertas_por_producto(db, ids)

    filas = []
    for p in productos:
        factor = float(p.unidades_por_bulto or 1) or 1.0
        grupo = p.grupo_bulto if (p.grupo_bulto and p.grupo_bulto.activo) else None
        precio_unidad, precio_bulto = precios.get(p.id, (None, None))
        if precio_unidad is None:
            precio_unidad = float(p.precio_venta or 0)
        if precio_bulto is None:
            precio_bulto = float(precio_unidad or 0) * factor
        disponible, proyectado = disp.get(p.id, (0.0, 0.0))
        filas.append({
            "id": p.id,
            "nombre": p.nombre,
            "marca": p.marca,
            "sku": p.sku,
            "codigo_barras": p.codigo_barras,
            "codigo_interno": p.codigo_interno,
            "imagen_url": p.imagen_url,
            "categoria_id": p.categoria_id,
            "categoria_nombre": p.categoria.nombre if p.categoria else None,
            "categoria_color": p.categoria.color if p.categoria else None,
            "grupo_bulto_id": grupo.id if grupo else None,
            "grupo_bulto_nombre": grupo.nombre if grupo else None,
            "grupo_bulto_unidades": (
                int(grupo.unidades_por_bulto) if grupo else None
            ),
            "tipo_venta": p.tipo_venta,
            "venta_unidad": precio_service.venta_unidad_habilitada(p),
            "venta_bulto": precio_service.venta_bulto_habilitada(p),
            "unidades_por_bulto": factor,
            "precio_unidad": _redondear(precio_unidad),
            "precio_bulto": _redondear(precio_bulto),
            "precio_bulto_unidad": round(float(precio_bulto or 0) / factor, 6),
            "disponible": None if p.controla_stock is False else _redondear(disponible),
            "proyectado": None if p.controla_stock is False else _redondear(proyectado),
            "controla_stock": p.controla_stock is not False,
            "ofertas": ofertas.get(p.id, []),
        })
    return filas


def catalogo_para_cliente(
    db: Session,
    cliente: Optional[Cliente],
    search: Optional[str] = None,
    limite: Optional[int] = None,
    *,
    categoria_id: Optional[int] = None,
    marca: Optional[str] = None,
    solo_stock: bool = False,
    stock_bajo: bool = False,
    orden: str = "nombre_asc",
    page: int = 1,
    page_size: int = 200,
) -> Tuple[list, int]:
    """Catálogo paginado con el precio de la lista del cliente y su stock.

    Si ``cliente`` es ``None`` (la UI muestra el catálogo antes de elegir
    cliente) se usan los precios de la lista default y el stock general.
    Devuelve ``(filas, total)``. ``limite`` queda por compatibilidad con el
    caller viejo y pisa ``page_size``.
    """
    if limite is not None:
        page_size = limite
    page = max(1, int(page or 1))
    page_size = max(1, min(200, int(page_size or 60)))

    query = _filtros_catalogo(
        db.query(Producto)
        .options(joinedload(Producto.categoria), joinedload(Producto.grupo_bulto))
        .filter(Producto.activo == True),
        search=search,
        categoria_id=categoria_id,
        marca=marca,
        solo_stock=solo_stock,
        stock_bajo=stock_bajo,
    )
    total = query.count()

    if orden in ("precio_asc", "precio_desc"):
        lista_id = precio_service._resolver_lista_id(
            db, cliente, getattr(cliente, "lista_precio_id", None)
        )
        general = precio_service.obtener_lista_default(db)

        def precio_en(id_lista):
            return (
                db.query(PrecioProducto.precio_unidad)
                .filter(
                    PrecioProducto.producto_id == Producto.id,
                    PrecioProducto.lista_precio_id == id_lista,
                    PrecioProducto.activo == True,
                )
                .limit(1)
                .correlate(Producto)
                .scalar_subquery()
            )

        precio_expr = func.coalesce(
            precio_en(lista_id), precio_en(general.id if general else None),
            Producto.precio_venta,
        )
        query = query.order_by(
            precio_expr.asc() if orden == "precio_asc" else precio_expr.desc(),
            Producto.nombre.asc(),
        )
    elif orden == "stock_desc":
        query = query.order_by(Producto.stock_actual.desc(), Producto.nombre.asc())
    elif orden == "nombre_desc":
        query = query.order_by(Producto.nombre.desc())
    else:
        termino = str(search or "").strip().lower()
        if termino:
            # El codigo interno exacto (ej. 11107) va primero aunque otro
            # producto tenga ese numero dentro del nombre o del codigo de barras.
            prioridad = case(
                (func.lower(func.coalesce(Producto.codigo_interno, "")) == termino, 0),
                (func.lower(Producto.codigo_barras) == termino, 1),
                (func.lower(func.coalesce(Producto.sku, "")) == termino, 2),
                else_=3,
            )
            query = query.order_by(prioridad, Producto.nombre.asc())
        else:
            query = query.order_by(Producto.nombre.asc())

    productos = query.offset((page - 1) * page_size).limit(page_size).all()
    return _catalogo_filas(db, cliente, productos), total


def catalogo_por_ids(db: Session, cliente: Optional[Cliente], producto_ids: List[int]) -> list:
    """Filas del catálogo para un conjunto puntual de productos (reprecio)."""
    if not producto_ids:
        return []
    productos = (
        db.query(Producto)
        .options(joinedload(Producto.categoria), joinedload(Producto.grupo_bulto))
        .filter(Producto.id.in_(producto_ids), Producto.activo == True)
        .all()
    )
    return _catalogo_filas(db, cliente, productos)


def marcas_catalogo(
    db: Session,
    *,
    search: Optional[str] = None,
    categoria_id: Optional[int] = None,
) -> list:
    """Marcas distintas del catálogo para poblar el filtro."""
    query = db.query(Producto.marca).filter(
        Producto.activo == True,
        Producto.marca.isnot(None),
        Producto.marca != "",
    )
    if search:
        like = f"%{search}%"
        query = query.filter(or_(
            Producto.nombre.ilike(like),
            Producto.codigo_barras.ilike(like),
            Producto.codigo_interno.ilike(like),
            Producto.sku.ilike(like),
            Producto.marca.ilike(like),
        ))
    if categoria_id is not None:
        query = query.filter(Producto.categoria_id == categoria_id)
    filas = query.distinct().order_by(Producto.marca.asc()).all()
    return [f[0] for f in filas]


def pedidos_colgados(db: Session, dias: int = 7) -> list:
    """Pedidos confirmados/preparados con más de `dias` sin entregar."""
    corte = datetime.now(timezone.utc) - timedelta(days=dias)
    return (
        db.query(Pedido)
        .filter(
            Pedido.estado.in_(("CONFIRMADO", "PREPARADO")),
            Pedido.fecha_pedido < corte,
        )
        .order_by(Pedido.fecha_pedido)
        .all()
    )
