"""Reconcilia `productos.stock_actual` con la suma de lotes activos.

Los lotes son la fuente de verdad del stock (FEFO); `productos.stock_actual`
es una caché que puede quedar desfasada por escrituras viejas o datos
históricos. Este script recalcula solo esa caché: no toca lotes ni movimientos.

Uso:
    python scripts/sincronizar_stock.py             # dry-run (no modifica nada)
    python scripts/sincronizar_stock.py --aplicar   # aplica las correcciones

Solo revisa productos que controlan stock y que tienen al menos un lote:
los productos sin lotes no se inventan ni se ponen en cero desde acá.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models.lote import Lote
from app.models.producto import Producto


def sincronizar_stock(db, aplicar: bool = False) -> dict:
    """Recalcula `stock_actual` desde los lotes activos.

    Con ``aplicar=False`` solo devuelve el diagnóstico (dry-run). Devuelve un
    resumen con ``revisados``, ``consistentes``, ``desfasados``, ``corregidos``
    y la lista ``cambios`` (id, nombre, actual, lotes, diff).
    """
    from app.services.producto_service import _suma_lotes_activos

    productos = (
        db.query(Producto)
        .filter(Producto.controla_stock == True, Producto.lotes.any())
        .order_by(Producto.id.asc())
        .all()
    )
    cambios = []
    consistentes = 0
    for p in productos:
        actual = round(float(p.stock_actual or 0), 4)
        suma = round(float(_suma_lotes_activos(db, p.id) or 0), 4)
        diff = round(actual - suma, 4)
        if abs(diff) < 0.0001:
            consistentes += 1
            continue
        cambios.append({
            "id": p.id,
            "nombre": p.nombre or "",
            "actual": actual,
            "lotes": suma,
            "diff": diff,
        })
        if aplicar:
            p.stock_actual = suma
    if aplicar and cambios:
        db.commit()
    return {
        "aplicado": bool(aplicar),
        "revisados": len(productos),
        "consistentes": consistentes,
        "desfasados": len(cambios),
        "corregidos": len(cambios) if aplicar else 0,
        "cambios": cambios,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Reconcilia productos.stock_actual con la suma de lotes activos."
    )
    parser.add_argument(
        "--aplicar",
        action="store_true",
        help="Guardar las correcciones en la base (sin esto es dry-run).",
    )
    args = parser.parse_args(argv)

    from app.database import SessionLocal

    db = SessionLocal()
    try:
        res = sincronizar_stock(db, aplicar=args.aplicar)
    finally:
        db.close()

    for c in res["cambios"]:
        estado = "CORREGIDO" if args.aplicar else "DESFASADO"
        print(
            f"P#{c['id']:<4} {c['nombre'][:45]:<45} "
            f"actual={c['actual']:>10.2f} lotes={c['lotes']:>10.2f} "
            f"diff={c['diff']:>+9.2f} {estado}"
        )
    print(
        f"\nResumen: {res['revisados']} producto(s) con lotes, "
        f"{res['consistentes']} ya consistentes, {res['desfasados']} desfasados, "
        f"{res['corregidos']} corregidos"
    )
    if not args.aplicar and res["desfasados"]:
        print("Dry-run: no se modificó nada. Usá --aplicar para corregir.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
