# Plan maestro — ApexERP Mayorista

> **Fecha de corte:** 15/12/2026 · último commit `d7606a84`
> **Propósito:** estado real y roadmap priorizado de **toda la app** (ERP base + adaptación mayorista + Autoventa + operación). Consolida los planes dispersos; el detalle de cada tema vive en los documentos de la sección "Fuentes".

## Fuentes de este plan

| Documento | Qué aporta |
|---|---|
| `FASE_MAYORISTA.md` | Plan original mayorista: modelo de datos, fases M0–M7, futuras M8–M9 y decisiones de negocio cerradas |
| `PROMPT_AUTOVENTA_UI.md` | Contrato y alcance de Autoventa móvil: UI, impresora Bluetooth, offline fase 1 y grupos de bulto (§13–§14) |
| `PENDIENTES.md` | Changelog e backlog detallado del ERP base (alta/media/baja prioridad, Fase G, multi-cliente, ideas) |
| `FASE_G_CONTINUIDAD.md` | Plan de failover principal → secundaria → retorno (G1–G6) |
| `MULTITENANT.md` / `DEPLOY.md` | Venta del ERP a terceros (Docker multi-instancia, licencias) y operación |
| `PROMPT_UI_PEDIDO.md` | Rediseño de toma de pedido, subzonas, código de cliente, habitual y WhatsApp |

---

## 1. Visión y arquitectura

- **Qué es:** ERP para comercio/distribuidora mayorista con POS, caja, stock por lotes, compras, proveedores, clientes, cuenta corriente, facturación ARCA/AFIP, MercadoPago, ofertas, etiquetas, reportes y operación de calle (preventa, reparto, Autoventa).
- **Backend:** FastAPI + SQLAlchemy sobre **SQLite** (WAL + `busy_timeout`). Sin Alembic: migraciones aditivas a mano en `app/main.py::_migrate_new_columns()`.
- **Frontend:** Vue 3 + Vite + Tailwind + Pinia. PWA con service worker; 32 vistas, incluidas pantallas mobile-first (`meta.bare`) para piso y calle.
- **Tenencia:** **multi-instancia** (un contenedor + una SQLite por cliente). **No** se usa `tenant_id`. Las sucursales son una división interna de un mismo cliente.
- **Offline:** POS/caja con cola local e idempotencia (fases D/E); Autoventa con cache IndexedDB, cola local y sincronización al reconectar.
- **Build/deploy:** `frontend/dist` se versiona en el repo (build + commit). Backend en `127.0.0.1:8000` en desarrollo; en producción systemd (principal) con Litestream hacia R2.

---

## 2. Estado actual por área

Leyenda: ✅ completo · 🟡 parcial · ⏳ pendiente

### 2.1 ERP base

