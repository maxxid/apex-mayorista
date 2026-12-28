"""Router de Compras: crear, items, recibir, anular, listar."""

from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from app.database import get_db
from app.services import compra_service
from app.services import auditoria_service, edicion_rapida_service, precio_service, proveedor_pago_service
from app.schemas.common import RespuestaData, RespuestaLista
from app.auth.dependencies import get_current_user, require_role
from app.models.usuario import Usuario
from app.models.compra import Compra
from app.models.producto import Producto
from app.models.proveedor import Proveedor
from app.models.proveedor_pago import DeudaProveedor

router = APIRouter(prefix="/api/compras", tags=["Compras"])


def _compra_to_dict(c: Compra) -> dict:
    return {
        "id": c.id, "numero": c.numero,
        "proveedor_id": c.proveedor_id,
        "proveedor_nombre": c.proveedor.nombre if c.proveedor else "",
        "proveedor_telefono": c.proveedor.telefono if c.proveedor else "",
        "usuario_id": c.usuario_id,
        "sucursal_id": c.sucursal_id,
        "fecha": c.fecha.isoformat() if c.fecha else None,
        "subtotal": c.subtotal, "iva": c.iva, "total": c.total,
        "estado": c.estado, "notas": c.notas,
        "items": [
            {
                "id": i.id, "producto_id": i.producto_id,
                "producto_nombre": i.producto.nombre if i.producto else "",
                "unidades_por_bulto": (i.producto.unidades_por_bulto or 1) if i.producto else 1,
                "cantidad": i.cantidad,
                "cantidad_recibida": i.cantidad_recibida or 0,
                "pendiente_recibir": i.pendiente_recibir if hasattr(i, 'pendiente_recibir') else max(0, i.cantidad - (i.cantidad_recibida or 0)),
                "precio_unitario": i.precio_unitario,
                "subtotal": i.subtotal,
            }
            for i in (c.items or [])
        ],
        "created_at": c.created_at.isoformat() if c.created_at else None,
    }


class CompraCreate(BaseModel):
    proveedor_id: int
    sucursal_id: int = 1
    notas: Optional[str] = None
    recibir_directo: bool = False
    items: Optional[List[dict]] = Field(default_factory=list, description="Lista de items: {codigo_barras, producto, cantidad, precio, categoria_id, sector_id, vencimiento}")
    # Si la mercadería se pagó con plata de la caja del día, el egreso se
    # registra al confirmar la compra: sin esto había que cargarlo a mano
    # desde Caja y el arqueo cerraba con una diferencia que no existía.
    pagar_con_caja: bool = False
    medio_pago_caja: str = Field(
        "efectivo",
        description="De qué caja sale el pago (efectivo, debito, smartpoint, ...)",
    )


class CompraItemAdd(BaseModel):
    producto_id: int
    cantidad: float = Field(..., gt=0)
    precio_unitario: float = Field(..., gt=0)


