"""Pipeline de pedidos: tablero por estado y movimientos permitidos."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.movimiento_caja import MovimientoCaja
from app.models.movimiento_stock import MovimientoStock
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import pedidos as router_pedidos
from app.routers.pedidos import EstadoPipelineRequest
from app.services import pedido_service, producto_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_pipe", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="prev_pipe", nombre="Preventista", password_hash="x",
                            rol="preventista", activo=True))
        session.add(Usuario(username="prev_otro", nombre="Otro Preventista", password_hash="x",
                            rol="preventista", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.add(Zona(id=1, nombre="Centro", activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db, username):
    return db.query(Usuario).filter(Usuario.username == username).first()


def _cliente(db, doc="P-1", zona_id=1):
    c = Cliente(nombre=f"Cliente {doc}", numero_documento=doc, zona_id=zona_id,
                direccion="Calle 123", telefono="3884000000", activo=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo="PIPE-1", precio=100, stock=500):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio,
        "unidades_por_bulto": 12,
        "precio_unidad": precio,
        "cantidad_inicial": stock,
    })


def _pedido(db, cliente, preventista, items=None, **kwargs):
    p = pedido_service.crear_borrador(db, cliente, preventista, **kwargs)
    for producto, cantidad in (items or []):
        pedido_service.agregar_item(db, p, producto, cantidad, "unidad")
    db.refresh(p)
    return p


def test_mover_pipeline_confirma_prepara_vuelve_y_anula_sin_tocar_stock_ni_caja(db):
    cliente = _cliente(db)
    prev = _user(db, "prev_pipe")
    producto = _producto(db)
    pedido = _pedido(db, cliente, prev, items=[(producto, 2)])

    pedido, warnings = pedido_service.mover_en_pipeline(db, pedido, "CONFIRMADO")
    assert pedido.estado == "CONFIRMADO"
    assert isinstance(warnings, list)
    assert db.query(MovimientoStock).count() == 0
    assert db.query(MovimientoCaja).count() == 0

    pedido, _ = pedido_service.mover_en_pipeline(db, pedido, "preparado")
    assert pedido.estado == "PREPARADO"

    pedido, _ = pedido_service.mover_en_pipeline(db, pedido, "CONFIRMADO")
    assert pedido.estado == "CONFIRMADO"

    pedido, _ = pedido_service.mover_en_pipeline(db, pedido, "ANULADO", motivo="sin stock")
    assert pedido.estado == "ANULADO"
    assert "Anulado: sin stock" in (pedido.observaciones or "")

    with pytest.raises(ValueError, match="ya está Anulado"):
        pedido_service.mover_en_pipeline(db, pedido, "CONFIRMADO")


def test_mover_pipeline_bloquea_estados_de_reparto_y_borrador_vacio(db):
    cliente = _cliente(db)
    prev = _user(db, "prev_pipe")
    vacio = _pedido(db, cliente, prev)

    with pytest.raises(ValueError, match="no tiene ítems"):
        pedido_service.mover_en_pipeline(db, vacio, "CONFIRMADO")

    producto = _producto(db)
    pedido = _pedido(db, cliente, prev, items=[(producto, 1)])
    pedido, _ = pedido_service.mover_en_pipeline(db, pedido, "CONFIRMADO")

    with pytest.raises(ValueError, match="Repartos u Hoja de Ruta"):
        pedido_service.mover_en_pipeline(db, pedido, "EN_RUTA")
    with pytest.raises(ValueError, match="Repartos u Hoja de Ruta"):
        pedido_service.mover_en_pipeline(db, pedido, "ENTREGADO")

    pedido.estado = "ENTREGADO"
    db.commit()
    with pytest.raises(ValueError, match="no se puede mover"):
        pedido_service.mover_en_pipeline(db, pedido, "ANULADO")


def test_pipeline_agrupa_por_estado_y_resume(db):
    admin = _user(db, "admin_pipe")
    prev = _user(db, "prev_pipe")
    cliente = _cliente(db)
    producto = _producto(db)

    borrador = _pedido(db, cliente, prev, items=[(producto, 2)])
    confirmado = _pedido(db, cliente, prev, items=[(producto, 3)])
    pedido_service.mover_en_pipeline(db, confirmado, "CONFIRMADO")
    entregado = _pedido(db, cliente, prev, items=[(producto, 1)])
    entregado.estado = "ENTREGADO"
    entregado.total = 100.0
    db.commit()

    # Un pedido atrasado y uno colgado para probar filtros.
    atrasado = _pedido(db, cliente, prev, items=[(producto, 4)])
    atrasado.fecha_entrega = datetime.now(timezone.utc) - timedelta(days=2)
    db.commit()
    colgado = _pedido(db, cliente, prev, items=[(producto, 1)])
    pedido_service.mover_en_pipeline(db, colgado, "CONFIRMADO")
    colgado.fecha_pedido = datetime.now(timezone.utc) - timedelta(days=10)
    db.commit()

    resp = router_pedidos.pipeline(
        filtro="all", zona_id=None, preventista_id=None, search=None, db=db, user=admin
    )
    data = resp.data
    estados = [c["estado"] for c in data["columnas"]]
    assert estados == [
        "BORRADOR", "CONFIRMADO", "PREPARADO", "EN_RUTA",
        "REPROGRAMADO", "ENTREGADO", "RECHAZADO", "ANULADO",
    ]
    por_estado = {c["estado"]: c for c in data["columnas"]}
    assert por_estado["BORRADOR"]["cantidad"] == 2  # borrador + atrasado
    assert por_estado["CONFIRMADO"]["cantidad"] == 2  # confirmado + colgado
    assert por_estado["ENTREGADO"]["cantidad"] == 1
    assert por_estado["ENTREGADO"]["total"] == 100.0

    cards = {p["id"]: p for p in por_estado["BORRADOR"]["pedidos"]}
    assert cards[atrasado.id]["vencido"] is True
    assert cards[atrasado.id]["items_count"] == 1
    assert cards[atrasado.id]["cliente_zona_nombre"] == "Centro"
    assert cards[atrasado.id]["preventista_nombre"] == "Preventista"
    assert data["resumen"]["atrasados"] == 1
    assert data["resumen"]["abiertos"] == 4
    assert data["resumen"]["entregados"] == 1
    assert data["resumen"]["total"] == 5

    resp_atrasados = router_pedidos.pipeline(
        filtro="atrasados", zona_id=None, preventista_id=None, search=None, db=db, user=admin
    )
    ids_atrasados = [
        p["id"] for c in resp_atrasados.data["columnas"] for p in c["pedidos"]
    ]
    assert ids_atrasados == [atrasado.id]

    resp_colgados = router_pedidos.pipeline(
        filtro="colgados", zona_id=None, preventista_id=None, search=None, db=db, user=admin
    )
    ids_colgados = [
        p["id"] for c in resp_colgados.data["columnas"] for p in c["pedidos"]
    ]
    assert ids_colgados == [colgado.id]

    resp_zona = router_pedidos.pipeline(
        filtro="all", zona_id=99, preventista_id=None, search=None, db=db, user=admin
    )
    assert resp_zona.data["resumen"]["total"] == 0

    resp_search = router_pedidos.pipeline(
        filtro="all", zona_id=None, preventista_id=None, search="Cliente P-1",
        db=db, user=admin,
    )
    assert resp_search.data["resumen"]["total"] == 5
    assert borrador.id in [
        p["id"] for c in resp_search.data["columnas"] for p in c["pedidos"]
    ]


def test_pipeline_preventista_solo_ve_sus_pedidos_y_no_mueve_ajenos(db):
    prev = _user(db, "prev_pipe")
    otro = _user(db, "prev_otro")
    cliente = _cliente(db)
    producto = _producto(db)

    propio = _pedido(db, cliente, prev, items=[(producto, 1)])
    ajeno = _pedido(db, cliente, otro, items=[(producto, 1)])

    resp = router_pedidos.pipeline(
        filtro="all", zona_id=None, preventista_id=None, search=None, db=db, user=prev
    )
    ids = [p["id"] for c in resp.data["columnas"] for p in c["pedidos"]]
    assert ids == [propio.id]

    resp_mine = router_pedidos.pipeline(
        filtro="mine", zona_id=None, preventista_id=None, search=None, db=db, user=prev
    )
    ids_mine = [p["id"] for c in resp_mine.data["columnas"] for p in c["pedidos"]]
    assert ids_mine == [propio.id]

    with pytest.raises(HTTPException) as exc:
        router_pedidos.mover_estado_pipeline(
            ajeno.id, EstadoPipelineRequest(estado="CONFIRMADO"), db, prev
        )
    assert exc.value.status_code == 403


def test_router_mover_estado_responde_pedido_y_warnings(db):
    admin = _user(db, "admin_pipe")
    prev = _user(db, "prev_pipe")
    cliente = _cliente(db)
    producto = _producto(db, stock=0)
    pedido = _pedido(db, cliente, prev, items=[(producto, 2)])

    resp = router_pedidos.mover_estado_pipeline(
        pedido.id, EstadoPipelineRequest(estado="CONFIRMADO"), db, admin
    )
    assert resp.data["pedido"]["estado"] == "CONFIRMADO"
    assert any("Stock" in w or "stock" in w for w in resp.data["warnings"])

    # La auditoría no debe guardar el id del pedido como venta_id (FK a ventas).
    from app.models.auditoria import Auditoria
    evento = (
        db.query(Auditoria)
        .filter(Auditoria.tipo == "pedido_estado_pipeline")
        .order_by(Auditoria.id.desc())
        .first()
    )
    assert evento is not None
    assert evento.venta_id is None
    assert '"pedido_id"' in (evento.detalle or "")

    with pytest.raises(HTTPException) as exc:
        router_pedidos.mover_estado_pipeline(
            pedido.id, EstadoPipelineRequest(estado="EN_RUTA"), db, admin
        )
    assert exc.value.status_code == 400
    assert "Repartos" in exc.value.detail
