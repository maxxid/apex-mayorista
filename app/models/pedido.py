"""
Modelos Pedido y PedidoItem.

Un Pedido es el documento de preventa: vive días y recién al entregarse genera
una Venta (que es la que toca stock, caja y AFIP). Al confirmarlo no descuenta
stock; el comprometido se calcula por consulta (ver ATP).

`unidad_pedido` (unidad | bulto) define qué precio se usa y cómo se descuenta
stock (un bulto son `unidades_por_bulto` unidades base). `es_bonificacion`
marca un ítem entregado sin cargo: entra al consolidado de carga y descuenta
stock, pero con `precio_unitario = 0`.

El precio se congela al confirmar: `precio_unitario` es el que vale en la
entrega aunque cambie la lista en el medio.
"""

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, Text, Index, JSON,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Pedido(Base):
    __tablename__ = "pedidos"

    id = Column(Integer, primary_key=True, index=True)
    numero = Column(String(20), unique=True, nullable=False, index=True)
    idempotency_key = Column(String(64), unique=True, index=True, nullable=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=True, index=True)
    sucursal_id = Column(Integer, ForeignKey("sucursales.id"), nullable=False, default=1)
    preventista_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    lista_precio_id = Column(Integer, ForeignKey("listas_precio.id"), nullable=True)

    origen = Column(String(20), nullable=False, default="PREVENTA")
    estado = Column(String(20), nullable=False, default="BORRADOR")
    condicion_pago = Column(String(20), nullable=True)

    fecha_pedido = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    fecha_entrega = Column(DateTime, nullable=True)

    subtotal = Column(Float, nullable=False, default=0.0)
    descuento = Column(Float, nullable=False, default=0.0)
    descuento_detalle = Column(JSON, nullable=True)
    total = Column(Float, nullable=False, default=0.0)

    observaciones = Column(Text, nullable=True)
    venta_id = Column(Integer, ForeignKey("ventas.id"), nullable=True)

    # Si el remito del pedido ya fue impreso (individual o en el lote diario).
    # Se marca desde Pipeline / Comprobantes cuando se genera o imprime el remito.
    remito_impreso = Column(Boolean, nullable=False, default=False)

    # Plata ya cobrada en caja a cuenta de este pedido y todavía sin usar: se
    # descuenta de lo que cobra el repartidor al entregar.
    anticipo = Column(Float, nullable=False, default=0.0, server_default="0")

    lat_captura = Column(Float, nullable=True)
    lng_captura = Column(Float, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_pedidos_cliente_estado_entrega", "cliente_id", "estado", "fecha_entrega"),
        Index("ix_pedidos_sucursal_id", "sucursal_id"),
    )

    items = relationship("PedidoItem", back_populates="pedido", cascade="all, delete-orphan")
    cliente = relationship("Cliente")
    preventista = relationship("Usuario", foreign_keys=[preventista_id])
    lista_precio = relationship("ListaPrecio")
    venta = relationship("Venta")

    def __repr__(self):
        return f"<Pedido(id={self.id}, numero='{self.numero}', estado='{self.estado}', total={self.total})>"


class PedidoItem(Base):
    __tablename__ = "pedido_items"

    id = Column(Integer, primary_key=True, index=True)
    pedido_id = Column(Integer, ForeignKey("pedidos.id"), nullable=False, index=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False, index=True)

    unidad_pedido = Column(String(10), nullable=False, default="unidad")
    cantidad = Column(Float, nullable=False)
    precio_unitario = Column(Float, nullable=False)
    descuento = Column(Float, nullable=False, default=0.0)
    subtotal = Column(Float, nullable=False)

    es_bonificacion = Column(Boolean, nullable=False, default=False)
    oferta_info = Column(Text, nullable=True)
    cantidad_entregada = Column(Float, default=0.0)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    pedido = relationship("Pedido", back_populates="items")
    producto = relationship("Producto")

    def __repr__(self):
        return f"<PedidoItem(pedido={self.pedido_id}, prod={self.producto_id}, cant={self.cantidad})>"
