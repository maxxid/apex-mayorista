"""Servicio de Productos: CRUD + lógica de negocio."""

from typing import Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from app.models.producto import Producto, producto_proveedor
from app.models.categoria import Categoria
from app.models.lote import Lote
from app.services.texto_service import normalizar_producto_campos, title_case_es


def _suma_lotes_activos(db: Session, producto_id: int) -> float:
    """Suma de cantidad_actual de los lotes activos de un producto."""
    total = (
        db.query(func.coalesce(func.sum(Lote.cantidad_actual), 0.0))
        .filter(Lote.producto_id == producto_id, Lote.activo == True)
        .scalar()
    )
    return float(total or 0)


def listar_productos(
    db: Session,
    search: Optional[str] = None,
    categoria_id: Optional[int] = None,
    grupo_bulto_id: Optional[int] = None,
    solo_activos: bool = True,
    page: int = 1,
    page_size: int = 50,
) -> tuple[List[Producto], int]:
    """Lista productos con filtros y paginación."""
    query = db.query(Producto)

    if solo_activos:
        query = query.filter(Producto.activo == True)

    if search:
        like = f"%{search}%"
        query = query.filter(
            or_(
                Producto.nombre.ilike(like),
                Producto.codigo_barras.ilike(like),
                Producto.codigo_interno.ilike(like),
                Producto.marca.ilike(like),
            )
        )

    if categoria_id:
        query = query.filter(Producto.categoria_id == categoria_id)

    if grupo_bulto_id is not None:
        query = query.filter(Producto.grupo_bulto_id == grupo_bulto_id)

    total = query.count()
    productos = (
        query.order_by(Producto.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    # El stock siempre es la suma de los lotes activos, nunca un dato editable.
    if productos:
        ids = [p.id for p in productos]
        sumas = dict(
            db.query(Lote.producto_id, func.sum(Lote.cantidad_actual))
            .filter(Lote.producto_id.in_(ids), Lote.activo == True)
            .group_by(Lote.producto_id)
            .all()
        )
        provs = {}
        for pid, prov_id in db.query(
            producto_proveedor.c.producto_id, producto_proveedor.c.proveedor_id
        ).filter(producto_proveedor.c.producto_id.in_(ids)).all():
            provs.setdefault(pid, []).append(prov_id)
        for p in productos:
            p.stock_actual = float(sumas.get(p.id, 0) or 0)
            p.proveedor_ids = provs.get(p.id, [])
        from app.services import precio_service
        precio_service.adjuntar_precios_default(db, productos)

    return productos, total


def obtener_producto(db: Session, producto_id: int) -> Optional[Producto]:
    """Obtiene un producto por ID."""
    return db.query(Producto).filter(Producto.id == producto_id).first()


def obtener_por_barcode(db: Session, codigo_barras: str, solo_activos: bool = True) -> Optional[Producto]:
    """Obtiene un producto por código de barras.

    Por defecto sólo los activos: un producto borrado no se ve en ninguna
    pantalla, y si el lookup lo devolvía igual, el dueño terminaba viendo
    "origen: demo" sobre un producto que ni aparecía en su lista.
    """
    query = db.query(Producto).filter(Producto.codigo_barras == codigo_barras)
    if solo_activos:
        query = query.filter(Producto.activo == True)
    return query.first()


def liberar_codigo_de_borrados(db: Session, codigo_barras: str) -> Optional[Producto]:
    """Le saca el código de barras a un producto borrado para que lo use uno nuevo.

    Al "eliminar" un producto sólo se pone `activo = False`: la fila sigue ahí
    con su historial (lotes, compras, ventas) y **con el código de barras, que
    es UNIQUE**. Resultado: nadie lo ve en ninguna pantalla, pero tampoco se
    puede crear otro producto con ese código — que es exactamente lo que le
    pasó al dueño con el `7790895000997` (un dato demo cargado en el arranque
    y borrado después, que igual le bloqueaba la carga).

    Acá el borrado pierde el código (queda `codigo-borrado-id`: único y deja el
    rastro de cuál tenía) y el producto nuevo se queda con el real.

    La condición es `activo == False` (el borrado real) y no `isnot(True)`:
    una fila con `activo` en NULL no está borrada, sólo se quedó sin estado, y
    los caminos de alta la normalizan antes (ver `normalizar_activo_nulo`). Si
    se la tratara como borrada, se le cambiaría el código y el producto real
    seguiría invisible mientras se crea un duplicado.
    """
    viejo = (
        db.query(Producto)
        .filter(Producto.codigo_barras == codigo_barras, Producto.activo == False)
        .first()
    )
    if not viejo:
        return None
    sufijo = f"-borrado-{viejo.id}"
    viejo.codigo_barras = codigo_barras[:50 - len(sufijo)] + sufijo
    db.flush()
    return viejo


def normalizar_activo_nulo(db: Session, codigo_barras: Optional[str] = None) -> int:
    """Pone en `activo = True` las filas que quedaron sin estado.

    El DDL de `productos` se creó con `activo BOOLEAN` **nullable y sin
    default** (`create_all` de una columna con `default=True` de Python no
    escribe DEFAULT en el DDL). Una fila insertada por SQL crudo, un restore o
    el arranque viejo quedó con `activo = NULL`, y eso la deja en un limbo:
    todos los listados filtran `activo == True` (no aparece en Productos, ni en
    el POS, ni en el buscador) pero el UNIQUE de `codigo_barras` la sigue
    contando, así que al darlo de alta el sistema responde "ya existe".

    NULL no es lo mismo que `activo = False`: el soft delete de la app siempre
    escribe 0, así que un NULL es "nunca se le puso estado", no "se borró". Se
    normaliza a activo para que vuelva a las pantallas y se pueda editar o
    borrar de verdad.

    Con `codigo_barras` normaliza sólo esa fila (lo que necesita el alta, sin
    recorrer la tabla); sin él, todas (barrido del arranque).

    No hace commit: el UPDATE se ejecuta en la transacción del caller, que ya
    commitea al final (y en Compras eso importa, porque el alta del producto
    corre dentro de la misma transacción que la compra).

    También completa `ia_analizado` si quedó en NULL: es una columna con la
    misma historia (nullable, sin default) y `ProductoOut` la exige bool. Sin
    esto, la fila que se acaba de devolver al catálogo rompería el listado
    entero con un error de validación.
    """
    query = db.query(Producto).filter(Producto.activo.is_(None))
    if codigo_barras is not None:
        query = query.filter(Producto.codigo_barras == codigo_barras)
    return int(
        query.update(
            {
                Producto.activo: True,
                Producto.ia_analizado: func.coalesce(Producto.ia_analizado, False),
            },
            synchronize_session="fetch",
        )
        or 0
    )


def _generar_codigo_barras(db: Session) -> str:
    """Arma el siguiente codigo interno (MAN-XXXXXXXXXX) para un producto sin codigo real.

    codigo_barras es NOT NULL y UNIQUE: escribir "" en dos productos revienta la
    BD. Por eso un producto sin codigo recibe siempre uno generado aca.
    """
    existing = db.query(Producto).filter(
        Producto.codigo_barras.like("MAN-%")
    ).order_by(Producto.id.desc()).first()
    seq = 1
    if existing and existing.codigo_barras:
        try:
            seq = int(existing.codigo_barras.split("-")[1]) + 1
        except (ValueError, IndexError):
            pass
    return f"MAN-{seq:010d}"


def resolver_grupo_etiqueta(db: Session, nombre: Optional[str]) -> Optional[str]:
    """Limpia el nombre de un grupo de etiqueta y reusa la grafía de uno existente.

    "ades 1 l" y "Ades 1 L" son el mismo grupo: se guarda siempre como el primero
    que se cargó, así no se parten las variantes por una mayúscula.
    """
    limpio = " ".join((nombre or "").split())[:100]
    if not limpio:
        return None
    clave = limpio.lower()
    for (existente,) in db.query(Producto.grupo_etiqueta).filter(
        Producto.grupo_etiqueta.isnot(None)
    ).distinct().all():
        if existente and existente.strip().lower() == clave:
            return existente
    return limpio


def crear_producto(db: Session, data: dict) -> Producto:
    """Crea un producto nuevo con stock inicial."""
    from app.services import precio_service

    cantidad_inicial = data.pop("cantidad_inicial", 0) or data.pop("stock_actual", 0) or 0
    precio_unidad = data.pop("precio_unidad", None)
    precio_bulto = data.pop("precio_bulto", None)

    if not data.get("codigo_barras"):
        data["codigo_barras"] = _generar_codigo_barras(db)

    # Un producto borrado puede estar ocupando ese código (es UNIQUE): lo libera
    # antes del INSERT para que el alta no revierta con un 409 que nadie entiende.
    liberar_codigo_de_borrados(db, data["codigo_barras"])

    normalizar_producto_campos(data)

    # Si un cliente viejo no manda los tipos de venta, ambos quedan prendidos.
    data["venta_unidad"] = True if data.get("venta_unidad") is None else bool(data["venta_unidad"])
    data["venta_bulto"] = True if data.get("venta_bulto") is None else bool(data["venta_bulto"])
    if not data["venta_unidad"] and not data["venta_bulto"]:
        raise ValueError("Elegí al menos un tipo de venta: unitaria o por bulto")

    producto = Producto(**data)
    producto.stock_actual = cantidad_inicial
    db.add(producto)
    db.commit()
    db.refresh(producto)
    if cantidad_inicial > 0:
        from app.services import lote_service
        lote_service.crear_lote(
            db,
            producto_id=producto.id,
            codigo_lote="AJUSTE",
            cantidad=cantidad_inicial,
            notas="Stock inicial de alta",
        )
    if precio_unidad is not None or precio_bulto is not None:
        precio_service.guardar_precio(
            db, producto,
            precio_unidad=precio_unidad if precio_unidad is not None else producto.precio_venta,
            precio_bulto=precio_bulto,
        )
        db.commit()
        db.refresh(producto)
    return producto


def actualizar_producto(db: Session, producto: Producto, data: dict) -> Producto:
    """Actualiza campos de un producto existente.

    El stock NO se edita aquí: es siempre la suma de los lotes activos.
    Se ignora cualquier `stock_actual` enviado y se recalcula desde lotes.
    """
    from app.services import precio_service

    normalizar_producto_campos(data)

    # No permitir que un producto quede sin ningún tipo de venta habilitado.
    nuevo_venta_unidad = (
        data.get("venta_unidad") if data.get("venta_unidad") is not None else producto.venta_unidad
    )
    nuevo_venta_bulto = (
        data.get("venta_bulto") if data.get("venta_bulto") is not None else producto.venta_bulto
    )
    if nuevo_venta_unidad is False and nuevo_venta_bulto is False:
        raise ValueError("Elegí al menos un tipo de venta: unitaria o por bulto")
    if nuevo_venta_unidad is False and getattr(producto, "grupo_bulto_id", None):
        raise ValueError("Los productos de un grupo de bulto se venden por unidad: no se puede desactivar la venta unitaria")

    toca_precio_unidad = "precio_unidad" in data
    toca_precio_bulto = "precio_bulto" in data
    precio_unidad = data.pop("precio_unidad", None)
    precio_bulto = data.pop("precio_bulto", None)
    precio_venta_anterior = producto.precio_venta
    imagen_anterior = producto.imagen_url

    updatable = [
        "nombre", "marca", "descripcion", "codigo_barras", "precio_referencia", "precio_costo",
        "precio_venta", "precio_etiqueta", "sku", "propiedades", "fuente",
        "categoria_id", "stock_minimo", "observaciones", "fecha_vencimiento",
        "tipo_venta", "unidades_por_bulto", "precio_por_kilo", "precio_por_unidad",
        "controla_stock", "venta_unidad", "venta_bulto", "es_recarga", "etiqueta_propia",
    ]
    for field in updatable:
        if field in data and data[field] is not None:
            setattr(producto, field, data[field])

    # El grupo de bulto sí se puede desasignar con NULL.
    if "grupo_bulto_id" in data:
        producto.grupo_bulto_id = data["grupo_bulto_id"] or None

    if "grupo_etiqueta" in data:
        producto.grupo_etiqueta = resolver_grupo_etiqueta(db, data["grupo_etiqueta"])

    # Borrar el campo de codigo no deja el producto sin el: se le asigna uno
    # interno, porque la columna es NOT NULL y UNIQUE.
    if "codigo_barras" in data and not str(data["codigo_barras"] or "").strip():
        producto.codigo_barras = _generar_codigo_barras(db)

    # `activo` nunca se escribe en NULL: el DDL de la columna no tiene DEFAULT,
    # así que un `{"activo": null}` la dejaba en el limbo invisible (no aparece
    # en ninguna lista pero retiene el código de barras). Se ignora ese None y
    # el producto conserva el estado que ya tenía.
    if data.get("activo") is not None:
        producto.activo = data["activo"]

    # Fuera del loop: `sector_id` sí acepta null (quitar el sector), mientras
    # que el resto de los campos ignora los None para no pisar valores.
    if "sector_id" in data:
        producto.sector_id = data["sector_id"]

    # La imagen y el codigo interno se pueden quitar: null/"" los deja vacios.
    if "imagen_url" in data:
        valor = data.get("imagen_url")
        producto.imagen_url = str(valor).strip() if isinstance(valor, str) and valor.strip() else None
    if "codigo_interno" in data:
        valor = data.get("codigo_interno")
        producto.codigo_interno = (str(valor).strip() or None) if valor is not None else None

    producto.stock_actual = _suma_lotes_activos(db, producto.id)

    precio_venta_cambio = (
        "precio_venta" in data
        and data.get("precio_venta") is not None
        and float(data.get("precio_venta") or 0) != float(precio_venta_anterior or 0)
    )

    if toca_precio_unidad:
        # Un precio de unidad vacío significa "usar el Precio Venta".
        if precio_unidad is None:
            precio_unidad = producto.precio_venta
        precio_service.guardar_precio(
            db, producto,
            precio_unidad=precio_unidad,
            precio_bulto=precio_bulto if toca_precio_bulto else precio_service.SIN_CAMBIO,
        )
    elif toca_precio_bulto:
        # Solo se toca el bulto: el precio por unidad de la lista queda igual.
        precio_service.guardar_precio(
            db, producto,
            precio_unidad=precio_service.SIN_CAMBIO,
            precio_bulto=precio_bulto,
        )
    elif precio_venta_cambio:
        # El Precio Venta cambió sin mandar precio de lista: si el producto ya
        # tenía precio en la lista default, se sincroniza para que el cambio se
        # vea en catálogo/POS (si no hay fila, el fallback ya usa precio_venta).
        precio_service.guardar_precio(
            db, producto,
            precio_unidad=producto.precio_venta,
            precio_bulto=precio_service.SIN_CAMBIO,
        )

    db.commit()
    db.refresh(producto)
    if imagen_anterior and imagen_anterior != producto.imagen_url:
        try:
            from app.services import producto_imagen_service
            producto_imagen_service.eliminar_si_local(imagen_anterior, db)
        except Exception:
            pass
    return producto


def guardar_desde_lookup(db: Session, data: dict) -> Producto:
    """Guarda un producto desde los datos del lookup (crea o actualiza).

    Si ya existe un producto con ese código de barras, lo actualiza.
    Si no, lo crea. La cantidad va a un lote AJUSTE; el stock cache
    queda sincronizado con los lotes.
    """
    from app.services import lote_service

    cantidad = float(data.get("cantidad") or 0)
    normalizar_producto_campos(data)

    # Igual que en crear_producto: una fila con `activo` NULL no se ve en
    # ninguna lista pero retiene el código, así que el lookup creaba un
    # duplicado y dejaba la original invisible para siempre.
    normalizar_activo_nulo(db, data["codigo_barras"])

    existente = obtener_por_barcode(db, data["codigo_barras"])
    if existente:
        updatable = [
            "nombre", "marca", "descripcion", "precio_referencia",
            "imagen_url", "sku", "propiedades", "fuente",
        ]
        for field in updatable:
            if field in data and data[field]:
                setattr(existente, field, data[field])
        if data.get("precio_venta") is not None:
            existente.precio_venta = data["precio_venta"]
        if data.get("categoria"):
            cat = _obtener_o_crear_categoria(db, data["categoria"])
            existente.categoria_id = cat.id
        db.commit()
        db.refresh(existente)
        if cantidad > 0:
            lote_service.crear_lote(
                db, producto_id=existente.id, codigo_lote="AJUSTE",
                cantidad=cantidad, notas="Stock desde lookup",
            )
        existente.stock_actual = _suma_lotes_activos(db, existente.id)
        return existente
    else:
        cat_id = None
        if data.get("categoria"):
            cat = _obtener_o_crear_categoria(db, data["categoria"])
            cat_id = cat.id
        # Mismo caso que en crear_producto: un borrado puede retener el código.
        liberar_codigo_de_borrados(db, data["codigo_barras"])
        producto = Producto(
            codigo_barras=data["codigo_barras"],
            nombre=data.get("nombre", ""),
            marca=data.get("marca"),
            descripcion=data.get("descripcion"),
            precio_referencia=data.get("precio_referencia"),
            precio_venta=data.get("precio_venta"),
            imagen_url=data.get("imagen_url"),
            sku=data.get("sku"),
            propiedades=data.get("propiedades"),
            fuente=data.get("fuente", "manual"),
            categoria_id=cat_id,
            stock_actual=0,
        )
        db.add(producto)
        db.commit()
        db.refresh(producto)
        if cantidad > 0:
            lote_service.crear_lote(
                db, producto_id=producto.id, codigo_lote="AJUSTE",
                cantidad=cantidad, notas="Stock desde lookup",
            )
        producto.stock_actual = _suma_lotes_activos(db, producto.id)
        return producto


def _obtener_o_crear_categoria(db: Session, nombre: str) -> Categoria:
    """Busca una categoría por nombre o la crea si no existe.

    La comparación va contra la forma canónica: el modelo guarda title case, así
    que comparar contra el input crudo dejaba pasar una variante de casing y el
    INSERT chocaba con el unique de la columna.
    """
    nombre = title_case_es(nombre)
    cat = db.query(Categoria).filter(Categoria.nombre == nombre).first()
    if not cat:
        cat = Categoria(nombre=nombre)
        db.add(cat)
        db.commit()
        db.refresh(cat)
    return cat
