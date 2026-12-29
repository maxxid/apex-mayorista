"""Entregar y cobrar: venta, cobro y entrega se guardan juntos, una sola vez."""

from datetime import datetime

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.devolucion import Devolucion
from app.models.movimiento_caja import MovimientoCaja
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta
from app.routers import entregas, pedidos as router_pedidos, repartos
from app.services import (
    caja_reparto_service, caja_service, comprobante_service, entrega_service, pedido_service,
)


@pytest.fixture
def Sesion(tmp_path, monkeypatch):
    monkeypatch.setattr(comprobante_service, "DOCS_DIR", str(tmp_path / "docs"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'a.db'}", connect_args={"check_same_thread": False, "timeout": 5}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        Usuario(id=2, username="r", nombre="Rep", password_hash="x", rol="repartidor"),
        Cliente(id=1, nombre="Kiosco", activo=True, saldo_cta_corriente=0),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=100, unidades_por_bulto=12, activo=True),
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


def _parada(db, condicion="CONTRA_ENTREGA", cantidad=5, estado="EN_RUTA"):
    """Pedido de $100 por unidad ya en la calle. Devuelve la parada."""
    n = db.query(Pedido).count() + 1
    pedido = Pedido(
        numero=f"P-{n}", cliente_id=1, sucursal_id=1, estado=estado, condicion_pago=condicion,
        subtotal=cantidad * 100, total=cantidad * 100, descuento=0,
    )
    pedido.items = [PedidoItem(producto_id=1, cantidad=cantidad, unidad_pedido="unidad",
                               precio_unitario=100, subtotal=cantidad * 100)]
    reparto = Reparto(fecha=datetime(2026, 12, 29), estado="EN_RUTA", repartidor_id=2, sucursal_id=1)
    rp = RepartoPedido(pedido=pedido, orden=1, estado_entrega="PENDIENTE")
    reparto.pedidos = [rp]
    db.add(reparto)
    db.commit()
    return rp


def _entregar(db, rp, estado="ENTREGADO", monto=None, medio="efectivo", **k):
    cuerpo = entregas.EntregaRequest(
        reparto_pedido_id=rp.id, estado_entrega=estado,
        cobros=[{"medio_pago": medio, "monto": monto}] if monto else None, **k)
    return entregas.entregar(cuerpo, db=db, user=db.get(Usuario, 2)).data


def _calle(db, rp):
    return caja_reparto_service.resumen(db, rp.reparto)["totales_por_medio"]


def _saldo(db):
    db.expire_all()
    return db.get(Cliente, 1).saldo_cta_corriente


def _pago(db, pedido, monto, medio="transferencia"):
    return router_pedidos.registrar_pago(
        pedido.id, router_pedidos.PagoPedidoRequest(monto=monto, medio_pago=medio),
        db=db, user=db.get(Usuario, 1)).data


# ── Todo o nada ──────────────────────────────────────────────────────────

def test_si_falla_el_cobro_no_queda_la_venta(Sesion, db, monkeypatch):
    rp = _parada(db)

    def se_corta(*a, **k):
        raise RuntimeError("se cortó")

    monkeypatch.setattr(caja_reparto_service, "registrar_cobro", se_corta)
    with pytest.raises(RuntimeError):
        _entregar(db, rp, monto=500)
    otra = Sesion()
    assert otra.query(Venta).count() == 0
    assert otra.get(Producto, 1).stock_actual == 100
    assert otra.query(PedidoItem).one().cantidad_entregada in (0, None)
    assert otra.query(RepartoPedido).one().estado_entrega == "PENDIENTE"
    otra.close()


def test_devolucion_invalida_no_deja_la_entrega_a_medias(Sesion, db):
    rp = _parada(db)
    with pytest.raises(HTTPException):
        _entregar(db, rp, monto=500, devoluciones=[{"producto_id": 999, "cantidad": 1, "motivo": "no_roto"}])
    otra = Sesion()
    assert otra.query(Venta).count() == 0 and otra.query(Devolucion).count() == 0
    otra.close()


def test_dos_toques_entregan_y_cobran_una_sola_vez(Sesion, db):
    rp = _parada(db)
    otra = Sesion()
    copia = otra.get(RepartoPedido, rp.id)
    assert copia.estado_entrega == "PENDIENTE" and copia.pedido.items and copia.reparto.estado
    _entregar(db, rp, monto=500)
    with pytest.raises(ValueError, match="ya tiene"):
        entrega_service.entregar(otra, copia, "ENTREGADO", cobros=[{"monto": 500}], usuario_id=2)
    otra.close()
    db.expire_all()
    assert db.query(Venta).count() == 1
    assert db.get(Producto, 1).stock_actual == 95
    assert _calle(db, rp) == {"efectivo": 500}


# ── Cobro en la puerta ───────────────────────────────────────────────────