| Módulo | Estado | Notas |
|---|---|---|
| Productos, categorías, sectores, ofertas, etiquetas | ✅ | Búsqueda, filtros, alta/edición, etiquetas con bandeja de sugerencias, agrupación por etiqueta |
| Imágenes de producto | ✅ | Subida desde el ABM de Productos (`POST /api/productos/{id}/imagen`, JPG/PNG/WebP/GIF hasta 5 MB), URL externa opcional, preview y quitar; se guardan en `data/productos_imagenes` con nombre **SHA-256 del contenido** (imágenes idénticas compartidas entre presentaciones se guardan una sola vez y comparten URL cacheable), se sirven en `/media/productos/...` con `Cache-Control: immutable` (más cache del service worker) y se muestran en tabla, detalle y cards de Autoventa. **Click en la miniatura de la tabla** abre directamente el selector para cambiar la imagen sin abrir el modal |
| POS (`POSView`) y Cobro Móvil | ✅ | Medios de pago, descuentos, tickets en pantalla/preview; offline nivel 1–3 (catálogo, cobro, caja) con cola e idempotencia |
| Caja central, arqueo, denominaciones, historial | ✅ | Apertura con efectivo contado, cierre por medio, egresos externos, historial corregido con hora AR. **Cajas en la calle**: panel de cajas de ruta abiertas (Autoventa de preventistas y repartos) con fondo, cobros por medio y rendición desde la caja central (`GET /api/caja-reparto/abiertas`, `POST /api/caja-reparto/reparto/{id}/cerrar`); bloqueo del cierre central si quedan cajas de ruta sin rendir; encargado/cajero pueden operar caja y ver historial; al cerrar no se fuerza logout |
| Stock por lotes + FEFO | ✅ | Ledger de movimientos, lotes, vencimientos; FEFO opcional para el piloto |
| Compras y proveedores | ✅ | Recepción, pago desde caja, proveedor al vuelo, comparación de precios, PDF de reposición |
| Clientes y cuenta corriente | ✅ | Límite de crédito, saldos, teléfono `+549`, WhatsApp, zonas/subzonas, código de cliente. **Cobrar deuda** puede registrar el ingreso en la caja central (medio de pago + `registrar_en_caja`; si la caja está cerrada solo baja la deuda) |
| Facturación ARCA/AFIP y MercadoPago | ✅ | Facturación electrónica y QR/Smart Point; falta endurecer clave privada AFIP y ciudad MP |
| Notificaciones y avisos Telegram | ✅ | Campana con dedup y aviso diario de stock bajo |
| Auditoría, usuarios, permisos, licencias | ✅ | Roles base + nuevos roles mayorista; protecciones de admin y licencia vigente |
| Recategorización con IA | ✅ | Panel, escaneo incremental y precisión medida (~85 %) |
| Respaldos y salud | ✅ | Snapshot local cada 15 min, R2 cada hora, chequeo de integridad y alertas Telegram |
| Reportes | 🟡 | En pantalla; falta exportación CSV/PDF |
| Impresión de tickets | 🟡 | Preview 80/58 mm; Autoventa imprime por Bluetooth ESC/POS (58/80 mm, acentos CP850, cola de pendientes y fallback por diálogo del sistema para USB/red/PDF) y tiene impresión de prueba; falta PDF descargable y térmica en POS/Cobro |
| Menú / navegación MVP | 🟡 | Ocultas las pestañas minoristas (Calendario, Recategorizar, Etiquetas, Precios Online y Vista Móvil: Cobro Móvil, Cargar Mercadería, Control Stock, Sectores) desde una lista central reversible; rutas conservadas. **POS de Ventas desactivado** (`POS_HABILITADO=false` en `frontend/src/config/features.js`: oculto del menú/atajos/Ajustes/paleta y `/pos` redirige a `/dashboard`) y **calculadora flotante apagada** (`CALCULADORA_HABILITADA=false`, pendiente de detalles). Código conservado para reactivar con un flag |
| Pipeline de pedidos (Kanban) | ✅ | Vista `/pipeline` estilo CRM: columnas por estado, KPIs, filtros (todos/míos/atrasados/colgados), búsqueda, zona, drag & drop y panel de detalle. Movimientos directos validados: confirmar (con warnings de ATP/crédito), preparar, volver a confirmado y anular; `EN_RUTA`/entrega se gestionan en Repartos/Hoja de Ruta. Endpoints `GET /api/pedidos/pipeline` y `POST /api/pedidos/{id}/estado` |

### 2.2 Adaptación mayorista (FASE_MAYORISTA.md)

