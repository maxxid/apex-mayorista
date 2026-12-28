"""Fase M3 — pedidos de preventa, ATP, promociones y permisos.

Cubre: totales con unidad/bulto y promo, confirmación sin tocar stock ni caja,
ATP (disponible baja al confirmar y sube al anular), warnings de oversell y
crédito, bonificación N+M, precio congelado, transiciones inválidas,
numeración y aislamiento del preventista.
"""

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.movimiento_caja import MovimientoCaja
from app.models.movimiento_stock import MovimientoStock
from app.models.oferta import Oferta
from app.models.pedido import PedidoItem  # noqa: F401
from app.models.usuario import Sucursal, Usuario
from app.models.visita_cliente import VisitaCliente
from app.routers import pedidos as router_pedidos
from app.services import pedido_service, producto_service, stock_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_m3", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="prev_m3", nombre="Preventista", password_hash="x",
                            rol="preventista", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_m3").first()


def _prev(db):
    return db.query(Usuario).filter(Usuario.username == "prev_m3").first()


def _cliente(db, doc="C-1", limite=0.0, saldo=0.0):
    cliente = Cliente(
        nombre=f"Cliente {doc}", numero_documento=doc,
        limite_credito=limite, saldo_cta_corriente=saldo, activo=True,
    )
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    return cliente


def _producto(db, codigo, precio_venta=100, factor=12, precio_unidad=None,
              precio_bulto=None, stock=1000):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio_venta,
        "unidades_por_bulto": factor,
        "precio_unidad": precio_unidad if precio_unidad is not None else precio_venta,
        "precio_bulto": precio_bulto,
        "cantidad_inicial": stock,
    })


def _pedido(db, cliente, items, preventista=None, condicion_pago=None):
    pedido = pedido_service.crear_borrador(
        db, cliente, preventista or _prev(db), condicion_pago=condicion_pago
    )
    for producto, cantidad, unidad in items:
        pedido_service.agregar_item(db, pedido, producto, cantidad, unidad)
    db.refresh(pedido)
    return pedido


class TestPedidoBasico:
    def test_tres_items_mixtos_con_promo(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-A", precio_venta=100, factor=12,
                      precio_unidad=100, precio_bulto=1100)
        b = _producto(db, "M3-B", precio_venta=50, factor=6)
        db.add(Oferta(producto_id=a.id, tipo="porcentaje", valor=10,
                      requiere_cantidad=2, activo=True))
        db.commit()

        pedido = _pedido(db, cliente, [
            (a, 2, "unidad"), (a, 1, "bulto"), (b, 3, "unidad"),
        ])
        assert pedido.subtotal == 1450
        # El bulto cuenta por sus 12 unidades: 10% sobre los 1300 del producto.
        assert pedido.descuento == 130
        assert pedido.total == 1320
        assert len(pedido.items) == 3

    def test_numeracion_distinta(self, db):
        cliente = _cliente(db)
        p1 = pedido_service.crear_borrador(db, cliente, _prev(db))
        p2 = pedido_service.crear_borrador(db, cliente, _prev(db))
        assert p1.numero != p2.numero


