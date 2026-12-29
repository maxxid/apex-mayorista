"""Encargado de repartos: armar, ordenar, controlar la mercadería y cargar."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from io import BytesIO

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.lote import Lote
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import repartos as router
from app.services import comprobante_service, consolidado_service, pedido_service

LUNES = "2027-01-04"


@pytest.fixture
def Sesion(tmp_path, monkeypatch):
    monkeypatch.setattr(comprobante_service, "DOCS_DIR", str(tmp_path / "docs"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'p.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin"),
        Usuario(id=2, username="r", nombre="Rep", password_hash="x", rol="repartidor", activo=True),
        Usuario(id=3, username="b", nombre="Baja", password_hash="x", rol="repartidor", activo=False),
        ListaPrecio(id=1, nombre="General", es_default=True),
        Zona(id=1, nombre="Norte"), Zona(id=2, nombre="Sur"),
        Cliente(id=1, nombre="Lunes", activo=True, zona_id=1, dia_visita=0),
        Cliente(id=2, nombre="Martes", activo=True, zona_id=1, dia_visita=1),
        Cliente(id=3, nombre="Sin zona", activo=True),
        Cliente(id=4, nombre="Sur", activo=True, zona_id=2, dia_visita=0),
        Producto(id=1, nombre="A", codigo_barras="1", precio_venta=100, precio_costo=50,
                 stock_actual=10, activo=True),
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


def _pedido(db, cliente=1, estado="CONFIRMADO", cant=1, entrega=None, impreso=False):
    n = db.query(Pedido).count() + 1
    p = Pedido(numero=f"P-{n}", cliente_id=cliente, sucursal_id=1, preventista_id=1, estado=estado,
               fecha_pedido=datetime.now(timezone.utc), condicion_pago="CONTRA_ENTREGA",
               origen="PREVENTA", remito_impreso=impreso,
               fecha_entrega=datetime.strptime(entrega, "%Y-%m-%d") if entrega else None)
    p.items.append(PedidoItem(producto_id=1, cantidad=cant, unidad_pedido="unidad",
                              precio_unitario=100, subtotal=cant * 100))
    db.add(p)
    db.flush()
    pedido_service.recalcular_totales(db, p)
    db.commit()
    return p.id


def _u(db):
    return db.get(Usuario, 1)


def _crear(db, **k):
    return router.crear(router.RepartoCreate(**{"fecha": LUNES, "zona_id": 1, **k}), db=db, user=_u(db)).data


def _estado(db, rid, estado):
    return router.cambiar_estado(rid, router.EstadoRequest(estado=estado), db=db, user=_u(db)).data


def _agregar(db, rid, *ids):
    return router.agregar_pedidos(rid, router.AgregarPedidos(pedido_ids=list(ids)), db=db, user=_u(db)).data


def _ids(r):
    return [p["pedido_id"] for p in r["pedidos"]]


# ── Armar ────────────────────────────────────────────────────────────────

def test_armar_respeta_la_fecha_de_entrega_pedida(db):
    para_ese_dia = _pedido(db, cliente=2, entrega=LUNES)      # no es su día de visita
    atrasado = _pedido(db, cliente=2, entrega="2027-01-02")
    futuro = _pedido(db, cliente=1, estado="PREPARADO", entrega="2027-01-11")
    r = _crear(db, armar_por_zona=True)
    assert set(_ids(r)) == {para_ese_dia, atrasado}
    assert futuro not in _ids(r)


def test_armar_junta_los_pedidos_del_mismo_cliente(db):
    a = _pedido(db, cliente=1)
    b = _pedido(db, cliente=2, estado="PREPARADO")
    c = _pedido(db, cliente=1)
    assert _ids(_crear(db, armar_por_zona=True)) == [a, c, b]


def test_armar_sin_pedidos_no_deja_un_reparto_vacio(db):
    with pytest.raises(HTTPException) as e:
        _crear(db, armar_por_zona=True)
    assert e.value.status_code == 400
    db.rollback()
    assert db.query(Reparto).count() == 0


def test_armar_a_la_vez_no_pone_el_pedido_en_dos_repartos(Sesion, db):
    for _ in range(4):
        _pedido(db)

    def armar(_):
        s = Sesion()
        try:
            _crear(s, armar_por_zona=True)
        except HTTPException:
            pass
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(armar, range(4)))
    db.expire_all()
    usados = [rp.pedido_id for rp in db.query(RepartoPedido)]
    assert len(usados) == 4 == len(set(usados))
    assert db.query(Reparto).count() == 1


def test_pedido_invalido_no_deja_el_reparto_a_medias(db):
    bueno, malo = _pedido(db), _pedido(db, estado="BORRADOR")
    with pytest.raises(HTTPException):
        _crear(db, pedido_ids=[bueno, malo])
    db.rollback()
    assert db.query(Reparto).count() == 0


def test_agregar_varios_es_todo_o_nada(db):
    r = _crear(db)
    bueno, malo = _pedido(db), _pedido(db, estado="ANULADO")
    with pytest.raises(HTTPException):
        _agregar(db, r["id"], bueno, malo)
    db.rollback()
    assert db.query(RepartoPedido).count() == 0


def test_crear_valida_repartidor_y_zona(db):
    for malo in ({"repartidor_id": 3}, {"repartidor_id": 1}, {"repartidor_id": 99}, {"zona_id": 99}):
        with pytest.raises(HTTPException):
            _crear(db, **malo)
        db.rollback()
    assert db.query(Reparto).count() == 0


def test_se_ven_todos_los_que_se_pueden_agregar_con_el_motivo(db):
    hoy = _pedido(db, cliente=1)
    otro_dia = _pedido(db, cliente=2)
    futuro = _pedido(db, cliente=1, entrega="2027-01-11")
    sin_zona = _pedido(db, cliente=3)
    otra_zona = _pedido(db, cliente=4)

    def ver(**k):
        args = dict(fecha=LUNES, zona_id=1, todos=True, otras_zonas=False)
        return {p["id"]: p for p in router.pendientes(**{**args, **k}, db=db, user=_u(db)).data}

    v = ver()
    assert set(v) == {hoy, otro_dia, futuro, sin_zona}
    assert v[hoy]["sugerido"] and not v[hoy]["motivo"]
    assert not v[otro_dia]["sugerido"] and "martes" in v[otro_dia]["motivo"].lower()
    assert "11/01" in v[futuro]["motivo"]
    assert "zona" in v[sin_zona]["motivo"].lower()
    assert otra_zona in ver(otras_zonas=True)
    assert otra_zona in ver(zona_id=None)


# ── Estados ──────────────────────────────────────────────────────────────

def test_no_se_agregan_pedidos_a_un_reparto_que_ya_cargo_o_salio(db):
    r = _crear(db, pedido_ids=[_pedido(db)], repartidor_id=2)
    nuevo = _pedido(db)
    _estado(db, r["id"], "EN_PREPARACION")
    for estado in ("CARGADO", "EN_RUTA"):
        _estado(db, r["id"], estado)
        with pytest.raises(HTTPException) as e:
            _agregar(db, r["id"], nuevo)
        assert e.value.status_code == 400
        db.rollback()
    db.get(Reparto, r["id"]).estado = "CERRADO"
    db.commit()
    with pytest.raises(HTTPException):
        _agregar(db, r["id"], nuevo)


def test_agregar_en_preparacion_deja_el_pedido_preparado(db):
    r = _crear(db, pedido_ids=[_pedido(db)])
    _estado(db, r["id"], "EN_PREPARACION")
    nuevo = _pedido(db)
    _agregar(db, r["id"], nuevo)
    db.expire_all()
    assert db.get(Pedido, nuevo).estado == "PREPARADO"


def test_quitar_en_preparacion_devuelve_el_pedido_a_como_estaba(db):
    sin, con = _pedido(db), _pedido(db, estado="PREPARADO", impreso=True)
    r = _crear(db, pedido_ids=[sin, con])
    _estado(db, r["id"], "EN_PREPARACION")
    for pid in (sin, con):
        router.quitar_pedido(r["id"], pid, db=db, user=_u(db))
    db.expire_all()
    assert db.get(Pedido, sin).estado == "CONFIRMADO"
    assert db.get(Pedido, con).estado == "PREPARADO"


def test_volver_a_planificado_no_abre_un_pedido_entregado_a_medias(db):
    pid = _pedido(db, estado="REPROGRAMADO", cant=5)
    db.get(Pedido, pid).items[0].cantidad_entregada = 2
    db.commit()
    r = _crear(db, pedido_ids=[pid])
    _estado(db, r["id"], "EN_PREPARACION")
    _estado(db, r["id"], "PLANIFICADO")
    db.expire_all()
    # En Confirmado se podría modificar lo que el cliente ya recibió y pagó.
    assert db.get(Pedido, pid).estado == "REPROGRAMADO"


def test_reparto_vacio_no_avanza(db):
    r = _crear(db)
    with pytest.raises(HTTPException):
        _estado(db, r["id"], "EN_PREPARACION")
    db.rollback()
    assert db.query(CajaReparto).count() == 0


def test_se_puede_descargar_para_corregir_antes_de_salir(db):
    r = _crear(db, pedido_ids=[_pedido(db)])
    for e in ("EN_PREPARACION", "CARGADO", "EN_PREPARACION"):
        assert _estado(db, r["id"], e)["reparto"]["estado"] == e


def test_salir_a_la_vez_abre_una_sola_caja(Sesion, db):
    r = _crear(db, pedido_ids=[_pedido(db)], repartidor_id=2)
    _estado(db, r["id"], "EN_PREPARACION")
    _estado(db, r["id"], "CARGADO")

    def salir(_):
        s = Sesion()
        try:
            return _estado(s, r["id"], "EN_RUTA")["reparto"]["estado"]
        finally:
            s.close()

    with ThreadPoolExecutor(4) as ex:
        assert set(ex.map(salir, range(4))) == {"EN_RUTA"}
    assert db.query(CajaReparto).count() == 1


def test_descartar_un_reparto_libera_los_pedidos(db):
    pid = _pedido(db)
    r = _crear(db, pedido_ids=[pid])
    _estado(db, r["id"], "EN_PREPARACION")
    router.descartar(r["id"], db=db, user=_u(db))
    db.expire_all()
    assert db.query(Reparto).count() == 0 and db.query(RepartoPedido).count() == 0
    assert db.get(Pedido, pid).estado == "CONFIRMADO"
    assert _ids(_crear(db, armar_por_zona=True)) == [pid]


def test_no_se_descarta_uno_que_ya_salio(db):
    r = _crear(db, pedido_ids=[_pedido(db)], repartidor_id=2)
    for e in ("EN_PREPARACION", "CARGADO", "EN_RUTA"):
        _estado(db, r["id"], e)
    with pytest.raises(HTTPException) as e:
        router.descartar(r["id"], db=db, user=_u(db))
    assert e.value.status_code == 400


def test_cambiar_la_fecha_de_uno_que_no_salio(db):
    r = _crear(db, pedido_ids=[_pedido(db)], repartidor_id=2)
    nuevo = router.cambiar_fecha(r["id"], router.FechaRequest(fecha="2027-01-05"), db=db, user=_u(db)).data
    assert nuevo["fecha"][:10] == "2027-01-05"
    for e in ("EN_PREPARACION", "CARGADO", "EN_RUTA"):
        _estado(db, r["id"], e)
    with pytest.raises(HTTPException):
        router.cambiar_fecha(r["id"], router.FechaRequest(fecha="2027-01-06"), db=db, user=_u(db))


def test_los_repartos_sin_terminar_de_otros_dias_se_encuentran(db):
    viejo, hoy = _crear(db, fecha="2026-12-22"), _crear(db)
    cerrado = _crear(db, fecha="2026-12-21")
    db.get(Reparto, cerrado["id"]).estado = "CERRADO"
    db.commit()
    data = router.listar(fecha=None, zona_id=None, repartidor_id=None, estado=None,
                         sin_terminar=True, db=db, user=_u(db)).data
    assert {r["id"] for r in data} == {viejo["id"], hoy["id"]}


def test_ruta_de_autoventa_no_se_maneja_desde_repartos(db):
    db.add(Reparto(id=50, origen="AUTOVENTA", estado="EN_PREPARACION", fecha=datetime.now(timezone.utc)))
    db.commit()
    with pytest.raises(HTTPException):
        _agregar(db, 50, _pedido(db))


def test_sin_fecha_usa_el_dia_argentino(monkeypatch):
    class Reloj(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 1, 5, 1, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(router, "datetime", Reloj)
    assert router._fecha(None).strftime("%Y-%m-%d") == LUNES


# ── Mercadería ───────────────────────────────────────────────────────────

def test_la_mercaderia_cargada_en_otro_camion_no_cuenta(db):
    uno = _crear(db, pedido_ids=[_pedido(db, cant=8)])
    _estado(db, uno["id"], "EN_PREPARACION")
    _estado(db, uno["id"], "CARGADO")
    dos = _crear(db, pedido_ids=[_pedido(db, cant=5)])
    fila = consolidado_service.calcular(db, dos["id"])[0]
    assert fila["stock_actual"] == 10 and fila["en_otros_repartos"] == 8
    assert fila["faltante"] == 3
    assert "faltan 3" in _estado(db, dos["id"], "EN_PREPARACION")["warnings"][0]
    # El primero sigue teniendo lo suyo.
    assert consolidado_service.calcular(db, uno["id"])[0]["faltante"] == 0


def test_avisa_faltante_tambien_al_cargar(db):
    r = _crear(db, pedido_ids=[_pedido(db, cant=12)])
    _estado(db, r["id"], "EN_PREPARACION")
    assert _estado(db, r["id"], "CARGADO")["warnings"]


def test_faltante_por_lote_coincide_con_el_total(db):
    db.add(Lote(producto_id=1, codigo_lote="L1", cantidad_inicial=10, cantidad_actual=10, activo=True))
    db.commit()
    r = _crear(db, pedido_ids=[_pedido(db, cant=15)])
    filas = consolidado_service.calcular(db, r["id"], "producto_lote")
    assert sum(f["faltante"] for f in filas) == 5


def test_pdf_de_carga_sale_actualizado(db):
    pypdf = pytest.importorskip("pypdf")

    def texto():
        comp, pdf = comprobante_service.generar_consolidado(db, db.get(Reparto, r["id"]))
        return comp.numero, pypdf.PdfReader(BytesIO(pdf or comprobante_service.pdf_de(db, comp))).pages[0].extract_text()

    r = _crear(db, pedido_ids=[_pedido(db, cant=3)])
    n1, t1 = texto()
    _agregar(db, r["id"], _pedido(db, cant=4))
    n2, t2 = texto()
    assert n1 == n2
    assert "0 b + 3 u" in t1 and "0 b + 7 u" in t2
