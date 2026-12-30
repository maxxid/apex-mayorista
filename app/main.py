"""
ERP Comercio — Aplicación principal.

FastAPI + SQLAlchemy + JWT.
Arranca con: uvicorn app.main:app --reload
"""

import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from app.config import settings
from app.database import engine, Base
from app.models import *  # noqa: F401, F403 — Registrar todos los modelos
from app.routers import auth, productos, categorias, dashboard, caja, clientes, ventas, proveedores, compras, calendario, backups, usuarios, auditoria, licencia, catalogo, ofertas, facturacion, configuracion as config_router, pagos, lotes, denominaciones, reportes, recargas, etiquetas, ia as ia_router, sectores, recategorizar, notificaciones, avisos, permisos, listas_precios, zonas, pedidos, repartos, despacho, entregas, comprobantes, caja_reparto, subzonas, autoventa, grupos_bulto


def crear_app() -> FastAPI:
    """Fábrica de la aplicación FastAPI."""
    app = FastAPI(
        title=settings.APP_TITLE,
        version=settings.APP_VERSION,
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Salud de la instancia (sin auth): la usan el healthcheck de Docker, el
    # alta de clientes y el vigilante de la Fase G.
    @app.get("/health")
    def health():
        from sqlalchemy import text
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        except Exception:
            raise HTTPException(status_code=503, detail="Base de datos no disponible")
        return {"status": "ok", "version": settings.APP_VERSION}

    # Routers
    app.include_router(auth.router)
    app.include_router(productos.router)
    app.include_router(listas_precios.router)
    app.include_router(zonas.router)
    app.include_router(subzonas.router)
    app.include_router(pedidos.router)
    app.include_router(repartos.router)
    app.include_router(despacho.router)
    app.include_router(entregas.router)
    app.include_router(comprobantes.router)
    app.include_router(caja_reparto.router)
    app.include_router(autoventa.router)
    app.include_router(grupos_bulto.router)
    # Antes que cualquier `/{producto_id}` suelto: así `/sugerencias/*` y
    # `/aplicar-sugerencias` nunca caen en la captura genérica de productos.
    app.include_router(recategorizar.router)
    app.include_router(categorias.router)
    app.include_router(dashboard.router)
    app.include_router(caja.router)
    app.include_router(clientes.router)
    app.include_router(ventas.router)
    app.include_router(proveedores.router)
    app.include_router(compras.router)
    app.include_router(calendario.router)
    app.include_router(backups.router)
    app.include_router(usuarios.router)
    app.include_router(permisos.router)
    app.include_router(auditoria.router)
    app.include_router(licencia.router)
    app.include_router(catalogo.router)
    app.include_router(ofertas.router)
    app.include_router(facturacion.router)
    app.include_router(config_router.router)
    app.include_router(pagos.router)
    app.include_router(lotes.router)
    app.include_router(denominaciones.router)
    app.include_router(reportes.router)
    app.include_router(recargas.router)
    app.include_router(etiquetas.router)
    app.include_router(ia_router.router)
    app.include_router(sectores.router)
    app.include_router(notificaciones.router)
    app.include_router(avisos.router)

    # Imágenes de productos (se guardan en data/productos_imagenes)
    @app.get("/media/productos/{filename}")
    async def serve_producto_imagen(filename: str):
        import mimetypes
        import os
        from app.services import producto_imagen_service
        ruta = producto_imagen_service.ruta_archivo(filename)
        if not ruta or not os.path.isfile(ruta):
            raise HTTPException(status_code=404, detail="Imagen no encontrada")
        media_type = mimetypes.guess_type(ruta)[0] or "application/octet-stream"
        # Los archivos se nombran por hash de contenido (nunca cambian):
        # cache inmutable en el navegador y en el service worker.
        return FileResponse(
            ruta,
            media_type=media_type,
            headers={"Cache-Control": "public, max-age=31536000, immutable"},
        )

    # Servir el frontend Vue 3 (producción)
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    frontend_dist = os.path.realpath(os.path.join(raiz, "frontend", "dist"))
    # El navegador puede guardar la página, pero siempre pregunta si cambió: con una
    # vieja pediría archivos que el último deploy ya borró.
    revisar_siempre = {"Cache-Control": "no-cache"}

    def _pagina_principal():
        index_path = os.path.join(frontend_dist, "index.html")
        if not os.path.exists(index_path):
            index_path = os.path.join(raiz, "index.html")  # viejo index.html
        return FileResponse(index_path, headers=revisar_siempre)

    @app.get("/app")
    async def serve_frontend():
        return _pagina_principal()

    # SPA fallback: todas las rutas bajo /app/ sirven el index.html de Vue
    @app.get("/app/{full_path:path}")
    async def serve_vue_spa(full_path: str):
        # Nunca salir de dist: "../" o una ruta absoluta entregaban cualquier
        # archivo del servidor (configuración, base de datos).
        try:
            file_path = os.path.realpath(os.path.join(frontend_dist, full_path))
            adentro = os.path.commonpath([frontend_dist, file_path]) == frontend_dist
        except ValueError:  # otra unidad (Windows) o caracteres nulos
            adentro = False
        if not adentro:
            raise HTTPException(status_code=404, detail="No encontrado")

        es_asset = full_path.startswith("assets/")
        if os.path.isfile(file_path):
            headers = (
                {"Cache-Control": "public, max-age=31536000, immutable"}
                if es_asset else revisar_siempre
            )
            return FileResponse(file_path, headers=headers)
        if es_asset:
            # Sin esto el navegador recibía la página en lugar del archivo y la guardaba.
            raise HTTPException(status_code=404, detail="No encontrado")
        return _pagina_principal()

    @app.get("/movil")
    async def serve_movil():
        from fastapi.responses import RedirectResponse
        return RedirectResponse(url="/app")

    # Crear tablas en SQLite (desarrollo). En prod usar Alembic.
    @app.on_event("startup")
    def on_startup():
        Base.metadata.create_all(bind=engine)
        _migrate_new_columns()
        _limpiar_clave_afip_en_db()
        _normalizar_productos_sin_estado()
        _backfill_vinculos_proveedor()
        _migrate_lotes_iniciales()
        _seed_denominaciones()
        _seed_database()
        _seed_producto_recarga()
        _seed_lista_precio_general()
        _start_backup_scheduler()
        _start_avisos_scheduler()
        _start_salud_scheduler()
        _start_telegram_bot_scheduler()
        _start_telegram_alertas_scheduler()

    return app


def _limpiar_clave_afip_en_db():
    """Limpia claves privadas AFIP que versiones anteriores guardaban en la DB.

    La clave privada ya no se persiste: se descarga al generar el CSR y, para
    facturación AFIP directa, el servidor la lee del archivo apuntado por
    ``AFIP_KEY`` (secrets manager / archivo 600).
    """
    from app.database import SessionLocal
    from app.models.configuracion import Configuracion
    db = SessionLocal()
    try:
        cfg = db.query(Configuracion).filter(Configuracion.clave == "afip_key").first()
        if cfg:
            db.delete(cfg)
            db.commit()
    finally:
        db.close()


def _normalizar_productos_sin_estado():
    """Devuelve al catálogo los productos que quedaron con `activo` en NULL.

    El DDL de `productos.activo` es `BOOLEAN` nullable y sin default, así que
    una fila insertada sin el campo (SQL crudo, un restore viejo, un
    `{"activo": null}` en un PUT) queda en un limbo: no aparece en Productos, ni
    en el POS, ni en el catálogo central, porque todos filtran `activo == True`.
    Pero el UNIQUE de `codigo_barras` la sigue contando, así que al escanear ese
    código el POS no lo encuentra y al darlo de alta responde "ya existe".

    NULL no es un borrado (la app escribe 0 para eso): es "nunca se le puso
    estado". Se normaliza a activo para que vuelva a las pantallas y se pueda
    editar o borrar de verdad. Idempotente: en el arranque normal no toca nada.
    """
    from app.database import SessionLocal
    from app.services import producto_service

    db = SessionLocal()
    try:
        afectadas = producto_service.normalizar_activo_nulo(db)
        db.commit()
        if afectadas:
            print(f"[Productos] {afectadas} producto(s) con 'activo' NULL normalizados a activos")
    except Exception as e:
        db.rollback()
        print(f"[Productos] Error al normalizar productos sin estado: {e}")
    finally:
        db.close()


def _seed_database():
    """Inserta datos iniciales si la BD está vacía."""
    from app.database import SessionLocal
    from app.models.usuario import Usuario, Sucursal
    from app.models.categoria import Categoria
    from app.models.licencia import Licencia
    from app.auth.security import hash_password
    from app.services.licencia_service import generar_clave
    from datetime import datetime, timezone, timedelta

    db = SessionLocal()
    try:
        if not db.query(Sucursal).first():
            db.add(Sucursal(nombre="Sucursal Principal", direccion="Dirección principal"))
            db.commit()

        if not db.query(Usuario).first():
            db.add(Usuario(
                username="admin",
                password_hash=hash_password(settings.ADMIN_PASSWORD_INICIAL),
                nombre="Administrador",
                rol="admin",
            ))
            db.commit()

        if not db.query(Categoria).first():
            categorias_default = [
                "Almacén", "Bebidas", "Frescos", "Golosinas",
                "Limpieza", "Perfumería", "Otros",
            ]
            for nombre in categorias_default:
                db.add(Categoria(nombre=nombre))
            db.commit()

        # Datos DEMO: sólo si SEED_DEMO=true (apagado por defecto). Un negocio
        # real no tiene que arrancar con productos falsos; encima un borrado
        # retiene su código de barras y con eso quedaba bloqueada la carga del
        # producto real con ese código (ver Fase H).
        from app.services.demo_service import sembrar_si_corresponde
        sembrar_si_corresponde(db)

        # En una instalación vendida a un cliente (LICENCIA_AUTO=false) la
        # licencia la siembra el alta: sin esto el arranque crearía una demo
        # pro de 30 días y la renovaría sola, así que nunca habría que pagar.
        if settings.LICENCIA_AUTO:
            if not db.query(Licencia).first():
                try:
                    from app.services.licencia_service import generar_clave, obtener_machine_id
                    mid = obtener_machine_id()
                    exp_demo = datetime.now(timezone.utc) + timedelta(days=30)
                    db.add(Licencia(
                        clave=generar_clave("DEMO", mid, exp_demo),
                        cliente="DEMO - Licencia de prueba",
                        machine_id=mid,
                        plan="pro",
                        fecha_expiracion=exp_demo,
                        activa=True,
                    ))
                    db.commit()
                except Exception as e:
                    print(f"[Licencia] Error al crear licencia demo: {e}")
            else:
                try:
                    from app.services.licencia_service import licencia_valida, obtener_machine_id, generar_clave
                    if not licencia_valida(db):
                        mid = obtener_machine_id()
                        exp_demo = datetime.now(timezone.utc) + timedelta(days=30)
                        nueva = Licencia(
                            clave=generar_clave("DEMO-TRIAL", mid, exp_demo),
                            cliente="DEMO-TRIAL - 30 dias de prueba",
                            machine_id=mid,
                            plan="pro",
                            fecha_expiracion=exp_demo,
                            activa=True,
                        )
                        db.add(nueva)
                        db.commit()
                except Exception as e:
                    print(f"[Licencia] Error al renovar licencia demo: {e}")

    finally:
        db.close()


app = crear_app()


def _migrate_new_columns():
    """Agrega columnas nuevas a tablas existentes sin borrar datos (SQLite-safe)."""
    from app.database import engine
    import sqlalchemy as sa
    conn = engine.connect()
    try:
        existentes = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(compra_items)"))]
        if "cantidad_recibida" not in existentes:
            conn.execute(sa.text("ALTER TABLE compra_items ADD COLUMN cantidad_recibida FLOAT NOT NULL DEFAULT 0.0"))
            conn.commit()
        existentes_prod = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(productos)"))]
        if "precio_etiqueta" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN precio_etiqueta FLOAT"))
            conn.commit()
        if "sector_id" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN sector_id INTEGER REFERENCES sectores (id)"))
            conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_productos_sector_id ON productos (sector_id)"))
            conn.commit()
        if "observaciones" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN observaciones TEXT"))
            conn.commit()
        if "fecha_vencimiento" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN fecha_vencimiento DATETIME"))
            conn.commit()
        if "flag_revision_stock" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN flag_revision_stock BOOLEAN DEFAULT 0"))
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN deficit_stock FLOAT DEFAULT 0.0"))
            conn.commit()
        if "controla_stock" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN controla_stock BOOLEAN NOT NULL DEFAULT 1"))
            conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_productos_controla_stock ON productos (controla_stock)"))
            conn.commit()
        if "es_recarga" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN es_recarga BOOLEAN NOT NULL DEFAULT 0"))
            conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_productos_es_recarga ON productos (es_recarga)"))
            conn.commit()
        # Tipos de venta: por defecto ambos habilitados (comportamiento previo).
        if "venta_unidad" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN venta_unidad BOOLEAN NOT NULL DEFAULT 1"))
            conn.commit()
        if "venta_bulto" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN venta_bulto BOOLEAN NOT NULL DEFAULT 1"))
            conn.commit()
        if "grupo_etiqueta" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN grupo_etiqueta VARCHAR(100)"))
            conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_productos_grupo_etiqueta ON productos (grupo_etiqueta)"))
            conn.commit()
        if "etiqueta_propia" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN etiqueta_propia BOOLEAN NOT NULL DEFAULT 0"))
            conn.commit()
        # Lo que la IA ya miró (escaneo incremental del panel). En la base de
        # producción ya existe por un ALTER manual; acá queda para el resto.
        if "ia_analizado" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN ia_analizado BOOLEAN DEFAULT 0"))
            conn.commit()
        # Codigo interno del comercio para buscar productos desde el teclado
        # numerico en pedidos (ej. 11107).
        if "codigo_interno" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN codigo_interno VARCHAR(50)"))
        conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_productos_codigo_interno ON productos (codigo_interno)"))
        conn.commit()
        # Color por rubro. NULL = la pantalla usa el color por defecto del rubro.
        existentes_cat = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(categorias)"))]
        if "color" not in existentes_cat:
            conn.execute(sa.text("ALTER TABLE categorias ADD COLUMN color VARCHAR(7)"))
            conn.commit()
        existentes_lic = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(licencias)"))]
        if "machine_id" not in existentes_lic:
            conn.execute(sa.text("ALTER TABLE licencias ADD COLUMN machine_id VARCHAR(200)"))
            conn.commit()
        # Plan de servicio. Las licencias existentes quedan en 'pro' para que la
        # instalación actual no pierda features al migrar; las nuevas se crean en
        # 'trial' (default del modelo) hasta que el admin elija plan al generarlas.
        if "plan" not in existentes_lic:
            conn.execute(sa.text("ALTER TABLE licencias ADD COLUMN plan VARCHAR(50) NOT NULL DEFAULT 'pro'"))
            conn.commit()
        if "limite_ia_mes" not in existentes_lic:
            conn.execute(sa.text("ALTER TABLE licencias ADD COLUMN limite_ia_mes INTEGER"))
            conn.commit()
        existentes_conf = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(configuraciones)"))]
        if "valor_texto" not in existentes_conf:
            conn.execute(sa.text("ALTER TABLE configuraciones ADD COLUMN valor_texto TEXT"))
            conn.commit()
        # Extender tabla puente producto_proveedor con datos por-relación
        existentes_pp = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(producto_proveedor)"))]
        for col, tipo in [
            ("codigo_proveedor", "VARCHAR(100)"),
            ("costo", "FLOAT"),
            ("plazo_entrega_dias", "INTEGER"),
            ("es_principal", "INTEGER NOT NULL DEFAULT 0"),
            ("activo", "INTEGER NOT NULL DEFAULT 1"),
            ("notas", "TEXT"),
            ("created_at", "DATETIME"),
            ("updated_at", "DATETIME"),
        ]:
            if col not in existentes_pp:
                conn.execute(sa.text(f"ALTER TABLE producto_proveedor ADD COLUMN {col} {tipo}"))
                conn.commit()
        existentes_ms = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(movimientos_stock)"))]
        if "lote_id" not in existentes_ms:
            conn.execute(sa.text("ALTER TABLE movimientos_stock ADD COLUMN lote_id INTEGER"))
            conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_movimientos_stock_lote_id ON movimientos_stock (lote_id)"))
            conn.commit()
        existentes_mc = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(movimientos_caja)"))]
        for col, tipo in [
            ("monto_esperado", "FLOAT"),
            ("monto_confirmado", "FLOAT"),
            ("confirmado_por_id", "INTEGER"),
            ("confirmado_at", "DATETIME"),
            ("fue_automatico", "INTEGER NOT NULL DEFAULT 0"),
            ("comentario_concil", "TEXT"),
            ("saldo_efectivo", "FLOAT"),
            # Egresos de cierre que además apuntan a un tercero (pago a
            # proveedor): el id del proveedor va en referencia_id y el de la
            # sesión acá.
            ("sesion_cierre_id", "INTEGER"),
            # 0 = el egreso no sale de ninguna caja del sistema (pago
            # particular, paga patronal): queda en el historial pero no baja
            # el esperado de ningún medio de pago.
            ("afecta_caja", "INTEGER NOT NULL DEFAULT 1"),
        ]:
            if col not in existentes_mc:
                conn.execute(sa.text(f"ALTER TABLE movimientos_caja ADD COLUMN {col} {tipo}"))
                conn.commit()
        # venta_items: medio_pago_carga para recargas (opcional, permite no generar egreso)
        existentes_vi = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(venta_items)"))]
        if "medio_pago_carga" not in existentes_vi:
            conn.execute(sa.text("ALTER TABLE venta_items ADD COLUMN medio_pago_carga VARCHAR(30)"))
            conn.commit()
        if "unidad_pedido" not in existentes_vi:
            conn.execute(sa.text("ALTER TABLE venta_items ADD COLUMN unidad_pedido VARCHAR(10) NOT NULL DEFAULT 'unidad'"))
            conn.commit()
        if "unidades_por_bulto" not in existentes_vi:
            conn.execute(sa.text("ALTER TABLE venta_items ADD COLUMN unidades_por_bulto FLOAT"))
            conn.commit()
        # ventas: bandera de que la venta se corrigió después de cobrada
        # (cambio de medio de pago). NULL = nunca se tocó.
        existentes_ventas = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(ventas)"))]
        if "modificada_en" not in existentes_ventas:
            conn.execute(sa.text("ALTER TABLE ventas ADD COLUMN modificada_en DATETIME"))
            conn.commit()
        if "descuento_detalle" not in existentes_ventas:
            conn.execute(sa.text("ALTER TABLE ventas ADD COLUMN descuento_detalle JSON"))
            conn.commit()
        # recargas: genera_egreso (si la recarga generó egreso real en caja)
        existentes_rc = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(recargas)"))]
        if "genera_egreso" not in existentes_rc:
            conn.execute(sa.text("ALTER TABLE recargas ADD COLUMN genera_egreso BOOLEAN NOT NULL DEFAULT 1"))
            conn.commit()
        # usuarios: permisos especiales otorgados a esa persona, JSON con la
        # lista de claves (ver app/auth/permisos.py). Las filas existentes
        # quedan con "[]", o sea sin permisos extra, que es el comportamiento
        # de antes de tocar esto.
        existentes_us = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(usuarios)"))]
        if "permisos" not in existentes_us:
            conn.execute(sa.text("ALTER TABLE usuarios ADD COLUMN permisos TEXT NOT NULL DEFAULT '[]'"))
            conn.commit()
        if "preferencias" not in existentes_us:
            conn.execute(sa.text("ALTER TABLE usuarios ADD COLUMN preferencias TEXT NOT NULL DEFAULT '{}'"))
            conn.commit()
        # Cuentas corrientes con proveedor: saldo cacheado en el maestro
        # (la verdad son las filas de deudas_proveedor y pagos_proveedor).
        existentes_prov = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(proveedores)"))]
        if "saldo_cta_corriente" not in existentes_prov:
            conn.execute(
                sa.text("ALTER TABLE proveedores ADD COLUMN saldo_cta_corriente FLOAT NOT NULL DEFAULT 0.0")
            )
            conn.commit()
        # Rescate de los datos previos a las tablas de deuda y pago.
        #
        # 1) Cada compra no anulada que aún no tiene deuda genera una. Si no, un
        #    comercio que ya venía usando el sistema vería a todos sus
        #    proveedores con saldo cero y recién las compras nuevas le
        #    mostrarían algo.
        # 2) Cada egreso de caja con referencia_tipo='pago_proveedor' se
        #    convierte en un pago. Sin este paso el saldo del proveedor saldría
        #    inflado: las compras generarían deuda pero los pagos ya hechos no se
        #    contabilizarían. Quedan sin deuda asociada, o sea marcados como "sin
        #    verificar" para que el dueño los revise con calma.
        #
        # Sólo corre una vez: si pagos_proveedor ya tiene filas, la migración ya
        # se hizo y no se toca nada.
        if not conn.execute(sa.text("SELECT 1 FROM pagos_proveedor LIMIT 1")).fetchone():
            compras = conn.execute(
                sa.text(
                    "SELECT c.id, c.proveedor_id, c.total, c.numero, c.fecha "
                    "FROM compras c "
                    "WHERE c.estado IN ('recibida', 'parcial') AND c.total > 0 "
                    "AND NOT EXISTS (SELECT 1 FROM deudas_proveedor d WHERE d.compra_id = c.id)"
                )
            ).fetchall()
            for c in compras:
                conn.execute(
                    sa.text(
                        "INSERT INTO deudas_proveedor "
                        "(proveedor_id, origen, compra_id, detalle, monto_original, saldo, "
                        " fecha_emision, estado, created_at, updated_at) "
                        "VALUES (:pid, 'compra', :cid, :det, :monto, :monto, :fecha, "
                        "        'pendiente', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {
                        "pid": c[1],
                        "cid": c[0],
                        "det": f"Compra {c[3]}",
                        "monto": float(c[2] or 0.0),
                        "fecha": c[4],
                    },
                )
            pagos = conn.execute(
                sa.text(
                    "SELECT m.id, m.referencia_id, m.monto, m.medio_pago, m.created_at, "
                    "       m.usuario_id, m.sucursal_id, m.sesion_cierre_id, p.nombre "
                    "FROM movimientos_caja m "
                    "LEFT JOIN proveedores p ON p.id = m.referencia_id "
                    "WHERE m.tipo = 'egreso' AND m.referencia_tipo = 'pago_proveedor' "
                    "AND m.referencia_id IS NOT NULL "
                    "AND NOT EXISTS (SELECT 1 FROM pagos_proveedor pp WHERE pp.movimiento_caja_id = m.id)"
                )
            ).fetchall()
            for m in pagos:
                conn.execute(
                    sa.text(
                        "INSERT INTO pagos_proveedor "
                        "(proveedor_id, usuario_id, monto, medio_pago, fecha, proveedor_nombre, "
                        " comprobante_nro, descripcion, afecta_arqueo, sesion_cierre_id, "
                        " movimiento_caja_id, anulado, created_at) "
                        "VALUES (:pid, :uid, :monto, :medio, :fecha, :nombre, NULL, "
                        "        'Rescatado del registro de caja anterior', 1, :sesion, :mov, 0, "
                        "        CURRENT_TIMESTAMP)"
                    ),
                    {
                        "pid": m[1],
                        "uid": m[5],
                        "monto": float(m[2] or 0.0),
                        "medio": m[3] or "efectivo",
                        "fecha": m[4],
                        "nombre": m[8],
                        "sesion": m[6],
                        "mov": m[0],
                    },
                )
            # Saldo final derivado de las filas, nunca calculado a mano: el
            # mismo criterio que usa proveedor_pago_service.recalcular_saldo.
            conn.execute(
                sa.text(
                    "UPDATE proveedores SET saldo_cta_corriente = ("
                    "  SELECT COALESCE((SELECT SUM(d.saldo) FROM deudas_proveedor d"
                    "                   WHERE d.proveedor_id = proveedores.id), 0.0)"
                    "  - COALESCE((SELECT SUM(pp.monto) FROM pagos_proveedor pp"
                    "               WHERE pp.proveedor_id = proveedores.id AND pp.anulado = 0"
                    "                 AND pp.deuda_id IS NULL), 0.0)"
                    ")"
                )
            )
            conn.commit()
        existentes_cli = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(clientes)"))]
        for col, tipo in [
            ("zona_id", "INTEGER"),
            ("subzona_id", "INTEGER"),
            ("orden", "INTEGER"),
            ("lista_precio_id", "INTEGER"),
            ("categoria_comercio", "VARCHAR(30)"),
            ("dia_visita", "INTEGER"),
            ("frecuencia", "VARCHAR(20)"),
            ("lat", "FLOAT"),
            ("lng", "FLOAT"),
            ("geo_precision", "VARCHAR(20)"),
            ("ultima_visita", "DATETIME"),
        ]:
            if col not in existentes_cli:
                conn.execute(sa.text(f"ALTER TABLE clientes ADD COLUMN {col} {tipo}"))
                conn.commit()
        conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_clientes_zona_id ON clientes (zona_id)"))
        conn.execute(sa.text("CREATE INDEX IF NOT EXISTS ix_clientes_subzona_id ON clientes (subzona_id)"))
        conn.execute(sa.text(
            "CREATE INDEX IF NOT EXISTS ix_clientes_zona_sub_orden ON clientes (zona_id, subzona_id, orden)"
        ))
        conn.commit()
        existentes_zonas = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(zonas)"))]
        if "codigo" not in existentes_zonas:
            conn.execute(sa.text("ALTER TABLE zonas ADD COLUMN codigo VARCHAR(3)"))
            conn.commit()
        conn.execute(sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS ix_zonas_codigo_unique "
            "ON zonas (codigo) WHERE codigo IS NOT NULL"
        ))
        conn.commit()
        if "unidades_por_bulto" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN unidades_por_bulto INTEGER NOT NULL DEFAULT 1"))
            conn.commit()
        if "grupo_bulto_id" not in existentes_prod:
            conn.execute(sa.text("ALTER TABLE productos ADD COLUMN grupo_bulto_id INTEGER"))
            conn.execute(sa.text(
                "CREATE INDEX IF NOT EXISTS ix_productos_grupo_bulto_id "
                "ON productos (grupo_bulto_id)"
            ))
            conn.commit()
        existentes_rep = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(repartos)"))]
        if "origen" not in existentes_rep:
            conn.execute(sa.text("ALTER TABLE repartos ADD COLUMN origen VARCHAR(20) NOT NULL DEFAULT 'REPARTO'"))
            conn.commit()
        existentes_rp = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(reparto_pedidos)"))]
        if existentes_rp and "entregado_en" not in existentes_rp:
            conn.execute(sa.text("ALTER TABLE reparto_pedidos ADD COLUMN entregado_en DATETIME"))
            conn.commit()
        existentes_cr = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(cajas_reparto)"))]
        if "monto_inicial" not in existentes_cr:
            conn.execute(sa.text("ALTER TABLE cajas_reparto ADD COLUMN monto_inicial FLOAT NOT NULL DEFAULT 0.0"))
            conn.commit()
        existentes_ped = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(pedidos)"))]
        if "idempotency_key" not in existentes_ped:
            conn.execute(sa.text("ALTER TABLE pedidos ADD COLUMN idempotency_key VARCHAR(64)"))
            conn.execute(sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_pedidos_idempotency_key "
                "ON pedidos (idempotency_key)"
            ))
            conn.commit()
        if "descuento_detalle" not in existentes_ped:
            conn.execute(sa.text("ALTER TABLE pedidos ADD COLUMN descuento_detalle JSON"))
            conn.commit()
        if "remito_impreso" not in existentes_ped:
            conn.execute(sa.text(
                "ALTER TABLE pedidos ADD COLUMN remito_impreso BOOLEAN NOT NULL DEFAULT 0"
            ))
            conn.commit()
        if "anticipo" not in existentes_ped:
            conn.execute(sa.text("ALTER TABLE pedidos ADD COLUMN anticipo FLOAT NOT NULL DEFAULT 0"))
            conn.commit()
        existentes_cli_idem = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(clientes)"))]
        if "idempotency_key" not in existentes_cli_idem:
            conn.execute(sa.text("ALTER TABLE clientes ADD COLUMN idempotency_key VARCHAR(64)"))
            conn.execute(sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_clientes_idempotency_key "
                "ON clientes (idempotency_key)"
            ))
            conn.commit()
        # visitas_cliente: ruta de autoventa + clave de idempotencia (reintentos
        # offline no duplican la visita) y fecha capturada en el teléfono.
        existentes_vis = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(visitas_cliente)"))]
        if existentes_vis:
            if "reparto_id" not in existentes_vis:
                conn.execute(sa.text("ALTER TABLE visitas_cliente ADD COLUMN reparto_id INTEGER"))
                conn.commit()
            if "idempotency_key" not in existentes_vis:
                conn.execute(sa.text("ALTER TABLE visitas_cliente ADD COLUMN idempotency_key VARCHAR(64)"))
                conn.commit()
            # Índices también para bases migradas (en bases nuevas los crea el modelo).
            conn.execute(sa.text(
                "CREATE INDEX IF NOT EXISTS ix_visitas_cliente_reparto_id "
                "ON visitas_cliente (reparto_id)"
            ))
            conn.execute(sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS ix_visitas_cliente_idempotency_key "
                "ON visitas_cliente (idempotency_key)"
            ))
            conn.commit()
    finally:
        conn.close()