| Fase | Estado | Entregado |
|---|---|---|
| M0 — Modelo base | ✅ | Tablas nuevas (`listas_precio`, `precio_productos`, `zonas`, `pedidos`, `pedido_items`, `visita_clientes`, `repartos`, `reparto_pedidos`, `comprobantes`, `devoluciones`), columnas y seeds |
| M1 — Precios unidad/bulto y listas | ✅ | Lista general default, `precio_unidad`/`precio_bulto`, venta por bulto, aumento masivo con preview |
| M2 — Zonas y clientes geolocalizados | ✅ | CRUD de zonas y subzonas, clientes con zona/día/frecuencia/lista, filtros y reasignación |
| M3 — Pedidos de preventa | ✅ | Pedido + ítems, estados, ATP (`comprometido`/`disponible`), promociones, visita cliente, pedidos colgados, UI de toma de pedido |
| M4 — Reparto y consolidado de carga | ✅ | Armado por zona/día o manual, consolidado por producto/lote/rubro, aviso de faltantes |
| M5 — Documentos y entrega | ✅ | Consolidado, boleta y remito PDF; entrega total/parcial/rechazo; caja de reparto y rendición; devoluciones/canje |
| M6 — Mapa y offline | 🟡 | Offline de **Autoventa** y de **Nuevo Pedido** (preventa) hecho; faltan mapa de cartera, navegación de hoja de ruta y definir entrega offline de Hoja de Ruta |
| M7 — Portal del cliente | ⏳ | No iniciado |
| M8 — Multi-depósito y traspasos | ⏳ | Futuro (fuera del MVP) |
| M9 — Optimización de recorrido | ⏳ | Futuro (fuera del MVP) |

### 2.3 Autoventa móvil

| Funcionalidad | Estado |
|---|---|
| Backend venta directa + caja/ruta flotante + ticket config | ✅ (`9853d7a2`, `9c80d268`) |
| Pantalla mobile-first (buscador, slider categorías, filtros/orden, stepper, carrito, pago, cierre de ruta) | ✅ (`ae7e87dc`) |
| Impresora térmica Bluetooth 58/80 mm (Web Bluetooth + ESC/POS, cola, fallback sistema) | ✅ | Chunks BLE de 20 bytes, CP850 y doble altura sin desborde; impresión de prueba; tickets pendientes se imprimen al conectar; fallback por diálogo del sistema en TicketPreview |
| Selector de cliente siempre visible con filtro por zona | ✅ (`29ee784d`) |
| Búsqueda y paginación server-side de clientes y catálogo | ✅ (`ccdfbb85`) |
| Modo offline fase 1: cache IndexedDB, cola local, precios congelados, alta de cliente offline, ticket provisional, sync idempotente, `forzar_stock`, cierre de ruta bloqueado con pendientes | ✅ (`926bdba6`) |
| Grupos de bulto combinables (muchos-a-uno) en catálogo, carrito, venta, ticket/boleta y offline | ✅ (`9fd91c6a`, `f47d985a`) |
| Shell e integración visual con el resto de la app | ✅ | En mobile sigue full-screen (`bare`); en desktop se muestra dentro del shell (sidebar + header + footer) con hero, bento (caja/catálogo/carrito), rail segmentado, grilla 3–4 columnas y barra de carrito sticky, alineado al estilo del Pipeline |
| Catálogo visible sin cliente | ✅ | Antes de elegir cliente muestra los productos con precios de la lista general y stock (`GET /api/pedidos/catalogo` con `cliente_id` opcional), con aviso “lista general”; al tocar Agregar abre el selector de cliente. Al elegir cliente recarga con su lista y reprecía el carrito |
| Cobro de saldos pendientes en ruta | ✅ | Con cliente con deuda, botón **Cobrar saldo** en la barra del cliente y en el carrito: monto parcial o total, medio de pago, baja `Cliente.saldo_cta_corriente`, suma a la `CajaReparto` de la ruta (se rinde contra la caja central) y queda auditado. `POST /api/autoventa/cobro-saldo` idempotente + tabla `cobros_saldo`; online (sin cola offline por ahora). En **Clientes → Cobrar deuda** se puede marcar “Registrar ingreso en caja central” con medio de pago |
| Limitaciones conocidas | Cache offline se actualiza manualmente; si la ruta se cerró en otro dispositivo la venta queda en revisión; no hay botón para descartar venta encolada |

### 2.4 Precios y bultos

