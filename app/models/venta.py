"""
Modelos Venta y VentaItem.

Venta representa una transacción de venta completa.
VentaItem es cada línea/producto dentro de la venta.
Guarda el precio al momento de la venta para integridad histórica.
"""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Boolean, JSON,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Venta(Base):
    __tablename__ = "ventas"

    id = Column(Integer, primary_key=True, index=True)
    numero = Column(String(20), unique=True, nullable=False, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False)
    sucursal_id = Column(Integer, ForeignKey("sucursales.id"), default=1, nullable=False)

    fecha = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    subtotal = Column(Float, nullable=False, default=0.0)
    descuento = Column(Float, nullable=False, default=0.0)
    descuento_detalle = Column(JSON, nullable=True)
    total = Column(Float, nullable=False, default=0.0)

    medio_pago = Column(String(30), nullable=True, default="efectivo")
    estado = Column(String(20), nullable=False, default="pendiente")  # pendiente | confirmada | anulada
    notas = Column(Text, nullable=True)
    comprador_cuit = Column(String(20), nullable=True)

    # Última vez que se corrigió algo de la venta ya cobrada (hoy: el medio de
    # pago). NULL = nunca se tocó. Es la bandera que se ve en la lista de
    # ventas; el detalle de qué cambió y quién lo hizo vive en auditoría.
    modificada_en = Column(DateTime, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    # Relaciones
    cliente = relationship("Cliente", back_populates="ventas")
    usuario = relationship("Usuario", back_populates="ventas")
    sucursal = relationship("Sucursal", back_populates="ventas")
    items = relationship("VentaItem", back_populates="venta", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Venta(id={self.id}, numero='{self.numero}', total={self.total})>"


class VentaItem(Base):
    __tablename__ = "venta_items"

    id = Column(Integer, primary_key=True, index=True)
    venta_id = Column(Integer, ForeignKey("ventas.id"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False)

    cantidad = Column(Float, nullable=False)
    precio_unitario = Column(Float, nullable=False)
    precio_costo = Column(Float, nullable=True)
    subtotal = Column(Float, nullable=False)

    oferta_tipo = Column(String(20), nullable=True)
    oferta_valor = Column(Float, nullable=True)
    oferta_info = Column(Text, nullable=True)

    por_kilo = Column(Boolean, default=False, nullable=True)
    peso = Column(Float, nullable=True)
    medio_pago_carga = Column(String(30), nullable=True)

    # Venta mayorista: la línea puede ser por unidad o por bulto. En bulto,
    # `cantidad` cuenta bultos y `precio_unitario` es el precio del bulto; el
    # stock se descuenta `cantidad x unidades_por_bulto` (se guarda el factor
    # usado al vender para no depender de cambios posteriores del producto).
    unidad_pedido = Column(String(10), nullable=False, default="unidad")
    unidades_por_bulto = Column(Float, nullable=True)

    # Relaciones
    venta = relationship("Venta", back_populates="items")
    producto = relationship("Producto", back_populates="venta_items")
    lote_consumos = relationship("VentaItemLote", back_populates="venta_item", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<VentaItem(prod={self.producto_id}, cant={self.cantidad}, subt={self.subtotal})>"


class VentaItemLote(Base):
    """Trazabilidad de qué lote se consumió por cada item de venta.

    Un item de venta puede consumir de varios lotes (FEFO). Cada VentaItemLote
    registra cuánto se sacó de cada lote, permitiendo reversión exacta al anular.
    """
    __tablename__ = "venta_item_lotes"

    id = Column(Integer, primary_key=True, index=True)
    venta_item_id = Column(Integer, ForeignKey("venta_items.id"), nullable=False, index=True)
    lote_id = Column(Integer, ForeignKey("lotes.id"), nullable=False, index=True)
    cantidad = Column(Float, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    venta_item = relationship("VentaItem", back_populates="lote_consumos")
    lote = relationship("Lote", back_populates="venta_item_lotes")

    def __repr__(self):
        return f"<VentaItemLote(item={self.venta_item_id}, lote={self.lote_id}, cant={self.cantidad})>"
