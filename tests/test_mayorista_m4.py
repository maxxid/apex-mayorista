"""Fase M4 — repartos y consolidado de carga.

El test central verifica que el consolidado por producto coincide exactamente
con la suma de los pedidos en unidades base (mezcla de unidad y bulto, con una
bonificación que también se carga).
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.categoria import Categoria
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.oferta import Oferta
from app.models.reparto import RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.services import consolidado_service, pedido_service, producto_service, reparto_service


FECHA = datetime(2026, 12, 7, tzinfo=timezone.utc)
DIA = FECHA.weekday()


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_m4", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.add(Usuario(username="rep_m4", nombre="Repartidor", password_hash="x",
                            rol="repartidor", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_m4").first()


def _zona(db, nombre="Centro"):
    zona = Zona(nombre=nombre, dias_reparto=[DIA], activo=True)
    db.add(zona)
    db.commit()
    db.refresh(zona)
    return zona


def _cliente(db, doc="C-1", zona=None, dia=None):
    cliente = Cliente(
        nombre=f"Cliente {doc}", numero_documento=doc,
        zona_id=zona.id if zona else None,
        dia_visita=DIA if dia is None else dia,
        activo=True, limite_credito=0, saldo_cta_corriente=0,
    )
    db.add(cliente)
    db.commit()
    db.refresh(cliente)
    return cliente


def _categoria(db, nombre):
    cat = Categoria(nombre=nombre)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def _producto(db, codigo, factor=12, precio=100, categoria=None, stock=1000):
    return producto_service.crear_producto(db, {
        "codigo_barras": codigo,
        "nombre": f"Producto {codigo}",
        "precio_venta": precio,
        "unidades_por_bulto": factor,
        "precio_unidad": precio,
        "cantidad_inicial": stock,
        "categoria_id": categoria.id if categoria else None,
    })


def _pedido(db, cliente, items):
    pedido = pedido_service.crear_borrador(db, cliente, _admin(db), condicion_pago="CONTRA_ENTREGA")
    for producto, cantidad, unidad in items:
        pedido_service.agregar_item(db, pedido, producto, cantidad, unidad)
    pedido, _warnings = pedido_service.confirmar(db, pedido)
    db.refresh(pedido)
    return pedido


class TestArmado:
    def test_armar_por_zona_y_dia(self, db):
        zona = _zona(db)
        c1 = _cliente(db, "ARM-1", zona=zona)
        c2 = _cliente(db, "ARM-2", zona=zona)
        c_otro_dia = _cliente(db, "ARM-3", zona=zona, dia=(DIA + 1) % 7)
        prod = _producto(db, "ARM-P", factor=1)

        p1 = _pedido(db, c1, [(prod, 1, "unidad")])
        p2 = _pedido(db, c2, [(prod, 2, "unidad")])
        _pedido(db, c_otro_dia, [(prod, 3, "unidad")])

        reparto = reparto_service.armar_por_zona_y_dia(db, FECHA, zona)
        ids = {rp.pedido_id for rp in reparto.pedidos}
        assert ids == {p1.id, p2.id}

    def test_no_puede_estar_en_dos_repartos_activos(self, db):
        zona = _zona(db)
        cliente = _cliente(db, "DUP-1", zona=zona)
        prod = _producto(db, "DUP-P", factor=1)
        pedido = _pedido(db, cliente, [(prod, 1, "unidad")])

        r1 = reparto_service.crear(db, FECHA, zona=zona)
        r2 = reparto_service.crear(db, FECHA, zona=zona)
        reparto_service.agregar_pedido(db, r1, pedido)
        with pytest.raises(ValueError):
            reparto_service.agregar_pedido(db, r2, pedido)

    def test_reordenar_persiste(self, db):
        zona = _zona(db)
        prod = _producto(db, "ORD-P", factor=1)
        pedidos = [_pedido(db, _cliente(db, f"ORD-{i}", zona=zona), [(prod, 1, "unidad")])
                   for i in range(3)]
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        for p in pedidos:
            reparto_service.agregar_pedido(db, reparto, p)

        reparto_service.reordenar(db, reparto, {
            pedidos[0].id: 3, pedidos[1].id: 1, pedidos[2].id: 2,
        })
        db.refresh(reparto)
        ordenes = {rp.pedido_id: rp.orden for rp in reparto.pedidos}
        assert ordenes[pedidos[1].id] == 1
        assert ordenes[pedidos[2].id] == 2
        assert ordenes[pedidos[0].id] == 3


class TestConsolidadoSagrado:
    def test_coincide_exacto_con_la_suma_de_pedidos(self, db):
        zona = _zona(db)
        almacen = _categoria(db, "Almacén")
        bebidas = _categoria(db, "Bebidas")
        cliente = _cliente(db, "CON-1", zona=zona)

        a = _producto(db, "M4-A", factor=12, precio=100, categoria=almacen, stock=1000)
        b = _producto(db, "M4-B", factor=6, precio=50, categoria=bebidas, stock=1000)
        db.add(Oferta(producto_id=a.id, tipo="bonificacion", valor=1,
                      requiere_cantidad=10, activo=True))
        db.commit()

        p1 = _pedido(db, cliente, [(a, 2, "unidad"), (b, 1, "bulto")])
        p2 = _pedido(db, cliente, [(a, 1, "bulto"), (b, 4, "unidad")])
        p3 = _pedido(db, cliente, [(a, 10, "unidad"), (b, 2, "unidad")])

        reparto = reparto_service.crear(db, FECHA, zona=zona)
        for p in (p1, p2, p3):
            reparto_service.agregar_pedido(db, reparto, p)

        filas = {f["producto_id"]: f for f in consolidado_service.calcular(db, reparto.id)}

        # Suma esperada calculada a mano desde los pedidos (unidades base).
        esperado = {a.id: 0.0, b.id: 0.0}
        for pedido in (p1, p2, p3):
            for item in pedido.items:
                factor = 12 if item.producto_id == a.id else 6
                cantidad = item.cantidad * (factor if item.unidad_pedido == "bulto" else 1)
                esperado[item.producto_id] += cantidad

        assert esperado[a.id] == 26  # 2u + 12u (bulto) + 1u gratis + 10u + 1u gratis
        assert esperado[b.id] == 12  # 6u (bulto) + 4u + 2u
        assert filas[a.id]["cantidad_unidades"] == esperado[a.id]
        assert filas[b.id]["cantidad_unidades"] == esperado[b.id]
        assert filas[a.id]["cantidad_bultos"] == 2
        assert filas[a.id]["unidades_sueltas"] == 2
        assert filas[b.id]["cantidad_bultos"] == 2
        assert filas[b.id]["unidades_sueltas"] == 0
        assert filas[a.id]["pedidos_count"] == 3

    def test_agrupamiento_por_rubro(self, db):
        zona = _zona(db)
        almacen = _categoria(db, "Almacén")
        bebidas = _categoria(db, "Bebidas")
        cliente = _cliente(db, "RUB-1", zona=zona)
        a = _producto(db, "RUB-A", factor=12, categoria=almacen)
        b = _producto(db, "RUB-B", factor=6, categoria=bebidas)
        pedido = _pedido(db, cliente, [(a, 12, "unidad"), (b, 6, "unidad")])

        reparto = reparto_service.crear(db, FECHA, zona=zona)
        reparto_service.agregar_pedido(db, reparto, pedido)
        filas = {f["rubro"]: f for f in consolidado_service.calcular(db, reparto.id, "rubro")}

        assert filas["Almacén"]["cantidad_unidades"] == 12
        assert filas["Bebidas"]["cantidad_unidades"] == 6

    def test_conversion_27_unidades_en_bultos(self, db):
        zona = _zona(db)
        cliente = _cliente(db, "BUL-1", zona=zona)
        prod = _producto(db, "BUL-P", factor=12, stock=1000)
        pedido = _pedido(db, cliente, [(prod, 27, "unidad")])
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        reparto_service.agregar_pedido(db, reparto, pedido)

        fila = consolidado_service.calcular(db, reparto.id)[0]
        assert fila["cantidad_unidades"] == 27
        assert fila["cantidad_bultos"] == 2
        assert fila["unidades_sueltas"] == 3

    def test_faltante_cuando_supera_stock(self, db):
        zona = _zona(db)
        cliente = _cliente(db, "FAL-1", zona=zona)
        prod = _producto(db, "FAL-P", factor=1, stock=10)
        pedido = _pedido(db, cliente, [(prod, 25, "unidad")])
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        reparto_service.agregar_pedido(db, reparto, pedido)

        faltantes = consolidado_service.faltantes(db, reparto.id)
        assert faltantes[0]["faltante"] == 15


class TestTransiciones:
    def test_cambia_estado_de_pedidos_en_bloque(self, db):
        zona = _zona(db)
        prod = _producto(db, "TRA-P", factor=1)
        pedidos = [_pedido(db, _cliente(db, f"TRA-{i}", zona=zona), [(prod, 1, "unidad")])
                   for i in range(2)]
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        for p in pedidos:
            reparto_service.agregar_pedido(db, reparto, p)

        reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
        for p in pedidos:
            db.refresh(p)
            assert p.estado == "PREPARADO"

        reparto_service.cambiar_estado(db, reparto, "CARGADO")
        for p in pedidos:
            db.refresh(p)
            assert p.estado == "PREPARADO"

        reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
        for p in pedidos:
            db.refresh(p)
            assert p.estado == "EN_RUTA"

    def test_volver_a_planificado_desde_preparacion(self, db):
        zona = _zona(db)
        prod = _producto(db, "VUE-P", factor=1)
        pedido = _pedido(db, _cliente(db, "VUE-1", zona=zona), [(prod, 1, "unidad")])
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        reparto_service.agregar_pedido(db, reparto, pedido)

        reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
        db.refresh(pedido)
        assert pedido.estado == "PREPARADO"
        reparto_service.cambiar_estado(db, reparto, "PLANIFICADO")
        db.refresh(pedido)
        assert pedido.estado == "CONFIRMADO"

    def test_transicion_invalida(self, db):
        zona = _zona(db)
        reparto = reparto_service.crear(db, FECHA, zona=zona)
        with pytest.raises(ValueError):
            reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