- **Precios:** `Producto.precio_venta` como base y `PrecioProducto` por lista (`precio_unidad`, `precio_bulto`). El piloto usa una sola lista (Lista general); la infraestructura admite varias.
- **Regla de resolución:** precio de la lista del cliente/lista default → fallback `precio_venta`. Bulto sin `precio_bulto` = `precio_unidad × unidades_por_bulto`.
- **Aumento masivo +X%:** preview obligatoria y aplicación a todos los productos activos con precio, tengan o no fila en la lista.
- **Fix 15/12/2026:** editar Precio Venta sincroniza el precio de unidad de la lista cuando antes lo espejaba; editar unidad o bulto ya no pisa el otro; la respuesta del `PUT` trae los precios guardados; la tabla de Productos muestra el precio efectivo; el aumento masivo ya no ignora productos sin fila.
- **Grupos de bulto combinables:** `grupos_bulto` (`nombre`, `unidades_por_bulto`, `activo`) + `productos.grupo_bulto_id` (muchos-a-uno). Pantalla `/grupos-bulto` (admin/encargado) con asignación en bloque y búsqueda.
- **Cálculo mixto:** los productos del grupo suman unidades; **bultos completos a precio bulto + resto a unidad**; las unidades del bulto se prorratean proporcionalmente entre las líneas; `precio_bulto_unidad = precio_bulto / unidades_por_bulto`. El descuento se guarda a nivel venta con detalle JSON (`descuento_detalle`) y se refleja en ticket y boleta.
- **Alcance:** integrado en **Autoventa** (online y offline). **No** integrado aún en POS ni PedidoNuevo; `bulto_service` y los campos del catálogo quedan listos para reutilizar.

### 2.5 Datos del piloto (estado al 15/12/2026)

- **51 productos** en total: “Recarga Sube” + **50 productos** cargados el 11/12/2026 en 6 categorías nuevas:
  - Agua (2), Alfajores (10), Papas Clásicas (10), Línea Especial (3), Saborizadas (12), Otros Snacks (13).
- Cargados con precio 0, stock 0, `unidades_por_bulto` de la tabla (`-` → 1) y **sin grupo de bulto**.
- Los nombres/marcas se normalizan a title case en el modelo (“500 ml” → “500 Ml”, “g” → “G”).
- Solo 2 productos tienen precios de prueba cargados (Mega Negro 100 G y Triplazo Choc./Limón 100 G). **Falta carga real de precios unidad/bulto, stock y grupos.**
- El script de carga idempotente quedó en `C:\Users\maxib\AppData\Local\Temp\opencode\cargar_productos.py`.

### 2.6 Operación e infraestructura

- **Respaldos:** locales cada 15 min + R2 cada hora; `salud_service` valida frescura e integridad y alerta por Telegram.
- **Fase G (continuidad):** G2 (Litestream) hecho; G1 (Cloudflare DNS TTL 5 min + Worker) y G3–G6 (secundaria, vigilante/salto, retorno 06:00, ensayo) pendientes.
- **Multi-cliente:** andamiaje Docker/licencias/scripts ensayado; falta VM dedicada para clientes y primer cliente real.
- **Seguridad (Tramo C, 29/12/2026):** `JWT_SECRET` real en `EnvironmentFile` 600 (prod verificado; `setup-oracle.sh` corregido). La clave privada AFIP ya no se guarda en la DB: se descarga al generar el CSR y, para AFIP directo, se lee del archivo apuntado por `AFIP_KEY`.

---

## 3. Roadmap priorizado

### P0 — Inmediato / operativo (esta semana)

1. **Completar datos del piloto**
   - Cargar precio unidad, precio bulto y stock real de los 50 productos.
   - Revisar los 2 productos con precios de prueba (el bulto quedó más barato que la unidad; confirmar valores reales).
   - Crear grupos en `/grupos-bulto` (ej. Alfajores, Papas) y asignar productos.
   - *DoD:* catálogo de Autoventa con precios/stock reales y al menos un grupo combinable probado de punta a punta.
