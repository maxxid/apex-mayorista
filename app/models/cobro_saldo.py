"""Cobro de saldo pendiente (cuenta corriente) en la ruta de Autoventa.

El preventista puede cobrarle a un cliente parte o la totalidad de su deuda
mientras está en la calle. El dinero entra a la `CajaReparto` de la ruta y se
rinde con el resto de los cobros; la deuda del cliente baja en el momento.
Esta tabla guarda el detalle y la clave de idempotencia del cobro.
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from datetime import datetime, timezone
from app.database import Base


class CobroSaldo(Base):
    __tablename__ = "cobros_saldo"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    reparto_id = Column(Integer, ForeignKey("repartos.id"), nullable=False, index=True)
    preventista_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)
    sucursal_id = Column(Integer, ForeignKey("sucursales.id"), nullable=False, default=1)

    monto = Column(Float, nullable=False)
    medio_pago = Column(String(30), nullable=False, default="efectivo")
    saldo_anterior = Column(Float, nullable=False, default=0.0)
    saldo_nuevo = Column(Float, nullable=False, default=0.0)
    descripcion = Column(String(255), nullable=True)

    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)
    idempotency_key = Column(String(64), unique=True, index=True, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def __repr__(self):
        return (
            f"<CobroSaldo(id={self.id}, cliente_id={self.cliente_id}, "
            f"reparto_id={self.reparto_id}, monto={self.monto})>"
        )
