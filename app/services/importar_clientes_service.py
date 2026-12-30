"""Importación inicial de clientes desde Google Maps y la agenda del teléfono.

El cliente piloto tiene las ubicaciones en Google Maps y los teléfonos en la
agenda, sin relación entre sí. Se hace en dos pasos con una persona en el medio:

1. `leer_lugares` + `leer_contactos` + `cruzar` → `escribir_planilla`: un Excel
   con las coincidencias propuestas.
2. Alguien revisa el Excel y recién ahí `leer_planilla` + `importar` escriben.

Solo lo que coincide exacto y sin repetidos viene marcado para importar: un
cruce equivocado manda al repartidor a la puerta de otro.

La línea de comandos está en `scripts/importar_clientes.py`.
"""

import csv
import io
import json
import math
import quopri
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Iterable, List, Optional, Tuple
from urllib.parse import unquote
from xml.etree import ElementTree

from app.services.telefono_service import normalizar_telefono_ar

DIAS = ("lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo")
CATEGORIAS = ("kiosco", "almacen", "supermercado", "bar", "otros")
MAX_NOMBRE = 150

# Palabras que no distinguen un comercio de otro: "Kiosco El Sol" y "Kiosco La
# Luna" comparten la mitad del nombre y no tienen nada que ver.
GENERICAS = {
    "kiosco", "kiosko", "maxikiosco", "maxikiosko", "drugstore", "almacen", "despensa",
    "autoservicio", "supermercado", "super", "mercado", "minimercado", "minimarket",
    "bar", "local", "negocio", "cliente", "casa", "sr", "sra", "don", "dona",
    "el", "la", "los", "las", "de", "del", "y", "lo",
}
SIMILITUD_MINIMA = 0.82


class ImportacionError(ValueError):
    """Archivo o planilla que no se puede usar; el mensaje es para la persona."""


@dataclass
class Lugar:
    nombre: str
    lat: Optional[float] = None
    lng: Optional[float] = None
    direccion: str = ""
    nota: str = ""
    link: str = ""
    aproximada: bool = False


@dataclass
class Contacto:
    nombre: str
    telefono: str = ""
    empresa: str = ""
    direccion: str = ""
    otros_telefonos: List[str] = field(default_factory=list)
    etiquetas: List[str] = field(default_factory=list)

    @property
    def rotulo(self) -> str:
        """Texto único con el que se lo elige en el desplegable de la planilla."""
        nombre = self.nombre or self.empresa
        if self.empresa and self.empresa != nombre:
            nombre = f"{nombre} ({self.empresa})"
        return f"{nombre} · {self.telefono}"


@dataclass
class Cruce:
    lugar: Lugar
    contacto: Optional[Contacto] = None
    tipo: str = "SIN CONTACTO"  # SEGURA | REVISAR | SIN CONTACTO


# ── Texto, coordenadas y teléfonos ──────────────────────────────────────


def normalizar(texto) -> str:
    base = unicodedata.normalize("NFKD", str(texto or "")).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", base.lower()).split())


def _distintivo(texto) -> str:
    return " ".join(p for p in normalizar(texto).split() if p not in GENERICAS)


def _coordenada_valida(lat: float, lng: float) -> bool:
    # Google exporta 0,0 cuando perdió el lugar: es el mar frente a África.
    return -90 <= lat <= 90 and -180 <= lng <= 180 and not (abs(lat) < 1e-6 and abs(lng) < 1e-6)


_NUM = r"(-?\d{1,3}(?:\.\d+)?)"
_PATRONES_LINK = (
    (re.compile(rf"!3d{_NUM}!4d{_NUM}"), False),
    (re.compile(rf"[?&](?:q|query|ll|destination|daddr)=(?:loc:)?{_NUM},\s*\+?{_NUM}(?=$|[&#\s])"), False),
    (re.compile(rf"/(?:search|place|dir)/{_NUM},\s*\+?{_NUM}(?=$|[/?&#@\s])"), False),
    # El @ es el centro de la pantalla, no el pin: puede errar una cuadra o más.
    (re.compile(rf"/@{_NUM},{_NUM}"), True),
)
_PAR_SUELTO = re.compile(rf"^\s*\(?\s*{_NUM}\s*[,;]\s*{_NUM}\s*\)?\s*$")


