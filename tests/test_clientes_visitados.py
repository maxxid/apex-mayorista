"""Clientes visitados en la semana / sin visitar, en Autoventa y Nuevo pedido."""

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.usuario import Usuario
from app.models.visita_cliente import VisitaCliente
from app.models.zona import Zona
from app.routers import clientes as router

SRC = Path(__file__).resolve().parent.parent / "frontend" / "src"
# Lunes 28/12/2026 00:00 en Argentina.
LUNES = datetime(2026, 12, 28, tzinfo=timezone(timedelta(hours=-3)))


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    session.add(Usuario(id=1, username="u", password_hash="x", nombre="U", rol="admin", activo=True))
    session.add(Zona(id=1, codigo="A", nombre="Centro"))
    for i, nombre in enumerate(["Domingo", "Lunes", "Miercoles", "Nunca"], start=1):
        session.add(Cliente(id=i, nombre=nombre, activo=True, zona_id=1 if i > 2 else None))
    session.flush()
    for cliente_id, fecha, resultado in [
        (1, LUNES - timedelta(minutes=1), "COMPRO"),
        (2, LUNES - timedelta(days=20), "COMPRO"),
        (2, LUNES, "CERRADO"),
        (3, LUNES + timedelta(days=2), "NO_COMPRO"),
    ]:
        session.add(VisitaCliente(
            cliente_id=cliente_id, usuario_id=1, resultado=resultado,
            fecha=fecha.astimezone(timezone.utc),
        ))
    session.commit()
    yield session
    session.close()


def _listar(db, **filtros):
    base = dict(
        search=None, zona_id=None, subzona_id=None, sin_zona=False, dia_visita=None,
        lista_precio_id=None, order_by="codigo", page=1, page_size=50, db=db, user=None,
    )
    return router.listar(**{**base, **filtros})


def test_separa_por_el_lunes_a_las_cero_hora_local(db):
    visitados = _listar(db, visitado=True, visitado_desde=LUNES, order_by="visita")
    assert [c["nombre"] for c in visitados.data] == ["Miercoles", "Lunes"]
    sin_visitar = _listar(db, visitado=False, visitado_desde=LUNES)
    assert {c["nombre"] for c in sin_visitar.data} == {"Domingo", "Nunca"}
    assert visitados.total + sin_visitar.total == _listar(db).total == 4


def test_se_combina_con_zona_y_paginado(db):
    r = _listar(db, visitado=True, visitado_desde=LUNES, zona_id=1)
    assert [c["nombre"] for c in r.data] == ["Miercoles"]
    pagina = _listar(db, visitado=True, visitado_desde=LUNES, order_by="visita", page=2, page_size=1)
    assert (pagina.total, [c["nombre"] for c in pagina.data]) == (2, ["Lunes"])


def test_ultima_visita_sale_de_las_visitas_en_utc(db):
    por_nombre = {c["nombre"]: c["ultima_visita"] for c in _listar(db).data}
    assert por_nombre["Lunes"] == "2026-12-28T03:00:00Z"
    assert por_nombre["Nunca"] is None
    assert router._cli_to_dict(db.get(Cliente, 3))["ultima_visita"] == "2026-12-30T03:00:00Z"


def test_las_dos_pantallas_usan_las_mismas_listas():
    picker = (SRC / "components/autoventa/ClientPickerSheet.vue").read_text(encoding="utf-8")
    pedido = (SRC / "views/PedidoNuevoView.vue").read_text(encoding="utf-8")
    for texto in (picker, pedido):
        assert "<ClientesPorVisita" in texto
        assert 'aria-label="Filtrar por zona"' in texto


def test_cada_visita_se_anota_en_el_equipo():
    store = (SRC / "stores/autoventa.js").read_text(encoding="utf-8")
    pedido = (SRC / "views/PedidoNuevoView.vue").read_text(encoding="utf-8")
    assert store.count("marcarVisita(") == 3
    assert pedido.count("marcarVisita(") == 4


def test_numerico_se_apaga_al_cerrar_el_teclado():
    comp = (SRC / "composables/useBuscadorCodigo.js").read_text(encoding="utf-8")
    assert "visualViewport" in comp
    assert "function alternarNumerico" in comp
    vista = (SRC / "views/AutoventaView.vue").read_text(encoding="utf-8")
    assert "@mousedown.prevent" in vista and '@click="alternarBusquedaCodigo"' in vista
