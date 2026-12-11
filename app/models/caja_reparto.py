"""Modelo CajaReparto.

Caja operativa del repartidor para cobrar en la calle sin depender de que la
caja central de la sucursal esté abierta. Al cerrar el reparto se rinde contra
la caja de sucursal en uno o más `MovimientoCaja`.

`totales_por_medio` es un JSON {medio_pago: monto} que se acumula con cada
cobro de entrega.
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, JSON
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class CajaReparto(Base):
    __tablename__ = "cajas_reparto"

    id = Column(Integer, primary_key=True, index=True)
    reparto_id = Column(Integer, ForeignKey("repartos.id"), nullable=False, unique=True)
    repartidor_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    estado = Column(String(20), nullable=False, default="ABIERTA")
    monto_inicial = Column(Float, nullable=False, default=0.0)
    totales_por_medio = Column(JSON, nullable=True)
    rendicion_movimiento_caja_id = Column(Integer, ForeignKey("movimientos_caja.id"), nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    cerrado_at = Column(DateTime, nullable=True)

    reparto = relationship("Reparto")
    repartidor = relationship("Usuario")

    def __repr__(self):
        return f"<CajaReparto(reparto={self.reparto_id}, estado='{self.estado}')>"
