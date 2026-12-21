"""Preferencias de interfaz guardadas en la cuenta del usuario."""

import json
from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.usuario import Sucursal, Usuario
from app.routers import auth

RAIZ = Path(__file__).resolve().parent.parent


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


def _usuario(db, username="operador"):
    u = Usuario(
        username=username,
        password_hash="x",
        nombre="Operador",
        rol="preventista",
        activo=True,
    )
    db.add(u)
    db.commit()
    db.refresh(u)
    return u


def test_preferencias_arrancan_vacias_y_se_guardan_por_usuario(db):
    u1 = _usuario(db, "operador1")
    u2 = _usuario(db, "operador2")

    assert auth.preferencias_de(u1) == {}
    assert auth.obtener_preferencias(u1).data == {}

    resp = auth.actualizar_preferencias(
        auth.PreferenciasUpdate(preferencias={"autoventa_vista": "lista"}),
        db,
        u1,
    )
    assert resp.data == {"autoventa_vista": "lista"}
    db.refresh(u1)
    assert json.loads(u1.preferencias) == {"autoventa_vista": "lista"}
    assert auth.preferencias_de(u2) == {}

    auth.actualizar_preferencias(
        auth.PreferenciasUpdate(preferencias={"autoventa_vista": "grilla"}),
        db,
        u2,
    )
    assert auth.obtener_preferencias(u1).data == {"autoventa_vista": "lista"}
    assert auth.obtener_preferencias(u2).data == {"autoventa_vista": "grilla"}


def test_preferencias_parciales_conservan_otras_claves_y_me_las_incluye(db):
    u = _usuario(db)
    u.preferencias = json.dumps({"autoventa_vista": "lista", "otra": "x"})
    db.commit()

    auth.actualizar_preferencias(
        auth.PreferenciasUpdate(preferencias={"autoventa_vista": "grilla"}),
        db,
        u,
    )
    assert auth.preferencias_de(u) == {"autoventa_vista": "grilla", "otra": "x"}
    assert auth.me(u).data["preferencias"] == {"autoventa_vista": "grilla", "otra": "x"}


def test_preferencias_invalidas_o_demasiado_grandes_fallan(db):
    u = _usuario(db)

    with pytest.raises(HTTPException) as exc:
        auth.actualizar_preferencias(
            auth.PreferenciasUpdate(preferencias={"autoventa_vista": "tabla"}),
            db,
            u,
        )
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException) as exc:
        auth.actualizar_preferencias(
            auth.PreferenciasUpdate(preferencias={"relleno": "a" * 5000}),
            db,
            u,
        )
    assert exc.value.status_code == 400


def test_json_corrupto_no_rompe_la_carga_de_preferencias(db):
    u = _usuario(db)
    u.preferencias = "no-es-json"
    db.commit()
    assert auth.preferencias_de(u) == {}


def test_migracion_agrega_columna_preferencias_a_usuarios():
    main = (RAIZ / "app" / "main.py").read_text(encoding="utf-8")
    assert 'if "preferencias" not in existentes_us:' in main
    assert "ALTER TABLE usuarios ADD COLUMN preferencias TEXT NOT NULL DEFAULT '{}'" in main
