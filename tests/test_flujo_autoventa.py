"""Autoventa: la plata y la mercadería cierran aunque se corte la señal."""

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
from app.models.cobro_saldo import CobroSaldo
from app.models.movimiento_caja import MovimientoCaja
from app.models.pedido import Pedido
from app.models.producto import Producto
from app.models.reparto import Reparto
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta
from app.models.visita_cliente import VisitaCliente
from app.routers import autoventa as router
from app.routers import pedidos as router_pedidos
from app.services import (
    autoventa_service, caja_reparto_service, caja_service, stock_service, venta_service,
)


@pytest.fixture
def Sesion(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'a.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        Usuario(id=2, username="p", nombre="Prev", password_hash="x", rol="preventista"),
        Usuario(id=3, username="q", nombre="Otro", password_hash="x", rol="preventista"),
        Cliente(id=1, nombre="Kiosco", activo=True, saldo_cta_corriente=1000),
        Cliente(id=2, nombre="De baja", activo=False),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=100, unidades_por_bulto=12, activo=True),
        Producto(id=2, nombre="Borrado", codigo_barras="2", precio_venta=100, precio_costo=50,
                 stock_actual=100, activo=False),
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


def _ruta(db, usuario=2, inicial=0):
    return autoventa_service.iniciar_ruta(db, usuario, inicial)["reparto_id"]


def _vender(db, *, usuario=2, cantidad=1, clave=None, producto=1, cliente=1, medio="efectivo", **k):
    cuerpo = router.AutoventaRequest(
        cliente_id=cliente,
        items=k.pop("items", None) or [
            {"producto_id": producto, "cantidad": cantidad, "precio_unitario": 100}],
        cobros=k.pop("cobros", [{"medio_pago": medio, "monto": cantidad * 100}]),
        idempotency_key=clave, **k)
    return router.crear(cuerpo, db=db, user=db.get(Usuario, usuario)).data


def _totales(db, rid):
    db.expire_all()
    return db.query(CajaReparto).filter_by(reparto_id=rid).one().totales_por_medio


def test_si_se_corta_a_mitad_no_queda_nada_y_el_reintento_la_registra(db, monkeypatch):
    rid = _ruta(db)
    real = venta_service.confirmar_venta

    def corte(*a, **k):
        raise RuntimeError("se cortó")

    monkeypatch.setattr(venta_service, "confirmar_venta", corte)
    with pytest.raises(RuntimeError):
        _vender(db, clave="k1")
    db.rollback()
    assert (db.query(Pedido).count(), db.query(Venta).count()) == (0, 0)

    monkeypatch.setattr(venta_service, "confirmar_venta", real)
    data = _vender(db, clave="k1")
    assert data["venta"]["total"] == 100
    assert _totales(db, rid) == {"efectivo": 100}
    assert db.get(Producto, 1).stock_actual == 99


def test_si_falla_el_cobro_no_queda_la_venta(db, monkeypatch):
    _ruta(db)

    def falla(*a, **k):
        raise ValueError("La caja del reparto ya está cerrada")

    monkeypatch.setattr(caja_reparto_service, "registrar_cobro", falla)
    with pytest.raises(HTTPException):
        _vender(db)
    db.expire_all()
    assert db.query(Venta).count() == 0
    assert db.get(Producto, 1).stock_actual == 100


def test_ventas_a_la_vez_suman_toda_la_plata_y_todo_el_stock(Sesion, db):
    rid = _ruta(db)

    def vender(i):
        s = Sesion()
        try:
            return _vender(s, clave=f"p{i}")["venta"]["numero"]
        finally:
            s.close()

    with ThreadPoolExecutor(5) as ex:
        numeros = list(ex.map(vender, range(10)))
    assert len(set(numeros)) == 10
    assert _totales(db, rid) == {"efectivo": 1000}
    assert db.get(Producto, 1).stock_actual == 90


def test_el_mismo_envio_a_la_vez_registra_una_sola_venta(Sesion, db):
    rid = _ruta(db)

    def vender(_):
        s = Sesion()
        try:
            return _vender(s, clave="unica")["venta"]["id"]
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        ids = set(ex.map(vender, range(4)))
    assert len(ids) == 1
    assert db.query(Venta).count() == 1
    assert _totales(db, rid) == {"efectivo": 100}


