"""
Modelo VisitaCliente.

Registra cada visita del preventista a un cliente, haya comprado o no. Sirve
para la cobertura de ruta (visitados vs. planificados) y para el "no compró"
con motivo.

`resultado`: COMPRO | NO_COMPRO | CERRADO | AUSENTE
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class VisitaCliente(Base):
    __tablename__ = "visitas_cliente"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=False, index=True)

    fecha = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    resultado = Column(String(20), nullable=True)
    motivo_no_compra = Column(Text, nullable=True)
    pedido_id = Column(Integer, ForeignKey("pedidos.id"), nullable=True)
    reparto_id = Column(Integer, ForeignKey("repartos.id"), nullable=True, index=True)
    idempotency_key = Column(String(64), unique=True, index=True, nullable=True)

    lat = Column(Float, nullable=True)
    lng = Column(Float, nullable=True)

    cliente = relationship("Cliente")
    usuario = relationship("Usuario")
    pedido = relationship("Pedido")

    def __repr__(self):
        return f"<VisitaCliente(cliente={self.cliente_id}, user={self.usuario_id}, resultado='{self.resultado}')>"