def _backfill_vinculos_proveedor():
    """Vincula productos con los proveedores de sus compras recibidas.

    Idempotente: sólo inserta las combinaciones que todavía no existen. Así lo
    comprado antes de que existiera el auto-vínculo también aparece en la ficha
    del producto y en el reporte por proveedor.
    """
    from app.database import engine
    import sqlalchemy as sa
    conn = engine.connect()
    try:
        conn.execute(sa.text(
            "INSERT INTO producto_proveedor "
            "(producto_id, proveedor_id, activo, es_principal, created_at, updated_at) "
            "SELECT DISTINCT ci.producto_id, c.proveedor_id, 1, 0, "
            "       CURRENT_TIMESTAMP, CURRENT_TIMESTAMP "
            "FROM compra_items ci JOIN compras c ON c.id = ci.compra_id "
            "WHERE c.estado IN ('recibida', 'parcial') "
            "  AND NOT EXISTS (SELECT 1 FROM producto_proveedor pp "
            "                  WHERE pp.producto_id = ci.producto_id "
            "                    AND pp.proveedor_id = c.proveedor_id)"
        ))
        conn.commit()
    finally:
        conn.close()


def _migrate_lotes_iniciales():
    """Crea un 'Lote inicial' para cada producto con stock > 0 que aún no tenga lotes.

    Esto preserva el stock existente al activar el sistema de lotes: las ventas
    futuras consumirán primero de este lote (sin vencimiento → FEFO lo manda al
    final), y al recibir nueva mercadería se crearán lotes frescos con vencimiento
    que tendrán prioridad en el despacho.
    """
    from app.database import SessionLocal
    from app.models.producto import Producto
    from app.models.lote import Lote
    from datetime import datetime, timezone, timedelta

    db = SessionLocal()
    try:
        productos_con_stock = (
            db.query(Producto)
            .filter(Producto.activo == True, Producto.stock_actual > 0)
            .all()
        )
        creados = 0
        for prod in productos_con_stock:
            tiene_lotes = db.query(Lote).filter(Lote.producto_id == prod.id).first()
            if tiene_lotes:
                continue
            fecha_vto = prod.fecha_vencimiento
            db.add(Lote(
                producto_id=prod.id,
                codigo_lote="INICIAL",
                cantidad_inicial=prod.stock_actual,
                cantidad_actual=prod.stock_actual,
                costo=prod.precio_costo,
                activo=True,
                notas="Lote creado automáticamente al activar el sistema de lotes/FEFO.",
                fecha_vencimiento=fecha_vto,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            ))
            creados += 1
        if creados:
            db.commit()
            print(f"[Lotes] {creados} lote(s) inicial(es) creado(s) para stock preexistente")
    except Exception as e:
        print(f"[Lotes] Error al crear lotes iniciales: {e}")
        db.rollback()
    finally:
        db.close()


