"""Despacho: tomar pedidos, llevarlos, entregarlos y rendir, con cualquier rol de la calle."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.caja_reparto import CajaReparto
from app.models.cliente import Cliente
from app.models.lista_precio import ListaPrecio
from app.models.pedido import Pedido, PedidoItem
from app.models.producto import Producto
from app.models.reparto import Reparto, RepartoPedido
from app.models.usuario import Sucursal, Usuario
from app.models.zona import Zona
from app.routers import caja_reparto as r_caja
from app.routers import despacho as router
from app.routers import entregas as r_entregas
from app.services import caja_service, comprobante_service, pedido_service


@pytest.fixture
def Sesion(tmp_path, monkeypatch):
    monkeypatch.setattr(comprobante_service, "DOCS_DIR", str(tmp_path / "docs"))
    engine = create_engine(
        f"sqlite:///{tmp_path / 'd.db'}", connect_args={"check_same_thread": False, "timeout": 20}
    )
    Base.metadata.create_all(engine)
    fabrica = sessionmaker(bind=engine, autoflush=False)
    s = fabrica()
    s.add_all([
        Sucursal(id=1, nombre="Central"),
        Usuario(id=1, username="a", nombre="Admin", password_hash="x", rol="admin", activo=True),
        Usuario(id=2, username="p", nombre="Pre", password_hash="x", rol="preventista", activo=True),
        Usuario(id=3, username="r", nombre="Rep", password_hash="x", rol="repartidor", activo=True),
        ListaPrecio(id=1, nombre="General", es_default=True),
        Zona(id=1, nombre="Norte"), Zona(id=2, nombre="Sur"),
        Cliente(id=1, nombre="Uno", activo=True, zona_id=1),
        Cliente(id=2, nombre="Dos", activo=True, zona_id=2),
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


def _pedido(db, cliente=1, estado="PREPARADO", cant=2, preventista=1):
    p = Pedido(numero=f"P-{db.query(Pedido).count() + 1}", cliente_id=cliente, sucursal_id=1,
               preventista_id=preventista, estado=estado, fecha_pedido=datetime.now(timezone.utc),
               condicion_pago="CONTRA_ENTREGA", origen="PREVENTA")
    p.items.append(PedidoItem(producto_id=1, cantidad=cant, unidad_pedido="unidad",
                              precio_unitario=100, subtotal=cant * 100))
    db.add(p)
    db.flush()
    pedido_service.recalcular_totales(db, p)
    db.commit()
    return p.id


def _u(db, i=2):
    return db.get(Usuario, i)


def _ids(*ids):
    return router.IdsRequest(pedido_ids=list(ids))


def _estado(db, pid):
    db.expire_all()
    return db.get(Pedido, pid).estado


def _parada(db, pid):
    return db.query(RepartoPedido).filter_by(pedido_id=pid, estado_entrega="PENDIENTE").one()


def _entregar(db, pid, usuario=2, estado="ENTREGADO", monto=200):
    return r_entregas.entregar(r_entregas.EntregaRequest(
        reparto_pedido_id=_parada(db, pid).id, estado_entrega=estado,
        cobros=[{"medio_pago": "efectivo", "monto": monto}] if monto else [],
    ), db=db, user=_u(db, usuario)).data


def test_dia_completo_de_un_preventista_con_pedido_ajeno(db):
    pid = _pedido(db, estado="BORRADOR", preventista=1)
    assert router.confirmar(router.ConfirmarRequest(pedido_ids=[pid]), db=db, user=_u(db)).data["hechos"] == 1
    assert router.armar(_ids(pid), db=db, user=_u(db)).data["hechos"] == 1
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert _estado(db, pid) == "EN_RUTA"

    tablero = router.tablero(db=db, user=_u(db)).data
    assert tablero["pedidos"][0]["reparto"]["mio"] is True
    assert tablero["mis_repartos"][0]["faltan"] == 1

    _entregar(db, pid)
    assert _estado(db, pid) == "ENTREGADO"
    tablero = router.tablero(db=db, user=_u(db)).data
    assert tablero["pedidos"] == []  # ya se ve en Ventas
    assert tablero["mis_repartos"][0]["caja"]["total"] == 200

    caja_service.abrir_caja(db, 0, 1)
    resumen = r_caja.cerrar(tablero["mis_repartos"][0]["id"], db=db, user=_u(db)).data
    assert resumen["total"] == 200
    assert router.tablero(db=db, user=_u(db)).data["mis_repartos"] == []


def test_segunda_tanda_va_al_mismo_reparto_y_a_la_misma_caja(db):
    a, b = _pedido(db), _pedido(db, cliente=2)
    router.llevar(_ids(a), db=db, user=_u(db))
    assert db.query(Reparto).one().zona_id == 1
    router.llevar(_ids(b), db=db, user=_u(db))
    assert len(db.query(Reparto).one().pedidos) == 2
    assert db.query(Reparto).one().zona_id is None  # mezcla zonas
    assert db.query(CajaReparto).count() == 1


def test_no_usa_la_ruta_de_autoventa(db):
    db.add(Reparto(id=50, repartidor_id=2, origen="AUTOVENTA", estado="EN_RUTA", sucursal_id=1))
    db.commit()
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert _parada(db, pid).reparto_id != 50
    assert [r["id"] for r in router.tablero(db=db, user=_u(db)).data["mis_repartos"]] != [50]


def test_lo_que_ya_lleva_otro_se_informa_y_el_resto_se_toma(db):
    a, b = _pedido(db), _pedido(db)
    router.llevar(_ids(a), db=db, user=_u(db, 3))
    r = router.llevar(_ids(a, b), db=db, user=_u(db)).data
    assert r["hechos"] == 1 and r["omitidos"][0]["motivo"] == "Lo lleva Rep"
    with pytest.raises(HTTPException, match="Lo lleva Rep"):
        router.llevar(_ids(a), db=db, user=_u(db))


def test_dos_personas_a_la_vez_no_se_llevan_lo_mismo(Sesion):
    s = Sesion()
    pids = [_pedido(s) for _ in range(3)]
    s.close()

    def tomar(usuario):
        ses = Sesion()
        try:
            return router.llevar(_ids(*pids), db=ses, user=_u(ses, usuario)).data["hechos"]
        except HTTPException:
            return 0
        finally:
            ses.close()

    with ThreadPoolExecutor(2) as ex:
        assert sorted(ex.map(tomar, (2, 3))) == [0, 3]
    s = Sesion()
    assert s.query(RepartoPedido).count() == 3
    s.close()


def test_solo_se_lleva_lo_armado(db):
    pid = _pedido(db, estado="CONFIRMADO")
    with pytest.raises(HTTPException, match="Ya no está por entregar"):
        router.llevar(_ids(pid), db=db, user=_u(db))
    assert db.query(Reparto).count() == 0


def test_no_se_pudo_y_se_vuelve_a_llevar(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    _entregar(db, pid, estado="REPROGRAMADO", monto=0)
    assert _estado(db, pid) == "REPROGRAMADO"
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert db.query(RepartoPedido).count() == 1
    _entregar(db, pid)
    assert _estado(db, pid) == "ENTREGADO"


def test_resto_de_una_entrega_parcial_no_pisa_lo_cobrado(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    item = db.get(Pedido, pid).items[0].id
    r_entregas.entregar(r_entregas.EntregaRequest(
        reparto_pedido_id=_parada(db, pid).id, estado_entrega="PARCIAL",
        items_entregados=[{"item_id": item, "cantidad": 1}],
        cobros=[{"medio_pago": "efectivo", "monto": 100}],
    ), db=db, user=_u(db))
    tarjeta = router.tablero(db=db, user=_u(db)).data["pedidos"][0]
    assert tarjeta["por_entregar"] == tarjeta["a_cobrar"] == 100
    router.llevar(_ids(pid), db=db, user=_u(db))
    assert sorted(rp.cobrado for rp in db.query(RepartoPedido)) == [0, 100]


def test_soltar_devuelve_el_pedido_y_no_deja_un_reparto_vacio(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db))
    with pytest.raises(HTTPException, match="otra persona"):
        router.soltar(_ids(pid), db=db, user=_u(db, 3))
    router.soltar(_ids(pid), db=db, user=_u(db))
    assert _estado(db, pid) == "PREPARADO"
    assert db.query(Reparto).count() == 0 and db.query(CajaReparto).count() == 0
    router.llevar(_ids(pid), db=db, user=_u(db))
    router.soltar(_ids(pid), db=db, user=_u(db, 1))  # el admin libera lo de cualquiera
    assert _estado(db, pid) == "PREPARADO"


def test_soltar_libera_pedido_de_hoja_de_ruta_planificada(db):
    pid = _pedido(db)
    router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid], repartidor_id=3), db=db, user=_u(db, 1))
    with pytest.raises(HTTPException, match="otra persona"):
        router.soltar(_ids(pid), db=db, user=_u(db, 2))
    router.soltar(_ids(pid), db=db, user=_u(db, 3))
    assert _estado(db, pid) == "PREPARADO"
    assert db.query(Reparto).count() == 0 and db.query(RepartoPedido).count() == 0


def test_soltar_en_preparacion_respeta_remito_y_bloquea_cargado(db):
    from app.services import reparto_service

    pid = _pedido(db)
    r = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid], repartidor_id=3), db=db, user=_u(db, 1)).data
    reparto_service.cambiar_estado(db, db.get(Reparto, r["reparto_id"]), "EN_PREPARACION")
    router.soltar(_ids(pid), db=db, user=_u(db, 1))
    assert _estado(db, pid) == "CONFIRMADO"
    assert db.query(Reparto).count() == 0

    pid2 = _pedido(db)
    db.get(Pedido, pid2).remito_impreso = True
    db.commit()
    r2 = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid2], repartidor_id=3), db=db, user=_u(db, 1)).data
    reparto_service.cambiar_estado(db, db.get(Reparto, r2["reparto_id"]), "EN_PREPARACION")
    router.soltar(_ids(pid2), db=db, user=_u(db, 3))
    assert _estado(db, pid2) == "PREPARADO"

    pid3 = _pedido(db)
    r3 = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid3], repartidor_id=3), db=db, user=_u(db, 1)).data
    reparto = db.get(Reparto, r3["reparto_id"])
    reparto_service.cambiar_estado(db, reparto, "EN_PREPARACION")
    reparto_service.cambiar_estado(db, db.get(Reparto, r3["reparto_id"]), "CARGADO")
    with pytest.raises(HTTPException, match="cargado"):
        router.soltar(_ids(pid3), db=db, user=_u(db, 1))
    assert _estado(db, pid3) == "PREPARADO"
    assert db.query(Reparto).count() == 1


def test_salir_reparto_planificado_desde_despacho_abre_la_calle_y_la_caja(db):
    a, b = _pedido(db), _pedido(db, cliente=2)
    r = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[a, b], repartidor_id=3), db=db, user=_u(db, 1)).data
    with pytest.raises(HTTPException, match="no es tuyo"):
        router.salir_reparto(r["reparto_id"], db=db, user=_u(db, 2))
    router.salir_reparto(r["reparto_id"], db=db, user=_u(db, 3))
    reparto = db.get(Reparto, r["reparto_id"])
    assert reparto.estado == "EN_RUTA"
    assert _estado(db, a) == "EN_RUTA" and _estado(db, b) == "EN_RUTA"
    caja = db.query(CajaReparto).filter_by(reparto_id=reparto.id).one()
    assert caja.estado == "ABIERTA"
    with pytest.raises(HTTPException, match="ya salió"):
        router.salir_reparto(r["reparto_id"], db=db, user=_u(db, 3))


def test_salir_reparto_sin_asignar_lo_toma_el_admin(db):
    pid = _pedido(db)
    r = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid]), db=db, user=_u(db, 1)).data
    router.salir_reparto(r["reparto_id"], db=db, user=_u(db, 1))
    reparto = db.get(Reparto, r["reparto_id"])
    assert reparto.estado == "EN_RUTA" and reparto.repartidor_id == 1
    tablero = router.tablero(db=db, user=_u(db, 1)).data
    assert tablero["pedidos"][0]["reparto"]["mio"] is True


def test_recorrido_mejor_ruta_ordena_mis_paradas_sin_pasar_por_repartos(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    r = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=pedidos, repartidor_id=3), db=db, user=_u(db, 1)).data
    reparto = db.get(Reparto, r["reparto_id"])
    for i, rp in enumerate(sorted(reparto.pedidos, key=lambda x: x.pedido.cliente.nombre), start=1):
        rp.orden = i
    db.commit()

    with pytest.raises(HTTPException, match="no está a tu nombre"):
        router.recorrido_preview(_ids(*pedidos), db=db, user=_u(db, 2))
    with pytest.raises(HTTPException, match="No hay paradas tuyas"):
        router.recorrido_preview(_ids(_pedido(db, cliente=ids["A"])), db=db, user=_u(db, 3))

    preview = router.recorrido_preview(_ids(*pedidos), db=db, user=_u(db, 3)).data
    assert len(preview["repartos"]) == 1 and preview["repartos"][0]["metodo"] == "CERCANIA"
    assert preview["pedidos_count"] == 4 and preview["paradas_count"] == 4
    assert [p["cliente_nombre"] for p in preview["repartos"][0]["paradas"]] in (["A", "C", "D", "B"], ["B", "D", "C", "A"])

    aplicado = router.recorrido_aplicar(_ids(*pedidos), db=db, user=_u(db, 3)).data
    assert aplicado["cambiado"] is True
    db.expire_all()
    reparto = db.get(Reparto, r["reparto_id"])
    assert _nombres_paradas(reparto) in (["A", "C", "D", "B"], ["B", "D", "C", "A"])
    assert _estado(db, pedidos[0]) == "PREPARADO"


def test_recorrido_acepta_punto_de_partida_elegido(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    r = router.hoja_ruta(router.HojaRutaRequest(pedido_ids=pedidos, repartidor_id=3), db=db, user=_u(db, 1)).data
    data = router.RecorridoRequest(pedido_ids=pedidos, inicio_lat=-24.03, inicio_lng=-65.0)
    preview = router.recorrido_preview(data, db=db, user=_u(db, 3)).data
    bloque = preview["repartos"][0]
    assert bloque["con_deposito"] is True and bloque["distancia_km"] > 0
    assert bloque["paradas"][0]["cliente_nombre"] == "B"
    router.recorrido_aplicar(data, db=db, user=_u(db, 3))
    db.expire_all()
    assert _nombres_paradas(db.get(Reparto, r["reparto_id"]))[0] == "B"
    with pytest.raises(HTTPException, match="latitud y longitud"):
        router.recorrido_preview(router.RecorridoRequest(pedido_ids=pedidos, inicio_lat=-24.0), db=db, user=_u(db, 3))
    with pytest.raises(HTTPException, match="inválidas"):
        router.recorrido_preview(router.RecorridoRequest(pedido_ids=pedidos, inicio_lat=100, inicio_lng=-65), db=db, user=_u(db, 3))


def test_recorrido_preview_informa_si_el_deposito_esta_configurado(db):
    from app.services import config_service

    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    router.hoja_ruta(router.HojaRutaRequest(pedido_ids=pedidos, repartidor_id=3), db=db, user=_u(db, 1))
    preview = router.recorrido_preview(_ids(*pedidos), db=db, user=_u(db, 3)).data
    assert preview["deposito_configurado"] is False
    config_service.set_config(db, "deposito_lat", "-24.0", "")
    config_service.set_config(db, "deposito_lng", "-65.0", "")
    preview = router.recorrido_preview(_ids(*pedidos), db=db, user=_u(db, 3)).data
    assert preview["deposito_configurado"] is True


def test_recorrido_respeta_las_paradas_ya_visitadas(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    router.llevar(_ids(*pedidos), db=db, user=_u(db, 3))
    reparto = db.query(Reparto).one()
    paradas = sorted(reparto.pedidos, key=lambda x: x.orden)
    paradas[0].estado_entrega = "ENTREGADO"
    db.commit()
    visitada = paradas[0]
    pendientes = paradas[1:]
    for i, rp in enumerate(reversed(pendientes), start=2):
        rp.orden = i
    db.commit()
    pendientes_ids = [rp.pedido_id for rp in pendientes]
    router.recorrido_aplicar(_ids(*pendientes_ids), db=db, user=_u(db, 3))
    db.expire_all()
    reparto = db.get(Reparto, reparto.id)
    ordenadas = sorted(reparto.pedidos, key=lambda x: x.orden)
    assert ordenadas[0].id == visitada.id and ordenadas[0].estado_entrega == "ENTREGADO"
    assert [rp.estado_entrega for rp in ordenadas] == ["ENTREGADO", "PENDIENTE", "PENDIENTE", "PENDIENTE"]


def test_tablero_incluye_zonas_activas_aunque_no_tengan_pedidos(db):
    db.add_all([Zona(nombre="Centro", activo=True), Zona(nombre="Vieja", activo=False)])
    db.commit()
    data = router.tablero(db=db, user=_u(db)).data
    nombres = [z["nombre"] for z in data["zonas"]]
    assert "Centro" in nombres and "Vieja" not in nombres


def test_tablero_marca_hoja_de_ruta_sin_salir_como_mia(db):
    pid = _pedido(db)
    router.hoja_ruta(router.HojaRutaRequest(pedido_ids=[pid], repartidor_id=3), db=db, user=_u(db, 1))
    data = router.tablero(db=db, user=_u(db, 3)).data
    assert data["pedidos"][0]["reparto"]["mio"] is True
    assert data["pedidos"][0]["reparto"]["estado"] == "PLANIFICADO"
    assert data["mis_repartos"] == []


def test_preventista_no_entrega_ni_rinde_lo_de_otro(db):
    pid = _pedido(db)
    router.llevar(_ids(pid), db=db, user=_u(db, 3))
    with pytest.raises(HTTPException) as e:
        _entregar(db, pid, usuario=2)
    assert e.value.status_code == 403
    with pytest.raises(HTTPException) as e:
        r_caja.cerrar(db.query(Reparto).one().id, db=db, user=_u(db))
    assert e.value.status_code == 403


def test_mercaderia_suma_por_producto_y_marca_lo_que_falta(db):
    a, b = _pedido(db, cant=8), _pedido(db, cant=5)
    fila = router.mercaderia(_ids(a, b), db=db, user=_u(db)).data[0]
    assert fila["cantidad_unidades"] == 13 and fila["faltante"] == 3


def test_imprimir_no_mueve_el_pedido(db):
    pid = _pedido(db, estado="CONFIRMADO")
    r = router.remitos(_ids(pid), db=db, user=_u(db))
    assert r.body.startswith(b"%PDF")
    assert _estado(db, pid) == "CONFIRMADO" and db.get(Pedido, pid).remito_impreso


def _clientes_en_linea(db):
    """Cuatro clientes en línea recta, cargados en orden A, B, C, D."""
    coords = {"A": -24.00, "B": -24.03, "C": -24.01, "D": -24.02}
    ids = {}
    for nombre, lat in coords.items():
        c = Cliente(nombre=nombre, activo=True, zona_id=1, lat=lat, lng=-65.0)
        db.add(c)
        db.flush()
        ids[nombre] = c.id
    db.commit()
    return ids


def _pedidos_en_linea(db, ids):
    return [_pedido(db, cliente=ids[n], estado="PREPARADO") for n in "ABCD"]


def _nombres_paradas(reparto):
    return [rp.pedido.cliente.nombre for rp in sorted(reparto.pedidos, key=lambda x: x.orden)]


def test_preview_hoja_ruta_ordena_por_cercania_sin_mover_pedidos(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    admin = _u(db, 1)

    data = router.hoja_ruta_preview(router.IdsRequest(pedido_ids=pedidos), db=db, user=admin).data
    assert data["metodo"] == "CERCANIA"
    assert data["paradas_count"] == 4 and data["pedidos_count"] == 4
    assert [p["cliente_nombre"] for p in data["paradas"]] in (["A", "C", "D", "B"], ["B", "D", "C", "A"])
    assert all(p["con_ubicacion"] for p in data["paradas"])
    assert 3.0 < data["distancia_km"] < 3.7
    assert [r["nombre"] for r in data["repartidores"]] == ["Rep"]
    # La vista previa no toca los pedidos.
    assert all(db.get(Pedido, pid).estado == "PREPARADO" for pid in pedidos)
    assert db.query(Reparto).count() == 0


def test_preview_no_ofrece_asignar_repartidor_a_quien_no_gestiona(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    data = router.hoja_ruta_preview(router.IdsRequest(pedido_ids=pedidos), db=db, user=_u(db, 2)).data
    assert data["repartidores"] == []


def test_armar_hoja_ruta_crea_planificada_ordenada_y_sin_sacar_a_la_calle(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    r = router.hoja_ruta(
        router.HojaRutaRequest(pedido_ids=pedidos, repartidor_id=3), db=db, user=_u(db, 1),
    ).data
    reparto = db.get(Reparto, r["reparto_id"])
    assert r["hechos"] == 4 and r["paradas"] == 4 and r["omitidos"] == []
    assert reparto.estado == "PLANIFICADO"
    assert reparto.repartidor_id == 3 and reparto.zona_id == 1
    assert _nombres_paradas(reparto) in (["A", "C", "D", "B"], ["B", "D", "C", "A"])
    # Sigue todo por entregar: la hoja queda para preparar y salir desde Repartos.
    assert all(db.get(Pedido, pid).estado == "PREPARADO" for pid in pedidos)


def test_hoja_ruta_omite_pedidos_que_no_estan_por_entregar(db):
    ids = _clientes_en_linea(db)
    listo = _pedido(db, cliente=ids["A"], estado="PREPARADO")
    sin_armar = _pedido(db, cliente=ids["B"], estado="CONFIRMADO")
    r = router.hoja_ruta(
        router.HojaRutaRequest(pedido_ids=[listo, sin_armar]), db=db, user=_u(db, 1),
    ).data
    assert r["hechos"] == 1 and len(r["omitidos"]) == 1
    assert r["omitidos"][0]["numero"] == db.get(Pedido, sin_armar).numero
    assert db.get(Reparto, r["reparto_id"]).pedidos[0].pedido_id == listo
    assert db.get(Pedido, sin_armar).estado == "CONFIRMADO"


def test_llevar_estrena_hoja_ordenada_por_cercania(db):
    ids = _clientes_en_linea(db)
    pedidos = _pedidos_en_linea(db, ids)
    r = router.llevar(router.IdsRequest(pedido_ids=pedidos), db=db, user=_u(db, 2)).data
    reparto = db.get(Reparto, r["reparto_id"])
    assert reparto.estado == "EN_RUTA"
    assert _nombres_paradas(reparto) in (["A", "C", "D", "B"], ["B", "D", "C", "A"])
    assert all(db.get(Pedido, pid).estado == "EN_RUTA" for pid in pedidos)


def test_remito_por_bluetooth_marca_impreso_sin_mover_estado(db):
    pid = _pedido(db, estado="PREPARADO")
    assert db.get(Pedido, pid).remito_impreso is False
    r = router.remitos_impresos(_ids(pid), db=db, user=_u(db))
    db.expire_all()
    assert r.data["actualizados"] == 1
    assert _estado(db, pid) == "PREPARADO"
    assert db.get(Pedido, pid).remito_impreso is True


def test_armar_informa_lo_que_ya_cambio_de_solapa(db):
    a, b = _pedido(db, estado="CONFIRMADO"), _pedido(db, estado="EN_RUTA")
    r = router.armar(_ids(a, b), db=db, user=_u(db)).data
    assert r["hechos"] == 1 and len(r["omitidos"]) == 1
    router.desarmar(_ids(a), db=db, user=_u(db))
    assert _estado(db, a) == "CONFIRMADO"


def test_borrador_reciente_figura_cargandose_y_vacio_no_aparece(db):
    pid = _pedido(db, estado="BORRADOR")
    db.add(Pedido(numero="P-VACIO", cliente_id=1, sucursal_id=1, preventista_id=1, estado="BORRADOR"))
    db.commit()
    ver = lambda: router.tablero(db=db, user=_u(db)).data["pedidos"]
    assert [p["cargandose"] for p in ver()] == [True]
    db.query(Pedido).filter(Pedido.id == pid).update(
        {"updated_at": datetime.now(timezone.utc) - timedelta(minutes=30)})
    db.commit()
    db.expire_all()
    assert ver()[0]["cargandose"] is False


def test_descartar(db):
    pid = _pedido(db, estado="CONFIRMADO")
    router.descartar(pid, router.DescartarRequest(), db=db, user=_u(db))
    assert _estado(db, pid) == "ANULADO"
    assert [p["id"] for p in router.caidos(db=db, user=_u(db)).data] == [pid]
    tomado = _pedido(db)
    router.llevar(_ids(tomado), db=db, user=_u(db))
    with pytest.raises(HTTPException):
        router.descartar(tomado, router.DescartarRequest(), db=db, user=_u(db))
