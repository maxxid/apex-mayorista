"""Fase M2 — zonas, datos de distribución y geolocalización del cliente.

Cubre el alta de zona con días de reparto, los filtros del listado de clientes
por zona/día/lista, la carga de coordenadas (gps y pin) y la no-regresión del
alta de cliente sin coordenadas.
"""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import clientes as router_clientes
from app.routers import zonas as router_zonas
from app.routers.clientes import ClienteCreate
from app.routers.zonas import ZonaCreate


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(
            username="admin_m2", nombre="Admin", password_hash="x",
            rol="admin", activo=True,
        ))
        session.add(ListaPrecio(nombre="Lista general", es_default=True, activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _user(db):
    return db.query(Usuario).filter(Usuario.username == "admin_m2").first()


class TestZonas:
    def test_crear_zona_con_dias_de_reparto(self, db):
        resp = router_zonas.crear(
            ZonaCreate(nombre="Centro", dias_reparto=[3, 0], color="#112233"),
            db, _user(db),
        )
        zona = db.query(Zona).filter(Zona.nombre == "Centro").first()
        assert zona is not None
        assert zona.dias_reparto == [0, 3]
        assert resp.data["dias_reparto"] == [0, 3]

    def test_dia_fuera_de_rango_da_400(self, db):
        with pytest.raises(HTTPException) as exc:
            router_zonas.crear(ZonaCreate(nombre="Mala", dias_reparto=[7]), db, _user(db))
        assert exc.value.status_code == 400


class TestFiltrosClientes:
    def _sembrar(self, db):
        centro = Zona(nombre="Centro", dias_reparto=[0], activo=True)
        norte = Zona(nombre="Norte", dias_reparto=[1], activo=True)
        db.add_all([centro, norte])
        db.commit()
        lista = db.query(ListaPrecio).first()
        db.add_all([
            Cliente(nombre="Kiosco Uno", numero_documento="K-1", zona_id=centro.id,
                    dia_visita=0, lista_precio_id=lista.id, activo=True),
            Cliente(nombre="Kiosco Dos", numero_documento="K-2", zona_id=centro.id,
                    dia_visita=1, lista_precio_id=lista.id, activo=True),
            Cliente(nombre="Almacén Tres", numero_documento="K-3", zona_id=norte.id,
                    dia_visita=0, lista_precio_id=None, activo=True),
        ])
        db.commit()
        return centro, norte, lista

    def test_filtra_por_zona(self, db):
        centro, _norte, _lista = self._sembrar(db)
        resp = router_clientes.listar(
            search=None, zona_id=centro.id, dia_visita=None, lista_precio_id=None,
            page=1, page_size=50, db=db, user=_user(db),
        )
        nombres = {c["nombre"] for c in resp.data}
        assert nombres == {"Kiosco Uno", "Kiosco Dos"}

    def test_filtra_por_dia(self, db):
        centro, _norte, _lista = self._sembrar(db)
        resp = router_clientes.listar(
            search=None, zona_id=centro.id, dia_visita=1, lista_precio_id=None,
            page=1, page_size=50, db=db, user=_user(db),
        )
        assert [c["nombre"] for c in resp.data] == ["Kiosco Dos"]

    def test_filtra_por_lista(self, db):
        _centro, _norte, lista = self._sembrar(db)
        resp = router_clientes.listar(
            search=None, zona_id=None, dia_visita=None, lista_precio_id=lista.id,
            page=1, page_size=50, db=db, user=_user(db),
        )
        assert len(resp.data) == 2


class TestGeolocalizacionYAlta:
    def test_alta_con_gps(self, db):
        resp = router_clientes.crear(ClienteCreate(
            nombre="Con GPS", numero_documento="GPS-1",
            lat=-24.185, lng=-65.299, geo_precision="gps",
        ), db, _user(db))
        cliente = db.query(Cliente).filter(Cliente.numero_documento == "GPS-1").first()
        assert cliente.lat == -24.185
        assert cliente.geo_precision == "gps"
        assert resp.data["tiene_geo"] is True

    def test_alta_con_pin(self, db):
        router_clientes.crear(ClienteCreate(
            nombre="Con Pin", numero_documento="PIN-1",
            lat=-24.1, lng=-65.2, geo_precision="pin",
        ), db, _user(db))
        cliente = db.query(Cliente).filter(Cliente.numero_documento == "PIN-1").first()
        assert cliente.geo_precision == "pin"

    def test_alta_sin_coordenadas_sigue_funcionando(self, db):
        resp = router_clientes.crear(ClienteCreate(
            nombre="Sin Coordenadas", numero_documento="SIN-1", limite_credito=1000,
        ), db, _user(db))
        assert resp.data["nombre"] == "Sin Coordenadas"
        assert resp.data["lat"] is None
        assert resp.data["tiene_geo"] is False
        assert resp.data["saldo_cta_corriente"] == 0

    def test_lat_fuera_de_rango_da_400(self, db):
        with pytest.raises(HTTPException) as exc:
            router_clientes.crear(ClienteCreate(
                nombre="Mala Lat", numero_documento="BAD-1", lat=200, lng=0,
            ), db, _user(db))
        assert exc.value.status_code == 400
