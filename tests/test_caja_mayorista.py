"""Caja central en un mayorista: cajas de ruta (preventistas/repartidores).

- La caja central lista las cajas de ruta abiertas para poder rendirlas.
- No se puede cerrar la caja central mientras haya cajas de ruta sin rendir.
- Al rendir desde la caja central se registran los ingresos por medio y queda
  auditado.
"""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.security import hash_password
from app.database import Base
from app.models.auditoria import Auditoria
from app.models.caja_reparto import CajaReparto
from app.models.movimiento_caja import MovimientoCaja
from app.models.reparto import Reparto
from app.models.usuario import Sucursal, Usuario
from app.routers import caja_reparto as router_caja_reparto
from app.services import autoventa_service, caja_reparto_service, caja_service


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.commit()
        yield session
    finally:
        session.close()


def _usuario(db, rol, nombre):
    u = Usuario(
        username=f"{rol}_{nombre.lower()}",
        password_hash=hash_password("secret1"),
        nombre=nombre,
        rol=rol,
        activo=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _ruta_con_cobro(db, preventista, monto_efectivo=1500.0, monto_transf=0.0, inicial=500.0):
    ruta = autoventa_service.iniciar_ruta(db, preventista.id, monto_inicial=inicial)
    reparto = db.query(Reparto).filter(Reparto.id == ruta["reparto_id"]).first()
    if monto_efectivo > 0:
        caja_reparto_service.registrar_cobro(db, reparto, "efectivo", monto_efectivo)
    if monto_transf > 0:
        caja_reparto_service.registrar_cobro(db, reparto, "transferencia", monto_transf)
    return reparto


class TestCajasEnLaCalle:
    def test_lista_rutas_abiertas_con_fondo_y_cobros(self, db):
        prev = _usuario(db, "preventista", "Juan")
        reparto = _ruta_con_cobro(db, prev, monto_efectivo=1500.0)

        abiertas = caja_reparto_service.listar_abiertas(db)

        assert len(abiertas) == 1
        caja = abiertas[0]
        assert caja["reparto_id"] == reparto.id
        assert caja["origen"] == "AUTOVENTA"
        assert caja["repartidor_nombre"] == "Juan"
        assert caja["monto_inicial"] == 500.0
        assert caja["totales_por_medio"] == {"efectivo": 1500.0}
        assert caja["total"] == 1500.0
        assert caja["fecha"]
        assert caja["abierta_desde"]

    def test_cierra_ruta_y_desaparece_de_abiertas(self, db):
        prev = _usuario(db, "preventista", "Juan")
        admin = _usuario(db, "admin", "Admin")
        reparto = _ruta_con_cobro(db, prev)

        caja_service.abrir_caja(db, 0.0, admin.id)
        caja_reparto_service.cerrar(db, reparto, admin.id)

        assert caja_reparto_service.listar_abiertas(db) == []

    def test_no_muestra_cajas_de_otra_sucursal(self, db):
        db.add(Sucursal(id=2, nombre="Sucursal 2"))
        db.commit()
        prev = _usuario(db, "preventista", "Juan")
        reparto = _ruta_con_cobro(db, prev)
        reparto.sucursal_id = 2
        db.commit()

        assert caja_reparto_service.listar_abiertas(db, sucursal_id=1) == []
        assert len(caja_reparto_service.listar_abiertas(db, sucursal_id=2)) == 1


class TestNoCerrarCajaCentralConRutasAbiertas:
    def test_cerrar_todo_se_bloquea_y_nombra_al_responsable(self, db):
        admin = _usuario(db, "admin", "Admin")
        prev = _usuario(db, "preventista", "Juan")
        caja_service.abrir_caja(db, 1000.0, admin.id)
        _ruta_con_cobro(db, prev)

        with pytest.raises(ValueError) as exc:
            caja_service.cerrar_todo(db, admin.id)

        assert "de ruta sin rendir" in str(exc.value)
        assert "Juan" in str(exc.value)
        assert caja_service.caja_abierta(db)

    def test_cerrar_metodo_tambien_se_bloquea(self, db):
        admin = _usuario(db, "admin", "Admin")
        prev = _usuario(db, "preventista", "Juan")
        caja_service.abrir_caja(db, 1000.0, admin.id)
        _ruta_con_cobro(db, prev)

        with pytest.raises(ValueError, match="Cajas en la calle"):
            caja_service.cerrar_metodo(db, "efectivo", 2500.0, admin.id)

    def test_despues_de_rendir_la_caja_central_cierra_normal(self, db):
        admin = _usuario(db, "admin", "Admin")
        prev = _usuario(db, "preventista", "Juan")
        caja_service.abrir_caja(db, 1000.0, admin.id)
        reparto = _ruta_con_cobro(db, prev, monto_efectivo=1500.0)

        resumen = caja_reparto_service.cerrar(db, reparto, admin.id)
        assert resumen["total"] == 1500.0

        caja_service.cerrar_metodo(db, "efectivo", 2500.0, admin.id)
        cierre, desglose = caja_service.cerrar_todo(db, admin.id, "Fin del día")
        assert cierre.tipo == "cierre"
        assert desglose["saldo_efectivo"] == 2500.0
        assert not caja_service.caja_abierta(db)


class TestRendicionDesdeCajaCentral:
    def test_endpoint_abiertas_devuelve_las_rutas(self, db):
        admin = _usuario(db, "admin", "Admin")
        prev = _usuario(db, "preventista", "Juan")
        reparto = _ruta_con_cobro(db, prev, monto_efectivo=800.0, monto_transf=200.0)

        resp = router_caja_reparto.abiertas(db=db, user=admin)

        assert len(resp.data) == 1
        assert resp.data[0]["reparto_id"] == reparto.id
        assert resp.data[0]["totales_por_medio"] == {"efectivo": 800.0, "transferencia": 200.0}
        assert resp.data[0]["total"] == 1000.0

    def test_encargado_o_cajero_rinde_y_queda_auditado(self, db):
        admin = _usuario(db, "admin", "Admin")
        encargado = _usuario(db, "encargado", "Marta")
        prev = _usuario(db, "preventista", "Juan")
        caja_service.abrir_caja(db, 0.0, admin.id)
        reparto = _ruta_con_cobro(db, prev, monto_efectivo=1500.0)

        resp = router_caja_reparto.cerrar(reparto.id, db=db, user=encargado)

        assert resp.data["estado"] == "CERRADA"
        assert resp.data["total"] == 1500.0
        mov = db.query(MovimientoCaja).filter(
            MovimientoCaja.referencia_tipo == "rendicion_reparto",
            MovimientoCaja.referencia_id == reparto.id,
        ).one()
        assert mov.medio_pago == "efectivo"
        assert mov.monto == 1500.0
        aud = db.query(Auditoria).filter(Auditoria.tipo == "rendicion_caja_reparto").one()
        assert aud.usuario_id == encargado.id
        assert '"reparto_id": %d' % reparto.id in aud.detalle
        assert caja_reparto_service.listar_abiertas(db) == []
