"""Pedidos de preventa tomados sin señal (Tramo B).

- `POST /api/pedidos/offline` crea (o retoma un borrador) y confirma todo o nada.
- Idempotente por `idempotency_key`: reintentar no duplica pedido ni visita.
- Respeta precios congelados en el teléfono, fecha de entrega, nota y hora real
  de la visita; permite clientes/productos dados de baja después de tomarlo.
"""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido
from app.models.producto import Producto
from app.models.usuario import Sucursal, Usuario
from app.models.visita_cliente import VisitaCliente
from app.routers import pedidos as router
from app.routers.pedidos import PedidoOfflineCreate, PedidoOfflineItem


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine, autoflush=False)()
    try:
        session.add_all([
            Sucursal(id=1, nombre="Central"),
            Usuario(id=1, username="admin_off", nombre="Admin", password_hash="x", rol="admin", activo=True),
            Usuario(id=2, username="prev_off", nombre="Prev", password_hash="x", rol="preventista", activo=True),
            ListaPrecio(id=1, nombre="General", es_default=True, activo=True),
            Cliente(id=1, nombre="Kiosco", activo=True),
            Cliente(id=2, nombre="Baja", activo=False),
            Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                     stock_actual=50, controla_stock=True, activo=True),
            Producto(id=2, nombre="B", codigo_barras="2", precio_venta=50, precio_costo=20,
                     stock_actual=50, controla_stock=True, activo=True),
        ])
        session.commit()
        yield session
    finally:
        session.close()


def _prev(db):
    return db.get(Usuario, 2)


def _payload(**over):
    base = dict(
        idempotency_key="off-test-0001",
        cliente_id=1,
        items=[dict(producto_id=1, cantidad=3, unidad_pedido="unidad", precio_unitario=80.0)],
        condicion_pago="CUENTA_CORRIENTE",
        observaciones="entregar después de las 17",
        fecha_entrega=datetime(2027, 1, 4),
        lat=-24.1,
        lng=-65.3,
        fecha_visita=(datetime.now(timezone.utc) - timedelta(hours=2)),
    )
    base.update(over)
    return PedidoOfflineCreate(**base)


def test_crea_y_confirma_con_precio_congelado_y_visita_real(db):
    data = router.crear_offline(_payload(), db=db, user=_prev(db)).data
    assert data["idempotente"] is False
    pedido = data["pedido"]
    assert pedido["estado"] == "CONFIRMADO"
    assert pedido["total"] == 240.0  # 3 x $80 congelados, no los $100 actuales
    assert pedido["items"][0]["precio_unitario"] == 80.0
    assert pedido["observaciones"] == "entregar después de las 17"
    assert pedido["fecha_entrega"].startswith("2027-01-04")
    assert pedido["lat_captura"] == -24.1 and pedido["lng_captura"] == -65.3
    assert data["warnings"] == [] or isinstance(data["warnings"], list)

    assert db.query(Pedido).count() == 1
    visita = db.query(VisitaCliente).one()
    assert visita.resultado == "COMPRO" and visita.pedido_id == pedido["id"]
    # La hora real del teléfono se conserva (SQLite la guarda UTC naive).
    guardada = visita.fecha.replace(tzinfo=timezone.utc)
    assert abs((guardada - (datetime.now(timezone.utc) - timedelta(hours=2))).total_seconds()) < 60

    # Reintento con la misma clave: mismo pedido, sin duplicar visita.
    otra = router.crear_offline(_payload(), db=db, user=_prev(db)).data
    assert otra["idempotente"] is True
    assert otra["pedido"]["id"] == pedido["id"]
    assert otra["pedido"]["numero"] == pedido["numero"]
    assert db.query(Pedido).count() == 1
    assert db.query(VisitaCliente).count() == 1


def test_retoma_y_confirma_un_borrador_creado_online(db):
    borrador = router.crear(
        router.PedidoCreate(cliente_id=1, items=[{"producto_id": 1, "cantidad": 1}]),
        db=db, user=_prev(db),
    ).data
    data = router.crear_offline(_payload(
        idempotency_key="off-test-0002",
        pedido_id=borrador["id"],
        items=[dict(producto_id=2, cantidad=2, unidad_pedido="unidad", precio_unitario=40.0)],
    ), db=db, user=_prev(db)).data
    assert data["idempotente"] is False
    pedido = data["pedido"]
    assert pedido["id"] == borrador["id"]
    assert pedido["numero"] == borrador["numero"]
    assert pedido["estado"] == "CONFIRMADO"
    assert [i["producto_id"] for i in pedido["items"]] == [2]
    assert pedido["items"][0]["precio_unitario"] == 40.0
    assert pedido["total"] == 80.0
    assert db.query(Pedido).count() == 1
    assert db.query(VisitaCliente).count() == 1

    # Un borrador ya confirmado no se puede volver a tocar con otra clave.
    with pytest.raises(HTTPException) as exc:
        router.crear_offline(_payload(
            idempotency_key="off-test-0003",
            pedido_id=borrador["id"],
        ), db=db, user=_prev(db))
    assert exc.value.status_code == 400


def test_acepta_cliente_y_producto_dados_de_baja_despues_de_tomarlo(db):
    c = db.get(Cliente, 1)
    p = db.get(Producto, 1)
    c.activo = False
    p.activo = False
    db.commit()
    data = router.crear_offline(_payload(idempotency_key="off-test-0004"), db=db, user=_prev(db)).data
    assert data["pedido"]["estado"] == "CONFIRMADO"
    assert data["pedido"]["cliente_id"] == 1


def test_sin_items_o_con_producto_invalido_no_deja_pedido(db):
    with pytest.raises(HTTPException) as exc:
        router.crear_offline(_payload(idempotency_key="off-test-0005", items=[]), db=db, user=_prev(db))
    assert exc.value.status_code == 400
    with pytest.raises(HTTPException) as exc:
        router.crear_offline(_payload(
            idempotency_key="off-test-0006",
            items=[dict(producto_id=999, cantidad=1)],
        ), db=db, user=_prev(db))
    assert exc.value.status_code == 404
    assert db.query(Pedido).count() == 0
    assert db.query(VisitaCliente).count() == 0


def test_cliente_ajeno_al_preventista_no_se_puede_tocar(db):
    # Un preventista no puede retomar un borrador de otro.
    ajeno = router.crear(
        router.PedidoCreate(cliente_id=1, items=[{"producto_id": 1, "cantidad": 1}]),
        db=db, user=db.get(Usuario, 1),
    ).data
    with pytest.raises(HTTPException) as exc:
        router.crear_offline(_payload(
            idempotency_key="off-test-0007",
            pedido_id=ajeno["id"],
        ), db=db, user=_prev(db))
    assert exc.value.status_code == 403
