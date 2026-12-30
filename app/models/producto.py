"""
Modelo Producto.

Representa un artículo vendible. El código de barras es único.
El stock se actualiza mediante MovimientoStock (nunca directamente).
Campos de precio: referencia (fuente externa), costo (proveedor), venta (público).
"""

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, JSON, Table,
    true, false,
)
from sqlalchemy.orm import relationship, validates
from datetime import datetime, timezone
from app.database import Base


# Tabla de asociación muchos-a-muchos entre Producto y Proveedor
# Además del vínculo, guarda datos propios de la relación (costo, código del proveedor, etc.)
producto_proveedor = Table(
    "producto_proveedor",
    Base.metadata,
    Column("producto_id", Integer, ForeignKey("productos.id"), primary_key=True),
    Column("proveedor_id", Integer, ForeignKey("proveedores.id"), primary_key=True),
    Column("codigo_proveedor", String(100), nullable=True),
    Column("costo", Float, nullable=True),
    Column("plazo_entrega_dias", Integer, nullable=True),
    Column("es_principal", Integer, default=0, nullable=False),
    Column("activo", Integer, default=1, nullable=False),
    Column("notas", Text, nullable=True),
    Column("created_at", DateTime, default=lambda: datetime.now(timezone.utc)),
    Column("updated_at", DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc)),
)


class Producto(Base):
    __tablename__ = "productos"

    id = Column(Integer, primary_key=True, index=True)
    codigo_barras = Column(String(50), unique=True, nullable=False, index=True)
    # Codigo interno del comercio (ej. 11107). Opcional; lo usan los
    # preventistas para buscar productos desde el teclado numerico.
    codigo_interno = Column(String(50), nullable=True, index=True)
    nombre = Column(String(200), nullable=False)
    marca = Column(String(100), nullable=True)
    descripcion = Column(Text, nullable=True)

    precio_referencia = Column(Float, nullable=True)
    precio_costo = Column(Float, nullable=True)
    precio_venta = Column(Float, nullable=True)
    precio_etiqueta = Column(Float, nullable=True)   # último precio impreso en etiqueta. Si != precio_venta, necesita re-etiquetado.

    tipo_venta = Column(String(20), default="unidad", nullable=False)  # "unidad" | "kilo" | "ambos"
    unidades_por_bulto = Column(Integer, nullable=False, default=1, server_default="1")
    precio_por_kilo = Column(Float, nullable=True)
    precio_por_unidad = Column(Float, nullable=True)

    imagen_url = Column(String(500), nullable=True)
    sku = Column(String(50), nullable=True)
    propiedades = Column(JSON, nullable=True)

    fuente = Column(String(20), default="manual")
    categoria_id = Column(Integer, ForeignKey("categorias.id"), nullable=True, index=True)
    sector_id = Column(Integer, ForeignKey("sectores.id"), nullable=True, index=True)
    grupo_bulto_id = Column(
        Integer, ForeignKey("grupos_bulto.id"), nullable=True, index=True
    )

    stock_actual = Column(Float, default=0.0)
    stock_transito = Column(Float, default=0.0)    # Mercadería comprada, aún no recibida
    stock_minimo = Column(Float, default=0.0)

    # False = el producto NO controla stock: venderlo no genera MovimientoStock,
    # no descuenta lotes y no marca déficit. Útil para fraccionados (panadería)
    # donde el stock en kg se desincroniza solo y solo importa lo vendido.
    # server_default para que el DDL quede con DEFAULT (INSERTS que no manden el
    # campo, tipo SQL crudo o instalaciones viejas, no rompen).
    controla_stock = Column(Boolean, default=True, server_default=true(), nullable=False, index=True)

    # Tipos de venta habilitados. Ambos vienen prendidos por defecto: el
    # producto se puede vender por unidad suelta y por bulto completo.
    venta_unidad = Column(Boolean, default=True, server_default=true(), nullable=False)
    venta_bulto = Column(Boolean, default=True, server_default=true(), nullable=False)

    # True = el producto es un SERVICIO DE RECARGA (SUBE, saldo, etc.).
    # No descuenta stock y además, al confirmar la venta, registra el egreso
    # real del dinero cargado (que sale de una cuenta digital, no del cajón).
    es_recarga = Column(Boolean, default=False, server_default=false(), nullable=False, index=True)

    # Variantes que comparten una sola etiqueta de góndola (ej. Ades 1 L en 4
    # sabores). Solo afecta la impresión de etiquetas: stock, lotes y ventas
    # siguen siendo por producto. etiqueta_propia saca al producto de su grupo
    # (precio distinto a propósito: oferta, edición especial).
    grupo_etiqueta = Column(String(100), nullable=True, index=True)
    etiqueta_propia = Column(Boolean, default=False, server_default=false(), nullable=False)

    # Bandera de revisión: se activa cuando un producto se vende por encima de su
    # stock real (suma de lotes). Indica posible error humano de carga (ej. se
    # cargó un lote de 10 y había 12) y requiere conteo/corrección posterior.
    flag_revision_stock = Column(Boolean, default=False)
    deficit_stock = Column(Float, default=0.0)     # Unidades vendidas sin cobertura de lote

    observaciones = Column(Text, nullable=True)
    fecha_vencimiento = Column(DateTime, nullable=True)

    activo = Column(Boolean, default=True)
    ia_analizado = Column(Boolean, default=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    # Relaciones
    categoria = relationship("Categoria", back_populates="productos")
    sector = relationship("Sector", back_populates="productos")
    grupo_bulto = relationship("GrupoBulto", back_populates="productos")
    venta_items = relationship("VentaItem", back_populates="producto")
    compra_items = relationship("CompraItem", back_populates="producto")
    movimientos_stock = relationship("MovimientoStock", back_populates="producto")
    proveedores = relationship("Proveedor", secondary=producto_proveedor, back_populates="productos")
    lotes = relationship("Lote", back_populates="producto", cascade="all, delete-orphan")

    @validates("nombre", "marca", "descripcion")
    def _title_case(self, campo, valor):
        # El protocolo del catálogo vive en el modelo para que lo cumplan también
        # los caminos que no pasan por producto_service (seeds, imports, scripts,
        # endpoints nuevos). El import va adentro: texto_service cuelga de
        # app.services, cuyo __init__ importa producto_service, que importa
        # estos modelos.
        if not isinstance(valor, str):
            return valor
        from app.services.texto_service import title_case_es
        return title_case_es(valor)

    @property
    def grupo_bulto_nombre(self):
        return self.grupo_bulto.nombre if self.grupo_bulto else None

    @property
    def grupo_bulto_unidades(self):
        return int(self.grupo_bulto.unidades_por_bulto) if self.grupo_bulto else None

    def __repr__(self):
        return f"<Producto(id={self.id}, nombre='{self.nombre[:30]}', stock={self.stock_actual})>"
