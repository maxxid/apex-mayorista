"""Desglose de deuda de cuenta corriente por pedidos y sus detalles."""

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
from app.models.venta import Venta, VentaItem
from app.routers import clientes as router_clientes
from app.services import cuenta_corriente_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_cc", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_cc").first()


def _cliente(db, saldo=0.0, doc="CC-1"):
    c = Cliente(
        nombre=f"Cliente {doc}", numero_documento=doc,
        saldo_cta_corriente=saldo, limite_credito=10000, activo=True,
    )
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


def _credito_con_pedido(db, cliente, numero, total, items, fecha, origen="AUTOVENTA"):
    """Crea un pedido entregado + venta confirmada en cuenta corriente."""
    pedido = Pedido(
        numero=numero,
        cliente_id=cliente.id,
        sucursal_id=1,
        origen=origen,
        estado="ENTREGADO",
        condicion_pago="CUENTA_CORRIENTE",
        fecha_pedido=fecha,
        fecha_entrega=fecha,
        subtotal=total,
        descuento=0.0,
        total=total,
    )
    db.add(pedido)
    db.flush()
    for producto, cantidad, precio in items:
        db.add(PedidoItem(
            pedido_id=pedido.id, producto_id=producto.id, unidad_pedido="unidad",
            cantidad=cantidad, precio_unitario=precio,
            subtotal=cantidad * precio, es_bonificacion=False,
            cantidad_entregada=cantidad,
        ))
    venta = Venta(
        numero="V-" + numero.split("-")[-1],
        cliente_id=cliente.id,
        usuario_id=_admin(db).id,
        sucursal_id=1,
        fecha=fecha,
        subtotal=total,
        descuento=0.0,
        total=total,
        medio_pago="cta_corriente",
        estado="confirmada",
        notas=f"Pedido {numero}",
    )
    db.add(venta)
    db.flush()
    for producto, cantidad, precio in items:
        db.add(VentaItem(
            venta_id=venta.id, producto_id=producto.id, cantidad=cantidad,
            precio_unitario=precio, subtotal=cantidad * precio,
            unidad_pedido="unidad",
        ))
    pedido.venta_id = venta.id
    db.commit()
    return pedido, venta


class TestDesgloseCuentaCorriente:
    def test_deuda_por_pedidos_con_items_y_pagos_fifo(self, db):
        cliente = _cliente(db, saldo=1200.0)
        p1 = _producto(db, "CC-P1", "Papas")
        p2 = _producto(db, "CC-P2", "Gaseosa")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        _, _ = _credito_con_pedido(
            db, cliente, "P-00001", 1000.0,
            [(p1, 2, 500.0)], ahora - timedelta(days=2),
        )
        _, _ = _credito_con_pedido(
            db, cliente, "P-00002", 600.0,
            [(p2, 3, 200.0)], ahora - timedelta(days=1),
        )

        data = cuenta_corriente_service.desglose_deuda(db, cliente)

        assert data["saldo"] == pytest.approx(1200.0)
        assert data["total_pedidos"] == pytest.approx(1600.0)
        assert data["pagos_aplicados"] == pytest.approx(400.0)
        assert data["total_pendiente_pedidos"] == pytest.approx(1200.0)
        assert data["saldo_sin_pedidos"] == 0.0
        # Los pagos se imputan al más antiguo: P-1 queda parcialmente pagado.
        assert [p["numero"] for p in data["pedidos"]] == ["P-00002", "P-00001"]
        reciente, viejo = data["pedidos"]
        assert reciente["pendiente"] == pytest.approx(600.0)
        assert reciente["pagado"] == 0.0
        assert viejo["pendiente"] == pytest.approx(600.0)
        assert viejo["pagado"] == pytest.approx(400.0)
        assert reciente["items"][0]["producto_nombre"] == "Gaseosa"
        assert reciente["items"][0]["cantidad"] == 3.0
        assert reciente["items"][0]["precio_unitario"] == pytest.approx(200.0)
        assert viejo["items"][0]["producto_nombre"] == "Papas"
        assert viejo["tipo_documento"] == "PEDIDO"
        assert viejo["pedido_id"]

    def test_saldo_sin_pedidos_cuando_la_deuda_supera_los_documentos(self, db):
        cliente = _cliente(db, saldo=500.0)
        p = _producto(db, "CC-P3", "Agua")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        _credito_con_pedido(
            db, cliente, "P-00003", 200.0, [(p, 1, 200.0)], ahora,
        )

        data = cuenta_corriente_service.desglose_deuda(db, cliente)

        assert data["total_pendiente_pedidos"] == pytest.approx(200.0)
        assert data["saldo_sin_pedidos"] == pytest.approx(300.0)
        assert data["pedidos"][0]["pendiente"] == pytest.approx(200.0)

    def test_sin_deuda_no_lista_pedidos_pendientes(self, db):
        cliente = _cliente(db, saldo=0.0)
        p = _producto(db, "CC-P4", "Jugo")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        _credito_con_pedido(
            db, cliente, "P-00004", 100.0, [(p, 1, 100.0)], ahora,
        )

        data = cuenta_corriente_service.desglose_deuda(db, cliente)

        assert data["saldo"] == 0.0
        assert data["pedidos"] == []
        assert data["saldo_sin_pedidos"] == 0.0
        assert data["pagos_aplicados"] == pytest.approx(100.0)

    def test_venta_en_cuenta_corriente_sin_pedido_aparece_como_venta(self, db):
        cliente = _cliente(db, saldo=300.0)
        p = _producto(db, "CC-P5", "Galletas")
        venta = Venta(
            numero="V-00099", cliente_id=cliente.id, usuario_id=_admin(db).id,
            sucursal_id=1, subtotal=300.0, total=300.0,
            medio_pago="cta_corriente", estado="confirmada",
        )
        db.add(venta)
        db.flush()
        db.add(VentaItem(
            venta_id=venta.id, producto_id=p.id, cantidad=2,
            precio_unitario=150.0, subtotal=300.0,
        ))
        db.commit()

        data = cuenta_corriente_service.desglose_deuda(db, cliente)

        assert len(data["pedidos"]) == 1
        doc = data["pedidos"][0]
        assert doc["tipo_documento"] == "VENTA"
        assert doc["numero"] == "V-00099"
        assert doc["pedido_id"] is None
        assert doc["items"][0]["producto_nombre"] == "Galletas"

    def test_endpoint_devuelve_desglose_y_404(self, db):
        cliente = _cliente(db, saldo=250.0)
        p = _producto(db, "CC-P6", "Yerba")
        ahora = datetime.now(timezone.utc).replace(tzinfo=None)
        _credito_con_pedido(
            db, cliente, "P-00006", 250.0, [(p, 1, 250.0)], ahora,
        )

        resp = router_clientes.cuenta_corriente(cliente.id, db, _admin(db))
        assert resp.data["cliente_id"] == cliente.id
        assert resp.data["saldo"] == pytest.approx(250.0)
        assert resp.data["pedidos"][0]["items"][0]["producto_nombre"] == "Yerba"

        with pytest.raises(HTTPException) as exc:
            router_clientes.cuenta_corriente(99999, db, _admin(db))
        assert exc.value.status_code == 404
