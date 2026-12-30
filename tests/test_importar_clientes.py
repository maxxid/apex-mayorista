"""Importación de clientes desde Google Maps y la agenda."""

import json
import os
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from openpyxl import load_workbook

from app.services import importar_clientes_service as imp

RAIZ = Path(__file__).resolve().parent.parent

GEOJSON = {"type": "FeatureCollection", "features": [
    {"geometry": {"coordinates": [-65.30, -24.18]}, "properties": {
        "google_maps_url": "http://maps.google.com/?cid=1",
        "location": {"name": "Kiosco El Sol", "address": "Belgrano 100"}}},
    {"geometry": {"coordinates": [-65.31, -24.19]}, "properties": {"location": {"name": "Almacén Ñandú"}}},
    {"geometry": {"coordinates": [0, 0]}, "properties": {
        "google_maps_url": "http://maps.google.com/?q=-24.2,-65.32", "Title": "Despensa Norte"}},
    {"geometry": {"coordinates": [-65.40, -24.30]}, "properties": {"location": {"name": "Plaza Belgrano"}}},
]}
VCF = """BEGIN:VCARD
VERSION:3.0
FN:Kiosco El Sol
TEL;TYPE=CELL:+54 9 388 412-3456
END:VCARD
BEGIN:VCARD
VERSION:2.1
N;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:;=C3=91and=C3=BA=20Alm=
ac=C3=A9n;;;
TEL;CELL:154123457
END:VCARD
BEGIN:VCARD
VERSION:3.0
FN:Marta
item1.TEL:0388 15 412-3458
END:VCARD
BEGIN:VCARD
VERSION:3.0
FN:Sin telefono
END:VCARD
"""


@pytest.fixture
def archivos(tmp_path):
    maps = tmp_path / "takeout.zip"
    with zipfile.ZipFile(maps, "w") as z:
        z.writestr("Takeout/Maps (tus lugares)/Lugares guardados.json", json.dumps(GEOJSON))
        z.writestr("Takeout/Guardado/Clientes.csv",
                   "\nTítulo,Nota,URL,Comentario\n"
                   "Bar Luna,388 4123459,https://www.google.com/maps/place/Bar+Luna/data=!4m2!3m1!1s0x9:0x1,\n")
    agenda = tmp_path / "contactos.vcf"
    agenda.write_text(VCF, encoding="utf-8")
    return maps, agenda


@pytest.mark.parametrize("texto,esperado", [
    ("-24.18, -65.30", (-24.18, -65.30, False)),
    ("https://www.google.com/maps/place/X/@-24.1,-65.1,17z/data=!3m1!8m2!3d-24.18!4d-65.3", (-24.18, -65.3, False)),
    ("https://www.google.com/maps/search/-24.18,+-65.3?entry=tts", (-24.18, -65.3, False)),
    ("https://maps.google.com/?q=-24.18%2C-65.3", (-24.18, -65.3, False)),
    ("https://www.google.com/maps/@-24.18,-65.3,17z", (-24.18, -65.3, True)),
    ("https://maps.app.goo.gl/abc123", None),
    ("0,0", None),
    ("Belgrano 100, 2", None),
])
def test_coordenadas(texto, esperado):
    assert imp.coordenadas_de(texto) == esperado


@pytest.mark.parametrize("crudo,esperado", [
    ("+54 9 388 412-3456", "5493884123456"),
    ("0388 15 412-3456", "5493884123456"),
    ("154123456", "5493884123456"),  # sin área no puede terminar siendo de Buenos Aires
    ("4123456", "5493884123456"),
    ("911", None),
])
def test_telefono_con_caracteristica_local(crudo, esperado):
    assert imp.telefono_importado(crudo, "388") == esperado


def test_telefono_local_sin_area_no_se_inventa():
    assert imp.telefono_importado("154123456") is None