def _seed_denominaciones():
    """Crea las denominaciones de efectivo por defecto si la tabla está vacía."""
    from app.database import SessionLocal
    from app.services import denominacion_service

    db = SessionLocal()
    try:
        creadas = denominacion_service.asegurar_defaults(db)
        if creadas:
            print(f"[Denominaciones] {creadas} denominación(es) por defecto creada(s)")
    except Exception as e:
        print(f"[Denominaciones] Error al crear denominaciones por defecto: {e}")
        db.rollback()
    finally:
        db.close()


def _seed_producto_recarga():
    """Crea el producto de servicio de recarga si todavía no hay ninguno.

    Es idempotente: solo corre la primera vez (o si el usuario lo borró).
    El precio de venta real lo calcula el POS como base + adicional, así que
    el precio del producto es solo un valor de referencia.
    """
    from app.database import SessionLocal
    from app.models.producto import Producto

    db = SessionLocal()
    try:
        if db.query(Producto).filter(Producto.es_recarga == True).first():
            return
        db.add(Producto(
            codigo_barras="REC-SUBE",
            nombre="Recarga SUBE",
            descripcion="Carga de saldo. Se cobra base + adicional; el dinero sale de la cuenta digital configurada.",
            precio_venta=1100,
            precio_costo=1000,
            stock_actual=0,
            controla_stock=False,
            es_recarga=True,
            fuente="sistema",
        ))
        db.commit()
        print("[Recargas] Producto 'Recarga SUBE' creado")
    except Exception as e:
        print(f"[Recargas] Error al crear el producto de recarga: {e}")
        db.rollback()
    finally:
        db.close()