def coordenadas_de(texto) -> Optional[Tuple[float, float, bool]]:
    """`(lat, lng, aproximada)` desde "lat, lng" o un link de Google Maps."""
    texto = unquote(str(texto or "")).strip()
    if not texto:
        return None
    par = _PAR_SUELTO.match(texto)
    candidatos = [(par, False)] if par else [(p.search(texto), a) for p, a in _PATRONES_LINK]
    for hallado, aproximada in candidatos:
        if hallado:
            lat, lng = float(hallado.group(1)), float(hallado.group(2))
            if _coordenada_valida(lat, lng):
                return lat, lng, aproximada
    return None


def distancia_m(a_lat, a_lng, b_lat, b_lng) -> float:
    dlat = math.radians(b_lat - a_lat)
    dlng = math.radians(b_lng - a_lng) * math.cos(math.radians((a_lat + b_lat) / 2))
    return 6371000 * math.hypot(dlat, dlng)


def telefono_importado(valor, area: str = "") -> Optional[str]:
    """Normaliza un teléfono de agenda, completando la característica local.

    `normalizar_telefono_ar` toma "15 412-3456" como de Buenos Aires. En una
    agenda del interior eso es un número local guardado sin característica.
    """
    digitos = re.sub(r"\D", "", str(valor or ""))
    local = digitos[2:] if digitos.startswith("15") and len(digitos) in (8, 9, 10) else digitos
    if 6 <= len(local) <= 8 and (local != digitos or len(digitos) <= 8):
        area = re.sub(r"\D", "", area or "").lstrip("0")
        if len(area) + len(local) != 10:
            return None
        return normalizar_telefono_ar(area + local)
    return normalizar_telefono_ar(valor)


# ── Lectura de archivos ─────────────────────────────────────────────────


def _archivos(rutas: Iterable, extensiones: Tuple[str, ...]):
    """`(nombre, bytes)` de cada archivo; acepta carpetas y .zip de Takeout."""
    for ruta in rutas:
        ruta = Path(ruta)
        if not ruta.exists():
            raise ImportacionError(f"No existe: {ruta}")
        for item in sorted(ruta.rglob("*")) if ruta.is_dir() else [ruta]:
            sufijo = item.suffix.lower()
            if not item.is_file():
                continue
            if sufijo in (".zip", ".kmz"):
                with zipfile.ZipFile(item) as comprimido:
                    for nombre in sorted(comprimido.namelist()):
                        if Path(nombre).suffix.lower() in extensiones:
                            yield nombre, comprimido.read(nombre)
            elif sufijo in extensiones:
                yield item.name, item.read_bytes()


def _texto(contenido: bytes) -> str:
    for codificacion in ("utf-8-sig", "utf-16" if contenido[:2] in (b"\xff\xfe", b"\xfe\xff") else "cp1252"):
        try:
            return contenido.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return contenido.decode("utf-8", "replace")


def _filas_csv(contenido: bytes, columnas: set) -> List[dict]:
    """Filas con encabezado normalizado. Saltea lo que haya antes del encabezado."""
    filas = list(csv.reader(io.StringIO(_texto(contenido))))
    for i, fila in enumerate(filas):
        encabezado = [normalizar(c) for c in fila]
        if columnas & set(encabezado):
            return [dict(zip(encabezado, f)) for f in filas[i + 1:] if any(c.strip() for c in f)]
    return []


def _primero(fila: dict, *claves) -> str:
    return next((str(fila[c]).strip() for c in claves if fila.get(c) and str(fila[c]).strip()), "")


def _lugar(nombre, coords=None, **datos) -> Lugar:
    lat, lng, aproximada = coords or (None, None, False)
    return Lugar(nombre=" ".join(str(nombre or "").split()), lat=lat, lng=lng, aproximada=aproximada, **datos)


def _lugares_geojson(contenido: bytes) -> List[Lugar]:
    try:
        datos = json.loads(_texto(contenido))
    except ValueError:
        return []
    salida = []
    for item in (datos.get("features") or []) if isinstance(datos, dict) else []:
        props = item.get("properties") or {}
        lugar = props.get("location") or props.get("Location") or {}
        link = props.get("google_maps_url") or props.get("Google Maps URL") or ""
        punto = (item.get("geometry") or {}).get("coordinates") or []
        coords = None
        if len(punto) >= 2 and _coordenada_valida(float(punto[1]), float(punto[0])):
            coords = (float(punto[1]), float(punto[0]), False)
        salida.append(_lugar(
            lugar.get("name") or lugar.get("Business Name") or props.get("Title") or props.get("name"),
            coords or coordenadas_de(link),
            direccion=lugar.get("address") or lugar.get("Address") or props.get("address") or "",
            nota=props.get("Comment") or props.get("comment") or "",
            link=link,
        ))
    return salida


