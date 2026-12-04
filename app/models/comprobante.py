"""
Modelo Comprobante.

Documento imprimible generado por el sistema (boleta de venta, remito,
consolidado de carga). La numeración es por tipo: UNIQUE(tipo, numero), con un
contador calculado en la misma transacción que crea el registro.

`tipo`: BOLETA_VENTA | REMITO | CONSOLIDADO_CARGA
"""

from sqlalchemy import (
    Column, Integer, String, DateTime, ForeignKey, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Comprobante(Base):
    __tablename__ = "comprobantes"

    id = Column(Integer, primary_key=True, index=True)
    tipo = Column(String(30), nullable=False)
    numero = Column(Integer, nullable=False)
    sucursal_id = Column(Integer, ForeignKey("sucursales.id"), nullable=False, default=1)

    pedido_id = Column(Integer, ForeignKey("pedidos.id"), nullable=True)
    reparto_id = Column(Integer, ForeignKey("repartos.id"), nullable=True)
    archivo_path = Column(String(500), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        UniqueConstraint("tipo", "numero", name="uq_comprobante_tipo_numero"),
    )

    sucursal = relationship("Sucursal")
    pedido = relationship("Pedido")
    reparto = relationship("Reparto")

    def __repr__(self):
        return f"<Comprobante(tipo='{self.tipo}', numero={self.numero})>"
