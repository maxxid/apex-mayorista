"""Router de Productos: CRUD, lookup por código de barras."""

from typing import Optional
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import func, desc
from sqlalchemy.exc import IntegrityError
from app.database import get_db
from app.schemas.producto import (
    ProductoCreate, ProductoUpdate, ProductoOut,
    ProductoLookupRequest, ProductoLookupResponse, EdicionRapidaRequest,
)
from app.schemas.producto_proveedor import (
    ProductoProveedorAsignar, ProductoProveedorUpdate,
)
from app.schemas.common import RespuestaData, RespuestaLista
from app.auth.dependencies import get_current_user, require_role
from app.models.usuario import Usuario
from app.models.producto import Producto, producto_proveedor
from app.services import producto_service
from app.services import producto_imagen_service
from app.services import precio_service
from app.services import lookup_service as lk
from app.services import stock_service
from app.services import edicion_rapida_service
from app.services import catalogo_service
from app.services import auditoria_service
from app.services import analisis_precios_service
from app.services.analisis_precios_pdf import generar_analisis_precios_pdf, ReportlabNoDisponible
from app.models.compra import Compra, CompraItem
from app.models.proveedor import Proveedor

router = APIRouter(prefix="/api/productos", tags=["Productos"])


@router.get("", response_model=RespuestaLista[ProductoOut])
def listar(
    search: Optional[str] = Query(None),
    categoria_id: Optional[int] = Query(None),
    grupo_bulto_id: Optional[int] = None,
    solo_activos: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100000),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista productos con filtros y paginación."""
    productos, total = producto_service.listar_productos(
        db, search=search, categoria_id=categoria_id,
        grupo_bulto_id=grupo_bulto_id,
        solo_activos=solo_activos, page=page, page_size=page_size,
    )
    return RespuestaLista(
        data=productos, total=total, page=page, page_size=page_size,
        message=f"{total} producto(s)"
    )


@router.get("/revision-stock", response_model=RespuestaLista)
def revision_stock(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Productos con bandera de revisión de stock (se vendieron por encima de
    lo registrado en lotes y requieren conteo/corrección manual)."""
    productos = (
        db.query(Producto)
        .filter(
            Producto.activo == True,
            Producto.flag_revision_stock == True,
        )
        .order_by(Producto.deficit_stock.desc(), Producto.nombre.asc())
        .all()
    )
    data = [
        {
            "id": p.id, "nombre": p.nombre, "codigo_barras": p.codigo_barras,
            "stock_actual": p.stock_actual,
            "deficit_stock": p.deficit_stock or 0,
        }
        for p in productos
    ]
    return RespuestaLista(
        data=data, total=len(data),
        message=f"{len(data)} producto(s) para revisar"
    )


class ResolverRevisionRequest(BaseModel):
    """Marca un producto como revisado, limpiando su bandera de stock."""
    stock_real: Optional[float] = None


@router.post("/revision-stock/{producto_id}/resolver")
def resolver_revision(
    producto_id: int,
    payload: ResolverRevisionRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Limpia la bandera de revisión. Si viene `stock_real`, ajusta el stock
    del producto a ese valor real contado (vía stock directo) antes de
    resolver."""
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    if payload.stock_real is not None:
        if payload.stock_real < 0:
            raise HTTPException(status_code=400, detail="stock_real no puede ser negativo")
        stock_actual = producto_service._suma_lotes_activos(db, producto.id)
        delta = round(payload.stock_real - stock_actual, 2)
        if abs(delta) > 1e-9:
            tipo = "entrada" if delta > 0 else "salida"
            try:
                stock_service.ajustar_stock_por_lote(
                    db,
                    producto_id=producto.id,
                    cantidad_delta=delta,
                    tipo=tipo,
                    usuario_id=user.id,
                    referencia_tipo="revision_stock",
                    notas="Conteo físico de revisión de stock",
                )
            except ValueError as e:
                raise HTTPException(status_code=400, detail=str(e))

    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    producto.flag_revision_stock = False
    producto.deficit_stock = 0.0
    db.commit()
    auditoria_service.registrar(
        db, user.id, "revision_stock_resuelta", None, None,
        {"producto_id": producto.id, "nombre": producto.nombre},
    )
    return RespuestaData(data={"id": producto.id}, message="Revisión resuelta")


@router.get("/pendientes-etiquetar", response_model=RespuestaLista)
def pendientes_etiquetar(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Productos cuyo precio_venta cambió y necesitan re-etiquetado."""
    productos = (
        db.query(Producto)
        .filter(
            Producto.activo == True,
            Producto.precio_venta.isnot(None),
            (Producto.precio_etiqueta.is_(None)) | (Producto.precio_etiqueta != Producto.precio_venta),
        )
        .all()
    )
    data = [
        {
            "id": p.id, "nombre": p.nombre, "codigo_barras": p.codigo_barras,
            "precio_venta": p.precio_venta, "precio_etiqueta": p.precio_etiqueta,
        }
        for p in productos
    ]
    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} producto(s) necesitan etiquetado")


class MarcarEtiquetadoRequest(BaseModel):
    productos_ids: list[int]