def test_lee_y_cruza(archivos):
    maps, agenda = archivos
    lugares = imp.leer_lugares([maps])
    contactos = imp.leer_contactos([agenda], "388")
    assert len(lugares) == 5 and [c.nombre for c in contactos] == ["Kiosco El Sol", "Ñandú Almacén", "Marta"]
    cruces = {c.lugar.nombre: c for c in imp.cruzar(lugares, contactos, "388")}
    assert cruces["Kiosco El Sol"].tipo == "SEGURA"
    assert cruces["Kiosco El Sol"].contacto.telefono == "5493884123456"
    assert cruces["Almacén Ñandú"].tipo == "REVISAR"
    assert cruces["Plaza Belgrano"].contacto is None
    assert cruces["Despensa Norte"].lugar.lat == -24.2
    assert cruces["Bar Luna"].lugar.lat is None


def test_kml(tmp_path):
    kml = tmp_path / "mapa.kml"
    kml.write_text(
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document><Placemark><name>Kiosco Uno</name>'
        "<Point><coordinates>\n -65.3,-24.18,0\n</coordinates></Point></Placemark>"
        "<Placemark><name>Recorrido</name><LineString/></Placemark></Document></kml>", encoding="utf-8")
    lugares = imp.leer_lugares([kml])
    assert [(l.nombre, l.lat, l.lng) for l in lugares] == [("Kiosco Uno", -24.18, -65.3)]


def test_csv_de_google_y_etiqueta(tmp_path):
    agenda = tmp_path / "c.csv"
    agenda.write_text(
        "First Name,Last Name,Organization Name,Labels,Phone 1 - Value,Phone 2 - Value\n"
        "Marta,Paz,Kiosco El Sol,Clientes ::: * myContacts,3884123456 ::: 3884123457,\n"
        "Tía,,,* myContacts,3884123458,\n", encoding="utf-8")
    contactos = imp.leer_contactos([agenda], etiqueta="clientes")
    assert len(contactos) == 1
    assert contactos[0].otros_telefonos == ["5493884123457"]
    assert imp.cruzar([imp.Lugar("Kiosco El Sol")], contactos)[0].tipo == "SEGURA"


def test_nombres_repetidos_o_genericos_nunca_son_seguros():
    c = [imp.Contacto("El Sol", "1"), imp.Contacto("El Sol", "2"), imp.Contacto("Kiosco", "3")]
    cruces = imp.cruzar([imp.Lugar("El Sol"), imp.Lugar("Kiosco"), imp.Lugar("Kiosco La Luna")], c)
    assert [x.tipo for x in cruces] == ["REVISAR", "SIN CONTACTO", "SIN CONTACTO"]


@pytest.mark.parametrize("contacto,telefono,esperado", [
    ("Ana · 111", "111", "111"),
    ("Ana · 111", "222", "222"),       # corrigió el número
    ("Eva · 333", "111", "333"),       # eligió otro contacto
    ("Eva · 333", "", "333"),
    ("", "111", ""),                   # sacó el contacto: no queda el número viejo
    ("", "222", "222"),
])
def test_telefono_elegido(contacto, telefono, esperado):
    datos = {"contacto": contacto, "telefono": telefono, "propuesto": "Ana · 111"}
    assert imp._telefono_elegido(datos) == esperado


def _correr(*args):
    return subprocess.run(
        [sys.executable, str(RAIZ / "scripts" / "importar_clientes.py"), *map(str, args)],
        cwd=str(RAIZ), capture_output=True, text=True, encoding="utf-8", timeout=120,
        env={k: v for k, v in os.environ.items() if k != "DATABASE_URL"})


def _clientes(db):
    conn = sqlite3.connect(db)
    try:
        return conn.execute("SELECT nombre, telefono, zona_id, orden, dia_visita, lat, geo_precision "
                            "FROM clientes ORDER BY id").fetchall()
    finally:
        conn.close()


