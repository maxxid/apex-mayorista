"""
Modelos Reparto y RepartoPedido.

Reparto es la hoja de ruta de un día para una zona/sucursal. RepartoPedido
ordena los pedidos dentro del reparto y guarda el resultado de la entrega
(estado, firma/foto, cobro y coordenadas).

`estado_entrega`: PENDIENTE | ENTREGADO | PARCIAL | RECHAZADO | REPROGRAMADO
"""

from sqlalchemy import (
    Column, Integer, String, Float, DateTime, ForeignKey, Text, Index, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from datetime import datetime, timezone
from app.database import Base


class Reparto(Base):
    __tablename__ = "repartos"

    id = Column(Integer, primary_key=True, index=True)
    fecha = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    sucursal_id = Column(Integer, ForeignKey("sucursales.id"), nullable=False, default=1)
    zona_id = Column(Integer, ForeignKey("zonas.id"), nullable=True)
    repartidor_id = Column(Integer, ForeignKey("usuarios.id"), nullable=True)

    origen = Column(String(20), nullable=False, default="REPARTO")
    estado = Column(String(20), nullable=False, default="PLANIFICADO")
    vehiculo = Column(String(100), nullable=True)
    notas = Column(Text, nullable=True)

    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))

    pedidos = relationship("RepartoPedido", back_populates="reparto",
                           cascade="all, delete-orphan")
    sucursal = relationship("Sucursal")
    zona = relationship("Zona")
    repartidor = relationship("Usuario")

    def __repr__(self):
        return f"<Reparto(id={self.id}, fecha={self.fecha}, estado='{self.estado}')>"


class RepartoPedido(Base):
    __tablename__ = "reparto_pedidos"

    id = Column(Integer, primary_key=True, index=True)
    reparto_id = Column(Integer, ForeignKey("repartos.id"), nullable=False, index=True)
    pedido_id = Column(Integer, ForeignKey("pedidos.id"), nullable=False)

    orden = Column(Integer, nullable=False, default=0)
    estado_entrega = Column(String(20), nullable=False, default="PENDIENTE")

    firma_path = Column(String(500), nullable=True)
    foto_path = Column(String(500), nullable=True)
    lat_entrega = Column(Float, nullable=True)
    lng_entrega = Column(Float, nullable=True)
    # Hora de la visita: con esto se aprende el recorrido de la zona.
    entregado_en = Column(DateTime, nullable=True)

    cobrado = Column(Float, nullable=False, default=0.0)
    medio_cobro = Column(String(30), nullable=True)
    movimiento_caja_id = Column(Integer, ForeignKey("movimientos_caja.id"), nullable=True)
    observaciones = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("reparto_id", "pedido_id", name="uq_reparto_pedido"),
        Index("ix_reparto_pedidos_reparto_orden", "reparto_id", "orden"),
    )

    reparto = relationship("Reparto", back_populates="pedidos")
    pedido = relationship("Pedido")

    def __repr__(self):
        return f"<RepartoPedido(reparto={self.reparto_id}, pedido={self.pedido_id}, estado='{self.estado_entrega}')>"
