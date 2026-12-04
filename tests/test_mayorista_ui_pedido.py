"""UI-Pedido (M3.5) — backend: subzonas, código de cliente, teléfono, habitual y WA."""

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.subzona import Subzona
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import clientes as router_clientes
from app.routers import subzonas as router_subzonas
from app.routers.clientes import ClienteCreate, ReasignarClientesRequest, RenumerarRequest
from app.routers.subzonas import SubzonaCreate
from app.services import (
    entrega_service,
    pedido_service,
    producto_service,
    reparto_service,
    telefono_service,
    wa_service,
)

FECHA = datetime(2026, 12, 7, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_ui", nombre="Vendedor",
                            password_hash="x", rol="admin", activo=True))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_ui").first()


def _zona(db, nombre, codigo):
    zona = Zona(nombre=nombre, codigo=codigo, dias_reparto=[0], activo=True)
    db.add(zona)
    db.commit()
    db.refresh(zona)
    return zona


def _subzona(db, zona, codigo, nombre):
    return router_subzonas.crear(
        SubzonaCreate(zona_id=zona.id, codigo=codigo, nombre=nombre), db, _admin(db)
    ).data


def _cliente(db, doc, zona=None, subzona=None, orden=None, telefono=None, nombre=None):
    return Cliente(
        nombre=nombre or f"Cliente {doc}", numero_documento=doc,
        zona_id=zona.id if zona else None,
        subzona_id=subzona["id"] if subzona else None,
        orden=orden, telefono=telefono, activo=True,
        limite_credito=0, saldo_cta_corriente=0,
    )


class TestTelefono:
    def test_buenos_aires(self):
        assert telefono_service.normalizar_telefono_ar("11 2345-6789") == "5491123456789"

    def test_cordoba_con_0_y_15(self):
        assert telefono_service.normalizar_telefono_ar("0351 15 234-5678") == "5493512345678"

    def test_jujuy(self):
        assert telefono_service.normalizar_telefono_ar("0388 15 456-7890") == "5493884567890"

    def test_internacional_es_idempotente(self):
        assert telefono_service.normalizar_telefono_ar("+54 9 11 2345-6789") == "5491123456789"
        assert telefono_service.normalizar_telefono_ar("5491123456789") == "5491123456789"

    def test_vacio_o_invalido_devuelve_none(self):
        assert telefono_service.normalizar_telefono_ar("") is None
        assert telefono_service.normalizar_telefono_ar("123") is None


class TestSubzonas:
    def test_no_repite_codigo_en_la_misma_zona(self, db):
        zona = _zona(db, "Zona A", "A")
        _subzona(db, zona, "a", "Norte")
        with pytest.raises(HTTPException) as exc:
            _subzona(db, zona, "A", "Sur")
        assert exc.value.status_code == 400
        _subzona(db, zona, "b", "Sur")  # otra letra sí


class TestCodigoCliente:
    def test_codigo_con_zona_subzona_y_orden(self, db):
        zona = _zona(db, "Zona A", "A")
        sub = _subzona(db, zona, "a", "Norte")
        cliente = _cliente(db, "COD-1", zona=zona, subzona=sub, orden=1)
        db.add(cliente)
        db.commit()
        db.refresh(cliente)
        assert cliente.codigo_cliente == "Aa001"

    def test_codigo_sin_subzona_y_fallback(self, db):
        zona = _zona(db, "Zona A", "A")
        c1 = _cliente(db, "COD-2", zona=zona, orden=23)
        c2 = _cliente(db, "COD-3")
        db.add_all([c1, c2])
        db.commit()
        db.refresh(c1); db.refresh(c2)
        assert c1.codigo_cliente == "A023"
        assert c2.codigo_cliente == f"ID{c2.id}"


class TestListadoYOrden:
    def test_order_by_codigo_agrupa(self, db):
        zona_a = _zona(db, "Zona A", "A")
        zona_b = _zona(db, "Zona B", "B")
        sub = _subzona(db, zona_a, "a", "Norte")
        db.add_all([
            _cliente(db, "L-1", zona=zona_a, orden=2),
            _cliente(db, "L-2", zona=zona_a, orden=1),
            _cliente(db, "L-3", zona=zona_b, orden=1),
            _cliente(db, "L-4", zona=zona_a, subzona=sub, orden=1),
            _cliente(db, "L-5", orden=1),
        ])
        db.commit()
        resp = router_clientes.listar(
            search=None, zona_id=None, subzona_id=None, dia_visita=None,
            lista_precio_id=None, order_by="codigo", page=1, page_size=50,
            db=db, user=_admin(db),
        )
        codigos = [c["codigo_cliente"] for c in resp.data]
        assert codigos[0] == "A001"
        assert codigos[1] == "A002"
        assert codigos[2] == "Aa001"
        assert codigos[3] == "B001"

    def test_proximo_orden_y_renumerar(self, db):
        zona = _zona(db, "Zona A", "A")
        c1 = _cliente(db, "R-1", zona=zona, orden=5)
        c2 = _cliente(db, "R-2", zona=zona, orden=9)
        db.add_all([c1, c2]); db.commit()
        db.refresh(c1); db.refresh(c2)

        prox = router_clientes.proximo_orden(zona_id=zona.id, subzona_id=None,
                                             db=db, user=_admin(db))
        assert prox.data["orden"] == 10

        router_clientes.renumerar(
            RenumerarRequest(zona_id=zona.id, subzona_id=None, order=[c1.id, c2.id]),
            db, _admin(db),
        )
        db.refresh(c1); db.refresh(c2)
        assert (c1.orden, c2.orden) == (1, 2)