def test_cobros_de_saldo_a_la_vez_no_se_pisan(Sesion, db):
    rid = _ruta(db)

    def cobrar(i):
        s = Sesion()
        try:
            autoventa_service.cobrar_saldo(
                s, cliente_id=1, monto=100, preventista_id=2, reparto_id=rid, idempotency_key=f"c{i}")
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(cobrar, range(8)))
    assert _totales(db, rid) == {"efectivo": 800}
    assert db.get(Cliente, 1).saldo_cta_corriente == 200
    assert db.query(CobroSaldo).count() == 8


def test_cobro_de_saldo_repetido_con_la_ruta_cerrada_no_da_error(db):
    rid = _ruta(db)
    cuerpo = router.CobroSaldoRequest(cliente_id=1, monto=100, idempotency_key="c", reparto_id=rid)
    user = db.get(Usuario, 2)
    router.cobrar_saldo(cuerpo, db=db, user=user)
    caja_service.abrir_caja(db, monto_inicial=0, usuario_id=1, sucursal_id=1)
    autoventa_service.cerrar_ruta(db, rid, 1)
    assert router.cobrar_saldo(cuerpo, db=db, user=user).data["idempotente"] is True


def test_la_ruta_de_ayer_sigue_abierta_hasta_rendirla(db):
    rid = _ruta(db, inicial=500)
    db.get(Reparto, rid).fecha = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    user = db.get(Usuario, 2)

    ruta = router.ruta_activa(db=db, user=user).data
    assert (ruta["reparto_id"], ruta["de_otro_dia"]) == (rid, True)
    assert router.iniciar(router.IniciarRutaRequest(), db=db, user=user).data["reparto_id"] == rid
    router.cerrar(db=db, user=user)
    assert router.ruta_activa(db=db, user=user).data is None

    nueva = router.iniciar(router.IniciarRutaRequest(), db=db, user=user).data
    assert nueva["reparto_id"] != rid and nueva["de_otro_dia"] is False


def test_dos_toques_en_iniciar_abren_una_sola_ruta(Sesion, db):
    def iniciar(_):
        s = Sesion()
        try:
            return router.iniciar(
                router.IniciarRutaRequest(), db=s, user=s.get(Usuario, 2)).data["reparto_id"]
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        assert len(set(ex.map(iniciar, range(4)))) == 1
    assert db.query(Reparto).count() == 1


def _cerrar(db, rid):
    if not caja_service.caja_abierta(db, 1):
        caja_service.abrir_caja(db, monto_inicial=0, usuario_id=1, sucursal_id=1)
    autoventa_service.cerrar_ruta(db, rid, 1)


def test_venta_ya_registrada_se_reconoce_aunque_la_ruta_este_cerrada(db):
    rid = _ruta(db)
    primera = _vender(db, clave="k", reparto_id=rid, offline_sync=True)
    _cerrar(db, rid)
    otra = _vender(db, clave="k", reparto_id=rid, offline_sync=True)
    assert otra["venta"]["id"] == primera["venta"]["id"]


def test_venta_sin_senal_con_la_ruta_cerrada_entra_en_la_ruta_nueva(db):
    vieja = _ruta(db)
    _cerrar(db, vieja)
    datos = dict(clave="k", reparto_id=vieja, offline_sync=True, forzar_stock=True)
    with pytest.raises(HTTPException) as e:
        _vender(db, **datos)
    assert "ruta" in e.value.detail.lower()

    nueva = _ruta(db)
    assert _vender(db, **datos)["venta"]["total"] == 100
    assert _totales(db, nueva) == {"efectivo": 100}

    visita = router_pedidos.VisitaRequest(
        cliente_id=1, resultado="NO_COMPRO", motivo_no_compra="sin_plata",
        reparto_id=vieja, idempotency_key="v")
    router_pedidos.registrar_visita(visita, db=db, user=db.get(Usuario, 2))
    assert db.query(VisitaCliente).filter_by(idempotency_key="v").one().reparto_id == nueva

    # La de otra persona no se puede mandar.
    _ruta(db, usuario=3)
    with pytest.raises(HTTPException) as e:
        _vender(db, usuario=3, clave="z", reparto_id=vieja, offline_sync=True)
    assert e.value.status_code == 403


