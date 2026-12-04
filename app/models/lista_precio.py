"""
Modelos ListaPrecio y PrecioProducto.

Una lista agrupa los precios de venta de un conjunto de clientes (mayorista A,
promocional, etc.). El precio del producto se resuelve por la lista del cliente
y cae al `precio_venta` del producto si esa lista no lo tiene cargado.

`precio_unidad` es el precio por unidad de venta; `precio_bulto` es el precio
del bulto/caja completo. Si `precio_bulto` es NULL, el bulto se cobra como
`precio_unidad x unidades_por_bulto`.
"""

from sqlalchemy import (
    Column, Integer, String, Float, Boolean, DateTime, ForeignKey, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class ListaPrecio(Base):
    __tablename__ = "listas_precio"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    es_default = Column(Boolean, default=False, nullable=False)
    activo = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    precios = relationship("PrecioProducto", back_populates="lista_precio",
                           cascade="all, delete-orphan")

    def __repr__(self):
        return f"<ListaPrecio(id={self.id}, nombre='{self.nombre}', default={self.es_default})>"


class PrecioProducto(Base):
    __tablename__ = "precio_productos"

    id = Column(Integer, primary_key=True, index=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False, index=True)
    lista_precio_id = Column(Integer, ForeignKey("listas_precio.id"), nullable=False, index=True)

    precio_unidad = Column(Float, nullable=False, default=0.0)
    precio_bulto = Column(Float, nullable=True)

    activo = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("producto_id", "lista_precio_id", name="uq_precio_producto_lista"),
    )

    producto = relationship("Producto")
    lista_precio = relationship("ListaPrecio", back_populates="precios")

    def __repr__(self):
        return f"<PrecioProducto(prod={self.producto_id}, lista={self.lista_precio_id}, unidad={self.precio_unidad})>"