class TestTelefonoEnAlta:
    def test_crear_normaliza_telefono(self, db):
        resp = router_clientes.crear(
            ClienteCreate(nombre="Kiosco", numero_documento="TEL-1", telefono="11 2345-6789"),
            db, _admin(db),
        )
        assert resp.data["telefono"] == "5491123456789"
        assert resp.data["warnings"] == []


class TestReasignacionMasiva:
    def test_mueve_clientes_y_renumera(self, db):
        zona_a = _zona(db, "Zona A", "A")
        zona_b = _zona(db, "Zona B", "B")
        sub_b = _subzona(db, zona_b, "a", "Norte")
        c1 = _cliente(db, "RE-1", zona=zona_a, orden=1)
        c2 = _cliente(db, "RE-2", zona=zona_a, orden=2)
        c3 = _cliente(db, "RE-3", zona=zona_a, orden=3)
        db.add_all([c1, c2, c3])
        db.commit()
        for c in (c1, c2, c3):
            db.refresh(c)

        resp = router_clientes.reasignar(
            ReasignarClientesRequest(
                cliente_ids=[c1.id, c2.id], zona_id=zona_b.id,
                subzona_id=sub_b["id"], renumerar=True,
            ),
            db, _admin(db),
        )
        assert resp.data["afectados"] == 2
        for c in (c1, c2):
            db.refresh(c)
            assert c.zona_id == zona_b.id
            assert c.subzona_id == sub_b["id"]
        assert (c1.orden, c2.orden) == (1, 2)

    def test_rechaza_subzona_de_otra_zona(self, db):
        zona_a = _zona(db, "Zona A", "A")
        zona_b = _zona(db, "Zona B", "B")
        sub_a = _subzona(db, zona_a, "a", "Norte")
        cliente = _cliente(db, "RE-X", zona=zona_a)
        db.add(cliente); db.commit(); db.refresh(cliente)
        with pytest.raises(HTTPException) as exc:
            router_clientes.reasignar(
                ReasignarClientesRequest(
                    cliente_ids=[cliente.id], zona_id=zona_b.id,
                    subzona_id=sub_a["id"],
                ),
                db, _admin(db),
            )
        assert exc.value.status_code == 400


class TestHabitualYWA:
    def _entrega(self, db):
        zona = _zona(db, "Zona A", "A")
        cliente = _cliente(db, "HAB-1", zona=zona, orden=1, telefono="5491123456789")
        db.add(cliente); db.commit(); db.refresh(cliente)
        producto = producto_service.crear_producto(db, {
            "codigo_barras": "HAB-P", "nombre": "Papas Lays",
            "precio_venta": 100, "precio_unidad": 100, "unidades_por_bulto": 12,
            "cantidad_inicial": 100,
        })
        pedido = pedido_service.crear_borrador(db, cliente, _admin(db),
                                               condicion_pago="CONTRA_ENTREGA")
        pedido_service.agregar_item(db, pedido, producto, 2, "unidad")
        pedido, _ = pedido_service.confirmar(db, pedido)
        reparto = reparto_service.crear(db, FECHA, zona=zona, repartidor=_admin(db))
        reparto_service.agregar_pedido(db, reparto, pedido)
        reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
        reparto_service.cambiar_estado(db, reparto, "CARGADO")
        reparto_service.cambiar_estado(db, reparto, "EN_RUTA")
        from app.models.reparto import RepartoPedido
        rp = db.query(RepartoPedido).filter(RepartoPedido.pedido_id == pedido.id).first()
        entrega_service.entregar(db, rp, "ENTREGADO")
        return cliente, producto

    def test_habitual_devuelve_productos_comprados(self, db):
        cliente, producto = self._entrega(db)
        filas = router_clientes._habitual_data(db, cliente, 90)
        assert len(filas) == 1
        fila = filas[0]
        assert fila["producto_id"] == producto.id
        assert fila["veces_pedido"] == 1
        assert fila["ultima_cantidad"] == 2
        assert fila["ultima_unidad"] == "unidad"
        assert fila["disponible"] is not None

    def test_wa_habituales_arma_url(self, db):
        cliente, _producto = self._entrega(db)
        resp = router_clientes.wa_habituales(
            cliente.id, preventista_id=None, dias=90, db=db, user=_admin(db),
        )
        assert resp.data["telefono"] == "5491123456789"
        assert resp.data["url"].startswith("https://wa.me/5491123456789?text=")
        assert "Papas Lays" in resp.data["mensaje"]