class AsignarSectorRequest(BaseModel):
    productos_ids: list[int]
    sector_id: Optional[int] = None   # None = quitar el sector


@router.post("/asignar-sector", response_model=RespuestaData)
def asignar_sector(
    data: AsignarSectorRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Asigna (o quita con sector_id null) un sector a un lote de productos."""
    from app.models.sector import Sector

    if not data.productos_ids:
        raise HTTPException(status_code=400, detail="No se indicaron productos")

    nombre_sector = None
    if data.sector_id is not None:
        sector = db.query(Sector).filter(Sector.id == data.sector_id, Sector.activo == True).first()
        if not sector:
            raise HTTPException(status_code=404, detail="Sector no encontrado")
        nombre_sector = sector.nombre

    filtro = (Producto.id.in_(data.productos_ids), Producto.activo == True)
    afectados = db.query(func.count(Producto.id)).filter(*filtro).scalar() or 0
    db.query(Producto).filter(*filtro).update(
        {"sector_id": data.sector_id}, synchronize_session=False
    )
    db.commit()

    accion = f"Sector '{nombre_sector}' asignado" if data.sector_id is not None else "Sector quitado"
    return RespuestaData(
        data={"asignados": afectados, "sector_id": data.sector_id},
        message=f"{accion} a {afectados} producto(s)",
    )


class AsignarGrupoEtiquetaRequest(BaseModel):
    productos_ids: list[int]
    grupo: Optional[str] = None   # None o vacío = sacar del grupo


class EtiquetaPropiaRequest(BaseModel):
    productos_ids: list[int]
    propia: bool = True


@router.get("/grupos-etiqueta", response_model=RespuestaData)
def listar_grupos_etiqueta(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Nombres de los grupos de etiqueta existentes (para autocompletar)."""
    nombres = sorted(
        {g.strip() for (g,) in db.query(Producto.grupo_etiqueta).filter(
            Producto.activo == True, Producto.grupo_etiqueta.isnot(None)
        ).distinct().all() if g and g.strip()},
        key=str.lower,
    )
    return RespuestaData(data=nombres, message=f"{len(nombres)} grupo(s)")


@router.post("/asignar-grupo-etiqueta", response_model=RespuestaData)
def asignar_grupo_etiqueta(
    data: AsignarGrupoEtiquetaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Agrupa productos bajo una sola etiqueta (o los saca del grupo con grupo vacío)."""
    if not data.productos_ids:
        raise HTTPException(status_code=400, detail="No se indicaron productos")

    grupo = producto_service.resolver_grupo_etiqueta(db, data.grupo)
    filtro = (Producto.id.in_(data.productos_ids), Producto.activo == True)
    afectados = db.query(func.count(Producto.id)).filter(*filtro).scalar() or 0
    db.query(Producto).filter(*filtro).update(
        {"grupo_etiqueta": grupo, "etiqueta_propia": False}, synchronize_session=False
    )
    db.commit()

    accion = f"Agrupados en '{grupo}'" if grupo else "Sacados del grupo"
    return RespuestaData(
        data={"asignados": afectados, "grupo": grupo},
        message=f"{accion}: {afectados} producto(s)",
    )


@router.post("/etiqueta-propia", response_model=RespuestaData)
def marcar_etiqueta_propia(
    data: EtiquetaPropiaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Imprime al producto con etiqueta individual aunque pertenezca a un grupo."""
    if not data.productos_ids:
        raise HTTPException(status_code=400, detail="No se indicaron productos")

    filtro = (Producto.id.in_(data.productos_ids), Producto.activo == True)
    afectados = db.query(func.count(Producto.id)).filter(*filtro).scalar() or 0
    db.query(Producto).filter(*filtro).update(
        {"etiqueta_propia": data.propia}, synchronize_session=False
    )
    db.commit()

    accion = "con etiqueta propia" if data.propia else "de vuelta en su grupo"
    return RespuestaData(
        data={"afectados": afectados, "propia": data.propia},
        message=f"{afectados} producto(s) {accion}",
    )


@router.post("/marcar-etiquetado", response_model=RespuestaData)
def marcar_etiquetado(
    data: MarcarEtiquetadoRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Marca productos como etiquetados (precio_etiqueta = precio_venta)."""
    count = 0
    for pid in data.productos_ids:
        p = db.query(Producto).filter(Producto.id == pid).first()
        if p:
            p.precio_etiqueta = p.precio_venta
            count += 1
    db.commit()
    return RespuestaData(data={"marcados": count}, message=f"{count} producto(s) marcados como etiquetados")


@router.get("/{producto_id}/info-detallada", response_model=RespuestaData)
def info_detallada_producto(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Devuelve info detallada del producto: proveedores, historial de compras, historial de ventas, stats."""
    from app.models.venta import Venta, VentaItem
    from app.models.compra import Compra, CompraItem
    from sqlalchemy import func, desc
    from datetime import datetime, timedelta, timezone
    
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    
    # Obtener proveedores con datos de relación
    proveedores_data = []
    for prov in producto.proveedores:
        rel_data = db.execute(
            producto_proveedor.select().where(
                (producto_proveedor.c.producto_id == producto_id) &
                (producto_proveedor.c.proveedor_id == prov.id)
            )
        ).first()
        
        proveedores_data.append({
            "id": prov.id,
            "nombre": prov.nombre,
            "cuit": prov.cuit,
            "telefono": prov.telefono,
            "codigo_proveedor": rel_data.codigo_proveedor if rel_data else None,
            "costo": rel_data.costo if rel_data else None,
            "plazo_entrega_dias": rel_data.plazo_entrega_dias if rel_data else None,
            "es_principal": rel_data.es_principal if rel_data else 0,
            "activo": rel_data.activo if rel_data else 1,
        })
    
    # Historial de compras (recibidas y parciales, últimas 50)
    compras = db.query(CompraItem).join(Compra).filter(
        CompraItem.producto_id == producto_id,
        Compra.estado.in_(["recibida", "parcial"])
    ).order_by(desc(Compra.fecha)).limit(50).all()

    historial_compras = []
    for ci in compras:
        c = ci.compra
        p = c.proveedor
        historial_compras.append({
            "compra_id": c.id,
            "fecha": c.fecha.isoformat() if c.fecha else None,
            "numero_orden": c.numero,
            "estado": c.estado,
            "proveedor": p.nombre if p else "—",
            "proveedor_id": p.id if p else None,
            "cantidad": float(ci.cantidad_recibida or ci.cantidad or 0),
            "precio_unitario": float(ci.precio_unitario or 0),
            "subtotal": float(ci.subtotal or 0),
        })

    # Historial de ventas (confirmadas)
    ventas_items = db.query(VentaItem).join(Venta).filter(
        VentaItem.producto_id == producto_id,
        Venta.estado == "confirmada"
    ).order_by(desc(Venta.fecha)).all()

    total_vendido = 0
    primera_venta = None
    ultima_venta = None
    ventas_por_fecha = {}
    ventas_detalle = []

    for idx, vi in enumerate(ventas_items):
        v = vi.venta
        cant = float(vi.cantidad or 0)
        total_vendido += cant
        if primera_venta is None or (v.fecha and v.fecha < primera_venta):
            primera_venta = v.fecha
        if ultima_venta is None or (v.fecha and v.fecha > ultima_venta):
            ultima_venta = v.fecha
        # Agrupar por día para calcular ventas semanales
        if v.fecha:
            dia = v.fecha.date().isoformat()
            ventas_por_fecha[dia] = ventas_por_fecha.get(dia, 0) + cant
        # Filas de detalle (últimas 50)
        if idx < 50:
            ventas_detalle.append({
                "venta_id": v.id,
                "numero": v.numero,
                "fecha": v.fecha.isoformat() if v.fecha else None,
                "cantidad": cant,
                "precio_unitario": float(vi.precio_unitario or 0),
                "subtotal": float(vi.subtotal or 0),
                "medio_pago": v.medio_pago,
            })
    
    # Calcular promedio semanal desde la primera venta hasta hoy (o última venta si no hay stock)
    promedio_semanal = 0
    if primera_venta:
        fin_periodo = ultima_venta if ultima_venta else datetime.now(timezone.utc)
        dias = (fin_periodo - primera_venta).days
        if dias > 0:
            semanas = max(1, dias / 7)
            promedio_semanal = total_vendido / semanas
    
    # Última compra
    ultima_compra = db.query(Compra).join(CompraItem).filter(
        CompraItem.producto_id == producto_id,
        Compra.estado == "recibida"
    ).order_by(desc(Compra.fecha)).first()
    
    # Última venta
    ultima_venta_item = db.query(VentaItem).join(Venta).filter(
        VentaItem.producto_id == producto_id,
        Venta.estado == "confirmada"
    ).order_by(desc(Venta.fecha)).first()
    
    return RespuestaData(
        data={
            "producto": {
                "id": producto.id,
                "codigo_barras": producto.codigo_barras,
                "codigo_interno": producto.codigo_interno,
                "nombre": producto.nombre,
                "marca": producto.marca,
                "precio_venta": producto.precio_venta,
                "precio_costo": producto.precio_costo,
                "stock_actual": producto_service._suma_lotes_activos(db, producto.id),
                "stock_minimo": producto.stock_minimo,
                "imagen_url": producto.imagen_url,
                "tipo_venta": producto.tipo_venta,
                "venta_unidad": producto.venta_unidad is not False,
                "venta_bulto": producto.venta_bulto is not False,
                "controla_stock": producto.controla_stock,
            },
            "proveedores": proveedores_data,
            "historial_compras": historial_compras,
            "historial_ventas": {
                "total_vendido": total_vendido,
                "primera_venta": primera_venta.isoformat() if primera_venta else None,
                "ultima_venta": ultima_venta.isoformat() if ultima_venta else None,
                "promedio_semanal": round(promedio_semanal, 2),
                "dias_desde_primera_venta": (datetime.now(timezone.utc) - primera_venta.replace(tzinfo=timezone.utc)).days if primera_venta else None,
                "detalle": ventas_detalle,
            },
            "ultima_compra": {
                "fecha": ultima_compra.fecha.isoformat() if ultima_compra else None,
                "numero": ultima_compra.numero if ultima_compra else None,
                "proveedor_id": ultima_compra.proveedor_id if ultima_compra else None,
            } if ultima_compra else None,
            "ultima_venta": {
                "fecha": ultima_venta_item.venta.fecha.isoformat() if ultima_venta_item and ultima_venta_item.venta else None,
                "numero": ultima_venta_item.venta.numero if ultima_venta_item and ultima_venta_item.venta else None,
                "cantidad": float(ultima_venta_item.cantidad) if ultima_venta_item else 0,
            } if ultima_venta_item else None,
        }
    )


@router.get("/stock-bajo", response_model=RespuestaLista[ProductoOut])
def productos_stock_bajo(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista productos a reponer: bajo stock mínimo o sin stock.

    Usa el mismo criterio que el Dashboard y el chip de Productos
    (stock_service.filtro_reposicion). Los productos con controla_stock=False
    quedan fuera: no se les descuenta stock.
    """
    productos = stock_service.filtro_reposicion(db.query(Producto)).order_by(
        Producto.stock_actual
    ).all()
    return RespuestaLista(
        data=productos,
        total=len(productos),
        message=f"{len(productos)} producto(s) con stock bajo",
    )


@router.get("/precios-online/{barcode}", response_model=RespuestaData)
def precios_online(
    barcode: str,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "repositor")),
):
    """Busca precios online en todas las fuentes externas para un código de barras.

    Devuelve una lista de resultados con precio, fuente y URL directa, ordenada
    de menor a mayor. Si el producto está cargado localmente, cada resultado
    incluye la diferencia contra el precio de venta propio para saber si conviene
    comprar en esa fuente.

    Gateado a los mismos roles que la tab (admin, encargado, repositor): dispara
    scraping hacia 4 sitios externos y el cajero no tiene UI para esta pantalla.
    """
    resultados = lk.comparar_precios(barcode)

    for r in resultados:
        if not r.get("url"):
            fuente = r.get("fuente", "").lower()
            if fuente == "carrefour":
                r["url"] = f"https://www.carrefour.com.ar/{barcode}?_q={barcode}&map=ft"
            elif fuente == "vea":
                r["url"] = f"https://www.vea.com.ar/{barcode}?_q={barcode}&map=ft"
            elif fuente == "masonline":
                r["url"] = f"https://www.masonline.com.ar/{barcode}?_q={barcode}&map=ft"
            elif fuente == "supercoco":
                r["url"] = f"https://supercoco.com.ar/s/?q={barcode}"

    local = producto_service.obtener_por_barcode(db, barcode)
    if local and local.precio_venta:
        for r in resultados:
            diferencia = round(float(local.precio_venta) - float(r["precio"]), 2)
            r["diferencia_vs_local"] = diferencia
            r["porcentaje_vs_local"] = (
                round(diferencia / float(r["precio"]) * 100, 1) if r["precio"] else 0.0
            )

    return RespuestaData(
        data=resultados,
        message=f"{len(resultados)} resultado(s) encontrado(s)"
    )


def _analisis_por_id(db: Session, producto_id: int) -> dict:
    """Arma el analisis de un producto local, con precios online cuando hay codigo.

    Compartido por el JSON y el PDF para que ambos devuelvan exactamente lo mismo.
    """
    producto = db.query(Producto).filter(Producto.id == producto_id).first()
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    precios = []
    if producto.codigo_barras:
        precios = lk.comparar_precios(producto.codigo_barras)

    return analisis_precios_service.analizar_precios(db, producto, precios)


@router.get("/{producto_id}/analisis-precios", response_model=RespuestaData)
def analisis_precios(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "repositor")),
):
    """Historial de compras, costo por proveedor y precios online de un producto.

    Cierra el gap que dejaba /precios-online: comparar el precio online
    contra lo que realmente se pagó, y contra el costo de lista de cada
    proveedor.
    """
    return RespuestaData(
        data=_analisis_por_id(db, producto_id),
        message="Análisis de precios generado",
    )


@router.get("/{producto_id}/analisis-precios/pdf")
def analisis_precios_pdf(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "repositor")),
):
    """Descarga la ficha PDF del análisis, para compartir o imprimir."""
    analisis = _analisis_por_id(db, producto_id)
    try:
        pdf = generar_analisis_precios_pdf(analisis)
    except ReportlabNoDisponible as exc:
        # Falta una dependencia opcional. No es un 500: el resto de la app
        # funciona bien y el PDF es lo unico que no.
        raise HTTPException(status_code=503, detail=str(exc))

    nombre = analisis["producto"].get("nombre") or "producto"
    slug = "".join(c if c.isalnum() or c in "-_" else "-" for c in nombre.lower())
    slug = "-".join(p for p in slug.split("-") if p)[:60] or "producto"

    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="analisis-precios-{slug}.pdf"'},
    )


@router.get("/costos", response_model=RespuestaLista)
def costos(
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista productos con su último precio de compra y margen actual."""
    query = db.query(
        Producto.id, Producto.nombre, Producto.precio_venta, Producto.precio_costo,
        Producto.codigo_barras,
        func.coalesce(
            db.query(CompraItem.precio_unitario)
            .join(Compra, CompraItem.compra_id == Compra.id)
            .filter(CompraItem.producto_id == Producto.id, Compra.estado == "recibida")
            .order_by(desc(Compra.fecha))
            .limit(1).correlate(Producto).scalar_subquery(), 0
        ).label("ultimo_costo"),
        db.query(Compra.fecha)
            .join(CompraItem, CompraItem.compra_id == Compra.id)
            .filter(CompraItem.producto_id == Producto.id, Compra.estado == "recibida")
            .order_by(desc(Compra.fecha))
            .limit(1).correlate(Producto).scalar_subquery().label("ultima_compra"),
        db.query(Proveedor.nombre)
            .join(Compra, Compra.proveedor_id == Proveedor.id)
            .join(CompraItem, CompraItem.compra_id == Compra.id)
            .filter(CompraItem.producto_id == Producto.id, Compra.estado == "recibida")
            .order_by(desc(Compra.fecha))
            .limit(1).correlate(Producto).scalar_subquery().label("proveedor"),
    ).filter(Producto.activo == True)

    if search:
        query = query.filter(Producto.nombre.ilike(f"%{search}%"))

    rows = query.order_by(Producto.nombre).limit(200).all()

    data = []
    for r in rows:
        costo = float(r.ultimo_costo or 0)
        venta = float(r.precio_venta or 0)
        margen = venta - costo
        pct = round((margen / venta * 100), 1) if venta > 0 else 0
        data.append({
            "id": r.id, "nombre": r.nombre, "codigo_barras": r.codigo_barras,
            "precio_venta": venta, "ultimo_costo": costo,
            "margen": margen, "margen_pct": pct,
            "ultima_compra": r.ultima_compra.isoformat() if r.ultima_compra else None,
            "proveedor": r.proveedor or "",
        })

    return RespuestaLista(data=data, total=len(data), message=f"{len(data)} producto(s)")


@router.get("/{producto_id}", response_model=RespuestaData[ProductoOut])
def obtener(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Obtiene un producto por ID."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    producto.stock_actual = producto_service._suma_lotes_activos(db, producto.id)
    precio_service.adjuntar_precios_default(db, [producto])
    return RespuestaData(data=producto)


def _integridad_a_409(db: Session, e: IntegrityError, codigo_barras: Optional[str]) -> HTTPException:
    """Traduce un IntegrityError de la BD a un error que el usuario pueda entender.

    codigo_barras es UNIQUE: si el guardado deja dos productos con el mismo
    codigo, SQLite revienta el INSERT/UPDATE y el cliente se comia un
    "Internal Server Error" sin ninguna pista de cual era el problema.
    """
    db.rollback()  # tras el error la sesion queda sucia: sin esto, todo lo que siga explota
    if codigo_barras and "codigo_barras" in str(getattr(e, "orig", e)):
        return HTTPException(
            status_code=409,
            detail=(
                f"Ya existe otro producto con el código {codigo_barras}. "
                "Usá otro código o dejalo vacío para que el sistema le asigne uno."
            ),
        )
    return HTTPException(
        status_code=409,
        detail="No se pudo guardar el producto: los datos chocan con otro registro.",
    )


def _alta_producto(
    db: Session,
    data: ProductoCreate,
    user: Usuario,
    *,
    tipo_evento: str,
    forzar_fuente_manual: bool = False,
) -> Producto:
    """Alta de producto compartida por la pantalla de Productos y el POS.

    Sólo un producto **activo** puede bloquear el alta. Si el código lo tiene
    un borrado, `crear_producto` le cambia el código al borrado y el nuevo
    entra con el real (ver `liberar_codigo_de_borrados`).
    """
    payload = data.model_dump()
    if forzar_fuente_manual:
        payload["fuente"] = "manual"
    codigo = payload.get("codigo_barras")

    # Una fila con `activo` en NULL no la devuelve `obtener_por_barcode` (filtra
    # activos) pero igual retiene el código en el UNIQUE. Si no se normaliza
    # acá, el alta explota en un 409 "ya existe" sobre un producto que no está
    # en ninguna pantalla y que el usuario no puede ni encontrar ni borrar.
    #
    # Va con commit: si el alta termina en el 400 de "ya existe" (o en cualquier
    # otro error), el rollback del request se llevaría puesta la normalización y
    # el mensaje se repetiría en cada intento, para siempre.
    if codigo and producto_service.normalizar_activo_nulo(db, codigo):
        db.commit()

    existente = producto_service.obtener_por_barcode(db, codigo)
    if existente:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Ya existe un producto activo con el código {codigo}: "
                f"{existente.nombre}. Buscalo en la lista para editarlo."
            ),
        )
    try:
        producto = producto_service.crear_producto(db, payload)
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except IntegrityError as e:
        raise _integridad_a_409(db, e, codigo)
    auditoria_service.registrar(db, user.id, tipo_evento, None, None, {
        "producto_id": producto.id,
        "nombre": producto.nombre,
        "precio_venta": producto.precio_venta,
        "codigo_barras": producto.codigo_barras,
        "rol": user.rol,
    })
    return producto


@router.post("", response_model=RespuestaData[ProductoOut])
def crear(
    data: ProductoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Crea un producto manualmente desde la pantalla de Productos."""
    producto = _alta_producto(db, data, user, tipo_evento="producto_creado")
    return RespuestaData(data=producto, message="Producto creado")


@router.post("/pos", response_model=RespuestaData[ProductoOut])
def crear_desde_pos(
    data: ProductoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado", "cajero")),
):
    """Alta rápida desde el POS o Cobro Móvil.

    El cajero puede vender un producto que no está en el catálogo sin esperar
    al encargado. Queda con `fuente='manual'` y, si lo creó un cajero, como
    evento **pendiente** en Auditoría: puede ser una venta real o una carga
    para tapar un faltante. El alta general (`POST /api/productos`) sigue
    reservada a admin/encargado.
    """
    producto = _alta_producto(
        db, data, user,
        tipo_evento="producto_manual_creado",
        forzar_fuente_manual=True,
    )
    return RespuestaData(data=producto, message="Producto creado")


@router.post("/edicion-rapida", response_model=RespuestaData)
def edicion_rapida(
    data: EdicionRapidaRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Guarda varias filas de la grilla de una vez.

    Cada fila se guarda por separado: si una falla (código repetido, stock que
    cambió), las demás quedan guardadas y esa vuelve con su motivo.
    """
    usuario_id = user.id
    guardados, errores = [], []
    for fila in data.filas:
        campos = fila.model_dump(exclude_unset=True)
        producto_id = campos.pop("id")
        stock_nuevo = campos.pop("stock_nuevo", None)
        stock_visto = campos.pop("stock_visto", None)
        tocados = list(campos) + (["stock_actual"] if stock_nuevo is not None else [])
        producto = producto_service.obtener_producto(db, producto_id)
        if not producto or producto.activo is False:
            errores.append({"id": producto_id, "detalle": "El producto ya no existe"})
            continue
        try:
            producto = edicion_rapida_service.guardar_fila(
                db, producto, campos, usuario_id, stock_nuevo, stock_visto,
            )
        except edicion_rapida_service.StockCambio as e:
            db.rollback()
            errores.append({"id": producto_id, "detalle": str(e), "stock_actual": e.stock_actual})
            continue
        except ValueError as e:
            db.rollback()
            errores.append({"id": producto_id, "detalle": str(e)})
            continue
        except IntegrityError as e:
            detalle = _integridad_a_409(db, e, campos.get("codigo_barras")).detail
            errores.append({"id": producto_id, "detalle": detalle})
            continue
        auditoria_service.registrar(
            db, usuario_id, "producto_actualizado", None, None,
            {"producto_id": producto.id, "nombre": producto.nombre,
             "campos_actualizados": tocados, "origen": "edicion_rapida"},
        )
        precio_service.adjuntar_precios_default(db, [producto])
        # `proveedor_ids` no se calcula acá: no se manda para no vaciarlo en pantalla.
        guardados.append(
            ProductoOut.model_validate(producto).model_dump(mode="json", exclude={"proveedor_ids"})
        )
    return RespuestaData(
        data={"guardados": guardados, "errores": errores},
        message=f"{len(guardados)} producto(s) guardado(s)",
    )


@router.put("/{producto_id}", response_model=RespuestaData[ProductoOut])
def actualizar(
    producto_id: int,
    data: ProductoUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Actualiza un producto existente.
    
    Si el usuario no es admin y modifica stock, se registra como movimiento sospechoso.
    """
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    update_data = data.model_dump(exclude_unset=True)
    update_data["usuario_id"] = user.id

    # Auditoría si no-admin cambia stock
    if "stock_actual" in update_data and update_data["stock_actual"] is not None:
        nuevo = update_data["stock_actual"]
        anterior = producto.stock_actual
        if nuevo != anterior and user.rol != "admin":
            auditoria_service.registrar(
                db, user.id, "stock_sospechoso", None, None,
                {
                    "producto_id": producto.id,
                    "producto": producto.nombre,
                    "stock_anterior": anterior,
                    "stock_nuevo": nuevo,
                    "usuario": user.username,
                    "rol": user.rol,
                }
            )

    try:
        producto = producto_service.actualizar_producto(
            db, producto, update_data
        )
    except ValueError as e:
        db.rollback()
        raise HTTPException(status_code=400, detail=str(e))
    except IntegrityError as e:
        raise _integridad_a_409(db, e, update_data.get("codigo_barras"))
    auditoria_service.registrar(db, user.id, "producto_actualizado", None, None,
                               {"producto_id": producto.id, "nombre": producto.nombre, "campos_actualizados": list(update_data.keys())})
    # La respuesta debe traer los precios de la lista ya guardados (antes
    # devolvía precio_unidad/precio_bulto en null y el frontend los pisaba).
    precio_service.adjuntar_precios_default(db, [producto])
    return RespuestaData(data=producto, message="Producto actualizado")


@router.post("/{producto_id}/imagen", response_model=RespuestaData)
async def subir_imagen_producto(
    producto_id: int,
    archivo: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Sube/reemplaza la imagen de un producto (JPG, PNG, WebP o GIF hasta 5 MB)."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    try:
        contenido = await archivo.read(producto_imagen_service.MAX_BYTES + 1)
        url = producto_imagen_service.guardar_imagen(
            producto_id, contenido, archivo.content_type
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    anterior = producto.imagen_url
    producto.imagen_url = url
    db.commit()
    db.refresh(producto)
    if anterior and anterior != url:
        producto_imagen_service.eliminar_si_local(anterior, db)
    auditoria_service.registrar(db, user.id, "producto_imagen_actualizada", None, None, {
        "producto_id": producto.id, "imagen_url": url,
    })
    return RespuestaData(
        data={"producto_id": producto.id, "imagen_url": url},
        message="Imagen actualizada",
    )


@router.delete("/{producto_id}", response_model=RespuestaData)
def desactivar(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin")),
):
    """Desactiva un producto (soft delete)."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    producto_service.actualizar_producto(db, producto, {"activo": False})
    auditoria_service.registrar(db, user.id, "producto_desactivado", None, None,
                               {"producto_id": producto.id, "nombre": producto.nombre})
    return RespuestaData(message="Producto desactivado")


@router.post("/lookup", response_model=RespuestaData[ProductoLookupResponse])
def lookup(
    data: ProductoLookupRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Busca un producto por código de barras en fuentes externas.

    Primero busca en la base local, luego en el catálogo central
    (catalogo_completo.json), y finalmente en fuentes externas.
    """
    barcode = data.barcode.strip()

    # Una fila con `activo` NULL no la devuelve `obtener_por_barcode` (filtra
    # activos) y el POS no la encontraría al escanear, aunque el código exista
    # hace tiempo. Se la devuelve al catálogo antes de buscar.
    producto_service.normalizar_activo_nulo(db, barcode)
    db.commit()

    # Sólo los activos: si el código lo tenía un borrado, el formulario se
    # completaba con un producto que no aparece en ninguna lista del sistema y
    # marcaba "origen: demo" (le pasó al dueño con el 7790895000997). Un
    # borrado se saltea y se sigue buscando en el catálogo central y en las
    # fuentes externas.
    local = producto_service.obtener_por_barcode(db, barcode)
    if local:
        stock_real = producto_service._suma_lotes_activos(db, local.id)
        result = ProductoLookupResponse(
            id=local.id,
            codigo_barras=local.codigo_barras,
            nombre=local.nombre,
            marca=local.marca,
            descripcion=local.descripcion,
            precio_referencia=local.precio_referencia,
            precio_venta=local.precio_venta,
            stock_actual=stock_real,
            imagen_url=local.imagen_url,
            sku=local.sku,
            propiedades=local.propiedades,
            fuente=local.fuente,
            categoria=local.categoria.nombre if local.categoria else None,
            tipo_venta=local.tipo_venta,
            precio_por_kilo=local.precio_por_kilo,
            precio_por_unidad=local.precio_por_unidad,
            controla_stock=local.controla_stock is not False,
            es_recarga=bool(local.es_recarga),
            _cached=True,
            ia_mode=data.ia_mode,
        )
        return RespuestaData(data=result, message="Encontrado en base local")

    # Buscar en catálogo central (catalogo_completo.json)
    cat = catalogo_service.buscar_en_catalogo(barcode)
    if cat:
        result = ProductoLookupResponse(
            codigo_barras=barcode,
            nombre=cat.get("nombre", ""),
            marca=cat.get("marca", ""),
            descripcion=cat.get("descripcion", ""),
            precio_referencia=cat.get("precio_referencia"),
            imagen_url=cat.get("imagen_url", ""),
            sku=cat.get("sku", ""),
            propiedades=cat.get("propiedades"),
            fuente="catalogo_central",
            categoria=cat.get("categoria_nombre", ""),
            ia_mode=data.ia_mode,
        )
        return RespuestaData(data=result, message="Encontrado en catálogo central")

    producto = lk.lookup_producto(barcode, fuente=data.fuente)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    precios = lk.comparar_precios(barcode)
    result = ProductoLookupResponse(
        codigo_barras=producto["codigo_barras"],
        nombre=producto["nombre"],
        marca=producto.get("marca"),
        descripcion=producto.get("descripcion"),
        precio_referencia=producto.get("precio_referencia"),
        imagen_url=producto.get("imagen_url"),
        sku=producto.get("sku"),
        propiedades=producto.get("propiedades"),
        fuente=producto.get("fuente"),
        url=producto.get("url"),
        descuento=producto.get("descuento"),
        categoria=producto.get("categoria"),
        comparacion=precios,
        ia_mode=data.ia_mode,
    )
    return RespuestaData(data=result, message="Producto encontrado")


class AjustarStockRequest(BaseModel):
    cantidad: float = Field(...)
    notas: Optional[str] = None


@router.put("/{producto_id}/ajustar-stock", response_model=RespuestaData)
def ajustar_stock(
    producto_id: int,
    data: AjustarStockRequest,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Ajusta el stock de un producto (entrada o salida manual) usando FEFO.

    Entradas (+) crean un nuevo lote 'AJUSTE'.
    Salidas (-) descuentan vía FEFO (lote con vencimiento más próximo primero).
    """
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    tipo = "entrada" if data.cantidad > 0 else "salida"
    try:
        mov, consumos = stock_service.ajustar_stock_por_lote(
            db, producto_id, data.cantidad, tipo, user.id,
            referencia_tipo="ajuste_manual",
            notas=data.notas,
        )
        return RespuestaData(
            data={
                "stock_anterior": mov.stock_anterior,
                "stock_resultante": mov.stock_resultante,
                "lotes_afectados": [
                    {"lote_id": lid, "cantidad": cant} for lid, cant in consumos
                ],
            },
            message=f"Stock ajustado: {mov.stock_anterior} → {mov.stock_resultante}"
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/{producto_id}/proveedores", response_model=RespuestaData)
def listar_proveedores_producto(
    producto_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
):
    """Lista los proveedores asignados a un producto, con datos por-relación."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    from app.schemas.producto_proveedor import ProductoProveedorOut
    from sqlalchemy import select
    stmt = select(
        producto_proveedor.c.proveedor_id,
        producto_proveedor.c.codigo_proveedor,
        producto_proveedor.c.costo,
        producto_proveedor.c.plazo_entrega_dias,
        producto_proveedor.c.es_principal,
        producto_proveedor.c.activo,
        producto_proveedor.c.notas,
    ).where(producto_proveedor.c.producto_id == producto_id)
    rows = {r.proveedor_id: r._mapping for r in db.execute(stmt)}
    ultimos = analisis_precios_service.ultimo_precio_por_proveedor(db, producto_id)
    data = []
    for p in producto.proveedores:
        meta = rows.get(p.id, {})
        ultimo = ultimos.get(p.id)
        data.append(ProductoProveedorOut(
            id=p.id, nombre=p.nombre, cuit=p.cuit,
            codigo_proveedor=meta.get("codigo_proveedor"),
            costo=meta.get("costo"),
            plazo_entrega_dias=meta.get("plazo_entrega_dias"),
            es_principal=meta.get("es_principal") or 0,
            activo=meta.get("activo") if meta.get("activo") is not None else 1,
            notas=meta.get("notas"),
            ultimo_precio_pagado=ultimo["precio_unitario"] if ultimo else None,
            ultima_fecha_pago=ultimo["fecha"] if ultimo else None,
            ultima_compra_numero=ultimo["numero"] if ultimo else None,
        ).model_dump())
    return RespuestaData(data=data)


@router.post("/{producto_id}/proveedores", response_model=RespuestaData)
def asignar_proveedor(
    producto_id: int,
    data: dict,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Asigna un proveedor al producto."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    from app.models.proveedor import Proveedor
    proveedor_id = data.get("proveedor_id")
    prov = db.query(Proveedor).filter(Proveedor.id == proveedor_id).first()
    if not prov:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    if prov not in producto.proveedores:
        producto.proveedores.append(prov)
        db.commit()
    return RespuestaData(message=f"Proveedor '{prov.nombre}' asignado")


@router.put("/{producto_id}/proveedores/{proveedor_id}", response_model=RespuestaData)
def editar_proveedor_producto(
    producto_id: int,
    proveedor_id: int,
    data: ProductoProveedorUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Edita los datos por-relación de un proveedor asignado a un producto.
    Si se marca es_principal=True, desmarca los demás del mismo producto (transacción)."""
    from app.models.proveedor import Proveedor
    from datetime import datetime, timezone
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    prov = db.query(Proveedor).filter(Proveedor.id == proveedor_id).first()
    if not prov:
        raise HTTPException(status_code=404, detail="Proveedor no encontrado")
    if prov not in producto.proveedores:
        raise HTTPException(status_code=400, detail="El proveedor no está asignado a este producto")

    update_data = data.model_dump(exclude_unset=True)

    if update_data.get("es_principal") is True:
        # Desmarcar los demás del mismo producto
        db.execute(
            producto_proveedor.update()
            .where(producto_proveedor.c.producto_id == producto_id)
            .where(producto_proveedor.c.proveedor_id != proveedor_id)
            .values(es_principal=0, updated_at=datetime.now(timezone.utc))
        )
        update_data["es_principal"] = 1
    elif "es_principal" in update_data and update_data["es_principal"] is False:
        update_data["es_principal"] = 0

    if "activo" in update_data:
        update_data["activo"] = 1 if update_data["activo"] else 0

    update_data["updated_at"] = datetime.now(timezone.utc)

    db.execute(
        producto_proveedor.update()
        .where(producto_proveedor.c.producto_id == producto_id)
        .where(producto_proveedor.c.proveedor_id == proveedor_id)
        .values(**update_data)
    )
    db.commit()
    return RespuestaData(message=f"Proveedor '{prov.nombre}' actualizado")


@router.delete("/{producto_id}/proveedores/{proveedor_id}", response_model=RespuestaData)
def quitar_proveedor(
    producto_id: int,
    proveedor_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_role("admin", "encargado")),
):
    """Quita un proveedor del producto."""
    producto = producto_service.obtener_producto(db, producto_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    from app.models.proveedor import Proveedor
    prov = db.query(Proveedor).filter(Proveedor.id == proveedor_id).first()
    if prov and prov in producto.proveedores:
        producto.proveedores.remove(prov)
        db.commit()
    return RespuestaData(message="Proveedor quitado")