def _seed_lista_precio_general():
    """Crea la lista de precios default y backfillea los precios desde `precio_venta`.

    Idempotente: si la lista ya existe no la duplica, y sólo inserta los precios
    de los productos que todavía no tienen uno en esa lista.
    """
    from app.database import SessionLocal
    from app.models.lista_precio import ListaPrecio, PrecioProducto
    from app.models.producto import Producto

    db = SessionLocal()
    try:
        lista = db.query(ListaPrecio).filter(ListaPrecio.es_default == True).first()
        if lista is None:
            lista = ListaPrecio(nombre="Lista general", es_default=True, activo=True)
            db.add(lista)
            db.commit()
            db.refresh(lista)

        existentes = {
            row[0]
            for row in db.query(PrecioProducto.producto_id)
            .filter(PrecioProducto.lista_precio_id == lista.id)
            .all()
        }
        creados = 0
        for prod in db.query(Producto).filter(Producto.precio_venta.isnot(None)).all():
            if prod.id in existentes:
                continue
            db.add(PrecioProducto(
                producto_id=prod.id,
                lista_precio_id=lista.id,
                precio_unidad=prod.precio_venta,
                precio_bulto=None,
                activo=True,
            ))
            creados += 1
        if creados:
            db.commit()
            print(f"[Precios] {creados} precio(s) backfilleado(s) en la lista '{lista.nombre}'")
    except Exception as e:
        print(f"[Precios] Error al sembrar la lista general: {e}")
        db.rollback()
    finally:
        db.close()