def _lugares_csv(contenido: bytes) -> List[Lugar]:
    salida = []
    for fila in _filas_csv(contenido, {"url"}):
        link = _primero(fila, "url")
        nota = " ".join(filter(None, (_primero(fila, "note", "nota"), _primero(fila, "comment", "comentario"))))
        salida.append(_lugar(_primero(fila, "title", "titulo"), coordenadas_de(link), nota=nota, link=link))
    return salida


def _lugares_kml(contenido: bytes) -> List[Lugar]:
    try:
        raiz = ElementTree.fromstring(contenido)
    except ElementTree.ParseError as err:
        raise ImportacionError(f"El KML no se puede leer: {err}")
    salida = []
    for marca in raiz.iter():
        if marca.tag.rsplit("}", 1)[-1] != "Placemark":
            continue
        datos = {}
        for nodo in marca.iter():
            etiqueta = nodo.tag.rsplit("}", 1)[-1]
            if etiqueta == "Point":
                punto = next((n.text for n in nodo.iter() if n.tag.endswith("coordinates")), "")
                partes = (punto or "").strip().split(",")
                if len(partes) >= 2 and _coordenada_valida(float(partes[1]), float(partes[0])):
                    datos["coords"] = (float(partes[1]), float(partes[0]), False)
            elif etiqueta in ("name", "address", "description") and etiqueta not in datos:
                datos[etiqueta] = re.sub(r"<[^>]+>", " ", nodo.text or "").strip()
        if datos.get("coords") or datos.get("address"):  # las líneas y áreas no son clientes
            salida.append(_lugar(
                datos.get("name"), datos.get("coords"),
                direccion=datos.get("address", ""), nota=datos.get("description", ""),
            ))
    return salida


def leer_lugares(rutas: Iterable) -> List[Lugar]:
    """Lugares de Takeout (.json, .csv), My Maps (.kml, .kmz) o el .zip entero."""
    lectores = {".json": _lugares_geojson, ".csv": _lugares_csv, ".kml": _lugares_kml}
    vistos, salida = set(), []
    for nombre, contenido in _archivos(rutas, tuple(lectores)):
        for lugar in lectores[Path(nombre).suffix.lower()](contenido):
            if not lugar.nombre and lugar.lat is None:
                continue
            # El mismo lugar suele estar en Destacados y además en una lista.
            punto = (round(lugar.lat, 5), round(lugar.lng, 5)) if lugar.lat is not None else lugar.link
            clave = (normalizar(lugar.nombre), punto)
            if clave not in vistos:
                vistos.add(clave)
                salida.append(lugar)
    return salida


def _contacto(nombre, telefonos, area, empresa="", direccion="", etiquetas=()) -> Optional[Contacto]:
    # Un número ilegible se conserva tal cual: se ve en la planilla y se corrige.
    numeros = list(dict.fromkeys(telefono_importado(t, area) or t.strip() for t in telefonos if t.strip()))
    nombre, empresa = " ".join(nombre.split()), " ".join(empresa.split())
    if not numeros or not (nombre or empresa):
        return None
    # Si hay varios, primero uno que sirva para WhatsApp.
    numeros.sort(key=lambda n: normalizar_telefono_ar(n) != n)
    return Contacto(nombre or empresa, numeros[0], empresa, direccion.strip(), numeros[1:], list(etiquetas))


