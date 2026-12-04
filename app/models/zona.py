"""
Modelo Zona.

División geográfica del territorio del distribuidor (Centro, Palpalá, etc.).
`dias_reparto` es una lista JSON de enteros 0-6 (lunes=0 ... domingo=6) con los
días en que se reparte esa zona.
"""

from sqlalchemy import Column, Integer, String, Boolean, DateTime, JSON
from datetime import datetime, timezone
from app.database import Base


class Zona(Base):
    __tablename__ = "zonas"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(100), nullable=False)
    codigo = Column(String(3), nullable=True)
    dias_reparto = Column(JSON, nullable=True)
    color = Column(String(7), nullable=True)
    activo = Column(Boolean, default=True, nullable=False)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return f"<Zona(id={self.id}, nombre='{self.nombre}', dias={self.dias_reparto})>"
