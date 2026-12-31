"""El recorrido de la zona se aprende del orden real de entrega."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido
from app.models.reparto import Reparto
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import repartos
from app.services import entrega_service, recorrido_service as rs, reparto_service
from app.services.recorrido_service import orden_habitual

HOY = datetime(2026, 12, 21, tzinfo=timezone.utc)


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    s.add_all([
        Sucursal(id=1, nombre="Principal"),
        Usuario(username="enc", nombre="Enc", password_hash="x", rol="encargado", activo=True),
        ListaPrecio(nombre="General", es_default=True, activo=True),
        Zona(id=1, nombre="Centro", dias_reparto=[0], activo=True),
        Zona(id=2, nombre="Norte", dias_reparto=[1], activo=True),
    ])
    s.commit()
    yield s
    s.close()


def _cliente(db, nombre, lat=None, lng=None):
    c = Cliente(nombre=nombre, numero_documento=nombre, activo=True, zona_id=1, lat=lat, lng=lng)
    db.add(c)
    db.commit()
    return c


def _pedido(db, cliente, **extra):
    n = db.query(Pedido).count() + 1
    p = Pedido(**{**dict(numero=f"P-{n}", cliente_id=cliente.id, sucursal_id=1, origen="PREVENTA",
                         preventista_id=1, estado="PREPARADO", total=0,
                         fecha_pedido=HOY + timedelta(seconds=n)), **extra})
    db.add(p)
    db.commit()
    return p


def _hecho(db, clientes, dia=0, minutos=10, estado="ENTREGADO", zona_id=1, lat=None, lng=None):
    """Reparto ya hecho, visitando a los clientes en ese orden."""
    r = reparto_service.crear(db, HOY - timedelta(days=30 - dia), zona=db.get(Zona, zona_id))
    for i, c in enumerate(clientes):
        rp = reparto_service.agregar_pedido(db, r, _pedido(db, c))
        rp.estado_entrega = estado
        rp.entregado_en = HOY - timedelta(days=30 - dia) + timedelta(minutes=minutos * i)
        rp.lat_entrega, rp.lng_entrega = lat, lng
        rp.pedido.estado = "ENTREGADO"
    r.estado = "CERRADO"
    db.commit()
    return r


def _armar(db, clientes):
    """Pedidos cargados en el orden dado y reparto armado automáticamente."""
    for c in clientes:
        _pedido(db, c)
    return reparto_service.armar_por_zona_y_dia(db, HOY, db.get(Zona, 1))


def _nombres(reparto):
    return "".join(rp.pedido.cliente.nombre for rp in sorted(reparto.pedidos, key=lambda x: x.orden))


@pytest.fixture
def abcd(db):
    return [_cliente(db, n) for n in "ABCD"]


@pytest.mark.parametrize("recorridos,esperado", [
    (["ABCD"], "ABCD"),
    (["ABCD", "DCBA"], "ABCD"),              # empate: manda el primero
    (["ABCD", "ABCD", "BCDA"], "ABCD"),      # un día raro no cambia nada
    (["ABCD", "BCDA", "BCDA"], "BCDA"),      # la mayoría sí
    (["ABD", "ACD"], "ACBD"),                # se completa con quien faltaba
    (["CD", "AC"], "ACD"),
    (["AC", "BD", "CD", "AB", "BC"], "ABCD"),  # solo parciales
])
def test_orden_habitual(recorridos, esperado):
    assert "".join(orden_habitual([list(r) for r in recorridos])) == esperado


def test_primera_vez_no_toca_el_orden_y_la_segunda_ya_sale_ordenado(db, abcd):
    a, b, c, d = abcd
    primero = _armar(db, abcd)
    assert _nombres(primero) == "ABCD"
    assert repartos._reparto_to_dict(primero)["recorridos_aprendidos"] == 0
    for rp in primero.pedidos:
        rp.pedido.estado, rp.estado_entrega = "ENTREGADO", "ENTREGADO"
    for i, cli in enumerate((c, a, d, b)):
        rp = next(x for x in primero.pedidos if x.pedido.cliente_id == cli.id)
        rp.entregado_en = HOY + timedelta(minutes=9 * i)
    primero.estado = "CERRADO"
    db.commit()

    segundo = _armar(db, [a, b, c])
    assert _nombres(segundo) == "CAB"
    detalle = repartos._reparto_to_dict(segundo)
    assert detalle["recorridos_aprendidos"] == 1
    assert {p["origen_recorrido"] for p in detalle["pedidos"]} == {"APRENDIDO"}


def test_la_entrega_guarda_la_hora(db, abcd):
    r = _armar(db, abcd[:1])
    r.estado = "EN_RUTA"
    db.commit()
    entrega_service.entregar(db, r.pedidos[0], "RECHAZADO")
    assert r.pedidos[0].entregado_en is not None


@pytest.mark.parametrize("extra", [
    {"minutos": 0.2},                # todo cargado junto al volver
    {"estado": "REPROGRAMADO"},
    {"zona_id": 2},
])
def test_no_aprende_de_lo_que_no_sirve(db, abcd, extra):
    _hecho(db, abcd[::-1], **extra)
    assert rs.recorridos_hechos(db, 1) == []


def test_cliente_nuevo_entra_donde_menos_desvia(db):
    a, b, c = _cliente(db, "A", -24.0, -65.0), _cliente(db, "B", -24.02, -65.0), _cliente(db, "C", -24.04, -65.0)
    _hecho(db, [a, b, c])
    nuevo = _cliente(db, "N", -24.031, -65.001)
    sin_dato = _cliente(db, "S")
    r = _armar(db, [sin_dato, nuevo, c, a, b])
    assert _nombres(r) == "ABNCS"
    origen = {p["cliente_nombre"]: p["origen_recorrido"] for p in repartos._reparto_to_dict(r)["pedidos"]}
    assert origen["N"] == "UBICADO" and origen["S"] == "SIN_DATO" and origen["A"] == "APRENDIDO"


def test_usa_como_referencia_a_quien_hoy_no_tiene_pedido(db):
    a, b, c = _cliente(db, "A", -24.0, -65.0), _cliente(db, "B", -24.02, -65.0), _cliente(db, "C", -24.0, -65.03)
    _hecho(db, [a, b, c])
    nuevo = _cliente(db, "N", -24.021, -65.0)  # al lado de B, que hoy no compra
    assert _nombres(_armar(db, [nuevo, c, a])) == "ANC"


def test_ubicacion_sale_de_la_entrega_o_del_pedido_en_el_local(db):
    entregado, preventa, telefono = (_cliente(db, n) for n in "EPT")
    _hecho(db, [entregado], lat=-24.1, lng=-65.1)
    _pedido(db, preventa, lat_captura=-24.2, lng_captura=-65.2)
    _pedido(db, telefono, lat_captura=-24.3, lng_captura=-65.3, origen="TELEFONO")
    puntos = rs.ubicaciones(db, [entregado.id, preventa.id, telefono.id])
    assert puntos == {entregado.id: (-24.1, -65.1), preventa.id: (-24.2, -65.2)}


def test_agregar_respeta_lo_acomodado_a_mano(db, abcd):
    a, b, c, d = abcd
    _hecho(db, abcd)
    r = _armar(db, [d, b, a])
    assert _nombres(r) == "ABD"
    reparto_service.agregar_pedidos(db, r, [_pedido(db, c)])
    assert _nombres(r) == "ABCD"

    ids = {rp.pedido.cliente.nombre: rp.pedido_id for rp in r.pedidos}
    reparto_service.reordenar(db, r, {ids[n]: i for i, n in enumerate("DABC", 1)})
    reparto_service.agregar_pedidos(db, r, [_pedido(db, _cliente(db, "X"))])
    assert _nombres(r) == "DABCX"

    enc = db.query(Usuario).first()
    repartos.ordenar_recorrido(r.id, db, enc)
    assert _nombres(r) == "ABCDX"


def test_mejorar_recorrido_ordena_por_cercania_sin_historia(db):
    a = _cliente(db, "A", -24.00, -65.0)
    b = _cliente(db, "B", -24.03, -65.0)
    c = _cliente(db, "C", -24.01, -65.0)
    r = reparto_service.crear(db, HOY, zona=db.get(Zona, 1))
    for cli in (a, b, c):
        reparto_service.agregar_pedido(db, r, _pedido(db, cli))
    assert _nombres(r) == "ABC", "el orden de carga no es el mejor recorrido"

    plan = rs.mejorar(db, r)
    assert plan["metodo"] == rs.CERCANIA
    assert _nombres(r) == "ACB"
    assert plan["distancia_km"] > 0

    enc = db.query(Usuario).filter(Usuario.rol == "encargado").first()
    repartos.mejorar_recorrido(r.id, db, enc)
    assert _nombres(db.get(Reparto, r.id)) == "ACB"


def test_planificar_arranca_en_el_deposito_configurado_y_no_vuelve(db):
    from app.services import config_service
    config_service.set_config(db, "deposito_lat", "-24.00")
    config_service.set_config(db, "deposito_lng", "-65.00")
    # Clientes cargados en desorden; el depósito está al norte de todos.
    a = _cliente(db, "A", -24.10, -65.0)
    b = _cliente(db, "B", -24.12, -65.0)
    c = _cliente(db, "C", -24.01, -65.0)
    d = _cliente(db, "D", -24.05, -65.0)
    plan = rs.planificar(db, [a.id, b.id, c.id, d.id], zona_id=1)
    assert plan["con_deposito"] is True and plan["metodo"] == rs.CERCANIA
    assert plan["clientes"] == [c.id, d.id, a.id, b.id], "debe salir del depósito y terminar en el último cliente"
    # ~13,3 km de ida; si volviera al depósito serían ~26,6 km.
    assert 13.0 < plan["distancia_km"] < 13.8
    # El optimizador del reparto usa el mismo punto de partida.
    for cli in (a, b, c, d):
        _pedido(db, cli)
    r = reparto_service.armar_por_zona_y_dia(db, HOY, db.get(Zona, 1))
    assert _nombres(r) == "CDAB"


def test_mejorar_recorrido_sin_ubicaciones_respeta_el_orden(db, abcd):
    r = reparto_service.crear(db, HOY, zona=db.get(Zona, 1))
    for cli in abcd[::-1]:
        reparto_service.agregar_pedido(db, r, _pedido(db, cli))
    plan = rs.mejorar(db, r)
    assert plan["metodo"] == rs.SIN_DATOS
    assert plan["sin_ubicacion"] == 4
    assert _nombres(r) == "DCBA"


def test_ordenar_avisa_cuando_no_se_puede(db, abcd):
    enc = db.query(Usuario).first()
    r = _armar(db, abcd)
    with pytest.raises(HTTPException) as e:
        repartos.ordenar_recorrido(r.id, db, enc)
    assert "primer reparto" in e.value.detail
    _hecho(db, abcd[::-1])
    r.estado = "EN_RUTA"
    db.commit()
    with pytest.raises(HTTPException):
        repartos.ordenar_recorrido(r.id, db, enc)
    assert _nombres(r) == "ABCD"