def _start_backup_scheduler():
    """Inicia el scheduler de backups automáticos si está configurado."""
    from app.config import settings
    interval = settings.BACKUP_INTERVAL_MIN
    if interval <= 0:
        return
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from app.services.backup_service import backup_automatico
        scheduler = BackgroundScheduler()
        scheduler.add_job(backup_automatico, "interval", minutes=interval, id="backup_auto")
        scheduler.start()
        print(f"[Backup] Scheduler iniciado: cada {interval} minuto(s)")
    except ImportError:
        print("[Backup] APScheduler no disponible. Instalá: pip install apscheduler")
    except Exception as e:
        print(f"[Backup] Error al iniciar scheduler: {e}")


def _start_avisos_scheduler():
    """Chequea cada 10 minutos si hay que mandar el aviso diario de stock bajo.

    No se engancha a una hora fija del scheduler: el chequeo mira la config
    (habilitado y hora) en cada vuelta, así se puede cambiar en Ajustes sin
    reiniciar, y si el servicio estaba caído a la hora pierde, lo manda después.
    """
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from app.services.avisos_service import chequear_aviso_diario, CHEQUEO_CADA_MIN
        scheduler = BackgroundScheduler()
        scheduler.add_job(chequear_aviso_diario, "interval", minutes=CHEQUEO_CADA_MIN, id="aviso_stock_telegram")
        scheduler.start()
        print(f"[Avisos] Scheduler iniciado: chequeo de stock bajo cada {CHEQUEO_CADA_MIN} minuto(s)")
    except ImportError:
        print("[Avisos] APScheduler no disponible. Instalá: pip install apscheduler")
    except Exception as e:
        print(f"[Avisos] Error al iniciar scheduler: {e}")