def _contactos_vcf(contenido: bytes, area: str) -> List[Contacto]:
    lineas: List[str] = []
    for linea in _texto(contenido).splitlines():
        if lineas and "QUOTED-PRINTABLE" in lineas[-1].upper() and lineas[-1].endswith("="):
            lineas[-1] = lineas[-1][:-1] + linea.strip()
        elif linea[:1] in (" ", "\t") and lineas:
            lineas[-1] += linea[1:]
        else:
            lineas.append(linea)

    salida, actual = [], None
    for linea in lineas:
        clave, _, valor = linea.partition(":")
        propiedad, *parametros = clave.upper().split(";")
        propiedad = propiedad.rsplit(".", 1)[-1]  # "item1.TEL" de iPhone
        if any("QUOTED-PRINTABLE" in p for p in parametros):
            valor = quopri.decodestring(valor.encode()).decode("utf-8", "replace")
        partes = [re.sub(r"\\(.)", r"\1", p).strip() for p in re.split(r"(?<!\\);", valor)]
        if propiedad == "BEGIN":
            actual = {"tel": [], "cat": []}
        elif actual is None:
            continue
        elif propiedad == "FN":
            actual["fn"] = " ".join(partes)
        elif propiedad == "N":
            actual["n"] = " ".join(p for p in (partes + [""] * 3)[1:3] + partes[:1] if p)
        elif propiedad == "ORG":
            actual["org"] = partes[0]
        elif propiedad == "TEL":
            actual["tel"].append(valor.removeprefix("tel:"))
        elif propiedad == "ADR":
            actual.setdefault("adr", ", ".join(p.replace("\n", " ") for p in partes[2:4] if p))
        elif propiedad == "CATEGORIES":
            actual["cat"] += [c.strip() for c in valor.split(",")]
        elif propiedad == "END":
            contacto = _contacto(actual.get("fn") or actual.get("n") or "", actual["tel"], area,
                                 actual.get("org", ""), actual.get("adr", ""), actual["cat"])
            if contacto:
                salida.append(contacto)
            actual = None
    return salida


def _contactos_csv(contenido: bytes, area: str) -> List[Contacto]:
    salida = []
    for fila in _filas_csv(contenido, {"phone 1 value", "telefono 1 valor", "telefono"}):
        nombre = _primero(fila, "name", "nombre completo") or " ".join(filter(None, (
            _primero(fila, "first name", "given name", "nombre"),
            _primero(fila, "middle name", "additional name", "segundo nombre"),
            _primero(fila, "last name", "family name", "apellido", "apellidos"),
        )))
        telefonos = [
            t for clave, valor in fila.items()
            if clave and re.fullmatch(r"(phone \d+ value|telefono \d+ valor|telefono)", clave)
            for t in str(valor or "").split(":::")
        ]
        etiquetas = re.split(r"\s*:::\s*", _primero(fila, "labels", "group membership", "etiquetas"))
        contacto = _contacto(
            nombre, telefonos, area,
            _primero(fila, "organization name", "organization 1 name", "empresa"),
            _primero(fila, "address 1 formatted", "direccion").replace("\n", ", "), etiquetas,
        )
        if contacto:
            salida.append(contacto)
    return salida


def leer_contactos(rutas: Iterable, area: str = "", etiqueta: str = "") -> List[Contacto]:
    """Contactos de un .vcf o del .csv de Google. Sin teléfono no sirven."""
    vistos, salida = set(), []
    for nombre, contenido in _archivos(rutas, (".vcf", ".csv")):
        leer = _contactos_vcf if nombre.lower().endswith(".vcf") else _contactos_csv
        for contacto in leer(contenido, area):
            if etiqueta and normalizar(etiqueta) not in {normalizar(e) for e in contacto.etiquetas}:
                continue
            clave = (normalizar(contacto.nombre), contacto.telefono)
            if clave not in vistos:
                vistos.add(clave)
                salida.append(contacto)
    return salida


# ── Cruce ───────────────────────────────────────────────────────────────


def _ratio(a: str, b: str) -> float:
    # Los descartes rápidos evitan minutos de espera con agendas de miles.
    comparador = SequenceMatcher(None, a, b)
    if comparador.real_quick_ratio() < SIMILITUD_MINIMA or comparador.quick_ratio() < SIMILITUD_MINIMA:
        return 0.0
    return comparador.ratio()


def _similitud(a: str, b: str) -> float:
    """Parecido entre dos nombres ya pasados por `_distintivo`."""
    if not a or not b:
        return 0.0
    parecido = max(_ratio(a, b), _ratio(" ".join(sorted(a.split())), " ".join(sorted(b.split()))))
    cortas, largas = sorted((set(a.split()), set(b.split())), key=len)
    # "El Sol" dentro de "Kiosco El Sol Marta": propuesta razonable, no certeza.
    if cortas <= largas and len("".join(cortas)) >= 4:
        parecido = max(parecido, 0.85)
    return parecido


