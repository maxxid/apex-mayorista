"""Carga inicial: usuarios de todos los roles y clientes con dirección."""

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.auth.permisos import MATRIZ, NOMBRE_ROL, ROLES
from app.database import Base
from app.models.usuario import Usuario
from app.routers import usuarios


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    s.add(Usuario(username="duenio", nombre="Dueño", password_hash="x", rol="admin", activo=True))
    s.commit()
    yield s
    s.close()


@pytest.mark.parametrize("rol", ROLES)
def test_se_puede_crear_y_asignar_cada_rol(db, rol):
    admin = db.query(Usuario).filter_by(username="duenio").one()
    alta = usuarios.UsuarioCreate(username=f"u_{rol}", password="prueba1234", nombre="Prueba", rol=rol)
    creado = usuarios.crear(alta, db, admin).data
    assert creado["rol"] == rol
    otro = usuarios.crear(
        usuarios.UsuarioCreate(username="otro", password="prueba1234", nombre="Otro", rol="cajero"), db, admin
    ).data
    cambio = usuarios.actualizar(otro["id"], usuarios.UsuarioUpdate(rol=rol), db, admin).data
    assert cambio["rol"] == rol


def test_rol_inventado_se_rechaza(db):
    admin = db.query(Usuario).filter_by(username="duenio").one()
    with pytest.raises(HTTPException):
        usuarios.crear(
            usuarios.UsuarioCreate(username="malo", password="prueba1234", nombre="X", rol="chofer"), db, admin
        )


def test_la_pantalla_ofrece_todos_los_roles():
    vista = open("frontend/src/views/UsuariosView.vue", encoding="utf-8").read()
    for rol in ROLES:
        assert f"value: '{rol}'" in vista
        assert rol in NOMBRE_ROL
        assert any(rol in a["roles"] for area in MATRIZ for a in area["acciones"])
