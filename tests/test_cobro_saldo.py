"""Cobro de saldos pendientes (cuenta corriente) en la ruta de Autoventa.

- El preventista cobra en la calle y el dinero entra a la CajaReparto de su ruta.
- La deuda del cliente baja y queda detalle + auditoría.
- Es idempotente por clave.
- Al cerrar la ruta, el cobro se rinde contra la caja central.
- Clientes → Abonar puede registrar el ingreso en la caja central.
"""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.security import hash_password
from app.database import Base
from app.models.auditoria import Auditoria
from app.models.cliente import Cliente
from app.models.cobro_saldo import CobroSaldo
from app.models.movimiento_caja import MovimientoCaja
from app.models.usuario import Sucursal, Usuario
from app.routers import autoventa as router_autoventa
from app.routers import clientes as router_clientes
from app.routers.autoventa import CobroSaldoRequest
from app.routers.clientes import AbonoCreate
from app.services import autoventa_service, caja_service, caja_reparto_service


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


def _usuario(db, rol="preventista", nombre="Juan", username=None):
    u = Usuario(
        username=username or f"{rol}_{nombre.lower()}",
        password_hash=hash_password("secret1"),
        nombre=nombre,
        rol=rol,
        activo=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def _cliente(db, saldo=1000.0, nombre="Kiosco Norte"):
    c = Cliente(
        nombre=nombre,
        saldo_cta_corriente=saldo,
        limite_credito=5000.0,
        activo=True,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _ruta(db, preventista, inicial=0.0):
    ruta = autoventa_service.iniciar_ruta(db, preventista.id, monto_inicial=inicial)
    return ruta


class TestCobrarSaldoEnRuta:
    def test_cobro_parcial_baja_saldo_y_suma_a_caja_de_ruta(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=1000.0)
        ruta = _ruta(db, prev)

        res = autoventa_service.cobrar_saldo(
            db,
            cliente_id=cli.id,
            monto=400.0,
            medio_pago="efectivo",
            preventista_id=prev.id,
            reparto_id=ruta["reparto_id"],
            idempotency_key="cobro-1",
        )

        assert res["cobro"]["monto"] == 400.0
        assert res["cobro"]["saldo_anterior"] == 1000.0
        assert res["cobro"]["saldo_nuevo"] == 600.0
        assert res["cobro"]["medio_pago"] == "efectivo"
        assert res["cliente"]["saldo_cta_corriente"] == 600.0
        assert res["caja"]["totales_por_medio"] == {"efectivo": 400.0}
        assert res["caja"]["total"] == 400.0
        assert res["idempotente"] is False

        db.refresh(cli)
        assert cli.saldo_cta_corriente == 600.0
        cobro = db.query(CobroSaldo).one()
        assert cobro.monto == 400.0
        assert cobro.reparto_id == ruta["reparto_id"]
        assert cobro.saldo_anterior == 1000.0
        assert cobro.saldo_nuevo == 600.0

        aud = db.query(Auditoria).filter(Auditoria.tipo == "cobro_saldo_ruta").one()
        assert aud.usuario_id == prev.id
        assert '"monto": 400.0' in aud.detalle

    def test_cobro_total_deja_saldo_en_cero(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=750.0)
        ruta = _ruta(db, prev)

        res = autoventa_service.cobrar_saldo(
            db,
            cliente_id=cli.id,
            monto=750.0,
            medio_pago="transferencia",
            preventista_id=prev.id,
            reparto_id=ruta["reparto_id"],
        )

        assert res["cobro"]["saldo_nuevo"] == 0.0
        db.refresh(cli)
        assert cli.saldo_cta_corriente == 0.0
        assert res["caja"]["totales_por_medio"] == {"transferencia": 750.0}

    def test_usa_la_ruta_activa_si_no_se_manda_reparto(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=500.0)
        ruta = _ruta(db, prev)

        res = autoventa_service.cobrar_saldo(
            db,
            cliente_id=cli.id,
            monto=100.0,
            preventista_id=prev.id,
        )

        assert res["caja"]["reparto_id"] == ruta["reparto_id"]

    def test_idempotente_no_cobra_dos_veces(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=1000.0)
        ruta = _ruta(db, prev)
        kwargs = dict(
            cliente_id=cli.id,
            monto=300.0,
            medio_pago="efectivo",
            preventista_id=prev.id,
            reparto_id=ruta["reparto_id"],
            idempotency_key="misma-clave",
        )

        primero = autoventa_service.cobrar_saldo(db, **kwargs)
        segundo = autoventa_service.cobrar_saldo(db, **kwargs)

        assert primero["idempotente"] is False
        assert segundo["idempotente"] is True
        assert segundo["cobro"]["id"] == primero["cobro"]["id"]
        db.refresh(cli)
        assert cli.saldo_cta_corriente == 700.0
        assert db.query(CobroSaldo).count() == 1
        resumen = caja_reparto_service.resumen(
            db, db.query(autoventa_service.Reparto).filter_by(id=ruta["reparto_id"]).one()
        )
        assert resumen["total"] == 300.0

    @pytest.mark.parametrize("monto", [0, -10, 1000.01])
    def test_rechaza_monto_invalido_o_mayor_al_saldo(self, db, monto):
        prev = _usuario(db)
        cli = _cliente(db, saldo=500.0)
        ruta = _ruta(db, prev)

        with pytest.raises(ValueError):
            autoventa_service.cobrar_saldo(
                db,
                cliente_id=cli.id,
                monto=monto,
                preventista_id=prev.id,
                reparto_id=ruta["reparto_id"],
            )
        db.refresh(cli)
        assert cli.saldo_cta_corriente == 500.0
        assert db.query(CobroSaldo).count() == 0

    def test_rechaza_cuenta_corriente_como_medio(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=500.0)
        _ruta(db, prev)

        with pytest.raises(ValueError, match="Medio de pago inválido"):
            autoventa_service.cobrar_saldo(
                db,
                cliente_id=cli.id,
                monto=100.0,
                medio_pago="cta_corriente",
                preventista_id=prev.id,
            )

    def test_sin_ruta_activa_falla(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=500.0)

        with pytest.raises(ValueError, match="ruta de autoventa activa"):
            autoventa_service.cobrar_saldo(
                db,
                cliente_id=cli.id,
                monto=100.0,
                preventista_id=prev.id,
            )

    def test_cobro_se_rinde_junto_con_la_ruta(self, db):
        admin = _usuario(db, rol="admin", nombre="Admin")
        prev = _usuario(db)
        cli = _cliente(db, saldo=1000.0)
        caja_service.abrir_caja(db, 0.0, admin.id)
        ruta = _ruta(db, prev)

        autoventa_service.cobrar_saldo(
            db,
            cliente_id=cli.id,
            monto=600.0,
            medio_pago="efectivo",
            preventista_id=prev.id,
            reparto_id=ruta["reparto_id"],
        )
        resumen = autoventa_service.cerrar_ruta(db, ruta["reparto_id"], prev.id)

        assert resumen["estado"] == "CERRADA"
        assert resumen["total"] == 600.0
        mov = db.query(MovimientoCaja).filter(
            MovimientoCaja.referencia_tipo == "rendicion_reparto",
            MovimientoCaja.referencia_id == ruta["reparto_id"],
        ).one()
        assert mov.monto == 600.0
        assert mov.medio_pago == "efectivo"


class TestEndpointCobroSaldo:
    def test_endpoint_devuelve_cobro_y_caja(self, db):
        prev = _usuario(db)
        cli = _cliente(db, saldo=800.0)
        ruta = _ruta(db, prev)

        resp = router_autoventa.cobrar_saldo(
            CobroSaldoRequest(
                cliente_id=cli.id,
                monto=300.0,
                medio_pago="efectivo",
                idempotency_key="api-1",
                reparto_id=ruta["reparto_id"],
            ),
            db=db,
            user=prev,
        )

        assert resp.data["cobro"]["saldo_nuevo"] == 500.0
        assert resp.data["caja"]["total"] == 300.0
        assert resp.message == "Cobro de saldo registrado"

    def test_endpoint_rechaza_ruta_ajena(self, db):
        prev = _usuario(db)
        otro = _usuario(db, rol="preventista", nombre="Otro")
        cli = _cliente(db, saldo=800.0)
        ruta = _ruta(db, prev)

        with pytest.raises(HTTPException) as exc:
            router_autoventa.cobrar_saldo(
                CobroSaldoRequest(
                    cliente_id=cli.id,
                    monto=100.0,
                    reparto_id=ruta["reparto_id"],
                ),
                db=db,
                user=otro,
            )
        assert exc.value.status_code == 403


class TestAbonarClientesConCaja:
    def test_abonar_sin_caja_solo_baja_deuda(self, db):
        admin = _usuario(db, rol="admin", nombre="Admin")
        cli = _cliente(db, saldo=500.0)

        resp = router_clientes.abonar(
            cli.id,
            AbonoCreate(monto=200.0, notas="efectivo en mostrador"),
            db=db,
            user=admin,
        )

        assert resp.data["saldo_cta_corriente"] == 300.0
        assert db.query(MovimientoCaja).count() == 0

    def test_abonar_con_caja_registra_ingreso(self, db):
        admin = _usuario(db, rol="admin", nombre="Admin")
        cli = _cliente(db, saldo=500.0)
        caja_service.abrir_caja(db, 0.0, admin.id)

        resp = router_clientes.abonar(
            cli.id,
            AbonoCreate(monto=200.0, notas="parcial", medio_pago="transferencia", registrar_en_caja=True),
            db=db,
            user=admin,
        )

        assert resp.data["saldo_cta_corriente"] == 300.0
        mov = db.query(MovimientoCaja).filter(MovimientoCaja.referencia_tipo == "abono_cliente").one()
        assert mov.tipo == "ingreso"
        assert mov.monto == 200.0
        assert mov.medio_pago == "transferencia"
        assert "Kiosco Norte" in mov.descripcion

    def test_abonar_con_caja_cerrada_rechaza_sin_tocar_saldo(self, db):
        admin = _usuario(db, rol="admin", nombre="Admin")
        cli = _cliente(db, saldo=500.0)

        with pytest.raises(HTTPException) as exc:
            router_clientes.abonar(
                cli.id,
                AbonoCreate(monto=200.0, medio_pago="efectivo", registrar_en_caja=True),
                db=db,
                user=admin,
            )

        assert exc.value.status_code == 400
        assert "caja central está cerrada" in exc.value.detail
        db.rollback()
        db.refresh(cli)
        assert cli.saldo_cta_corriente == 500.0
        assert db.query(MovimientoCaja).count() == 0