def _telefonos_en(texto: str, area: str) -> set:
    hallados = re.findall(r"\+?\d[\d\s().-]{6,}\d", texto or "")
    return {t for t in (telefono_importado(h, area) for h in hallados) if t}


def cruzar(lugares: List[Lugar], contactos: List[Contacto], area: str = "") -> List[Cruce]:
    """Propone un contacto por lugar. SEGURA solo si es exacto y no hay otro igual."""
    cruces = [Cruce(lugar) for lugar in lugares]
    usados = set()

    def asignar(i, j, tipo):
        cruces[i].contacto, cruces[i].tipo = contactos[j], tipo
        usados.add(j)

    # 1. El teléfono anotado en el propio lugar.
    for i, lugar in enumerate(lugares):
        numeros = _telefonos_en(f"{lugar.nombre} {lugar.nota}", area)
        hallados = [j for j, c in enumerate(contactos) if numeros & {c.telefono, *c.otros_telefonos}]
        if len(hallados) == 1 and hallados[0] not in usados:
            asignar(i, hallados[0], "SEGURA")

    # 2. Mismo nombre, una sola vez de cada lado y con algo que lo distinga.
    por_lugar, por_contacto = {}, {}
    for i, lugar in enumerate(lugares):
        por_lugar.setdefault(normalizar(lugar.nombre), []).append(i)
    for j, contacto in enumerate(contactos):
        for nombre in {normalizar(contacto.nombre), normalizar(contacto.empresa)} - {""}:
            por_contacto.setdefault(nombre, []).append(j)
    for nombre, indices in por_lugar.items():
        candidatos = por_contacto.get(nombre, [])
        if len(indices) == len(candidatos) == 1 and _distintivo(nombre):
            if cruces[indices[0]].contacto is None and candidatos[0] not in usados:
                asignar(indices[0], candidatos[0], "SEGURA")

    # 3. Parecidos: de mayor a menor, y siempre para revisar.
    pares = []
    nombres = [{_distintivo(c.nombre), _distintivo(c.empresa)} for c in contactos]
    for i, lugar in enumerate(lugares):
        if cruces[i].contacto is None:
            buscado = _distintivo(lugar.nombre)
            for j, opciones in enumerate(nombres):
                if j not in usados:
                    puntaje = max(_similitud(buscado, opcion) for opcion in opciones)
                    if puntaje >= SIMILITUD_MINIMA:
                        pares.append((-puntaje, i, j))
    for _, i, j in sorted(pares):
        if cruces[i].contacto is None and j not in usados:
            asignar(i, j, "REVISAR")
    return cruces


def categoria_de(nombre: str) -> str:
    palabras = set(normalizar(nombre).split())
    for categoria, claves in (
        ("kiosco", {"kiosco", "kiosko", "maxikiosco", "maxikiosko", "drugstore"}),
        ("supermercado", {"supermercado", "super", "autoservicio", "minimercado"}),
        ("almacen", {"almacen", "despensa"}),
        ("bar", {"bar"}),
    ):
        if palabras & claves:
            return categoria
    return ""


# ── Planilla ────────────────────────────────────────────────────────────

HOJA_CLIENTES = "Clientes"
HOJA_CONTACTOS = "Contactos sin lugar"
COLUMNAS = (
    ("Importar", 10), ("Nombre", 32), ("Contacto", 38), ("Teléfono", 18), ("Dirección", 34),
    ("Zona", 16), ("Día de visita", 14), ("Categoría", 14), ("Ubicación", 26),
    ("Coincidencia", 15), ("Observaciones", 46), ("Link de Maps", 40),
    # Oculta: sirve para saber qué cambió a mano quien revisó.
    ("Propuesto", 10),
)
AYUDA = (
    "Cómo completar esta planilla",
    "",
    "1. En la hoja Clientes, poné SI en Importar en cada cliente que quieras cargar. Lo que quede vacío o en NO no se carga.",
    "2. SEGURA: el nombre es igual en Maps y en la agenda. Ya viene en SI.",
    "3. REVISAR: el nombre se parece. Si el contacto es el correcto, poné SI. Si no, elegí otro en la columna Contacto.",
    "4. SIN CONTACTO: elegí el contacto de la lista en la columna Contacto, o dejalo sin teléfono.",
    "5. Al elegir otro contacto no hace falta tocar Teléfono: vale el del contacto elegido.",
    "6. Si el número está mal o no está en la agenda, escribilo en Teléfono: lo escrito a mano manda.",
    "7. Zona y Día de visita son opcionales. Escribí la zona siempre igual (ej. Centro).",
    "8. Si falta la Ubicación: abrí el Link de Maps, apretá el punto con el botón derecho, copiá las coordenadas y pegalas.",
    "9. En Contactos sin lugar están los que no se cruzaron. Con SI se cargan sin ubicación.",
)