def test_cobro_mitad_efectivo_mitad_transferencia(db):
    rp = _parada(db)
    entregas.entregar(entregas.EntregaRequest(
        reparto_pedido_id=rp.id, estado_entrega="ENTREGADO",
        cobros=[{"medio_pago": "efectivo", "monto": 300}, {"medio_pago": "transferencia", "monto": 200}],
    ), db=db, user=db.get(Usuario, 2))
    assert _calle(db, rp) == {"efectivo": 300, "transferencia": 200}
    assert rp.medio_cobro == "MIXTO" and _saldo(db) == 0


def test_cuenta_corriente_que_paga_algo_en_la_puerta(db):
    rp = _parada(db, "CUENTA_CORRIENTE")
    _entregar(db, rp, monto=200)
    assert _calle(db, rp) == {"efectivo": 200}
    assert _saldo(db) == 300 and rp.cobrado == 200


def test_cuenta_corriente_sin_pago_va_entera_a_la_cuenta(db):
    rp = _parada(db, "CUENTA_CORRIENTE")
    r = _entregar(db, rp)
    assert _saldo(db) == 500 and r["warnings"] == []


@pytest.mark.parametrize("medio", ["", "bitcoin", "cta_corriente"])
def test_medio_de_cobro_desconocido_se_rechaza(db, medio):
    rp = _parada(db)
    with pytest.raises(HTTPException):
        _entregar(db, rp, monto=500, medio=medio or "x")
    db.rollback()
    assert db.query(Venta).count() == 0


# ── Pago anticipado ──────────────────────────────────────────────────────

def test_pago_anticipado_entra_a_caja_y_no_se_cobra_de_nuevo(db):
    rp = _parada(db, "ANTICIPADO")
    caja_service.abrir_caja(db, 0, 1)
    datos = _pago(db, rp.pedido, 500)
    assert datos["anticipo"] == 500 and datos["a_cobrar"] == 0
    mov = db.query(MovimientoCaja).filter_by(referencia_tipo="anticipo_pedido").one()
    assert (mov.monto, mov.medio_pago, mov.referencia_id) == (500, "transferencia", rp.pedido_id)
    parada = repartos._rp_to_dict(rp)
    assert parada["anticipo"] == 500 and parada["a_cobrar"] == 0
    _entregar(db, rp)
    assert _saldo(db) == 0 and _calle(db, rp) == {}
    assert rp.pedido.anticipo == 0 and rp.pedido.estado == "ENTREGADO"


def test_anticipado_sin_pago_registrado_se_cobra_o_queda_como_deuda(db):
    rp = _parada(db, "ANTICIPADO")
    assert repartos._rp_to_dict(rp)["a_cobrar"] == 500
    _entregar(db, rp, monto=200)
    assert _calle(db, rp) == {"efectivo": 200} and _saldo(db) == 300


def test_sena_se_descuenta_de_lo_que_cobra_el_repartidor(db):
    rp = _parada(db)
    caja_service.abrir_caja(db, 0, 1)
    _pago(db, rp.pedido, 200)
    with pytest.raises(HTTPException, match="supera"):
        _entregar(db, rp, monto=500)
    db.rollback()
    _entregar(db, rp, monto=300)
    assert _saldo(db) == 0 and _calle(db, rp) == {"efectivo": 300}


def test_entrega_parcial_guarda_el_resto_del_anticipo(db):
    rp = _parada(db, "ANTICIPADO")
    caja_service.abrir_caja(db, 0, 1)
    _pago(db, rp.pedido, 500)
    _entregar(db, rp, "PARCIAL", items_entregados=[{"item_id": rp.pedido.items[0].id, "cantidad": 2}])
    assert rp.pedido.anticipo == 300 and _saldo(db) == 0
    assert entrega_service.por_cobrar(rp.pedido) == 0


@pytest.mark.parametrize("final", ["RECHAZADO", "ANULADO"])
def test_anticipo_de_un_pedido_caido_queda_a_favor_del_cliente(db, final):
    rp = _parada(db, "ANTICIPADO", estado="EN_RUTA" if final == "RECHAZADO" else "CONFIRMADO")
    caja_service.abrir_caja(db, 0, 1)
    _pago(db, rp.pedido, 500)
    if final == "RECHAZADO":
        r = _entregar(db, rp, "RECHAZADO")
        assert "a favor" in r["warnings"][0]
    else:
        rp.reparto.estado = "CERRADO"
        db.commit()
        pedido_service.anular(db, rp.pedido)
    assert _saldo(db) == -500 and db.get(Pedido, rp.pedido_id).anticipo == 0


def test_pago_anticipado_valida_monto_estado_y_caja(db):
    rp = _parada(db)
    with pytest.raises(HTTPException, match="caja"):
        _pago(db, rp.pedido, 100)
    db.rollback()
    caja_service.abrir_caja(db, 0, 1)
    with pytest.raises(HTTPException, match="supera"):
        _pago(db, rp.pedido, 501)
    db.rollback()
    rp.pedido.estado = "BORRADOR"
    db.commit()
    with pytest.raises(HTTPException, match="Confirmá"):
        _pago(db, rp.pedido, 100)


# ── Archivos ─────────────────────────────────────────────────────────────

def test_firma_que_no_es_imagen_no_se_guarda(tmp_path):
    assert entrega_service.guardar_data_url("C:/otra/cosa.png", "firmas", "x") is None
