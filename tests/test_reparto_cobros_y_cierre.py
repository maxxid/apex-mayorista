"""Reparto: reprogramar, cobro en la puerta, cierre con rendición y asignación."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Sucursal, Usuario
from app.models.venta import Venta
from app.routers import entregas, repartos
from app.services import (
    caja_reparto_service, caja_service, cuenta_corriente_service, entrega_service,
    producto_service, reparto_service,
)
from tests.test_mayorista_m5 import (
    _admin, _cliente, _pedido, _producto, _rep, _reparto_en_ruta, _rp, _zona,
)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    s.add_all([
        Sucursal(id=1, nombre="Principal"),
        Usuario(username="admin_m5", nombre="Admin", password_hash="x", rol="admin", activo=True),
        Usuario(username="rep_m5", nombre="Repartidor", password_hash="x", rol="repartidor", activo=True),
        Usuario(username="enc", nombre="Encargada", password_hash="x", rol="encargado", activo=True),
        ListaPrecio(nombre="Lista general", es_default=True, activo=True),
    ])
    s.commit()
    yield s
    s.close()


@pytest.fixture
def caso(db):
    def armar(condicion="CONTRA_ENTREGA", descuento=0.0, cantidad=5):
        cliente, zona = _cliente(db), _zona(db)
        prod = _producto(db, "REP-1", factor=1, precio_unidad=100, stock=100)
        pedido = _pedido(db, cliente, [(prod, cantidad, "unidad")], condicion)
        if descuento:
            pedido.items[0].descuento = descuento
            pedido.descuento, pedido.total = descuento, cantidad * 100 - descuento
            db.commit()
        reparto = _reparto_en_ruta(db, [pedido], zona)
        return cliente, prod, pedido, reparto, _rp(db, reparto, pedido.id)
    return armar


def _caja(db, reparto):
    return caja_reparto_service.resumen(db, reparto)["total"]


def test_reprogramar_no_vende_ni_cobra_y_se_puede_entregar_despues(db, caso):
    cliente, prod, pedido, reparto, rp = caso()
    item = pedido.items[0]
    venta, _ = entrega_service.entregar(db, rp, "REPROGRAMADO")
    assert venta is None
    assert db.query(Venta).count() == 0
    assert _caja(db, reparto) == 0
    assert pedido.estado == "REPROGRAMADO"
    assert item.cantidad_entregada == 0
    assert producto_service._suma_lotes_activos(db, prod.id) == 100

    otro = _reparto_en_ruta(db, [pedido], reparto.zona)
    venta, _ = entrega_service.entregar(db, _rp(db, otro, pedido.id), "ENTREGADO")
    assert venta.total == 500 and pedido.estado == "ENTREGADO"


def test_reprogramar_ignora_cantidades_y_cobro_de_una_app_sin_actualizar(db, caso):
    _, _, pedido, reparto, rp = caso()
    venta, _ = entrega_service.entregar(
        db, rp, "REPROGRAMADO", [{"item_id": pedido.items[0].id, "cantidad": 5}],
        [{"medio_pago": "efectivo", "monto": 500}],
    )
    assert venta is None and _caja(db, reparto) == 0


def test_contra_entrega_pagado_no_genera_deuda(db, caso):
    cliente, _, _, reparto, rp = caso()
    venta, avisos = entrega_service.entregar(
        db, rp, "ENTREGADO", cobros=[{"medio_pago": "transferencia", "monto": 500}])
    db.refresh(cliente)
    assert venta.medio_pago == "efectivo" and cliente.saldo_cta_corriente == 0
    assert _caja(db, reparto) == 500 and avisos == []


@pytest.mark.parametrize("cobrado", [0, 200])
def test_lo_no_pagado_queda_como_deuda_y_no_como_plata_en_caja(db, caso, cobrado):
    cliente, _, _, reparto, rp = caso()
    pedido_api = entregas.EntregaRequest(
        reparto_pedido_id=rp.id, estado_entrega="ENTREGADO",
        cobros=[{"medio_pago": "efectivo", "monto": cobrado}] if cobrado else None,
    )
    r = entregas.entregar(pedido_api, db=db, user=_rep(db))
    assert "deuda" in r.data["warnings"][0]
    db.refresh(cliente)
    assert cliente.saldo_cta_corriente == 500 - cobrado
    assert _caja(db, reparto) == cobrado
    desglose = cuenta_corriente_service.desglose_deuda(db, cliente)
    assert desglose["total_pendiente_pedidos"] == 500 - cobrado


def test_anticipado_no_cobra_de_nuevo_ni_deja_deuda(db, caso):
    cliente, _, pedido, reparto, rp = caso("ANTICIPADO")
    pedido.anticipo = 500  # pago registrado en caja (POST /api/pedidos/{id}/pago)
    db.commit()
    entrega_service.entregar(db, rp, "ENTREGADO", cobros=[])
    db.refresh(cliente)
    assert _caja(db, reparto) == 0 and cliente.saldo_cta_corriente == 0


def test_cobrar_de_mas_se_rechaza_sin_registrar_nada(db, caso):
    _, prod, _, reparto, rp = caso()
    with pytest.raises(ValueError, match="supera"):
        entrega_service.entregar(db, rp, "ENTREGADO", cobros=[{"monto": 600}])
    db.rollback()
    assert db.query(Venta).count() == 0 and rp.estado_entrega == "PENDIENTE"


def test_la_entrega_respeta_el_descuento_del_pedido(db, caso):
    cliente, _, pedido, reparto, rp = caso(descuento=50)
    detalle = repartos._rp_to_dict(rp)
    assert detalle["items"][0]["precio_neto"] == 90
    venta, _ = entrega_service.entregar(
        db, rp, "PARCIAL", [{"item_id": pedido.items[0].id, "cantidad": 2}],
        [{"monto": 180}])
    db.refresh(cliente)
    assert (venta.subtotal, venta.descuento, venta.total) == (200, 20, 180)
    assert cliente.saldo_cta_corriente == 0


def test_no_se_cierra_sin_rendir_y_rendir_lo_cierra(db, caso):
    _, _, _, reparto, rp = caso()
    entrega_service.entregar(db, rp, "ENTREGADO")
    with pytest.raises(ValueError, match="Arqueos y Caja"):
        reparto_service.cambiar_estado(db, reparto, "CERRADO")
    caja_service.abrir_caja(db, 0.0, _admin(db).id)
    caja_reparto_service.cerrar(db, reparto, _admin(db).id)
    assert reparto.estado == "CERRADO"
    assert caja_reparto_service.listar_abiertas(db) == []


def test_se_puede_rendir_un_reparto_que_quedo_cerrado_sin_rendir(db, caso):
    _, _, _, reparto, rp = caso()
    entrega_service.entregar(db, rp, "ENTREGADO")
    reparto.estado = "CERRADO"
    db.commit()
    caja_service.abrir_caja(db, 0.0, _admin(db).id)
    assert caja_reparto_service.cerrar(db, reparto, _admin(db).id)["estado"] == "CERRADA"
    with pytest.raises(ValueError):
        caja_reparto_service.cerrar(db, reparto, _admin(db).id)


def test_el_encargado_ve_y_asigna_repartidor(db):
    enc = db.query(Usuario).filter(Usuario.username == "enc").first()
    rep = _rep(db)
    assert enc.rol in repartos.ROLES_GESTION and rep.rol not in repartos.ROLES_GESTION
    assert repartos.repartidores(db=db, user=enc).data == [{"id": rep.id, "nombre": "Repartidor"}]
    reparto = reparto_service.crear(db, rep.created_at, zona=_zona(db))

    def asignar(uid):
        return repartos.asignar_repartidor(
            reparto.id, repartos.RepartidorRequest(repartidor_id=uid), db=db, user=enc)

    assert asignar(rep.id).data["repartidor_id"] == rep.id
    with pytest.raises(HTTPException) as exc:
        asignar(_admin(db).id)
    assert exc.value.status_code == 400
    # "/repartidores" tiene que resolverse antes que "/{reparto_id}".
    rutas = [r.path for r in repartos.router.routes]
    assert rutas.index("/api/repartos/repartidores") < rutas.index("/api/repartos/{reparto_id}")


def test_en_ruta_solo_se_completa_el_repartidor_que_faltaba(db, caso):
    _, _, _, reparto, _ = caso()
    otro = Usuario(username="rep2", nombre="Otro", password_hash="x", rol="repartidor", activo=True)
    db.add(otro)
    db.commit()
    with pytest.raises(ValueError, match="ya salió"):
        reparto_service.asignar_repartidor(db, reparto, otro.id)
    reparto.repartidor_id = None
    db.commit()
    reparto_service.asignar_repartidor(db, reparto, otro.id)
    caja = db.query(CajaReparto).filter(CajaReparto.reparto_id == reparto.id).first()
    assert reparto.repartidor_id == caja.repartidor_id == otro.id