def test_venta_sin_senal_queda_con_la_fecha_en_que_se_hizo(db):
    rid = _ruta(db)
    db.get(Reparto, rid).fecha = datetime.now(timezone.utc) - timedelta(days=2)
    db.commit()
    ayer = datetime.now(timezone.utc) - timedelta(days=1)
    data = _vender(db, clave="k", reparto_id=rid, offline_sync=True, fecha_visita=ayer)
    venta, pedido = db.get(Venta, data["venta"]["id"]), db.get(Pedido, data["pedido"]["id"])
    for fecha in (venta.fecha, pedido.fecha_pedido, pedido.fecha_entrega):
        assert abs(fecha.replace(tzinfo=timezone.utc) - ayer) < timedelta(seconds=1)

    # Reloj del teléfono adelantado o anterior a la ruta: vale la hora del servidor.
    for i, mala in enumerate((timedelta(days=3), timedelta(days=-30))):
        data = _vender(db, clave=f"m{i}", reparto_id=rid, offline_sync=True,
                       fecha_visita=datetime.now(timezone.utc) + mala)
        fecha = db.get(Venta, data["venta"]["id"]).fecha.replace(tzinfo=timezone.utc)
        assert abs(fecha - datetime.now(timezone.utc)) < timedelta(minutes=1)


def test_solo_pedido_queda_confirmado_y_reserva_stock(db):
    _ruta(db)
    data = _vender(db, cobros=None, items=[
        {"producto_id": 1, "cantidad": 5, "cantidad_entregada": 0}])
    assert data["solo_pedido"] is True
    assert data["pedido"]["estado"] == "CONFIRMADO"
    assert stock_service.disponible(db, 1) == 95


def test_el_aviso_de_stock_suma_unidades_y_bultos_del_mismo_producto(db):
    _ruta(db)
    items = [{"producto_id": 1, "cantidad": 8, "unidad_pedido": "bulto"},
             {"producto_id": 1, "cantidad": 10}]
    with pytest.raises(HTTPException) as e:
        _vender(db, items=items, cobros=[{"medio_pago": "efectivo", "monto": 10600}])
    assert e.value.status_code == 409
    assert len(e.value.detail["warnings"]) == 1


@pytest.mark.parametrize("k", [{"cliente": 2}, {"producto": 2}])
def test_no_se_vende_a_un_cliente_ni_un_producto_de_baja(db, k):
    rid = _ruta(db)
    with pytest.raises(HTTPException) as e:
        _vender(db, **k)
    assert e.value.status_code == 400
    # Lo que ya se entregó sin señal se registra igual: la plata está cobrada.
    assert _vender(db, clave="off", reparto_id=rid, offline_sync=True, **k)["venta"]["total"] == 100


def test_la_venta_devuelve_la_caja_actualizada(db):
    _ruta(db)
    assert _vender(db, cantidad=3)["caja"]["total"] == 300


def test_dia_completo_cierra(db):
    rid = _ruta(db, inicial=5000)
    caja_service.abrir_caja(db, monto_inicial=0, usuario_id=1, sucursal_id=1)
    _vender(db, cantidad=2)
    _vender(db, cantidad=3, medio="transferencia")
    _vender(db, cantidad=4, cobros=[{"medio_pago": "efectivo", "monto": 150},
                                    {"medio_pago": "debito", "monto": 250}])
    _vender(db, cantidad=5, cobros=None, condicion_pago="CUENTA_CORRIENTE")
    autoventa_service.cobrar_saldo(db, cliente_id=1, monto=600, preventista_id=2, reparto_id=rid)

    resumen = router.cerrar(db=db, user=db.get(Usuario, 2)).data
    assert resumen["totales_por_medio"] == {"efectivo": 950, "transferencia": 300, "debito": 250}
    db.expire_all()
    movs = db.query(MovimientoCaja).filter_by(referencia_tipo="rendicion_reparto").all()
    assert {m.medio_pago: m.monto for m in movs} == resumen["totales_por_medio"]
    assert db.get(Cliente, 1).saldo_cta_corriente == 1000 + 500 - 600
    assert db.get(Producto, 1).stock_actual == 100 - 14


def test_rendir_dos_veces_a_la_vez_ingresa_la_plata_una_sola_vez(Sesion, db):
    rid = _ruta(db)
    _vender(db, cantidad=2)
    caja_service.abrir_caja(db, monto_inicial=0, usuario_id=1, sucursal_id=1)

    def rendir(_):
        s = Sesion()
        try:
            autoventa_service.cerrar_ruta(s, rid, 1)
        except ValueError:
            pass
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(rendir, range(4)))
    movs = db.query(MovimientoCaja).filter_by(referencia_tipo="rendicion_reparto").all()
    assert [m.monto for m in movs] == [200]
