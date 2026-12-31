"""Despacho: tomar pedidos, llevarlos, entregarlos y rendir, con cualquier rol de la calle."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import caja_reparto as r_caja
from app.routers import despacho as router
from app.routers import entregas as r_entregas
from app.services import caja_service, comprobante_service, pedido_service


@pytest.fixture
def Sesion(tmp_path, monkeypatch):
    monkeypatch.setattr(comprobante_service, "DOCS_DIR", str(tmp_path / "docs"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'd.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin", activo=True),
        Usuario(id=2, username="p", nombre="Pre", password_hash="x", rol="preventista", activo=True),
        Usuario(id=3, username="r", nombre="Rep", password_hash="x", rol="repartidor", activo=True),
        ListaPrecio(id=1, nombre="General", es_default=True),
        Zona(id=1, nombre="Norte"), Zona(id=2, nombre="Sur"),
        Cliente(id=1, nombre="Uno", activo=True, zona_id=1),
        Cliente(id=2, nombre="Dos", activo=True, zona_id=2),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=10, activo=True),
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


def _pedido(db, cliente=1, estado="PREPARADO", cant=2, preventista=1):
    p = Pedido(numero=f"P-{db.query(Pedido).count() + 1}", cliente_id=cliente, sucursal_id=1,
               preventista_id=preventista, estado=estado, fecha_pedido=datetime.now(timezone.utc),
               condicion_pago="CONTRA_ENTREGA", origen="PREVENTA")
    p.items.append(PedidoItem(producto_id=1, cantidad=cant, unidad_pedido="unidad",
                              precio_unitario=100, subtotal=cant * 100))
    db.add(p)
    db.flush()
    pedido_service.recalcular_totales(db, p)
    db.commit()
    return p.id


def _u(db, i=2):
    return db.get(Usuario, i)


def _ids(*ids):
    return router.IdsRequest(pedido_ids=list(ids))


def _estado(db, pid):
    db.expire_all()
    return db.get(Pedido, pid).estado


def _parada(db, pid):
    return db.query(RepartoPedido).filter_by(pedido_id=pid, estado_entrega="PENDIENTE").one()


def _entregar(db, pid, usuario=2, estado="ENTREGADO", monto=200):
    return r_entregas.entregar(r_entregas.EntregaRequest(
        reparto_pedido_id=_parada(db, pid).id, estado_entrega=estado,
        cobros=[{"medio_pago": "efectivo", "monto": monto}] if monto else [],
    ), db=db, user=_u(db, usuario)).data


def test_dia_completo_de_un_preventista_con_pedido_ajeno(db):
    pid = _pedido(db, estado="BORRADOR", preventista=1)
    assert router.confirmar(router.ConfirmarRequest(pedido_ids=[pid]), db=db, user=_u(db)).data["hechos"] == 1
    assert router.armar(_ids(pid), db=db, user=_u(db)).data["hechos"] == 1
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert _estado(db, pid) == "EN_RUTA"

    tablero = router.tablero(db=db, user=_u(db)).data
    assert tablero["pedidos"][0]["reparto"]["mio"] is True
    assert tablero["mis_repartos"][0]["faltan"] == 1

    _entregar(db, pid)
    assert _estado(db, pid) == "ENTREGADO"
    tablero = router.tablero(db=db, user=_u(db)).data
    assert tablero["pedidos"] == []  # ya se ve en Ventas
    assert tablero["mis_repartos"][0]["caja"]["total"] == 200

    caja_service.abrir_caja(db, 0, 1)
    resumen = r_caja.cerrar(tablero["mis_repartos"][0]["id"], db=db, user=_u(db)).data
    assert resumen["total"] == 200
    assert router.tablero(db=db, user=_u(db)).data["mis_repartos"] == []


def test_segunda_tanda_va_al_mismo_reparto_y_a_la_misma_caja(db):
    a, b = _pedido(db), _pedido(db, cliente=2)
    router.llevar(_ids(a), db=db, user=_u(db))
    assert db.query(Reparto).one().zona_id == 1
    router.llevar(_ids(b), db=db, user=_u(db))
    assert len(db.query(Reparto).one().pedidos) == 2
    assert db.query(Reparto).one().zona_id is None  # mezcla zonas
    assert db.query(CajaReparto).count() == 1


def test_no_usa_la_ruta_de_autoventa(db):
    db.add(Reparto(id=50, repartidor_id=2, origen="AUTOVENTA", estado="EN_RUTA", sucursal_id=1))
    db.commit()
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert _parada(db, pid).reparto_id != 50
    assert [r["id"] for r in router.tablero(db=db, user=_u(db)).data["mis_repartos"]] != [50]


def test_lo_que_ya_lleva_otro_se_informa_y_el_resto_se_toma(db):
    a, b = _pedido(db), _pedido(db)
    router.llevar(_ids(a), db=db, user=_u(db, 3))
    r = router.llevar(_ids(a, b), db=db, user=_u(db)).data
    assert r["hechos"] == 1 and r["omitidos"][0]["motivo"] == "Lo lleva Rep"
    with pytest.raises(HTTPException, match="Lo lleva Rep"):
        router.llevar(_ids(a), db=db, user=_u(db))


def test_dos_personas_a_la_vez_no_se_llevan_lo_mismo(Sesion):
    s = Sesion()
    pids = [_pedido(s) for _ in range(3)]
    s.close()

    def tomar(usuario):
        ses = Sesion()
        try:
            return router.llevar(_ids(*pids), db=ses, user=_u(ses, usuario)).data["hechos"]
        except HTTPException:
            return 0
        finally:
            ses.close()

    with ThreadPoolExecutor(2) as ex:
        assert sorted(ex.map(tomar, (2, 3))) == [0, 3]
    s = Sesion()
    assert s.query(RepartoPedido).count() == 3
    s.close()


def test_solo_se_lleva_lo_armado(db):
    pid = _pedido(db, estado="CONFIRMADO")
    with pytest.raises(HTTPException, match="Ya no está por entregar"):
        router.llevar(_ids(pid), db=db, user=_u(db))
    assert db.query(Reparto).count() == 0


def test_no_se_pudo_y_se_vuelve_a_llevar(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    _entregar(db, pid, estado="REPROGRAMADO", monto=0)
    assert _estado(db, pid) == "REPROGRAMADO"
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert db.query(RepartoPedido).count() == 1
    _entregar(db, pid)
    assert _estado(db, pid) == "ENTREGADO"


def test_resto_de_una_entrega_parcial_no_pisa_lo_cobrado(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    item = db.get(Pedido, pid).items[0].id
    r_entregas.entregar(r_entregas.EntregaRequest(
        reparto_pedido_id=_parada(db, pid).id, estado_entrega="PARCIAL",
        items_entregados=[{"item_id": item, "cantidad": 1}],
        cobros=[{"medio_pago": "efectivo", "monto": 100}],
    ), db=db, user=_u(db))
    tarjeta = router.tablero(db=db, user=_u(db)).data["pedidos"][0]
    assert tarjeta["por_entregar"] == tarjeta["a_cobrar"] == 100
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert sorted(rp.cobrado for rp in db.query(RepartoPedido)) == [0, 100]


def test_soltar_devuelve_el_pedido_y_no_deja_un_reparto_vacio(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    with pytest.raises(HTTPException, match="otra persona"):
        router.soltar(_ids(pid), db=db, user=_u(db, 3))
    router.soltar(_ids(pid), db=db, user=_u(db))
    assert _estado(db, pid) == "PREPARADO"
    assert db.query(Reparto).count() == 0 and db.query(CajaReparto).count() == 0
    router.llevar(_ids(pid), db=db, user=_u(db))
    router.soltar(_ids(pid), db=db, user=_u(db, 1))  # el admin libera lo de cualquiera
    assert _estado(db, pid) == "PREPARADO"


def test_preventista_no_entrega_ni_rinde_lo_de_otro(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db, 3))
    with pytest.raises(HTTPException) as e:
        _entregar(db, pid, usuario=2)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        r_caja.cerrar(db.query(Reparto).one().id, db=db, user=_u(db))
    assert e.value.status_code == 403


def test_mercaderia_suma_por_producto_y_marca_lo_que_falta(db):
    a, b = _pedido(db, cant=8), _pedido(db, cant=5)
    fila = router.mercaderia(_ids(a, b), db=db, user=_u(db)).data[0]
    assert fila["cantidad_unidades"] == 13 and fila["faltante"] == 3


def test_imprimir_no_mueve_el_pedido(db):
    pid = _pedido(db, estado="CONFIRMADO")
    r = router.remitos(_ids(pid), db=db, user=_u(db))
    assert r.body.startswith(b"%PDF")
    assert _estado(db, pid) == "CONFIRMADO" and db.get(Pedido, pid).remito_impreso


def test_remito_por_bluetooth_marca_impreso_sin_mover_estado(db):
    pid = _pedido(db, estado="PREPARADO")
    assert db.get(Pedido, pid).remito_impreso is False
    r = router.remitos_impresos(_ids(pid), db=db, user=_u(db))
    db.expire_all()
    assert r.data["actualizados"] == 1
    assert _estado(db, pid) == "PREPARADO"
    assert db.get(Pedido, pid).remito_impreso is True


def test_armar_informa_lo_que_ya_cambio_de_solapa(db):
    a, b = _pedido(db, estado="CONFIRMADO"), _pedido(db, estado="EN_RUTA")
    r = router.armar(_ids(a, b), db=db, user=_u(db)).data
    assert r["hechos"] == 1 and len(r["omitidos"]) == 1
    router.desarmar(_ids(a), db=db, user=_u(db))
    assert _estado(db, a) == "CONFIRMADO"


def test_borrador_reciente_figura_cargandose_y_vacio_no_aparece(db):
    pid = _pedido(db, estado="BORRADOR")
    db.add(Pedido(numero="P-VACIO", cliente_id=1, sucursal_id=1, preventista_id=1, estado="BORRADOR"))
    db.commit()
    ver = lambda: router.tablero(db=db, user=_u(db)).data["pedidos"]
    assert [p["cargandose"] for p in ver()] == [True]
    db.query(Pedido).filter(Pedido.id == pid).update(
        {"updated_at": datetime.now(timezone.utc) - timedelta(minutes=30)})
    db.commit()
    db.expire_all()
    assert ver()[0]["cargandose"] is False


def test_descartar(db):
    pid = _pedido(db, estado="CONFIRMADO")
    router.descartar(pid, router.DescartarRequest(), db=db, user=_u(db))
    assert _estado(db, pid) == "ANULADO"
    assert [p["id"] for p in router.caidos(db=db, user=_u(db)).data] == [pid]
    tomado = _pedido(db)
    router.llevar(_ids(tomado), db=db, user=_u(db))
    with pytest.raises(HTTPException):
        router.descartar(tomado, router.DescartarRequest(), db=db, user=_u(db))
