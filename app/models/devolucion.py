"""
Modelo Devolucion.

Canje o devolución de mercadería (vencido, roto, error de carga, etc.).
Puede registrarse sobre una entrega (`reparto_pedido_id`) o suelta.

`destino`: STOCK (vuelve a venderse) | MERMA (no vuelve al stock vendible).
`motivo`: vencido | roto | no_roto | error_carga | otro
"""

from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Devolucion(Base):
    __tablename__ = "devoluciones"

    id = Column(Integer, primary_key=True, index=True)
    cliente_id = Column(Integer, ForeignKey("clientes.id"), nullable=False, index=True)
    reparto_pedido_id = Column(Integer, ForeignKey("reparto_pedidos.id"), nullable=True)
    producto_id = Column(Integer, ForeignKey("productos.id"), nullable=False, index=True)
    lote_id = Column(Integer, ForeignKey("lotes.id"), nullable=True)

    cantidad = Column(Float, nullable=False)
    motivo = Column(String(20), nullable=True)
    destino = Column(String(10), nullable=True)
    fecha = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    usuario_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    cliente = relationship("Cliente")
    reparto_pedido = relationship("RepartoPedido")
    producto = relationship("Producto")
    lote = relationship("Lote")
    usuario = relationship("Usuario")

    def __repr__(self):
        return f"<Devolucion(cliente={self.cliente_id}, prod={self.producto_id}, cant={self.cantidad}, destino='{self.destino}')>"