2. **Seguridad de producción — ✅ hecho (Tramo C, 29/12/2026)**
   - `JWT_SECRET` real en `EnvironmentFile` 600; `setup-oracle.sh` corregido y prod verificado (secreto de 64 hex fuera del unit y del repo).
   - Clave privada AFIP fuera de la DB (descarga única al generar CSR; `AFIP_KEY` en el servidor para AFIP directo). Ver `PENDIENTES.md` → Tramo C.
3. **Verificación manual en dispositivo real**
   - Autoventa offline con wifi apagado: preparar cache, vender, imprimir ticket provisional por Bluetooth, reconectar y sincronizar sin duplicar.
   - *DoD:* venta y cliente offline suben una sola vez y el cierre de ruta queda habilitado.

### P1 — Cerrar el producto mayorista / Autoventa (MVP completo)

1. **M6 — Mapa y offline de pedidos**
   - ✅ (29/12/2026, Tramo B) Cola offline de pedidos de preventa en **Nuevo Pedido**: cartera/catálogos en IndexedDB, carrito local, `POST /api/pedidos/offline` idempotente con precios congelados y visita real, visitas sin compra encoladas, indicador global. Ver `PENDIENTES.md` → Tramo B.
   - ⏳ Mapa de cartera del preventista y hoja de ruta numerada del repartidor; botón “ir” a Google Maps/Waze.
   - ⏳ Decidir si la entrega offline de Hoja de Ruta entra en la próxima etapa.
   - *DoD pendiente:* mapa usable en 360 px y definir alcance de Hoja de Ruta offline.
2. **Grupos de bulto y precios por bulto en POS y PedidoNuevo**
   - Reutilizar `bulto_service`, campos de catálogo y lógica de descuento ya probada en Autoventa.
   - Adaptar carrito/ticket de POS y PedidoNuevo para mostrar progreso de grupo y descuento.
   - *DoD:* misma compra mixta da el mismo total en Autoventa, POS y PedidoNuevo; tests de regresión.
3. **Imprenta y documentos**
   - PDF descargable de ticket, impresión térmica ESC/POS en POS/Cobro Móvil, formato fiscal simplificado cuando corresponda.
   - *DoD:* ticket descargable/imprimible sin depender de la ventana del navegador.
4. **Reportes exportables CSV/PDF**
   - Exportar los reportes existentes de `/reportes`.
   - *DoD:* descarga con los mismos filtros de pantalla.
5. **Historial de precios (opcional recomendado)**
   - Guardar mínimo de historial por producto/lista para explicar cambios y aumentos.
   - *DoD:* consulta de último cambio por producto y por aumento masivo.

### P2 — Backlog activo del ERP base (detalle en `PENDIENTES.md`)

| Prioridad | Ítem | Estado / próximo paso |
|---|---|---|
| Alta | **Ítem B — cambio de mercadería sobre venta cobrada** | Planificado: devolver ítems a stock (FEFO inverso), rehacer venta y marcar evento; botón “Editar” de Ventas apagado a propósito |
| Alta | **Ítem 16 — beneficio de compra del empleado** | Diseño acordado: % máximo por compra + tope mensual, general o por rubros, botón “Al costo”, validación en backend; tocar POS y Cobro Móvil |
| Alta | **MercadoPago: ciudad por provincia** | Segundo select dependiente de provincia (MP rechaza `city_name` inválido) |
| Alta | **Seguridad clave privada AFIP** | ✅ Ya no se guarda en DB ni usa key hardcodeada: descarga única al generar CSR y `AFIP_KEY` (archivo en servidor) para AFIP directo |
| Media | **Sincronizar `stock_actual` con lotes** | ✅ `scripts/sincronizar_stock.py` (dry-run por defecto, `--aplicar`) |
| Media | **Compras: producto similar/discontinuo** | Reemplazo al recibir, ítems “no enviado/discontinuo” |
| Media | **Etiquetas: sugerencias automáticas de grupos con IA** | Propone variantes por nombre/marca/categoría/tamaño; nunca crea solo |
| Media | **Agrupar bajo stock por proveedor** | En campana y detalle del Dashboard, pensado para armar compra |
| Media | **Impresión de tickets** (detalle) | PDF descargable + térmica + formato fiscal simplificado (ver P1) |
| Baja | **Ítems de higiene** | `auditoria.venta_id` histórico, rotación R2, multi-sucursal efectiva |

