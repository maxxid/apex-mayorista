"""Grupo de bulto combinable: productos de la misma familia comparten caja.

Ejemplo: todos los alfajores pertenecen al grupo "Alfajores" con 12 unidades
por bulto. Al vender 12 unidades mezclando sabores, el grupo completa un
bulto y se aplica el precio de bulto por unidad de cada producto.
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class GrupoBulto(Base):
    __tablename__ = "grupos_bulto"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), unique=True, nullable=False, index=True)
    unidades_por_bulto = Column(Integer, nullable=False, default=12)
    activo = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    productos = relationship("Producto", back_populates="grupo_bulto")

    def __repr__(self):
        return f"<GrupoBulto(id={self.id}, nombre='{self.nombre}', unidades={self.unidades_por_bulto})>"
