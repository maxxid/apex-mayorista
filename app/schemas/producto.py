"""Schemas para Producto."""

from pydantic import BaseModel, Field
from typing import Optional, Any, List
from datetime import datetime


class ProductoBase(BaseModel):
    """Campos compartidos por create y update."""
    codigo_barras: Optional[str] = Field(None, max_length=50)
    codigo_interno: Optional[str] = Field(None, max_length=50)
    nombre: str = Field(..., min_length=1, max_length=200)
    marca: Optional[str] = None
    descripcion: Optional[str] = None
    precio_referencia: Optional[float] = None
    precio_costo: Optional[float] = None
    precio_venta: Optional[float] = None
    precio_etiqueta: Optional[float] = None
    imagen_url: Optional[str] = None
    sku: Optional[str] = None
    propiedades: Optional[dict] = None
    fuente: Optional[str] = "manual"
    categoria_id: Optional[int] = None
    sector_id: Optional[int] = None
    grupo_bulto_id: Optional[int] = None
    stock_minimo: Optional[float] = 0.0
    stock_actual: Optional[float] = 0.0
    fecha_vencimiento: Optional[datetime] = None
    tipo_venta: Optional[str] = "unidad"
    unidades_por_bulto: Optional[int] = 1
    precio_por_kilo: Optional[float] = None
    precio_por_unidad: Optional[float] = None
    controla_stock: Optional[bool] = True
    venta_unidad: Optional[bool] = True
    venta_bulto: Optional[bool] = True
    es_recarga: Optional[bool] = False


class ProductoCreate(ProductoBase):
    """Schema para crear un producto."""
    cantidad_inicial: Optional[float] = 0.0
    precio_unidad: Optional[float] = None
    precio_bulto: Optional[float] = None


class ProductoUpdate(BaseModel):
    """Schema para actualizar. Todos los campos opcionales."""
    nombre: Optional[str] = None
    marca: Optional[str] = None
    descripcion: Optional[str] = None
    codigo_barras: Optional[str] = None
    codigo_interno: Optional[str] = Field(None, max_length=50)
    precio_referencia: Optional[float] = None
    precio_costo: Optional[float] = None
    precio_venta: Optional[float] = None
    precio_etiqueta: Optional[float] = None
    imagen_url: Optional[str] = None
    sku: Optional[str] = None
    propiedades: Optional[dict] = None
    fuente: Optional[str] = None
    categoria_id: Optional[int] = None
    sector_id: Optional[int] = None
    grupo_bulto_id: Optional[int] = None
    stock_minimo: Optional[float] = None
    stock_actual: Optional[float] = None
    observaciones: Optional[str] = None
    fecha_vencimiento: Optional[datetime] = None
    activo: Optional[bool] = None
    tipo_venta: Optional[str] = None
    unidades_por_bulto: Optional[int] = None
    precio_por_kilo: Optional[float] = None
    precio_por_unidad: Optional[float] = None
    controla_stock: Optional[bool] = None
    venta_unidad: Optional[bool] = None
    venta_bulto: Optional[bool] = None
    es_recarga: Optional[bool] = None
    grupo_etiqueta: Optional[str] = None
    etiqueta_propia: Optional[bool] = None
    precio_unidad: Optional[float] = None
    precio_bulto: Optional[float] = None


class EdicionRapidaFila(BaseModel):
    """Una fila de la edición rápida: solo viajan los campos que cambiaron."""
    id: int
    nombre: Optional[str] = Field(None, min_length=1, max_length=200)
    codigo_barras: Optional[str] = Field(None, max_length=50)
    codigo_interno: Optional[str] = Field(None, max_length=50)
    marca: Optional[str] = None
    precio_costo: Optional[float] = Field(None, ge=0)
    precio_unidad: Optional[float] = Field(None, ge=0)
    precio_bulto: Optional[float] = Field(None, ge=0)
    unidades_por_bulto: Optional[int] = Field(None, ge=1)
    categoria_id: Optional[int] = None
    stock_nuevo: Optional[float] = Field(None, ge=0)
    # Stock que la persona tenía en pantalla: si ya no es ese, no se pisa.
    stock_visto: Optional[float] = None


class EdicionRapidaRequest(BaseModel):
    filas: List[EdicionRapidaFila] = Field(..., min_length=1, max_length=200)


class ProductoOut(ProductoBase):
    """Schema de respuesta con todos los campos."""
    id: int
    stock_actual: float
    stock_transito: Optional[float] = 0.0
    precio_etiqueta: Optional[float] = None
    activo: bool
    ia_analizado: bool
    controla_stock: bool = True
    observaciones: Optional[str] = None
    fecha_vencimiento: Optional[datetime] = None
    categoria_nombre: Optional[str] = None
    grupo_bulto_nombre: Optional[str] = None
    grupo_bulto_unidades: Optional[int] = None
    flag_revision_stock: Optional[bool] = False
    deficit_stock: Optional[float] = 0.0
    es_recarga: bool = False
    grupo_etiqueta: Optional[str] = None
    etiqueta_propia: bool = False
    precio_unidad: Optional[float] = None
    precio_bulto: Optional[float] = None
    proveedor_ids: List[int] = []
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class ProductoLookupRequest(BaseModel):
    """Request para buscar producto por código de barras."""
    barcode: str = Field(..., min_length=1)
    fuente: Optional[str] = None
    ia_mode: bool = False


class ProductoLookupResponse(BaseModel):
    """Respuesta del lookup, incluye comparación de precios."""
    id: Optional[int] = None
    codigo_barras: str
    nombre: str
    marca: Optional[str] = None
    descripcion: Optional[str] = None
    precio_referencia: Optional[float] = None
    precio_venta: Optional[float] = None
    stock_actual: Optional[float] = None
    imagen_url: Optional[str] = None
    sku: Optional[str] = None
    propiedades: Optional[dict] = None
    fuente: Optional[str] = None
    url: Optional[str] = None
    descuento: Optional[dict] = None
    categoria: Optional[str] = None
    tipo_venta: Optional[str] = "unidad"
    precio_por_kilo: Optional[float] = None
    precio_por_unidad: Optional[float] = None
    controla_stock: bool = True
    es_recarga: bool = False
    ia_mode: bool = False
    _cached: bool = False
    comparacion: Optional[list] = None
