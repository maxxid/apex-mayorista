"""Fase M5 — entrega: pedido a Venta, caja de reparto, devoluciones y PDFs."""

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto  # noqa: F401
from app.models.cliente import Cliente
from app.models.comprobante import Comprobante
from app.models.lista_precio import ListaPrecio, PrecioProducto
from app.models.movimiento_caja import MovimientoCaja
from app.models.movimiento_stock import MovimientoStock
from app.models.reparto import RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import entregas as router_entregas
from app.services import (
    caja_reparto_service,
    caja_service,
    comprobante_service,
    consolidado_service,
    entrega_service,
    pedido_service,
    producto_service,
    reparto_service,
    venta_service,
)

FECHA = datetime(2026, 12, 7, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_m5", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="rep_m5", nombre="Repartidor", password_hash="x",
                            rol="repartidor", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_m5").first()


def _rep(db):
    return db.query(Usuario).filter(Usuario.username == "rep_m5").first()


def _zona(db):
    zona = Zona(nombre="Centro", dias_reparto=[0], activo=True)
    db.add(zona)
    db.commit()
    db.refresh(zona)
    return zona


def _cliente(db):
    cliente = Cliente(nombre="Cliente M5", numero_documento="M5-C",
                      activo=True, limite_credito=0, saldo_cta_corriente=0)
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    return cliente


def _producto(db, codigo, factor=12, precio_unidad=100, precio_bulto=None, stock=100):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_unidad,
        "unidades_por_bulto": factor,
        "precio_unidad": precio_unidad,
        "precio_bulto": precio_bulto,
        "cantidad_inicial": stock,
    })


def _pedido(db, cliente, items, condicion="CONTRA_ENTREGA"):
    pedido = pedido_service.crear_borrador(db, cliente, _rep(db), condicion_pago=condicion)
    for producto, cantidad, unidad in items:
        pedido_service.agregar_item(db, pedido, producto, cantidad, unidad)
    pedido, _warnings = pedido_service.confirmar(db, pedido)
    db.refresh(pedido)
    return pedido


def _reparto_en_ruta(db, pedidos, zona):
    reparto = reparto_service.crear(db, FECHA, zona=zona, repartidor=_rep(db))
    for pedido in pedidos:
        reparto_service.agregar_pedido(db, reparto, pedido)
    reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
    reparto_service.cambiar_estado(db, reparto, "CARGADO")
    reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
    db.refresh(reparto)
    return reparto


def _rp(db, reparto, pedido_id):
    return (
        db.query(RepartoPedido)
        .filter(RepartoPedido.reparto_id == reparto.id, RepartoPedido.pedido_id == pedido_id)
        .first()
    )


