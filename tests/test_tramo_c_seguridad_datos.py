"""Tramo C — seguridad y datos.

- La clave privada AFIP no se guarda ni se expone desde la DB: se devuelve una
  sola vez al generar el CSR para que el usuario la descargue; la facturación
  AFIP directa la toma del archivo apuntado por `AFIP_KEY` en el servidor.
- `/api/config/ajustes` nunca devuelve ni acepta `afip_key`.
- El unit de `setup-oracle.sh` genera un JWT_SECRET real en un EnvironmentFile
  600 (nada de `Environment="JWT_SECRET=$(openssl ...)"`, que systemd no ejecuta).
"""

from pathlib import Path

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database import Base
from app.models.configuracion import Configuracion
from app.models.usuario import Sucursal, Usuario
from app.routers import configuracion as router_config
from app.routers import facturacion as router_fact
from app.routers.configuracion import ConfigUpdate
from app.routers.facturacion import SubirPemRequest
from app.services import afip_csr_service, afip_service, config_service

RAIZ = Path(__file__).resolve().parent.parent


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        session.add(Sucursal(id=1, nombre="Principal"))
        session.add(Usuario(username="admin_tc", nombre="Admin", password_hash="x",
                            rol="admin", activo=True))
        session.commit()
        yield session
    finally:
        session.close()


def _admin(db):
    return db.query(Usuario).filter(Usuario.username == "admin_tc").first()


def test_generar_csr_devuelve_clave_una_vez_y_limpia_la_vieja_de_db(db):
    # Simula la fila que dejaban versiones anteriores con la clave en la DB.
    db.add(Configuracion(clave="afip_key", valor="clave-vieja", descripcion="legacy"))
    db.commit()

    res = afip_csr_service.generar_csr(db, cuit="20123456789", pto_vta=1, razon_social="Empresa Prueba")

    assert res["clave_pem"].startswith("-----BEGIN")
    assert "PRIVATE KEY" in res["clave_pem"]
    assert res["clave_privada_descargable"] is True
    csr = afip_csr_service.get_csr_guardado(db)
    assert csr and "BEGIN CERTIFICATE REQUEST" in csr
    # La clave privada no queda persistida en la DB.
    assert config_service.get_config(db, "afip_key") is None
    assert db.query(Configuracion).filter(Configuracion.clave == "afip_key").first() is None


def test_endpoints_afip_no_guardan_ni_descargar_clave_privada(db):
    paths = {r.path for r in router_fact.router.routes}
    assert "/api/facturacion/afip/generar-csr" in paths
    assert "/api/facturacion/afip/subir-key" not in paths
    assert "/api/facturacion/afip/descargar-clave" not in paths

    admin = _admin(db)
    with pytest.raises(HTTPException) as exc:
        router_fact.subir_pem(
            SubirPemRequest(contenido="-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----"),
            db=db, user=admin,
        )
    assert exc.value.status_code == 400
    assert "AFIP_KEY" in exc.value.detail
    assert config_service.get_config(db, "afip_key") is None

    ok = router_fact.subir_pem(
        SubirPemRequest(contenido="-----BEGIN CERTIFICATE-----\nabc\n-----END CERTIFICATE-----"),
        db=db, user=admin,
    )
    assert "Certificado" in ok.message
    assert config_service.get_config(db, "afip_cert").startswith("-----BEGIN CERTIFICATE-----")