@pytest.fixture
def base(tmp_path):
    ruta = tmp_path / "piloto.db"
    codigo = ("import app.models; from app.database import Base, engine, SessionLocal;"
              "from app.models.zona import Zona; from app.models.usuario import Usuario; from app.models.cliente import Cliente;"
              "Base.metadata.create_all(engine); s=SessionLocal(); s.add(Usuario(username='a', password_hash='x', nombre='A', rol='admin'));s.add(Zona(nombre='Centro')); s.flush();"
              "s.add(Cliente(nombre='Previo', zona_id=1, orden=7)); s.commit()")
    subprocess.run([sys.executable, "-c", codigo], cwd=str(RAIZ), check=True, capture_output=True, timeout=120,
                   env={**os.environ, "DATABASE_URL": f"sqlite:///{ruta.as_posix()}"})
    return ruta


def test_de_punta_a_punta(tmp_path, archivos, base):
    maps, agenda = archivos
    planilla = tmp_path / "clientes.xlsx"
    preparar = ("preparar", "--maps", maps, "--contactos", agenda, "--area", "388", "--db", base, "--salida", planilla)
    r = _correr(*preparar)
    assert r.returncode == 0, r.stdout + r.stderr
    assert _correr(*preparar).returncode == 1  # no pisa una planilla ya corregida

    libro = load_workbook(planilla)
    hoja = libro["Clientes"]
    filas = {f[1].value: f for f in hoja.iter_rows(min_row=2)}
    assert filas["Kiosco El Sol"][0].value == "SI"
    assert not filas["Almacén Ñandú"][0].value
    marta = libro["Contactos sin lugar"]["C2"].value
    filas["Despensa Norte"][0].value = "SI"
    filas["Despensa Norte"][2].value = marta
    filas["Kiosco El Sol"][5].value = "centro"
    filas["Kiosco El Sol"][6].value = "Miércoles"
    filas["Bar Luna"][0].value = "si"
    filas["Bar Luna"][5].value = "Palpalá"
    libro.save(planilla)

    cargar = ("cargar", planilla, "--db", base)
    r = _correr(*cargar)
    assert r.returncode == 1 and "Palpalá" in r.stdout
    assert _correr(*cargar, "--aplicar").returncode == 1
    r = _correr(*cargar, "--crear-zonas")
    assert r.returncode == 0 and "SIMULACRO" in r.stdout, r.stdout + r.stderr
    assert len(_clientes(base)) == 1

    r = _correr(*cargar, "--crear-zonas", "--aplicar")
    assert r.returncode == 0, r.stdout + r.stderr
    datos = {f[0]: f[1:] for f in _clientes(base)}
    assert datos["Kiosco El Sol"] == ("5493884123456", 1, 8, 2, -24.18, "pin")
    assert datos["Despensa Norte"][0] == "5493884123458"
    assert datos["Bar Luna"] == (None, 2, 1, None, None, None)
    respaldos = list(tmp_path.glob("piloto_pre_importar_clientes_*.db"))
    assert len(respaldos) == 1 and len(_clientes(respaldos[0])) == 1

    conn = sqlite3.connect(base)
    assert conn.execute("SELECT tipo, usuario_id FROM auditoria").fetchall() == [("clientes_importados", 1)]
    conn.close()

    r = _correr(*cargar, "--aplicar")  # otra vez: no duplica
    assert r.returncode == 0 and "No hay clientes nuevos" in r.stdout, r.stdout + r.stderr
    assert len(_clientes(base)) == 4


def test_no_crea_una_base_por_error_de_tipeo(tmp_path):
    r = _correr("cargar", "x.xlsx", "--db", tmp_path / "noexiste.db")
    assert r.returncode == 2 and not (tmp_path / "noexiste.db").exists()


def test_dos_locales_del_mismo_dueno():
    def fila(nombre, lat):
        return imp.FilaCliente("f", nombre, "5493884123456", lat=lat, lng=-65.3)
    assert not imp._es_el_mismo(fila("Kiosco 1", -24.18), fila("Kiosco 2", -24.19))
    assert imp._es_el_mismo(fila("Kiosco 1", -24.18), fila("Kiosco 1 ", -24.18))