### P3 — Infraestructura, continuidad y escala

1. **Fase G — continuidad automática**
   - G1: Cloudflare DNS TTL 5 min + Worker de mantenimiento + UptimeRobot como segunda alerta.
   - G3: segunda VM Oracle `e2.micro` en Santiago con `ROL_SERVIDOR=principal|secundaria` (secundaria no cobra).
   - G4: vigilante + salto automático con restauración Litestream, DNS y aviso Telegram.
   - G5: retorno programado 06:00 AR con verificación de integridad y conteo de ventas.
   - G6: ensayo real de caída.
   - *Regla:* una sola base a la vez; la cola offline es el salvavidas.
2. **Multi-cliente / venta a terceros**
   - Definir VM dedicada para clientes, build multi-arch si es ARM, primer cliente real.
3. **APK (Fase F) con Capacitor** para tablets/mostrador cuando se pida instalación sin navegador; antes confirmar si usan tablets o PCs.
4. **Deuda técnica estructural**
   - Sacar `frontend/dist` del repo y buildear en deploy (hoy se versiona).
   - Migrar a Postgres/Alembic solo si se comparte base; mientras tanto una SQLite por cliente.
   - Instalador Windows (.exe), dashboard multi-negocio, revisar migración de `Float` a `Decimal` (no ahora: rompe POS/caja/AFIP).
   - Multi-sucursal real (cada caja/usuario ve su sucursal).
   - Mover catálogo local del POS a IndexedDB si crece (hoy localStorage; Autoventa ya usa IndexedDB con fallback).

### P4 — Crecimiento (no arrancar sin pedido explícito)

- **M7 — Portal del cliente:** login de cliente, catálogo con su lista, carrito con mínimo, checkout y seguimiento; entra al mismo flujo de pedidos.
- **M8 — Multi-depósito y traspasos:** stock por depósito/lote, movimientos atómicos de traspaso.
- **M9 — Optimización de recorrido:** orden óptimo de paradas (OSRM+VROOM o Google Directions).
- **Backlog sin priorizar:** catálogo central cross-tenant, balanza/lector USB, app mobile del dueño, importar/exportar productos Excel, auditoría de carritos sospechosos, fuentes de Precios Online, etc.

---

## 4. Decisiones cerradas (no reabrir sin motivo)

- **Tenencia:** multi-instancia (un contenedor + una SQLite por cliente), nunca `tenant_id` en la base operativa.
- **Mayorista:** preventa y Autoventa oportunista conviven; pedido confirmado **no** descuenta stock ni toca caja (reserva vía ATP `comprometido`), descuenta al entregar generando `Venta`.
- **Precios:** finales con IVA incluido; la discriminación se resuelve al facturar según condición IVA del cliente. Una lista para el piloto, infraestructura multi-lista disponible.
- **Oversell y crédito:** advertir pero permitir por defecto (configurable a bloquear); `disponible = stock_actual − comprometido`.
- **Entrega:** total/parcial/rechazo, devoluciones/canje con destino `STOCK` o `MERMA`; caja de reparto por repartidor/día que rinde contra caja de sucursal.
- **Piloto:** una sucursal/depósito; FEFO/vencimientos disponibles pero opcionales; cheques solo como medio registrado sin cartera.
- **Grupos de bulto:** muchos-a-uno; un grupo por producto; precio bulto por unidad de cada producto; bultos completos + resto a unidad; prorrateo proporcional entre líneas; descuento a nivel venta + detalle JSON; gestión por pantalla dedicada.
- **Offline:** precios congelados, `idempotency_key`, clientes offline encolados antes de la venta, stock insuficiente se registra con warning (`forzar_stock=true`), cierre de ruta bloqueado con ventas pendientes.
- **Dinero:** se mantiene `Float` con redondeo a 2 decimales; no migrar a `Decimal` sin plan específico.