def test_config_ajustes_oculta_y_rechaza_afip_key(db):
    config_service.set_config(db, "afip_key", "secreto-en-db", "legacy")
    config_service.set_config(db, "empresa_nombre", "Mayorista Prueba", "Nombre")
    config_service.set_config(db, "mercadopago_access_token", "APP_USR-token", "MP")
    config_service.set_config(db, "telegram_bot_token", "123:abc", "TG")
    admin = _admin(db)
    encargado = Usuario(username="enc_tc", nombre="Encargado", password_hash="x",
                        rol="encargado", activo=True)
    db.add(encargado)
    db.commit()

    data = router_config.listar_ajustes(db=db, user=admin).data
    assert "afip_key" not in data
    assert data["empresa_nombre"]["valor"] == "Mayorista Prueba"
    # El admin sí ve los tokens que edita en Ajustes.
    assert data["mercadopago_access_token"]["valor"] == "APP_USR-token"

    # El encargado no recibe tokens ni secretos, sí la configuración pública.
    data_enc = router_config.listar_ajustes(db=db, user=encargado).data
    assert "afip_key" not in data_enc
    assert "mercadopago_access_token" not in data_enc
    assert "telegram_bot_token" not in data_enc
    assert data_enc["empresa_nombre"]["valor"] == "Mayorista Prueba"

    with pytest.raises(HTTPException) as exc:
        router_config.actualizar_ajuste(
            ConfigUpdate(clave="afip_key", valor="otra"), db=db, user=admin
        )
    assert exc.value.status_code == 400
    assert "AFIP_KEY" in exc.value.detail
    assert config_service.get_config(db, "afip_key") == "secreto-en-db"


def test_afip_lee_la_clave_solo_del_entorno_y_no_de_la_db(db, monkeypatch, tmp_path):
    config_service.set_config(db, "afip_key", "clave-vieja-en-db", "legacy")
    monkeypatch.delenv("AFIP_KEY", raising=False)
    cfg = config_service.get_afip_config(db)
    assert cfg["key"] == ""

    archivo = tmp_path / "afip.key"
    archivo.write_text("-----BEGIN PRIVATE KEY-----\nabc\n", encoding="utf-8")
    monkeypatch.setenv("AFIP_KEY", str(archivo))
    cfg = config_service.get_afip_config(db)
    assert cfg["key"] == str(archivo)

    cert_path, key_path = afip_service._resolver_archivos_afip({"cert": "", "key": cfg["key"]})
    assert cert_path is None
    assert key_path == str(archivo)

    # Aunque alguien pase un PEM crudo como "key", no se usa como clave.
    monkeypatch.delenv("AFIP_KEY", raising=False)
    cert_path, key_path = afip_service._resolver_archivos_afip({
        "cert": "",
        "key": "-----BEGIN RSA PRIVATE KEY-----\nabc\n-----END RSA PRIVATE KEY-----",
    })
    assert cert_path is None
    assert key_path is None


def test_no_queda_la_clave_de_cifrado_hardcodeada_ni_el_borrado_en_el_arranque():
    csr_src = (RAIZ / "app" / "services" / "afip_csr_service.py").read_text(encoding="utf-8")
    afip_src = (RAIZ / "app" / "services" / "afip_service.py").read_text(encoding="utf-8")
    main_src = (RAIZ / "app" / "main.py").read_text(encoding="utf-8")
    assert "erp-afip-key-encryption-v1" not in csr_src
    assert "erp-afip-key-encryption-v1" not in afip_src
    assert "_decrypt_key" not in afip_src
    assert "def _limpiar_clave_afip_en_db()" in main_src
    assert "_limpiar_clave_afip_en_db()" in main_src


def test_ajustes_frontend_descarga_la_clave_al_generar_sin_subirla():
    vista = (RAIZ / "frontend" / "src" / "views" / "AjustesView.vue").read_text(encoding="utf-8")
    assert "/api/facturacion/afip/descargar-clave" not in vista
    assert "/api/facturacion/afip/subir-key" not in vista
    assert "Cargar .key" not in vista
    assert "claveGenerada" in vista
    assert "descargarTexto(claveGenerada.value" in vista
    assert "AFIP_KEY" in vista


def test_setup_oracle_genera_jwt_real_en_environment_file_600():
    sh = (RAIZ / "setup-oracle.sh").read_text(encoding="utf-8")
    assert 'Environment="JWT_SECRET=$(openssl' not in sh
    assert "EnvironmentFile=$ENV_FILE" in sh
    assert "JWT_SECRET=$(openssl rand -hex 32)" in sh
    assert "chmod 600" in sh