def _start_salud_scheduler():
    """Chequea cada 30 minutos que los respaldos existan y abran.

    Si algo falla (sin respaldo fresco, copia dañada, R2 sin subir) manda un
    aviso por Telegram con guarda de 12 h. Cuando todo anda bien manda el
    resumen del día a la noche: sirve para saber que el canal de avisos vive,
    no sólo para enterarse cuando se rompe.

    La primera vuelta sale a los 3 minutos del arranque, así una máquina que
    volvió de una caída larga avisa apenas levanta.
    """
    from datetime import datetime, timedelta, timezone
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from app.services.salud_service import chequear_salud, CHEQUEO_CADA_MIN
        scheduler = BackgroundScheduler()
        scheduler.add_job(
            chequear_salud, "interval", minutes=CHEQUEO_CADA_MIN, id="salud_respaldos",
            next_run_time=datetime.now(timezone.utc) + timedelta(minutes=3),
        )
        scheduler.start()
        print(f"[Salud] Scheduler iniciado: chequeo de respaldos cada {CHEQUEO_CADA_MIN} minuto(s)")
    except ImportError:
        print("[Salud] APScheduler no disponible. Instalá: pip install apscheduler")
    except Exception as e:
        print(f"[Salud] Error al iniciar scheduler: {e}")