---

## 5. Riesgos y deuda técnica

| Riesgo / deuda | Impacto | Mitigación / acción |
|---|---|---|
| 3 tests preexistentes fallando por fechas hardcodeadas (`test_caja_reportes_historial`, `test_planes_licencia`, `test_salud_backup`) | Ruido en la suite | No confundir con regresiones; corregir cuando se toque cada módulo |
| `frontend/dist` versionado | Commits grandes y conflictos | Evaluar sacarlo del repo y buildear en deploy |
| Escritor único SQLite | Contención con varios preventistas/repartos | WAL + `busy_timeout`; transacciones cortas; medir antes de escalar |
| Sin Alembic | Migraciones manuales riesgosas | Backup + `PRAGMA integrity_check` antes de tocar base del piloto; Postgres/Alembic si se comparte base |
| `stock_actual` desincronizado de lotes en prod | Stock visible incorrecto | Script `scripts/sincronizar_stock.py` con dry-run por defecto y `--aplicar` |
| `JWT_SECRET` predecible en prod | Seguridad de sesiones | Resuelto en prod (EnvironmentFile 600, secreto real); `setup-oracle.sh` corregido |
| Clave privada AFIP en DB con key hardcodeada | Seguridad fiscal | Resuelto: no se persiste; descarga única al generar CSR y `AFIP_KEY` en el servidor |
| Grupos de bulto solo en Autoventa | Inconsistencia entre canales | Integrar en POS y PedidoNuevo (P1) |
| Cache offline de Autoventa manual | Precios/grupos viejos sin red | Re-preparar offline tras cambios de catálogo/precios/grupos; evaluar refresco automático |
| Nombres de productos normalizados a title case | “500 Ml”, “G” en etiquetas/tickets | Aceptado por protocolo del modelo; editar normalizador si el negocio pide otra grafía |
| Documentos de plan dispersos / `PENDIENTES.md` desactualizado | Pérdida de contexto | Este archivo es el índice maestro; actualizar ambos al cerrar hitos |

---

## 6. Criterios de trabajo (DoD general)

1. **Backend:** tests de regresión para cada fix/feature; no romper los contratos existentes. Antes de tocar la base del piloto: backup + `PRAGMA integrity_check`.
2. **Migraciones:** patrón `PRAGMA table_info` → `ALTER TABLE ADD COLUMN` → `CREATE INDEX IF NOT EXISTS` en `_migrate_new_columns()`.
3. **Frontend:** `cd frontend && npm run build` y commitear `dist/` actualizado; mobile-first en 360 px, targets ≥44 px, sin zoom en inputs.
4. **Dinero:** redondear a 2 decimales en cada total nuevo; tests de sumas y descuentos.
5. **Commits:** chicos y en español; mensaje con contexto del qué y por qué.
6. **Documentación:** al cerrar un hito relevante, actualizar `PENDIENTES.md` (changelog/backlog) y este `PLAN_APP.md` si cambia el roadmap.
7. **Privacidad/datos:** no exponer `precio_costo` a quien no lo usa (decisión abierta en ítem 16).

---

## 7. Próximos 3 pasos recomendados

1. **Cargar precios/stock/grupos** de los 50 productos y validar una venta mixta real en Autoventa.
2. **Reemplazar `JWT_SECRET` en producción** y hacer la prueba offline de Autoventa en dispositivo real.
3. **Arrancar P1:** M6 (mapa + offline de pedidos) o integración de grupos de bulto en POS/PedidoNuevo, según prioridad del negocio.