class TestEntregaTotal:
    def test_genera_una_venta_con_precio_congelado_y_descuenta_stock(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-A", factor=12, precio_unidad=100, stock=100)
        b = _producto(db, "M5-B", factor=6, precio_unidad=100, precio_bulto=500, stock=100)
        pedido = _pedido(db, cliente, [(a, 2, "unidad"), (b, 1, "bulto")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)

        venta, warnings = entrega_service.entregar(db, rp, "ENTREGADO")

        assert venta is not None
        assert venta.total == 700  # 2 x 100 + 1 x 500 (precio de bulto del pedido)
        assert pedido.venta_id == venta.id
        db.refresh(pedido)
        assert pedido.estado == "ENTREGADO"
        assert producto_service._suma_lotes_activos(db, a.id) == 98
        assert producto_service._suma_lotes_activos(db, b.id) == 94

        boletas = db.query(Comprobante).filter(
            Comprobante.tipo == "BOLETA_VENTA", Comprobante.pedido_id == pedido.id
        ).count()
        remitos = db.query(Comprobante).filter(
            Comprobante.tipo == "REMITO", Comprobante.pedido_id == pedido.id
        ).count()
        assert boletas == 1 and remitos == 1


class TestEntregaParcial:
    def test_descuenta_solo_lo_entregado_y_reprograma(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-P", factor=1, precio_unidad=100, stock=100)
        pedido = _pedido(db, cliente, [(a, 10, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)
        item = pedido.items[0]

        venta, _warnings = entrega_service.entregar(
            db, rp, "PARCIAL",
            items_entregados=[{"item_id": item.id, "cantidad": 4}],
            cobros=[{"medio_pago": "efectivo", "monto": 400}],
        )

        assert venta.total == 400
        db.refresh(item)
        assert item.cantidad_entregada == 4
        db.refresh(pedido)
        assert pedido.estado == "REPROGRAMADO"
        assert producto_service._suma_lotes_activos(db, a.id) == 96

        # El remanente se puede re-asignar y el consolidado toma 6 unidades.
        reparto2 = reparto_service.crear(db, FECHA, zona=zona, repartidor=_rep(db))
        reparto_service.agregar_pedido(db, reparto2, pedido)
        filas = consolidado_service.calcular(db, reparto2.id)
        assert filas[0]["cantidad_unidades"] == 6


class TestRechazo:
    def test_no_genera_venta_ni_mueve_stock(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-R", factor=1, stock=100)
        pedido = _pedido(db, cliente, [(a, 5, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)

        venta, _ = entrega_service.entregar(db, rp, "RECHAZADO")

        assert venta is None
        db.refresh(pedido)
        assert pedido.estado == "RECHAZADO"
        assert producto_service._suma_lotes_activos(db, a.id) == 100


class TestCajaReparto:
    def test_cobra_sin_caja_central_y_rinde_al_cerrar(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-C", factor=1, precio_unidad=100, stock=100)
        pedido = _pedido(db, cliente, [(a, 3, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)

        assert not caja_service.caja_abierta(db, 1)
        venta, _ = entrega_service.entregar(
            db, rp, "ENTREGADO",
            cobros=[{"medio_pago": "efectivo", "monto": 300}],
        )
        assert venta.total == 300

        resumen = caja_reparto_service.resumen(db, reparto)
        assert resumen["estado"] == "ABIERTA"
        assert resumen["totales_por_medio"]["efectivo"] == 300

        with pytest.raises(ValueError):
            caja_reparto_service.cerrar(db, reparto, _admin(db).id)

        caja_service.abrir_caja(db, 0.0, _admin(db).id)
        resumen = caja_reparto_service.cerrar(db, reparto, _admin(db).id)

        assert resumen["estado"] == "CERRADA"
        db.refresh(reparto)
        assert reparto.estado == "CERRADO"
        mov = db.query(MovimientoCaja).filter(
            MovimientoCaja.referencia_tipo == "rendicion_reparto",
            MovimientoCaja.referencia_id == reparto.id,
        ).all()
        assert len(mov) == 1
        assert mov[0].medio_pago == "efectivo"
        assert mov[0].monto == 300


class TestDevoluciones:
    def test_stock_genera_entrada_y_merma_no(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-D", factor=1, precio_unidad=100, stock=100)
        pedido = _pedido(db, cliente, [(a, 2, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)
        entrega_service.entregar(db, rp, "ENTREGADO")
        assert producto_service._suma_lotes_activos(db, a.id) == 98

        entrega_service.registrar_devolucion(
            db, rp, a.id, 2, motivo="error_carga", destino="STOCK",
            usuario_id=_admin(db).id,
        )
        assert producto_service._suma_lotes_activos(db, a.id) == 100
        entrada = db.query(MovimientoStock).filter(
            MovimientoStock.referencia_tipo == "devolucion",
            MovimientoStock.tipo == "entrada",
        ).count()
        assert entrada == 1

        entrega_service.registrar_devolucion(
            db, rp, a.id, 1, motivo="vencido", destino="MERMA",
            usuario_id=_admin(db).id,
        )
        assert producto_service._suma_lotes_activos(db, a.id) == 100


class TestPDFsYNumeracion:
    def test_numeracion_por_tipo_unica(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M5-X", factor=1, stock=100)
        p1 = _pedido(db, cliente, [(a, 1, "unidad")])
        p2 = _pedido(db, cliente, [(a, 1, "unidad")])

        b1, _ = comprobante_service.generar_boleta(db, p1)
        b2, _ = comprobante_service.generar_boleta(db, p2)
        r1, _ = comprobante_service.generar_remito(db, p1)

        assert b1.tipo == "BOLETA_VENTA" and r1.tipo == "REMITO"
        assert b1.numero != b2.numero
        assert b1.archivo_path and b1.archivo_path.endswith(".pdf")

    def test_consolidado_es_uno_por_reparto(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-Y", factor=1, stock=100)
        pedido = _pedido(db, cliente, [(a, 2, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)

        c1, _ = comprobante_service.generar_consolidado(db, reparto)
        c2, _ = comprobante_service.generar_consolidado(db, reparto)
        assert c1.id == c2.id
        assert c1.tipo == "CONSOLIDADO_CARGA"


class TestPrecioCambiado:
    def test_avisa_pero_respeta_el_precio_del_pedido(self, db):
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-Z", factor=1, precio_unidad=100, stock=100)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])

        precio = db.query(PrecioProducto).filter(PrecioProducto.producto_id == a.id).first()
        precio.precio_unidad = 150
        db.commit()

        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)
        venta, warnings = entrega_service.entregar(db, rp, "ENTREGADO")

        assert venta.total == 100
        assert any("cambió" in w for w in warnings)


class TestPOSNoRegresion:
    def test_venta_de_mostrador_sigue_exigiendo_caja(self, db):
        a = _producto(db, "M5-POS", factor=1, precio_unidad=100, stock=100)
        venta = venta_service.crear_venta(db, usuario_id=_admin(db).id, sucursal_id=1)
        venta_service.agregar_item(db, venta, a.id, 2)

        with pytest.raises(ValueError):
            venta_service.confirmar_venta(db, venta, medio_pago="efectivo")

        caja_service.abrir_caja(db, 0.0, _admin(db).id)
        venta = venta_service.confirmar_venta(db, venta, medio_pago="efectivo")
        assert venta.estado == "confirmada"
        ingresos = db.query(MovimientoCaja).filter(
            MovimientoCaja.referencia_tipo == "venta", MovimientoCaja.referencia_id == venta.id
        ).count()
        assert ingresos == 1


class TestPermisoRepartidor:
    def test_no_puede_operar_reparto_ajeno(self, db):
        from fastapi import HTTPException
        cliente = _cliente(db)
        zona = _zona(db)
        a = _producto(db, "M5-OWN", factor=1, stock=10)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])
        reparto = _reparto_en_ruta(db, [pedido], zona)
        rp = _rp(db, reparto, pedido.id)

        otro = Usuario(username="rep2", nombre="Otro", password_hash="x",
                       rol="repartidor", activo=True)
        db.add(otro)
        db.commit()
        with pytest.raises(HTTPException) as exc:
            router_entregas._autorizar(otro, rp)
        assert exc.value.status_code == 403