def _seguro(texto):
    """Un nombre de agenda que empieza con "=" Excel lo ejecutaría como fórmula."""
    texto = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(texto or ""))
    return "'" + texto if texto[:1] in ("=", "@") or re.match(r"[+-]\D", texto) else texto


def escribir_planilla(ruta, cruces: List[Cruce], contactos: List[Contacto], zonas: Iterable[str] = ()):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    libro = Workbook()
    ayuda = libro.active
    ayuda.title = "Ayuda"
    ayuda.column_dimensions["A"].width = 120
    for texto in AYUDA:
        ayuda.append([texto])
    ayuda["A1"].font = Font(bold=True, size=14)

    usados = {id(c.contacto) for c in cruces if c.contacto}
    orden = {"SEGURA": 0, "REVISAR": 1, "SIN CONTACTO": 2}
    filas = []
    for cruce in sorted(cruces, key=lambda c: (orden[c.tipo], normalizar(c.lugar.nombre))):
        lugar, contacto = cruce.lugar, cruce.contacto
        avisos = []
        if lugar.lat is None:
            avisos.append("Falta la ubicación")
        elif lugar.aproximada:
            avisos.append("Ubicación aproximada, verificar")
        if contacto and normalizar_telefono_ar(contacto.telefono) != contacto.telefono:
            avisos.append("Teléfono sin característica o incompleto")
        if contacto and contacto.otros_telefonos:
            avisos.append("Otros teléfonos: " + ", ".join(contacto.otros_telefonos))
        if lugar.nota:
            avisos.append(f"Nota en Maps: {lugar.nota}")
        filas.append([
            "SI" if cruce.tipo == "SEGURA" else "", lugar.nombre,
            contacto.rotulo if contacto else "", contacto.telefono if contacto else "",
            lugar.direccion or (contacto.direccion if contacto else ""), "", "",
            categoria_de(lugar.nombre),
            f"{lugar.lat:.6f}, {lugar.lng:.6f}" if lugar.lat is not None else "",
            cruce.tipo, ". ".join(avisos), lugar.link, contacto.rotulo if contacto else "",
        ])
    sueltos = [
        ["", c.nombre, c.rotulo, c.telefono, c.direccion, "", "", categoria_de(c.nombre), "",
         "SIN LUGAR", "Etiquetas: " + ", ".join(e for e in c.etiquetas if e) if any(c.etiquetas) else "", "", c.rotulo]
        for c in sorted(contactos, key=lambda c: normalizar(c.nombre)) if id(c) not in usados
    ]

    listas = libro.create_sheet("Listas")
    listas.sheet_state = "hidden"
    rotulos = sorted({c.rotulo for c in contactos}, key=normalizar)
    zonas = sorted(zonas, key=normalizar)
    for columna, valores in enumerate((rotulos, zonas, [d.capitalize() for d in DIAS], CATEGORIAS), 1):
        for fila, valor in enumerate(valores, 1):
            listas.cell(fila, columna, _seguro(valor))

    colores = {"SEGURA": "D1FAE5", "REVISAR": "FEF3C7", "SIN CONTACTO": "FEE2E2"}
    for posicion, (titulo, contenido) in enumerate(((HOJA_CLIENTES, filas), (HOJA_CONTACTOS, sueltos))):
        hoja = libro.create_sheet(titulo, posicion)
        hoja.append([c for c, _ in COLUMNAS])
        for fila in contenido:
            hoja.append([_seguro(v) for v in fila])
        for numero, (_, ancho) in enumerate(COLUMNAS, 1):
            hoja.column_dimensions[get_column_letter(numero)].width = ancho
            celda = hoja.cell(1, numero)
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = PatternFill("solid", fgColor="047857")
        for fila in hoja.iter_rows(min_row=2):
            fila[3].number_format = "@"  # sin esto Excel muestra 5,49388E+12
            fila[9].fill = PatternFill("solid", fgColor=colores.get(fila[9].value, "E2E8F0"))
            fila[10].alignment = Alignment(wrap_text=True, vertical="top")
        hoja.column_dimensions[get_column_letter(len(COLUMNAS))].hidden = True
        hoja.freeze_panes = "C2"
        ultima = max(hoja.max_row, 2)
        hoja.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNAS))}{ultima}"
        desplegables = [("A", '"SI,NO"', True)]
        if rotulos:
            desplegables.append(("C", f"Listas!$A$1:$A${len(rotulos)}", True))
        if zonas:  # se puede escribir una zona nueva
            desplegables.append(("F", f"Listas!$B$1:$B${len(zonas)}", False))
        desplegables += [("G", "Listas!$C$1:$C$7", True), ("H", f"Listas!$D$1:$D${len(CATEGORIAS)}", True)]
        for columna, formula, estricto in desplegables:
            regla = DataValidation(type="list", formula1=formula, allow_blank=True, showErrorMessage=estricto)
            regla.add(f"{columna}2:{columna}{ultima}")
            hoja.add_data_validation(regla)
    libro.active = 0
    ayuda.sheet_view.tabSelected = False
    libro.save(ruta)


