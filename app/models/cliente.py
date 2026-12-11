"""
Modelo Cliente.

Puede estar asociado a ventas (opcional). Si tiene saldo_cta_corriente > 0
significa que nos debe dinero. El límite de crédito controla cuánto puede
deber como máximo.
"""

from sqlalchemy import Column, Integer, String, Float, Boolean, DateTime, Text, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Cliente(Base):
    __tablename__ = "clientes"

    id = Column(Integer, primary_key=True, index=True)
    nombre = Column(String(150), nullable=False)
    tipo_documento = Column(String(10), nullable=True, default="DNI")
    numero_documento = Column(String(20), unique=True, nullable=True)
    idempotency_key = Column(String(64), unique=True, index=True, nullable=True)
    telefono = Column(String(30), nullable=True)
    email = Column(String(100), nullable=True)
    direccion = Column(Text, nullable=True)

    saldo_cta_corriente = Column(Float, default=0.0)
    limite_credito = Column(Float, default=0.0)

    zona_id = Column(Integer, ForeignKey("zonas.id"), nullable=True, index=True)
    subzona_id = Column(Integer, ForeignKey("subzonas.id"), nullable=True)
    orden = Column(Integer, nullable=True)
    lista_precio_id = Column(Integer, ForeignKey("listas_precio.id"), nullable=True)
    categoria_comercio = Column(String(30), nullable=True)
    dia_visita = Column(Integer, nullable=True)
    frecuencia = Column(String(20), nullable=True)
    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    geo_precision = Column(String(20), nullable=True)
    ultima_visita = Column(DateTime, nullable=True)

    notas = Column(Text, nullable=True)
    activo = Column(Boolean, default=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    ventas = relationship("Venta", back_populates="cliente")
    zona = relationship("Zona")
    subzona = relationship("Subzona")
    lista_precio = relationship("ListaPrecio")

    @property
    def codigo_cliente(self):
        z = self.zona.codigo if self.zona and self.zona.codigo else ""
        s = self.subzona.codigo if self.subzona and self.subzona.codigo else ""
        n = f"{self.orden:03d}" if self.orden else ""
        if not (z or s or n):
            return f"ID{self.id}"
        return f"{z}{s}{n}"

    def __repr__(self):
        return f"<Cliente(id={self.id}, nombre='{self.nombre}')>"
