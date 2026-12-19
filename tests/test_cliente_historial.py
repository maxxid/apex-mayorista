"""Historial de pedidos de un cliente: fechas, ítems, cantidades e importes."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.routers import clientes as router_clientes
from app.services import cliente_historial_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_hist", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_hist").first()


def _cliente(db):
    c = Cliente(nombre="Kiosco Historial", numero_documento="H-1", activo=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo, nombre):
    p = Producto(codigo_barras=codigo, nombre=nombre, precio_venta=100, activo=True)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p


def _pedido(db, cliente, numero, estado, items, fecha, origen="AUTOVENTA",
            condicion="CONTRA_ENTREGA", total=None):
    subtotal = round(sum(c * pr for _, c, pr in items), 2)
    total = subtotal if total is None else total
    p = Pedido(
        numero=numero,
        cliente_id=cliente.id,
        sucursal_id=1,
        preventista_id=_admin(db).id,
        origen=origen,
        estado=estado,
        condicion_pago=condicion,
        fecha_pedido=fecha,
        fecha_entrega=fecha if estado == "ENTREGADO" else None,
        subtotal=subtotal,
        descuento=round(subtotal - total, 2),
        total=total,
    )
    db.add(p)
    db.flush()
    for prod, cant, precio in items:
        db.add(PedidoItem(
            pedido_id=p.id, producto_id=prod.id, unidad_pedido="unidad",
            cantidad=cant, precio_unitario=precio, subtotal=cant * precio,
            descuento=0.0, es_bonificacion=False, cantidad_entregada=cant,
        ))
    db.commit()
    return p


class TestHistorialCliente:
    def test_resumen_pedidos_items_y_top_productos(self, db):
        cliente = _cliente(db)
        papas = _producto(db, "H-P1", "Papas")
        gaseosa = _producto(db, "H-P2", "Gaseosa")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)

        p1 = _pedido(
            db, cliente, "P-00001", "ENTREGADO",
            [(papas, 2, 500.0), (gaseosa, 1, 300.0)],
            ahora - timedelta(days=3), total=1200.0,
        )
        p2 = _pedido(
            db, cliente, "P-00002", "CONFIRMADO",
            [(papas, 1, 500.0)],
            ahora - timedelta(days=1),
        )
        _pedido(
            db, cliente, "P-00003", "ANULADO",
            [(gaseosa, 10, 300.0)],
            ahora - timedelta(days=2),
        )
        _pedido(
            db, cliente, "P-00004", "BORRADOR",
            [(gaseosa, 5, 300.0)],
            ahora,
        )

        data = cliente_historial_service.historial_cliente(db, cliente)

        assert [p["numero"] for p in data["pedidos"]] == ["P-00002", "P-00003", "P-00001"]
        assert data["resumen"]["pedidos"] == 2
        assert data["resumen"]["importe_total"] == pytest.approx(1700.0)
        assert data["resumen"]["ticket_promedio"] == pytest.approx(850.0)
        assert data["resumen"]["ultimo_pedido"] is not None

        reciente = data["pedidos"][0]
        assert reciente["id"] == p2.id
        assert reciente["estado"] == "CONFIRMADO"
        assert reciente["total"] == pytest.approx(500.0)
        assert reciente["items"][0]["producto_nombre"] == "Papas"
        assert reciente["items"][0]["cantidad"] == 1.0

        viejo = data["pedidos"][2]
        assert viejo["id"] == p1.id
        assert len(viejo["items"]) == 2
        assert viejo["descuento"] == pytest.approx(100.0)
        assert viejo["total"] == pytest.approx(1200.0)

        top = {x["producto_nombre"]: x for x in data["top_productos"]}
        assert top["Papas"]["pedidos"] == 2
        assert top["Gaseosa"]["pedidos"] == 1

    def test_limite_y_hay_mas(self, db):
        cliente = _cliente(db)
        p = _producto(db, "H-P3", "Agua")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        for i in range(3):
            _pedido(
                db, cliente, f"P-1000{i}", "ENTREGADO",
                [(p, 1, 100.0)], ahora - timedelta(days=i),
            )

        data = cliente_historial_service.historial_cliente(db, cliente, limite=2)

        assert len(data["pedidos"]) == 2
        assert data["total_historial"] == 3
        assert data["hay_mas"] is True
        assert data["resumen"]["pedidos"] == 3

    def test_endpoint_y_404(self, db):
        cliente = _cliente(db)
        p = _producto(db, "H-P4", "Yerba")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        _pedido(db, cliente, "P-20001", "ENTREGADO", [(p, 2, 250.0)], ahora)

        resp = router_clientes.historial_cliente(cliente.id, 50, db, _admin(db))
        assert resp.data["cliente_id"] == cliente.id
        assert resp.data["pedidos"][0]["numero"] == "P-20001"
        assert resp.data["pedidos"][0]["items"][0]["producto_nombre"] == "Yerba"

        with pytest.raises(HTTPException) as exc:
            router_clientes.historial_cliente(99999, 50, db, _admin(db))
        assert exc.value.status_code == 404