@dataclass
class FilaCliente:
    origen: str
    nombre: str
    telefono: Optional[str] = None
    direccion: Optional[str] = None
    zona: str = ""
    dia_visita: Optional[int] = None
    categoria: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    aproximada: bool = False


def _telefono_elegido(datos: dict) -> str:
    """El número escrito a mano; si no, el del contacto que se haya cambiado."""
    contacto, propuesto = datos.get("contacto", ""), datos.get("propuesto", "")
    telefono = datos["telefono"]
    if contacto == propuesto:
        return telefono
    if telefono and telefono != propuesto.rpartition(" · ")[2]:
        return telefono
    return contacto.rpartition(" · ")[2] if " · " in contacto else ""


def leer_planilla(ruta, area: str = "") -> Tuple[List[FilaCliente], List[str], int]:
    """`(filas a importar, errores, filas sin marcar)`."""
    from openpyxl import load_workbook

    libro = load_workbook(ruta, data_only=True)
    if HOJA_CLIENTES not in libro.sheetnames:
        raise ImportacionError(f"La planilla no tiene la hoja «{HOJA_CLIENTES}»")
    filas, errores, salteadas = [], [], 0
    for titulo in (HOJA_CLIENTES, HOJA_CONTACTOS):
        if titulo not in libro.sheetnames:
            continue
        valores = libro[titulo].iter_rows(values_only=True)
        encabezado = [normalizar(c) for c in next(valores, ())]
        faltan = {"importar", "nombre", "telefono"} - set(encabezado)
        if faltan:
            raise ImportacionError(f"En «{titulo}» faltan columnas: {', '.join(sorted(faltan))}")
        for numero, crudos in enumerate(valores, 2):
            datos = {}
            for clave, valor in zip(encabezado, crudos):
                if isinstance(valor, float) and valor.is_integer():
                    valor = int(valor)  # un teléfono que Excel guardó como número
                texto = str(valor if valor is not None else "").strip()
                datos[clave] = texto[1:] if re.match(r"'[=@+-]", texto) else texto
            if not any(datos.values()):
                continue
            marca = normalizar(datos["importar"])
            if marca in ("", "no", "n"):
                salteadas += 1
                continue
            origen = f"{titulo}, fila {numero}"
            problemas = []
            if marca not in ("si", "s", "x"):
                problemas.append(f"Importar dice «{datos['importar']}»; va SI o NO")
            nombre = datos["nombre"]
            if not nombre or len(nombre) > MAX_NOMBRE:
                problemas.append(f"el nombre es obligatorio y de hasta {MAX_NOMBRE} letras")
            crudo = _telefono_elegido(datos)
            telefono = telefono_importado(crudo, area) if crudo else None
            if crudo and not telefono:
                problemas.append(f"el teléfono «{crudo}» no es válido (con característica, sin 0 ni 15)")
            dia = normalizar(datos.get("dia de visita"))
            if dia and dia not in DIAS:
                problemas.append(f"el día «{datos['dia de visita']}» no existe")
            categoria = normalizar(datos.get("categoria"))
            if categoria and categoria not in CATEGORIAS:
                problemas.append(f"la categoría «{datos['categoria']}» no existe")
            ubicacion = datos.get("ubicacion", "")
            coords = coordenadas_de(ubicacion)
            if ubicacion and not coords:
                problemas.append(f"la ubicación «{ubicacion}» no se entiende; pegá «latitud, longitud»")
            if problemas:
                errores.append(f"{origen}: " + "; ".join(problemas))
                continue
            filas.append(FilaCliente(
                origen, nombre, telefono, datos.get("direccion") or None, datos.get("zona", ""),
                DIAS.index(dia) if dia else None, categoria or None,
                coords[0] if coords else None, coords[1] if coords else None,
                bool(coords and (coords[2] or "aproximada" in normalizar(datos.get("observaciones")))),
            ))
    return filas, errores, salteadas