def _start_telegram_bot_scheduler():
    """Bot interactivo de Telegram: polling cada 3 s si está habilitado."""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from app.services.telegram_bot_service import chequear_mensajes, CHEQUEO_CADA_SEG
        scheduler = BackgroundScheduler()
        scheduler.add_job(
            chequear_mensajes, "interval", seconds=CHEQUEO_CADA_SEG, id="telegram_bot_polling",
        )
        scheduler.start()
        print(f"[TelegramBot] Scheduler iniciado: polling cada {CHEQUEO_CADA_SEG} s")
    except ImportError:
        print("[TelegramBot] APScheduler no disponible. Instalá: pip install apscheduler")
    except Exception as e:
        print(f"[TelegramBot] Error al iniciar scheduler: {e}")


def _start_telegram_alertas_scheduler():
    """Alertas proactivas de Telegram cada 30 min."""
    try:
        from apscheduler.schedulers.background import BackgroundScheduler
        from datetime import timedelta
        from app.services.telegram_bot_service import chequear_alertas_proactivas
        scheduler = BackgroundScheduler()
        scheduler.add_job(chequear_alertas_proactivas, "interval", minutes=30, id="telegram_alertas")
        scheduler.start()
        print("[TelegramAlertas] Scheduler iniciado: cada 30 min")
    except ImportError:
        print("[TelegramAlertas] APScheduler no disponible.")
    except Exception as e:
        print(f"[TelegramAlertas] Error: {e}")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
