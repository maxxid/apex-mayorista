"""Pipeline: columna Nuevos, acciones en lote (confirmar / solo stock / descartar)
y flag `remito_impreso` por pedido (individual y por lote)."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.auditoria import Auditoria
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.movimiento_stock import MovimientoStock
from app.models.pedido import Pedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import pedidos as router_pedidos
from app.routers.pedidos import (
    LotePipelineRequest,
    RemitoImpresoRequest,
    RemitosImpresosRequest,
)
from app.services import pedido_service, producto_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_lote", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="prev_lote", nombre="Preventista", password_hash="x",
                            rol="preventista", activo=True))
        session.add(Usuario(username="prev_lote_otro", nombre="Otro", password_hash="x",
                            rol="preventista", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.add(Zona(id=1, nombre="Centro", activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db, username):
    return db.query(Usuario).filter(Usuario.username == username).first()


def _cliente(db, doc="L-1"):
    c = Cliente(nombre=f"Cliente {doc}", numero_documento=doc, zona_id=1,
                direccion="Calle 123", activo=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _producto(db, codigo="LOTE-1", precio=100, stock=500):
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


def test_pipeline_muestra_columna_nuevos_y_remito_impreso_por_defecto(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    cliente = _cliente(db)
    producto = _producto(db)
    pedido = _pedido(db, cliente, prev, items=[(producto, 1)])

    resp = router_pedidos.pipeline(
        filtro="all", zona_id=None, preventista_id=None, search=None, db=db, user=admin
    )
    primera = resp.data["columnas"][0]
    assert primera["estado"] == "BORRADOR"
    assert primera["label"] == "Nuevos"
    assert primera["cantidad"] == 1
    card = primera["pedidos"][0]
    assert card["id"] == pedido.id
    assert card["remito_impreso"] is False
    assert router_pedidos.obtener(pedido.id, db=db, user=admin).data["remito_impreso"] is False


def test_marcar_remito_impreso_individual_y_por_lote(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    otro = _user(db, "prev_lote_otro")
    cliente = _cliente(db)
    producto = _producto(db)
    p1 = _pedido(db, cliente, prev, items=[(producto, 1)])
    p2 = _pedido(db, cliente, prev, items=[(producto, 2)])
    ajeno = _pedido(db, cliente, otro, items=[(producto, 1)])

    r1 = router_pedidos.marcar_remito_impreso(
        p1.id, RemitoImpresoRequest(impreso=True), db=db, user=admin
    )
    assert r1.data["remito_impreso"] is True
    assert db.query(Pedido).filter(Pedido.id == p1.id).first().remito_impreso is True
    assert db.query(Auditoria).filter(
        Auditoria.tipo == "pedido_remito_impreso", Auditoria.venta_numero == p1.numero
    ).count() == 1

    lote = router_pedidos.marcar_remitos_impresos(
        RemitosImpresosRequest(pedido_ids=[p1.id, p2.id], impreso=True), db=db, user=admin
    )
    assert lote.data["actualizados"] == 1  # p1 ya estaba marcado
    por_id = {p["id"]: p for p in lote.data["pedidos"]}
    assert por_id[p1.id]["remito_impreso"] is True
    assert por_id[p2.id]["remito_impreso"] is True
    assert db.query(Pedido).filter(Pedido.id == p2.id).first().remito_impreso is True

    resp = router_pedidos.pipeline(
        filtro="all", zona_id=None, preventista_id=None, search=None, db=db, user=admin
    )
    cards = {p["id"]: p for c in resp.data["columnas"] for p in c["pedidos"]}
    assert cards[p1.id]["remito_impreso"] is True
    assert cards[p2.id]["remito_impreso"] is True

    # Desmarcar
    r2 = router_pedidos.marcar_remito_impreso(
        p1.id, RemitoImpresoRequest(impreso=False), db=db, user=admin
    )
    assert r2.data["remito_impreso"] is False

    # Un preventista no puede tocar el remito de un pedido ajeno
    with pytest.raises(HTTPException) as exc:
        router_pedidos.marcar_remito_impreso(
            ajeno.id, RemitoImpresoRequest(impreso=True), db=db, user=prev
        )
    assert exc.value.status_code == 403
    assert db.query(Pedido).filter(Pedido.id == ajeno.id).first().remito_impreso is False

    with pytest.raises(HTTPException) as exc:
        router_pedidos.marcar_remitos_impresos(
            RemitosImpresosRequest(pedido_ids=[p1.id, ajeno.id], impreso=True), db=db, user=prev
        )
    assert exc.value.status_code == 403
    assert db.query(Pedido).filter(Pedido.id == p1.id).first().remito_impreso is False


def test_lote_confirmar_todos_confirma_y_reporta_avisos(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    cliente = _cliente(db)
    prod_ok = _producto(db, codigo="OK-1", stock=100)
    prod_sin = _producto(db, codigo="SIN-1", stock=0)

    p_ok = _pedido(db, cliente, prev, items=[(prod_ok, 2)])
    p_sin = _pedido(db, cliente, prev, items=[(prod_sin, 1)])
    p_confirmado = _pedido(db, cliente, prev, items=[(prod_ok, 1)])
    pedido_service.mover_en_pipeline(db, p_confirmado, "CONFIRMADO")
    p_vacio = _pedido(db, cliente, prev)

    resp = router_pedidos.lote_pipeline(
        LotePipelineRequest(
            accion="confirmar_todos",
            pedido_ids=[p_ok.id, p_sin.id, p_confirmado.id, p_vacio.id, 99999],
        ),
        db=db, user=admin,
    )
    data = resp.data
    assert data["confirmados"] == 2
    assert data["descartados"] == 0
    omitidos = {o["pedido_id"]: o["motivo"] for o in data["omitidos"]}
    assert "Nuevos" in omitidos[p_confirmado.id]
    assert "ítems" in omitidos[p_vacio.id]
    assert omitidos[99999] == "Pedido no encontrado"
    assert [w["pedido_id"] for w in data["con_warnings"]] == [p_sin.id]
    assert any("Stock" in m for m in data["con_warnings"][0]["warnings"])
    assert "cambios" not in data

    for p in (p_ok, p_sin, p_confirmado, p_vacio):
        db.refresh(p)
    assert p_ok.estado == "CONFIRMADO"
    assert p_sin.estado == "CONFIRMADO"
    assert p_vacio.estado == "BORRADOR"
    assert db.query(MovimientoStock).count() == 0
    assert db.query(Auditoria).filter(
        Auditoria.tipo == "pedido_estado_pipeline", Auditoria.venta_numero == p_ok.numero
    ).count() == 1


def test_lote_confirmar_solo_stock_disponible_omite_faltantes(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    cliente = _cliente(db)
    prod_ok = _producto(db, codigo="OK-2", stock=100)
    prod_sin = _producto(db, codigo="SIN-2", stock=0)

    p_ok = _pedido(db, cliente, prev, items=[(prod_ok, 2)])
    p_sin = _pedido(db, cliente, prev, items=[(prod_sin, 3)])
    p_vacio = _pedido(db, cliente, prev)

    resp = router_pedidos.lote_pipeline(
        LotePipelineRequest(
            accion="confirmar_con_stock",
            pedido_ids=[p_ok.id, p_sin.id, p_vacio.id],
        ),
        db=db, user=admin,
    )
    data = resp.data
    assert data["confirmados"] == 1
    omitidos = {o["pedido_id"]: o["motivo"] for o in data["omitidos"]}
    assert "Stock insuficiente" in omitidos[p_sin.id]
    assert "Se puede confirmar igual" not in omitidos[p_sin.id]
    assert "ítems" in omitidos[p_vacio.id]
    assert data["con_warnings"] == []

    for p in (p_ok, p_sin, p_vacio):
        db.refresh(p)
    assert p_ok.estado == "CONFIRMADO"
    assert p_sin.estado == "BORRADOR"
    assert p_vacio.estado == "BORRADOR"


def test_lote_descartar_todos_anula_solo_los_nuevos(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    cliente = _cliente(db)
    producto = _producto(db)
    p1 = _pedido(db, cliente, prev, items=[(producto, 1)])
    p2 = _pedido(db, cliente, prev, items=[(producto, 1)])
    p_conf = _pedido(db, cliente, prev, items=[(producto, 1)])
    pedido_service.mover_en_pipeline(db, p_conf, "CONFIRMADO")

    resp = router_pedidos.lote_pipeline(
        LotePipelineRequest(
            accion="descartar_todos",
            pedido_ids=[p1.id, p2.id, p_conf.id],
            motivo="limpieza de pedidos viejos",
        ),
        db=db, user=admin,
    )
    data = resp.data
    assert data["descartados"] == 2
    assert data["confirmados"] == 0
    assert len(data["omitidos"]) == 1 and data["omitidos"][0]["pedido_id"] == p_conf.id

    for p in (p1, p2, p_conf):
        db.refresh(p)
    assert p1.estado == "ANULADO"
    assert p2.estado == "ANULADO"
    assert "Anulado: limpieza de pedidos viejos" in (p1.observaciones or "")
    assert p_conf.estado == "CONFIRMADO"


def test_lote_pipeline_valida_accion_ids_y_dueno(db):
    admin = _user(db, "admin_lote")
    prev = _user(db, "prev_lote")
    otro = _user(db, "prev_lote_otro")
    cliente = _cliente(db)
    producto = _producto(db)
    propio = _pedido(db, cliente, prev, items=[(producto, 1)])
    ajeno = _pedido(db, cliente, otro, items=[(producto, 1)])

    with pytest.raises(HTTPException) as exc:
        router_pedidos.lote_pipeline(
            LotePipelineRequest(accion="borrar_todo", pedido_ids=[propio.id]), db=db, user=admin
        )
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        router_pedidos.lote_pipeline(
            LotePipelineRequest(accion="confirmar_todos", pedido_ids=[]), db=db, user=admin
        )
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        router_pedidos.lote_pipeline(
            LotePipelineRequest(accion="confirmar_todos", pedido_ids=[propio.id, ajeno.id]),
            db=db, user=prev,
        )
    assert exc.value.status_code == 403
    db.refresh(propio)
    db.refresh(ajeno)
    assert propio.estado == "BORRADOR"
    assert ajeno.estado == "BORRADOR"

    # El dueño sí puede confirmar el suyo en lote
    ok = router_pedidos.lote_pipeline(
        LotePipelineRequest(accion="confirmar_todos", pedido_ids=[propio.id]),
        db=db, user=prev,
    )
    assert ok.data["confirmados"] == 1
    db.refresh(propio)
    assert propio.estado == "CONFIRMADO"
