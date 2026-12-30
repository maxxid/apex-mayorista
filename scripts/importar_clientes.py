"""Importa clientes desde Google Maps y la agenda del teléfono, con revisión.

Paso 1, arma la planilla (no toca la base; con `--db` ofrece las zonas que ya existen):

    python scripts/importar_clientes.py preparar \
        --maps data/importacion/takeout.zip --contactos data/importacion/contactos.vcf \
        --area 388 --salida data/importacion/clientes.xlsx

  `--maps` acepta el .zip de Google Takeout, .json, .csv, .kml y .kmz.
  `--contactos` acepta .vcf o el .csv de Google. `--etiqueta Clientes` filtra.
  `--area` completa los números guardados sin característica.

Paso 2, después de revisarla. Sin `--aplicar` solo muestra lo que haría:

    python scripts/importar_clientes.py cargar data/importacion/clientes.xlsx --db RUTA.db
    python scripts/importar_clientes.py cargar data/importacion/clientes.xlsx --db RUTA.db --aplicar

Con `--aplicar` respalda la base al lado antes de escribir. Correrlo dos veces no
duplica. Los archivos tienen datos personales: `data/` está fuera del repo.
"""

import argparse
import os
import sqlite3
import sys
from contextlib import closing
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def _argumentos():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    pasos = parser.add_subparsers(dest="paso", required=True)
    preparar = pasos.add_parser("preparar", help="arma la planilla para revisar")
    preparar.add_argument("--maps", nargs="+", required=True)
    preparar.add_argument("--contactos", nargs="+", default=[])
    preparar.add_argument("--etiqueta", default="", help="solo contactos con esta etiqueta")
    preparar.add_argument("--salida", default="data/importacion/clientes.xlsx")
    preparar.add_argument("--pisar", action="store_true", help="reemplaza la planilla si ya existe")
    cargar = pasos.add_parser("cargar", help="carga la planilla revisada")
    cargar.add_argument("planilla")
    cargar.add_argument("--crear-zonas", action="store_true", help="crea las zonas que no existan")
    cargar.add_argument("--aplicar", action="store_true", help="escribe en la base")
    for paso in (preparar, cargar):
        paso.add_argument("--area", default="", help="característica local, ej. 388")
        paso.add_argument("--db", default=None, help="archivo de la base")
    args = parser.parse_args()
    if args.paso == "cargar" and not args.db:
        parser.error("cargar necesita --db con el archivo de la base")
    if args.db:
        args.db = Path(args.db.removeprefix("sqlite:///")).resolve()
        if not args.db.is_file():  # SQLite crearía una base vacía sin avisar
            parser.error(f"no existe la base {args.db}")
    return args


def _preparar(args) -> int:
    from app.services import importar_clientes_service as servicio

    salida = Path(args.salida)
    if salida.exists() and not args.pisar:
        print(f"Ya existe {salida} y puede tener correcciones. Usá otra --salida o --pisar.")
        return 1
    lugares = servicio.leer_lugares(args.maps)
    if not lugares:
        print("No se encontraron lugares en los archivos de Maps.")
        return 1
    contactos = servicio.leer_contactos(args.contactos, args.area, args.etiqueta)
    zonas = []
    if args.db:
        with closing(sqlite3.connect(f"{args.db.as_uri()}?mode=ro", uri=True)) as conexion:
            zonas = [z for (z,) in conexion.execute("SELECT nombre FROM zonas WHERE activo = 1")]
    cruces = servicio.cruzar(lugares, contactos, args.area)
    salida.parent.mkdir(parents=True, exist_ok=True)
    servicio.escribir_planilla(salida, cruces, contactos, zonas)

    print(f"Lugares: {len(lugares)} ({sum(l.lat is None for l in lugares)} sin coordenadas)")
    print(f"Contactos con teléfono: {len(contactos)}")
    for tipo in ("SEGURA", "REVISAR", "SIN CONTACTO"):
        print(f"  {tipo}: {sum(c.tipo == tipo for c in cruces)}")
    print(f"Planilla: {salida}")
    return 0


def _respaldar(base: Path) -> Path:
    destino = base.with_name(f"{base.stem}_pre_importar_clientes_{datetime.now():%Y%m%d_%H%M%S}.db")
    with closing(sqlite3.connect(base)) as origen, closing(sqlite3.connect(destino)) as copia:
        origen.backup(copia)
        if copia.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise RuntimeError("el respaldo no quedó sano; no se cargó nada")
    return destino


def _cargar(args) -> int:
    import app.models  # noqa: F401
    from app.database import SessionLocal
    from app.models.usuario import Usuario
    from app.services import auditoria_service
    from app.services import importar_clientes_service as servicio

    filas, errores, salteadas = servicio.leer_planilla(args.planilla, args.area)
    db = SessionLocal()
    try:
        plan = servicio.planificar(db, filas, args.crear_zonas)
        plan["errores"] = errores + plan["errores"]
        nuevos = plan["nuevos"]
        print(f"Base: {args.db}")
        print(f"Clientes a crear: {len(nuevos)}")
        print(f"  sin teléfono: {sum(not f.telefono for f in nuevos)}")
        print(f"  sin ubicación: {sum(f.lat is None for f in nuevos)}")
        print(f"  sin zona: {sum(not f.zona for f in nuevos)}")
        print(f"Filas sin marcar (no se cargan): {salteadas}")
        for titulo, lineas in (("Zonas a crear", list(plan["zonas_nuevas"].values())),
                               ("Repetidos (no se cargan)", plan["repetidos"]),
                               ("Errores a corregir en la planilla", plan["errores"])):
            if lineas:
                print(f"{titulo}: {len(lineas)}")
                for linea in lineas:
                    print(f"  - {linea}")
        if plan["errores"]:
            print("No se cargó nada. Corregí la planilla y volvé a correrlo.")
            return 1
        if not nuevos:
            print("No hay clientes nuevos para cargar.")
            return 0
        if not args.aplicar:
            print("SIMULACRO: no se escribió nada. Agregá --aplicar para cargar.")
            return 0
        # Antes de escribir: si la base está desactualizada, que falle acá y no
        # con los clientes ya cargados.
        admin = db.query(Usuario.id).filter(
            Usuario.rol == "admin", Usuario.activo == True).order_by(Usuario.id).first()  # noqa: E712
        print(f"Respaldo: {_respaldar(args.db)}")
        creados = servicio.importar(db, plan)
        print(f"LISTO: {creados} cliente(s) creados.")
        if admin:  # la auditoría exige un usuario
            auditoria_service.registrar(db, admin.id, "clientes_importados", None, None, {
                "cantidad": creados, "planilla": Path(args.planilla).name,
                "origen": "scripts/importar_clientes.py",
            })
        return 0
    finally:
        db.close()


def main() -> int:
    args = _argumentos()
    # Antes de importar cualquier cosa de app: el engine se arma al importar.
    os.environ["DATABASE_URL"] = f"sqlite:///{args.db.as_posix()}" if args.db else "sqlite:///:memory:"
    from app.services.importar_clientes_service import ImportacionError
    try:
        return _preparar(args) if args.paso == "preparar" else _cargar(args)
    except ImportacionError as err:
        print(f"ERROR: {err}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