class TestConfirmarNoTocaStockNiCaja:
    def test_confirmar_no_genera_movimientos(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-C", precio_venta=100, factor=12, stock=1000)
        pedido = _pedido(db, cliente, [(a, 2, "unidad")])

        mov_stock = db.query(MovimientoStock).count()
        mov_caja = db.query(MovimientoCaja).count()
        pedido, warnings = pedido_service.confirmar(db, pedido, lat=-24.1, lng=-65.2)

        assert pedido.estado == "CONFIRMADO"
        assert db.query(MovimientoStock).count() == mov_stock
        assert db.query(MovimientoCaja).count() == mov_caja
        assert db.query(VisitaCliente).filter(VisitaCliente.pedido_id == pedido.id).count() == 1

    def test_confirmar_es_idempotente(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-D", precio_venta=100, factor=12, stock=1000)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])
        pedido_service.confirmar(db, pedido)
        pedido, warnings = pedido_service.confirmar(db, pedido)
        assert pedido.estado == "CONFIRMADO"
        assert warnings == []
        assert db.query(VisitaCliente).filter(VisitaCliente.pedido_id == pedido.id).count() == 1


class TestATP:
    def test_disponible_baja_al_confirmar_y_sube_al_anular(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-E", precio_venta=100, factor=12, stock=100)
        assert stock_service.disponible(db, a.id) == 100

        pedido = _pedido(db, cliente, [(a, 2, "bulto")])  # 24 unidades base
        assert stock_service.disponible(db, a.id) == 100
        pedido_service.confirmar(db, pedido)
        assert stock_service.disponible(db, a.id) == 76

        pedido_service.anular(db, pedido, "prueba")
        assert stock_service.disponible(db, a.id) == 100

    def test_disponible_bulk_usa_pocas_consultas(self, db):
        cliente = _cliente(db)
        productos = [_producto(db, f"M3-BULK-{i}", stock=10) for i in range(5)]
        ids = [p.id for p in productos]
        pedido = _pedido(db, cliente, [(productos[0], 2, "unidad")])
        pedido_service.confirmar(db, pedido)

        engine = db.get_bind()
        consultas = []

        def _contar(conn, cursor, statement, *args):
            if statement.lstrip().upper().startswith("SELECT"):
                consultas.append(statement)

        event.listen(engine, "before_cursor_execute", _contar)
        try:
            resultado = stock_service.disponible_bulk(db, ids)
        finally:
            event.remove(engine, "before_cursor_execute", _contar)

        assert resultado[ids[0]][0] == 8
        assert len(consultas) <= 2, f"disponible_bulk hizo {len(consultas)} consultas"

    def test_oversell_devuelve_warning_pero_confirma(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-F", precio_venta=100, factor=12, stock=1)
        pedido = _pedido(db, cliente, [(a, 5, "unidad")])
        pedido, warnings = pedido_service.confirmar(db, pedido)
        assert pedido.estado == "CONFIRMADO"
        assert any("Stock insuficiente" in w for w in warnings)

    def test_credito_excedido_devuelve_warning_pero_confirma(self, db):
        cliente = _cliente(db, doc="C-CRED", limite=1000, saldo=900)
        a = _producto(db, "M3-G", precio_venta=100, factor=12, stock=1000)
        pedido = _pedido(db, cliente, [(a, 2, "unidad")], condicion_pago="CUENTA_CORRIENTE")
        pedido, warnings = pedido_service.confirmar(db, pedido)
        assert pedido.estado == "CONFIRMADO"
        assert any("límite de crédito" in w for w in warnings)


class TestPromociones:
    def test_bonificacion_crea_item_gratis(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-H", precio_venta=100, factor=1, stock=1000)
        db.add(Oferta(producto_id=a.id, tipo="bonificacion", valor=1,
                      requiere_cantidad=10, activo=True))
        db.commit()
        pedido = _pedido(db, cliente, [(a, 10, "unidad")])
        bonif = [i for i in pedido.items if i.es_bonificacion]
        assert len(bonif) == 1
        assert bonif[0].cantidad == 1
        assert bonif[0].precio_unitario == 0

    def test_2x1_sigue_funcionando(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-I", precio_venta=100, factor=1, stock=1000)
        db.add(Oferta(producto_id=a.id, tipo="2x1", valor=0,
                      requiere_cantidad=2, activo=True))
        db.commit()
        pedido = _pedido(db, cliente, [(a, 4, "unidad")])
        assert pedido.descuento == 200
        assert pedido.total == 200


class TestPrecioCongelado:
    def test_cambiar_lista_no_toca_el_item(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-J", precio_venta=100, factor=1, precio_unidad=100, stock=1000)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])
        pedido_service.confirmar(db, pedido)

        from app.models.lista_precio import PrecioProducto
        precio = db.query(PrecioProducto).filter(PrecioProducto.producto_id == a.id).first()
        precio.precio_unidad = 999
        db.commit()

        db.refresh(pedido.items[0])
        assert pedido.items[0].precio_unitario == 100


class TestTransiciones:
    def test_no_se_puede_entregar_un_borrador(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-K", stock=10)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])
        with pytest.raises(ValueError):
            pedido_service.cambiar_estado(db, pedido, "ENTREGADO")

    def test_no_se_puede_confirmar_un_anulado(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-L", stock=10)
        pedido = _pedido(db, cliente, [(a, 1, "unidad")])
        pedido_service.anular(db, pedido)
        with pytest.raises(ValueError):
            pedido_service.confirmar(db, pedido)


class TestPermisosPreventista:
    def test_solo_ve_sus_pedidos(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-M", stock=100)
        propio = _pedido(db, cliente, [(a, 1, "unidad")], preventista=_prev(db))
        ajeno = pedido_service.crear_borrador(db, cliente, _admin(db))

        resp = router_pedidos.listar(
            cliente_id=None, preventista_id=None, estado=None,
            fecha_desde=None, fecha_hasta=None, page=1, page_size=50,
            db=db, user=_prev(db),
        )
        ids = {p["id"] for p in resp.data}
        assert propio.id in ids
        assert ajeno.id not in ids

    def test_no_puede_ver_pedido_ajeno(self, db):
        cliente = _cliente(db)
        a = _producto(db, "M3-N", stock=10)
        ajeno = pedido_service.crear_borrador(db, cliente, _admin(db))
        from fastapi import HTTPException
        with pytest.raises(HTTPException) as exc:
            router_pedidos._autorizar_pedido(_prev(db), ajeno)
        assert exc.value.status_code == 403


class TestColgados:
    def test_anular_libera_comprometido(self, db):
        from datetime import datetime, timedelta, timezone
        cliente = _cliente(db)
        a = _producto(db, "M3-O", factor=1, stock=100)
        pedido = _pedido(db, cliente, [(a, 10, "unidad")])
        pedido_service.confirmar(db, pedido)
        pedido.fecha_pedido = datetime.now(timezone.utc) - timedelta(days=10)
        db.commit()
        assert stock_service.disponible(db, a.id) == 90

        colgados = pedido_service.pedidos_colgados(db, dias=7)
        assert any(p.id == pedido.id for p in colgados)
        pedido_service.anular(db, pedido, "vencido por antigüedad")
        assert stock_service.disponible(db, a.id) == 100
