"""Tomar pedidos: nada se pierde al cargar rápido, y se puede corregir."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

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
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.visita_cliente import VisitaCliente
from app.routers import pedidos as router
from app.routers.clientes import _habitual_data
from app.services import entrega_service, pedido_service, stock_service


@pytest.fixture
def Sesion(tmp_path):
    # En archivo y sin autoflush, como la app: hace falta para probar en paralelo.
    engine = create_engine(
        f"sqlite:///{tmp_path / 'p.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        Usuario(id=2, username="p", nombre="Prev", password_hash="x", rol="preventista"),
        ListaPrecio(id=1, nombre="General", es_default=True),
        Cliente(id=1, nombre="Kiosco", activo=True),
        Cliente(id=2, nombre="De baja", activo=False),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=50, activo=True),
        Producto(id=2, nombre="Sin precio", codigo_barras="2", precio_venta=0, precio_costo=0,
                 stock_actual=50, activo=True),
        Producto(id=3, nombre="Borrado", codigo_barras="3", precio_venta=100, precio_costo=0,
                 stock_actual=50, activo=False),
        Producto(id=4, nombre="Servicio", codigo_barras="4", precio_venta=100, precio_costo=0,
                 stock_actual=0, controla_stock=False, activo=True),
    ])
    s.commit()
    s.close()
    yield fabrica
    engine.dispose()


@pytest.fixture
def db(Sesion):
    s = Sesion()
    yield s
    s.close()


def _crear(db, items=((1, 2),), usuario=1, **k):
    datos = router.PedidoCreate(
        cliente_id=k.pop("cliente_id", 1),
        items=[{"producto_id": p, "cantidad": c} for p, c in items], **k)
    return router.crear(datos, db=db, user=db.get(Usuario, usuario)).data


def test_toques_a_la_vez_no_pierden_unidades(Sesion, db):
    pid = _crear(db, items=())["id"]

    def tocar(_):
        s = Sesion()
        try:
            pedido_service.agregar_item(s, s.get(Pedido, pid), s.get(Producto, 1), 1)
        finally:
            s.close()

    with ThreadPoolExecutor(6) as ex:
        list(ex.map(tocar, range(12)))
    db.expire_all()
    pedido = db.get(Pedido, pid)
    assert [i.cantidad for i in pedido.items] == [12]
    assert pedido.total == 1200


@pytest.mark.parametrize("malo", [2, 3, 999])
def test_un_producto_invalido_no_deja_el_pedido_a_medias(db, malo):
    with pytest.raises(HTTPException):
        _crear(db, items=((1, 1), (malo, 1)))
    assert db.query(Pedido).count() == 0

    pid = _crear(db)["id"]
    with pytest.raises(HTTPException):
        router.actualizar(pid, router.PedidoUpdate(
            items=[{"producto_id": 1, "cantidad": 9}, {"producto_id": malo, "cantidad": 1}]
        ), db=db, user=db.get(Usuario, 1))
    db.expire_all()
    assert [i.cantidad for i in db.get(Pedido, pid).items] == [2]


def test_reemplazar_renglones(db):
    pid = _crear(db)["id"]
    data = router.actualizar(pid, router.PedidoUpdate(
        items=[{"producto_id": 1, "cantidad": 5}]), db=db, user=db.get(Usuario, 1)).data
    assert [i["cantidad"] for i in data["items"]] == [5]
    assert data["total"] == 500


def test_no_se_toma_pedido_a_un_cliente_de_baja(db):
    with pytest.raises(HTTPException):
        _crear(db, cliente_id=2)
    assert db.query(Pedido).count() == 0


def test_modificar_un_pedido_confirmado(db):
    pid = _crear(db)["id"]
    admin = db.get(Usuario, 1)
    pedido = db.get(Pedido, pid)
    pedido_service.confirmar(db, pedido)
    pedido_service.marcar_remitos_impresos(db, [pedido], True)
    assert stock_service.disponible_bulk(db, [1])[1][0] == 48

    data = router.reabrir(pid, db=db, user=admin).data
    assert (data["estado"], data["remito_impreso"]) == ("BORRADOR", False)
    assert stock_service.disponible_bulk(db, [1])[1][0] == 50

    pedido_service.agregar_item(db, pedido, db.get(Producto, 1), 3)
    pedido_service.confirmar(db, pedido)
    assert pedido.total == 500
    assert stock_service.disponible_bulk(db, [1])[1][0] == 45
    assert db.query(VisitaCliente).count() == 1  # es la misma visita


def test_no_se_reabre_si_ya_se_preparo_o_esta_en_un_reparto(db):
    admin = db.get(Usuario, 1)
    pid = _crear(db)["id"]
    pedido = db.get(Pedido, pid)
    pedido_service.confirmar(db, pedido)
    reparto = Reparto(sucursal_id=1, repartidor_id=1, estado="PLANIFICADO", fecha=datetime.now(timezone.utc))
    db.add(reparto)
    db.flush()
    db.add(RepartoPedido(reparto_id=reparto.id, pedido_id=pid, orden=1))
    db.commit()
    with pytest.raises(HTTPException, match="reparto"):
        router.reabrir(pid, db=db, user=admin)

    otro = db.get(Pedido, _crear(db)["id"])
    pedido_service.confirmar(db, otro)
    pedido_service.mover_en_pipeline(db, otro, "PREPARADO")
    with pytest.raises(HTTPException, match="ya se prepar"):
        router.reabrir(otro.id, db=db, user=admin)


def test_el_preventista_no_reabre_pedidos_ajenos(db):
    pid = _crear(db)["id"]
    pedido_service.confirmar(db, db.get(Pedido, pid))
    with pytest.raises(HTTPException) as e:
        router.reabrir(pid, db=db, user=db.get(Usuario, 2))
    assert e.value.status_code == 403


def test_fecha_y_nota_se_guardan_y_se_borran(db):
    pid = _crear(db)["id"]
    admin = db.get(Usuario, 1)
    data = router.actualizar(pid, router.PedidoUpdate(
        fecha_entrega="2027-01-04", observaciones=" después de las 17 "), db=db, user=admin).data
    assert data["fecha_entrega"].startswith("2027-01-04")
    assert data["observaciones"] == "después de las 17"
    # Cambiar otra cosa no toca la fecha; mandarla vacía la borra.
    router.actualizar(pid, router.PedidoUpdate(condicion_pago="CONTRA_ENTREGA"), db=db, user=admin)
    assert db.get(Pedido, pid).fecha_entrega is not None
    data = router.actualizar(pid, router.PedidoUpdate(fecha_entrega=None), db=db, user=admin).data
    assert data["fecha_entrega"] is None


def test_avisos_solo_cuando_corresponden(db):
    cliente = db.get(Cliente, 1)
    cliente.limite_credito, cliente.saldo_cta_corriente = 1000, 900
    db.commit()
    contado = db.get(Pedido, _crear(db, condicion_pago="CONTRA_ENTREGA", items=((1, 5), (4, 3)))["id"])
    # Se paga al entregar, y el servicio no lleva stock.
    assert pedido_service.previsualizar_confirmacion(db, contado) == []
    fiado = db.get(Pedido, _crear(db, condicion_pago="CUENTA_CORRIENTE", items=((1, 5),))["id"])
    assert "límite de crédito" in pedido_service.previsualizar_confirmacion(db, fiado)[0]
    cliente.saldo_cta_corriente = 1500
    db.commit()
    assert "ya debe" in pedido_service.previsualizar_confirmacion(db, contado)[0]


def test_al_entregar_queda_la_fecha_real_y_habitual_sin_borrados(db):
    pid = _crear(db)["id"]
    admin = db.get(Usuario, 1)
    router.actualizar(pid, router.PedidoUpdate(fecha_entrega="2030-01-04"), db=db, user=admin)
    pedido = db.get(Pedido, pid)
    pedido_service.confirmar(db, pedido)
    reparto = Reparto(sucursal_id=1, repartidor_id=1, estado="EN_RUTA", fecha=datetime.now(timezone.utc))
    db.add(reparto)
    db.flush()
    rp = RepartoPedido(reparto_id=reparto.id, pedido_id=pid, orden=1)
    db.add(rp)
    pedido.estado = "EN_RUTA"
    db.commit()
    entrega_service.entregar(db, rp, "ENTREGADO")
    assert pedido.fecha_entrega.year != 2030
    cliente = db.get(Cliente, 1)
    assert [f["producto_id"] for f in _habitual_data(db, cliente)] == [1]
    db.get(Producto, 1).activo = False
    db.commit()
    assert _habitual_data(db, cliente) == []


def test_el_pedido_nace_con_fecha_y_se_vacia_de_una(db):
    datos = router.PedidoCreate(
        cliente_id=1, fecha_entrega="2027-01-04", items=[{"producto_id": 1, "cantidad": 2}])
    admin = db.get(Usuario, 1)
    data = router.crear(datos, db=db, user=admin).data
    assert data["fecha_entrega"].startswith("2027-01-04")
    data = router.actualizar(data["id"], router.PedidoUpdate(items=[]), db=db, user=admin).data
    assert data["items"] == [] and data["total"] == 0 and data["descuento"] == 0
    assert data["fecha_entrega"].startswith("2027-01-04")