@router.get("", response_model=RespuestaLista)
def listar(
    estado: Optional[str] = Query(None),
    proveedor_id: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    compras, total = compra_service.listar_compras(
        db, estado=estado, proveedor_id=proveedor_id, page=page, page_size=page_size
    )
    return RespuestaLista(
        data=[_compra_to_dict(c) for c in compras],
        total=total, page=page, page_size=page_size,
    )


@router.get("/{compra_id}", response_model=RespuestaData)
def obtener(compra_id: int, db: Session = Depends(get_db), user: Usuario = Depends(get_current_user)):
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    return RespuestaData(data=_compra_to_dict(c))


@router.post("", response_model=RespuestaData)
def crear(
    data: CompraCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    if data.recibir_directo and not data.items:
        raise HTTPException(status_code=400, detail="Agregá al menos un producto")
    # Todo se valida antes de crear nada: un error a mitad de camino dejaba la
    # compra cargada a medias.
    if not db.query(Proveedor.id).filter(Proveedor.id == data.proveedor_id).first():
        raise HTTPException(status_code=400, detail="El proveedor no existe")
    for item_data in (data.items or []):
        _validar_item(db, item_data)

    c = compra_service.crear_compra(db, user.id, data.proveedor_id, data.sucursal_id, data.notas)

    from app.models.compra import CompraItem
    from app.services.compra_service import _recalcular_totales
    from app.services import producto_service

    vencimientos = {}
    productos_creados = 0
    precios_nuevos = []
    items_ids = []

    for item_data in (data.items or []):
        codigo = item_data.get("codigo_barras", "") or ""
        nombre_prod = item_data.get("producto", "") or ""
        cantidad = float(item_data.get("cantidad", 1) or 1)
        precio = float(item_data.get("precio", 0) or 0)
        categoria_id = item_data.get("categoria_id")

        if not codigo and not nombre_prod:
            continue

        producto_id = None
        prod = None
        if item_data.get("producto_id"):
            prod = db.query(Producto).filter(
                Producto.id == item_data["producto_id"], Producto.activo == True
            ).first()
        if not prod and codigo:
            # Una fila con `activo` NULL retiene el código (UNIQUE) pero no
            # aparece en ninguna lista: sin normalizarla, el alta de acá choca
            # contra el UNIQUE y la mercadería no entra.
            producto_service.normalizar_activo_nulo(db, codigo)
            # Sólo activos: pegar la mercadería a un producto borrado la manda a
            # una fila que no aparece en ninguna pantalla. Si no hay activo con
            # ese código se crea uno nuevo, y `crear_producto` le libera el
            # código al borrado que lo estuviera ocupando.
            prod = db.query(Producto).filter(
                Producto.codigo_barras == codigo, Producto.activo == True
            ).first()
        if not prod and nombre_prod:
            prod = db.query(Producto).filter(
                Producto.nombre.ilike(nombre_prod), Producto.activo == True
            ).first()

        if not prod:
            # Producto nuevo: se crea al vuelo con la categoría elegida (o General)
            nuevo_data = {"nombre": nombre_prod or (codigo or "Producto s/n")}
            if codigo:
                nuevo_data["codigo_barras"] = codigo
            if item_data.get("marca"):
                nuevo_data["marca"] = item_data.get("marca")
            if not categoria_id:
                from app.models.categoria import Categoria
                general = db.query(Categoria).filter(Categoria.nombre == "General").first()
                if not general:
                    general = Categoria(nombre="General")
                    db.add(general)
                    db.flush()
                categoria_id = general.id
            nuevo_data["categoria_id"] = categoria_id
            if precio > 0:
                nuevo_data["precio_costo"] = precio
            if item_data.get("precio_venta"):
                nuevo_data["precio_venta"] = item_data.get("precio_venta")
            nuevo_data["fuente"] = "manual"
            if item_data.get("sector_id"):
                nuevo_data["sector_id"] = item_data["sector_id"]
            if item_data.get("unidades_por_bulto"):
                nuevo_data["unidades_por_bulto"] = int(item_data["unidades_por_bulto"])
            prod = producto_service.crear_producto(db, nuevo_data)
            productos_creados += 1
            producto_id = prod.id
        elif item_data.get("cambiar_precio_venta") and data.recibir_directo:
            precios_nuevos.append((prod, float(item_data["precio_venta"])))

        # Reubicación: si al cargar se eligió sector, se aplica también a los
        # productos que ya existían (null = no tocar).
        if prod and item_data.get("sector_id"):
            prod.sector_id = item_data["sector_id"]

        if producto_id is None and prod:
            producto_id = prod.id

        if producto_id and cantidad > 0:
            subtotal = cantidad * precio
            item = CompraItem(
                compra_id=c.id,
                producto_id=producto_id,
                cantidad=cantidad,
                cantidad_recibida=0.0,
                precio_unitario=precio,
                subtotal=subtotal,
            )
            db.add(item)
            db.flush()
            items_ids.append(item.id)
            venc = item_data.get("vencimiento")
            if venc:
                vencimientos[str(item.id)] = venc
            prod.stock_transito = (prod.stock_transito or 0) + cantidad

    db.flush()
    _recalcular_totales(db, c)
    db.commit()
    db.refresh(c)

    if data.recibir_directo and items_ids:
        c = compra_service.recibir_compra(
            db, c, user.id, cantidades=None, vencimientos=vencimientos
        )

    con_precio_bulto = []
    for prod, precio_nuevo in precios_nuevos:
        campos = edicion_rapida_service.completar_precios(db, prod, {"precio_unidad": precio_nuevo})
        producto_service.actualizar_producto(db, prod, campos)
        if precio_service.precios_default_por_producto(db, [prod.id]).get(prod.id, (None, None))[1]:
            con_precio_bulto.append(prod.nombre)

    pago = None
    if data.pagar_con_caja and c.estado == "pendiente":
        msg_pago = " · el pago se registra cuando llegue la mercadería"
    elif data.pagar_con_caja:
        pago = _registrar_pago_de_compra(db, c, data, user)
        if pago is None:
            msg_pago = " · no se registró el pago: la caja no está abierta"
        else:
            msg_pago = f" · pagado ${pago.monto:,.2f} desde {data.medio_pago_caja}"
    else:
        msg_pago = ""

    msg = f"Compra {c.numero} creada"
    if data.recibir_directo and c.estado == "recibida":
        msg = f"Compra {c.numero} recibida"
    if productos_creados:
        msg += f" · {productos_creados} producto(s) nuevo(s)"
    if precios_nuevos:
        msg += f" · {len(precios_nuevos)} precio(s) de venta actualizado(s)"
    if con_precio_bulto:
        msg += f" · revisá el precio por bulto de: {', '.join(con_precio_bulto)}"
    msg += msg_pago

    return RespuestaData(data=_compra_to_dict(c), message=msg)


def _validar_item(db: Session, item: dict) -> None:
    nombre = item.get("producto") or item.get("codigo_barras") or "un producto"
    try:
        cantidad = float(item.get("cantidad", 1))
        precio = float(item.get("precio") or 0)
        venta = float(item.get("precio_venta") or 0)
        por_bulto = float(item.get("unidades_por_bulto") or 1)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"Revisá la cantidad y el precio de {nombre}")
    if not 0 < cantidad < 1e9:
        raise HTTPException(status_code=400, detail=f"La cantidad de {nombre} tiene que ser mayor a 0")
    if not 0 <= precio < 1e12 or not 0 <= venta < 1e12:
        raise HTTPException(status_code=400, detail=f"El precio de {nombre} no puede ser negativo")
    if por_bulto < 1 or por_bulto != int(por_bulto):
        raise HTTPException(status_code=400, detail=f"Revisá las unidades por bulto de {nombre}")
    if item.get("cambiar_precio_venta") and venta <= 0:
        raise HTTPException(status_code=400, detail=f"El precio de venta de {nombre} tiene que ser mayor a 0")


def _registrar_pago_de_compra(db: Session, c: Compra, data: CompraCreate, user: Usuario):
    """Registra el egreso de caja por la mercadería cargada.

    La caja tiene que estar abierta: un pago sin sesión no se puede arquear y
    dejaría el cajón con una diferencia que nadie puede explicar. Si no lo está,
    la compra se guarda igual y se avisa, en vez de perder la carga.
    """
    from app.services import caja_service

    if not caja_service.caja_abierta(db, data.sucursal_id):
        return None
    if not c.total or c.total <= 0:
        return None

    detalle = f"Compra {c.numero}" if c.numero else "Mercadería"
    if data.notas:
        detalle += f" — {data.notas[:80]}"

    # Se aplica a la deuda de esta compra: si no, quedaba pagada en la caja y
    # debiéndose en la cuenta del proveedor.
    deuda = db.query(DeudaProveedor).filter(DeudaProveedor.compra_id == c.id).first()
    pago = proveedor_pago_service.registrar_pago(
        db,
        c.proveedor_id,
        float(c.total),
        user.id,
        medio_pago=data.medio_pago_caja,
        deuda_id=deuda.id if deuda else None,
        descripcion=detalle,
        sucursal_id=data.sucursal_id,
    )
    db.commit()
    auditoria_service.registrar(db, user.id, "pago_proveedor_caja", None, None, {
        "movimiento_id": pago.movimiento_caja_id,
        "monto": pago.monto,
        "proveedor_id": c.proveedor_id,
        "compra_id": c.id,
        "medio_pago": data.medio_pago_caja,
        "origen": "compras",
    })
    return pago


@router.post("/{compra_id}/items", response_model=RespuestaData)
def agregar_item(
    compra_id: int,
    data: CompraItemAdd,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    try:
        item = compra_service.agregar_item(db, c, data.producto_id, data.cantidad, data.precio_unitario)
        db.refresh(c)
        return RespuestaData(
            data={"item_id": item.id, "subtotal": item.subtotal, "compra_subtotal": c.subtotal},
            message="Ítem agregado",
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/{compra_id}/items/{item_id}", response_model=RespuestaData)
def quitar_item(
    compra_id: int, item_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    try:
        compra_service.quitar_item(db, c, item_id)
        db.refresh(c)
        return RespuestaData(data={"compra_subtotal": c.subtotal}, message="Ítem quitado")
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{compra_id}/recibir", response_model=RespuestaData)
def recibir(
    compra_id: int,
    data: Optional[dict] = None,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Recibe la mercadería. Opcional: pasar 'cantidades' y/o 'vencimientos' por item_id.

    Ejemplo body:
        {
          "cantidades": {"1": 50, "2": 30},
          "vencimientos": {"1": "2026-12-15T00:00:00", "2": null}
        }
    """
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    try:
        cantidades = (data or {}).get("cantidades", None)
        vencimientos = (data or {}).get("vencimientos", None)
        c = compra_service.recibir_compra(
            db, c, user.id, cantidades=cantidades, vencimientos=vencimientos
        )
        return RespuestaData(data=_compra_to_dict(c), message=(
            f"Compra {c.numero} recibida" if c.estado == "recibida"
            else f"Recepción parcial de {c.numero} registrada"
        ))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/{compra_id}/anular", response_model=RespuestaData)
def anular(
    compra_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    try:
        era_parcial = c.estado == "parcial"
        c = compra_service.anular_compra(db, c, user.id)
        auditoria_service.registrar(db, user.id, "anular_compra", None, None, {
            "compra_id": c.id, "numero": c.numero, "solo_faltante": era_parcial,
        })
        return RespuestaData(data=_compra_to_dict(c), message=(
            f"Se canceló lo que faltaba de {c.numero}" if era_parcial else f"Compra {c.numero} anulada"
        ))
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))


class ComentarioRequest(BaseModel):
    texto: str = Field(..., min_length=1, max_length=500)


@router.post("/{compra_id}/comentario", response_model=RespuestaData)
def agregar_comentario(
    compra_id: int,
    data: ComentarioRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "cajero")),
):
    """Agrega un comentario con fecha/hora a la compra. Se concatena al historial."""
    c = compra_service.obtener_compra(db, compra_id)
    if not c: raise HTTPException(status_code=404, detail="Compra no encontrada")
    from datetime import datetime, timezone
    ahora = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M")
    entrada = f"[{ahora}] {user.nombre}: {data.texto}"
    if c.notas:
        c.notas = c.notas + "\n" + entrada
    else:
        c.notas = entrada
    db.commit()
    db.refresh(c)
    return RespuestaData(data={"notas": c.notas}, message="Comentario agregado")