# ── Carga ───────────────────────────────────────────────────────────────


def _es_el_mismo(a, b) -> bool:
    """Un dueño puede tener dos locales con el mismo teléfono: ahí decide el lugar."""
    lejos = None not in (a.lat, a.lng, b.lat, b.lng) and distancia_m(a.lat, a.lng, b.lat, b.lng) > 60
    if lejos:
        return False
    if a.telefono and b.telefono:
        return a.telefono == b.telefono
    return normalizar(a.nombre) == normalizar(b.nombre)


def planificar(db, filas: List[FilaCliente], crear_zonas: bool = False) -> dict:
    """Qué se crearía, sin escribir."""
    from app.models.cliente import Cliente
    from app.models.zona import Zona

    existentes = db.query(Cliente).filter(Cliente.activo == True).all()  # noqa: E712
    zonas = {normalizar(z.nombre): z for z in db.query(Zona).filter(Zona.activo == True).all()}  # noqa: E712
    nuevos, repetidos, errores, zonas_nuevas = [], [], [], {}
    for fila in filas:
        previo = next((c for c in existentes if _es_el_mismo(fila, c)), None)
        if previo:
            repetidos.append(f"{fila.origen}: {fila.nombre} ya está en el sistema como «{previo.nombre}»")
            continue
        otra = next((f for f in nuevos if _es_el_mismo(fila, f)), None)
        if otra:
            repetidos.append(f"{fila.origen}: {fila.nombre} es el mismo que {otra.nombre} ({otra.origen})")
            continue
        clave = normalizar(fila.zona)
        if clave and clave not in zonas:
            if crear_zonas:
                zonas_nuevas.setdefault(clave, fila.zona)
            else:
                errores.append(f"{fila.origen}: la zona «{fila.zona}» no existe en el sistema")
        nuevos.append(fila)
    return {"nuevos": nuevos, "repetidos": repetidos, "errores": errores,
            "zonas": zonas, "zonas_nuevas": zonas_nuevas}


def importar(db, plan: dict) -> int:
    """Crea los clientes del plan: todos o ninguno."""
    from sqlalchemy import func

    from app.models.cliente import Cliente
    from app.models.zona import Zona

    if plan["errores"]:
        raise ImportacionError("Hay errores sin resolver")
    try:
        zonas = dict(plan["zonas"])
        for clave, nombre in plan["zonas_nuevas"].items():
            zonas[clave] = Zona(nombre=nombre, dias_reparto=[])
            db.add(zonas[clave])
        db.flush()
        ordenes = {}
        for fila in plan["nuevos"]:
            zona = zonas.get(normalizar(fila.zona))
            orden = None
            if zona is not None:
                if zona.id not in ordenes:
                    ordenes[zona.id] = int(db.query(func.max(Cliente.orden)).filter(
                        Cliente.zona_id == zona.id).scalar() or 0)
                ordenes[zona.id] += 1
                orden = ordenes[zona.id]
            db.add(Cliente(
                nombre=fila.nombre, telefono=fila.telefono, direccion=fila.direccion,
                zona_id=zona.id if zona is not None else None, orden=orden,
                dia_visita=fila.dia_visita, categoria_comercio=fila.categoria,
                lat=fila.lat, lng=fila.lng,
                geo_precision=None if fila.lat is None else ("geocode" if fila.aproximada else "pin"),
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    return len(plan["nuevos"])
