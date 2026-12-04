"""Modelo Subzona.

Subdivisión opcional dentro de una zona. `codigo` es corto (ej. "a") y se
concatena al código de la zona para formar el código de cliente ("Aa001").
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Subzona(Base):
    __tablename__ = "subzonas"

    id = Column(Integer, primary_key=True, index=True)
    zona_id = Column(Integer, ForeignKey("zonas.id"), nullable=False, index=True)
    codigo = Column(String(3), nullable=True)
    nombre = Column(String(100), nullable=False)
    activo = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("zona_id", "codigo", name="uq_subzona_zona_codigo"),
    )

    zona = relationship("Zona")

    def __repr__(self):
        return f"<Subzona(zona={self.zona_id}, codigo='{self.codigo}', nombre='{self.nombre}')>"
