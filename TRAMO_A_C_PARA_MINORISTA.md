# Guía para aplicar Tramo A, Tramo C y Tramo B en Apex Minorista

> Documento de portabilidad. Resume los cambios hechos en `apex-mayorista` en los commits `2ea66e5b` (Tramo A), `51a93ba1` (Tramo C) y `3135d6f1` (Tramo B) para que se puedan aplicar en `E:\erp.commerce` (Apex minorista) sin tener que reconstruir el contexto.
>
> **Importante:** este repo (`apex-mayorista`) no tocó el repo minorista ni su producción. Los pasos de despliegue son una guía para hacerlos allá cuando se decida aplicar.

---

## Resumen rápido

| Tramo | Commit en mayorista | Qué resuelve |
|---|---|---|
| A | `2ea66e5b` | Pipeline ↔ Repartos ↔ Hoja de Ruta: detalle del pedido muestra reparto activo, cierre de reparto con confirmación inline, remito impreso por parada y Repartos más claro |
| C | `51a93ba1` | Clave privada AFIP fuera de la DB, secretos ocultos en `/api/config/ajustes`, `JWT_SECRET` real en `EnvironmentFile` 600, script de sincronización `stock_actual` vs lotes |
| B | `3135d6f1` | Pedidos de preventa offline (Nuevo Pedido): cache de cartera/catálogo, carrito local, cola idempotente `POST /api/pedidos/offline`, visitas sin compra offline e indicador global |

Ver commits completos desde el repo minorista si están en la misma red local:

```powershell
git -C E:\PREVENTISTAS\apex-mayorista show --stat 2ea66e5b
git -C E:\PREVENTISTAS\apex-mayorista show --stat 51a93ba1
```

---

## Tramo A — Pipeline ↔ Repartos ↔ Hoja de Ruta

### A.1 Backend

**Archivo:** `app/routers/pedidos.py`

- Importar `reparto_service`.
- Agregar helper `_reparto_activo_dict(db, pedido_id)` que use `reparto_service.reparto_activo_de_pedido(db, pedido_id)` y devuelva:
  ```python
  {
      "reparto_pedido_id": rp.id,
      "id": reparto.id,
      "estado": reparto.estado,
      "zona_nombre": reparto.zona.nombre if reparto.zona else None,
      "fecha": reparto.fecha.date().isoformat() if reparto.fecha else None,
  }
  ```
- En `GET /api/pedidos/{pedido_id}` (`obtener`), agregar al dict:
  ```python
  data = _pedido_to_dict(pedido)
  data["reparto_activo"] = _reparto_activo_dict(db, pedido.id)
  ```
  Si el pedido no está en un reparto activo (parada pendiente en `PLANIFICADO`, `EN_PREPARACION`, `CARGADO` o `EN_RUTA`) devuelve `None`.

**Archivo:** `app/routers/repartos.py`

- En `_rp_to_dict`, agregar:
  ```python
  "remito_impreso": bool(pedido.remito_impreso) if pedido else False,
  ```
- El endpoint `/api/repartos/pendientes` ya devolvía `estado` (Preparado/Confirmado/Reprogramado); no requiere cambio adicional.

> En minorista, si no existen Pipeline/Repartos/Hoja de Ruta, omitir A.1 y A.2; si existen, adaptar nombres de rutas/componentes.

### A.2 Frontend

**Archivo:** `frontend/src/views/PipelineView.vue`

- Constante `REPARTO_ESTADO_LABEL` y helper `labelRepartoEstado(v)`.
- `puedeVerRepartos = computed(() => ['admin', 'encargado'].includes(authStore.currentUser?.rol))`.
- `irARepartos()` con el mismo patrón que `irAHojaRuta()`:
  ```js
  const conEntradaOverlay = pilaOverlays.length > 0
  cerrarOverlaysParaNavegar()
  if (conEntradaOverlay) router.replace('/repartos')
  else router.push('/repartos')
  ```
- En el detalle del pedido, después del bloque cliente/teléfono, mostrar:
  - Si `detalle.reparto_activo && puedeVerRepartos`: botón que muestra `En reparto #{{ id }} ({{ labelRepartoEstado(estado) }})` y subtítulo `{{ zona }} · Ver en Repartos`.
  - Si `detalle.reparto_activo` pero el rol no puede entrar a Repartos: mismo texto como aviso no clickeable (`Se gestiona en Repartos`).

**Archivo:** `frontend/src/views/HojaRutaView.vue`

- `cerrarReparto()` reemplaza el `confirm('¿Cerrar el reparto y rendir la caja?')` por confirmación inline:
  - `pideCerrar = ref(false)`.
  - Botón principal abre `pideCerrar = true`.
  - Bloque inline con “¿Cerrar el reparto y rendir la caja?”, explicación, botones **Cerrar reparto y rendir** y **Cancelar**, con `cerrando` como estado ocupado.
  - `cerrarReparto()` sin `confirm()`; valida paradas hechas y limpia `pideCerrar` al salir.
- Rechazo/reprogramación y confirmación de entrega con deuda también pasaron a confirmación inline:
  - `pideConfirmarDeuda`, `pideSinEntrega`, `pedirSinEntrega()`, `confirmarSinEntrega()`, `intentarConfirmarEntrega()`.
  - `watch(entregaDeuda, ...)` cierra la confirmación de deuda si deja de haber deuda.
- Por parada, mostrar chip de remito:
  - Verde: `Remito impreso`.
  - Ámbar: `Remito sin imprimir`.
  - Usa `p.remito_impreso` que ahora viene de `_rp_to_dict`.
- La fila inferior de la parada pasó a `flex-wrap` y los botones **Ir** / **Entregar** quedaron agrupados en un div con `ml-auto`.

**Archivo:** `frontend/src/views/RepartosView.vue`

- Helpers:
  - `claseReparto(r, otroDia=false)`: resalta tarjetas `EN_RUTA` (verde) y `CARGADO` (celeste).
  - `claseEstadoReparto(estado)`: colores de badge.
  - `textoEstadoReparto(estado)`: `EN_RUTA` → “En la calle · se cierra al rendir la caja”; `CARGADO` → “Listo para salir · pasalo a En ruta”.
  - `ayudaEstadoPendiente(estado)`: textos para `PREPARADO`, `REPROGRAMADO` y `CONFIRMADO`.
- Tarjetas de reparto (día y otros días) usan esos helpers.
- Detalle:
  - `CARGADO`: aviso “Listo para salir: cuando salga, pasalo a En ruta.”
  - `EN_RUTA`: bloque verde con “En la calle: el repartidor lo ve en su Hoja de Ruta y lo cierra al rendir la caja.” + `router-link` **Abrir Hoja de Ruta** (`/hoja-ruta`).
  - `pideSalirSinRepartidor` reemplaza el `confirm()` al pasar a `EN_RUTA` sin repartidor; confirmación inline con “Sí, pasar a En ruta” / Cancelar.
- Paradas: chip `Remito impreso` / `Remito sin imprimir`.
- Pendientes: se mantiene el texto `{{ p.estado }}` y se agrega ayuda debajo para `PREPARADO` y `REPROGRAMADO` (el contrato previo esperaba `{{ p.estado }}`).
- Al imprimir `remitos` (`imprimir('remitos')`), después de descargar el PDF se refresca `GET /api/repartos/{id}` para actualizar los chips de remito impreso.

**Pruebas de referencia (mayorista):** `tests/test_repartos_pipeline_conexion.py` (se agregaron 2 tests: detalle con `reparto_activo` + `remito_impreso`, y contrato UI de las tres pantallas).

---

## Tramo C — Seguridad y datos

### C.1 Clave privada AFIP fuera de la base

**Problema:** la clave privada AFIP se guardaba cifrada en `configuraciones` (`afip_key`) con una clave hardcodeada (`erp-afip-key-encryption-v1`). Además `GET /api/config/ajustes` devolvía el contenido a admin/encargado y existían endpoints para subir/descargar la clave.

**Solución implementada (mayorista):**

1. `app/services/afip_csr_service.py`
   - Se eliminaron `_encrypt_key`, `_decrypt_key` y `descargar_clave_privada`.
   - `generar_csr(db, cuit, pto_vta, razon_social="")` devuelve además `clave_pem` (la clave RSA en PEM) **una sola vez** para que el frontend la descargue; no la guarda en la DB.
   - Antes de guardar el CSR limpia cualquier fila vieja: `delete_config(db, "afip_key")`.
   - `guardar_certificado` sigue guardando el certificado público `afip_cert` en la DB (no es secreto).
2. `app/services/config_service.py`
   - Nuevo `delete_config(db, clave) -> bool`.
   - `get_afip_config(db)` ahora devuelve `"key": os.getenv("AFIP_KEY", "")` (solo entorno) y `"cert": get_config(db, "afip_cert") or os.getenv("AFIP_CERT", "")`.
3. `app/services/afip_service.py`
   - Se eliminó la importación de `_decrypt_key` y `_encryption_secret`.
   - Nuevo helper `_resolver_archivos_afip(cfg)`:
     - certificado: acepta ruta existente o PEM desde DB (se escribe a temporal);
     - clave privada: **solo** acepta un archivo existente apuntado por `AFIP_KEY` (o `cfg["key"]` si viene de entorno). No acepta PEM crudo ni lee de la DB.
   - `_autenticar_zeep`, `_emitir_factura_zeep` y `emitir_factura` usan ese helper. Si falta clave, `emitir_factura` deja `FacturaElectronica.estado = "pendiente"` con observación que menciona `AFIP_KEY`.
4. `app/main.py`
   - Nueva `_limpiar_clave_afip_en_db()` llamada en `on_startup()` después de `_migrate_new_columns()`: borra la fila `afip_key` si existía en versiones viejas.
5. `app/routers/facturacion.py`
   - Eliminados `POST /api/facturacion/afip/subir-key` y `GET /api/facturacion/afip/descargar-clave`.
   - `POST /api/facturacion/afip/subir-pem`: si el contenido es una clave privada responde `400` con mensaje que indica usar `AFIP_KEY`; si es certificado, sigue guardando `afip_cert`.
6. `app/routers/configuracion.py`
   - `CLAVES_PRIVADAS = {"afip_key"}`: nunca se devuelve en `GET /api/config/ajustes` y `PUT` lo rechaza con `400`.
   - `CLAVES_SENSIBLES` (incluye `mercadopago_access_token`, `mercadopago_webhook_secret`, `facturacion_s360_token`, `telegram_bot_token`): si el rol no es `admin`, tampoco se devuelven. El admin sigue viendo esos tokens en Ajustes (la UI los necesita), pero nunca `afip_key`.
7. `frontend/src/views/AjustesView.vue`
   - Se eliminó `afip_key` del objeto `config`, `descs`, `keyUpload`, `cargarKeyDesdeArchivo` y el botón **Cargar .key**.
   - `generarCsr()` guarda `claveGenerada = resp.clave_pem` y descarga automáticamente `afip_key_<cuit>.key` con `descargarTexto()`.
   - **Descargar .key** solo funciona con `claveGenerada` en memoria (mientras no se recargue la página); si no está, avisa que hay que generar un CSR nuevo.
   - El bloque de advertencia y la guía ahora explican que el servidor no guarda la clave y que, para facturación AFIP directa, el equipo técnico debe dejar el `.key` en el servidor con la variable `AFIP_KEY` (archivo 600 / secrets manager). Si se usa Sistemas360 no hace falta.
   - Nota para minorista: el checkout minorista podría tener más pantallas o providers que usen `afip_key`; buscar `afip_key`, `_decrypt_key`, `descargar-clave`, `subir-key` antes de aplicar.

**Setup operativo en servidor (AFIP directo):**

```bash
# en el servidor, crear archivo 600 con la clave descargada desde Ajustes
sudo install -o root -g root -m 600 /dev/null /etc/apex-afip.key
sudo tee /etc/apex-afip.key >/dev/null < /ruta/a/afip_key_<cuit>.key
sudo chmod 600 /etc/apex-afip.key
# en el EnvironmentFile del servicio:
echo 'AFIP_KEY=/etc/apex-afip.key' | sudo tee -a /etc/apex-mayorista.env
sudo systemctl restart apex-mayorista
```

Si se usa Sistemas360 (default), no hace falta configurar `AFIP_KEY`.

### C.2 JWT_SECRET y secretos de entorno

- En producción de mayorista se verificó que `/etc/apex-mayorista.env` ya tenía un `JWT_SECRET` real de 64 hex (no el literal `$(openssl ...)`), con permisos `640 root:erp`; no se rotó para no cerrar sesiones.
- `setup-oracle.sh` corregido:
  - Genera `ENV_FILE=/etc/apex-mayorista.env` con `DATABASE_URL=...` y `JWT_SECRET=$(openssl rand -hex 32)` (ejecutado por bash, no systemd).
  - `chmod 600 "$ENV_FILE"`.
  - El unit usa `EnvironmentFile=$ENV_FILE` y ya no tiene `Environment="JWT_SECRET=$(openssl ...)"`.
- `deploy/clientes/alta_cliente.py`: `_escribir_env` ahora hace `os.chmod(path, 0o600)` también si el archivo ya existía.
- **Para minorista:** revisar el unit de producción (`systemctl cat ...`) y su EnvironmentFile; si el secreto está como literal `$(openssl rand -hex 32)` en el unit, generar uno real y moverlo a un archivo 600. Los usuarios deberán volver a loguearse si se rota.

### C.3 Script de sincronización de stock vs lotes

**Nuevo:** `scripts/sincronizar_stock.py`

- Recalcula **solo** `productos.stock_actual` desde la suma de `lotes.cantidad_actual` activos.
- No modifica lotes ni crea `MovimientoStock` (es corrección de caché; los lotes son la fuente de verdad).
- Filtra: `Producto.controla_stock == True` y `Producto.lotes.any()` (productos con al menos un lote, activo o no). No toca productos sin lotes ni productos que no controlan stock.
- Uso:
  ```bash
  python scripts/sincronizar_stock.py             # dry-run, no modifica nada
  python scripts/sincronizar_stock.py --aplicar   # aplica los cambios
  ```
- En producción de mayorista el dry-run dio `0 producto(s) con lotes, 0 desfasados` (base del piloto con 51 productos y 0 lotes). En minorista, correr primero el dry-run y revisar la salida antes de `--aplicar`; hacer backup previo de la SQLite.

**Relacionado:** `scripts/resync_stock_lotes.py` sigue existiendo para el sentido inverso (usa `stock_actual` como verdad y ajusta lotes); se actualizó su ruta de ejemplo a `/opt/apex-mayorista` y su docstring aclara cuál usar.

**Pruebas de referencia (mayorista):**
- `tests/test_tramo_c_seguridad_datos.py`
- `tests/test_sincronizar_stock.py`

---

## Checklist de aplicación en minorista

1. [ ] Crear rama en `E:\erp.commerce` (no trabajar directo sobre producción).
2. [ ] **Tramo A (si aplica):** portar `_reparto_activo_dict`/`reparto_activo` en detalle de pedido; portar `remito_impreso` en `_rp_to_dict`; portar cambios de `PipelineView`/`HojaRutaView`/`RepartosView` adaptando nombres de rutas y roles minoristas.
3. [ ] **Tramo C - AFIP:** buscar `afip_key`, `_decrypt_key`, `erp-afip-key-encryption-v1`, `descargar-clave`, `subir-key` en minorista. Aplicar el flujo de descarga única al generar CSR, bloqueo de persistencia, lectura de `AFIP_KEY`, limpieza al arrancar y filtros en `configuracion.py`.
4. [ ] **Tramo C - JWT:** revisar unit/systemd de minorista; si tiene el literal de `$(openssl ...)`, pasar a `EnvironmentFile` 600 con secreto real y reiniciar (avisar que cierra sesiones).
5. [ ] **Tramo C - secretos:** aplicar filtros de `CLAVES_PRIVADAS`/`CLAVES_SENSIBLES` en `/api/config/ajustes` (revisar si minorista tiene otros tokens: AFIP, MP, Telegram, IA, proveedor de facturación, etc.).
6. [ ] **Tramo C - stock:** copiar `scripts/sincronizar_stock.py` y sus tests; correr dry-run en producción antes de decidir `--aplicar`.
7. [ ] **Frontend:** `cd frontend && npm run build`; commitear `frontend/dist` + `frontend/src/version.js` según convención del repo minorista.
8. [ ] **Tests:** correr suite completa; si minorista tiene los 3 tests de fechas hardcodeadas, no confundirlos con regresiones (en mayorista ya quedaron en verde).
9. [ ] **Deploy:** pull + restart + verificar `/health`, index/assets y `sw.js` (stamp) en producción.
10. [ ] **No copiar** `TRAMO_A_C_PARA_MINORISTA.md` a producción ni commitearlo si el repo minorista no documenta en la raíz; es una guía de trabajo.

---

## Archivos tocados en mayorista (referencia)

**Commit `2ea66e5b` (Tramo A):**
- `app/routers/pedidos.py`
- `app/routers/repartos.py`
- `frontend/src/views/PipelineView.vue`
- `frontend/src/views/HojaRutaView.vue`
- `frontend/src/views/RepartosView.vue`
- `tests/test_repartos_pipeline_conexion.py`
- `PENDIENTES.md`
- `frontend/dist/*`, `frontend/src/version.js`

**Commit `51a93ba1` (Tramo C):**
- `app/services/afip_csr_service.py`
- `app/services/afip_service.py`
- `app/services/config_service.py`
- `app/routers/facturacion.py`
- `app/routers/configuracion.py`
- `app/main.py`
- `frontend/src/views/AjustesView.vue`
- `setup-oracle.sh`
- `deploy/clientes/alta_cliente.py`
- `scripts/sincronizar_stock.py` (nuevo)
- `scripts/resync_stock_lotes.py`
- `tests/test_tramo_c_seguridad_datos.py` (nuevo)
- `tests/test_sincronizar_stock.py` (nuevo)
- `PLAN_APP.md`, `PENDIENTES.md`
- `frontend/dist/*`, `frontend/src/version.js`

---

## Anexo — Tramo B: pedidos de preventa offline (Nuevo Pedido)

> **Alcance:** solo pedidos de preventa y visitas sin compra. **No** incluye entrega offline de Hoja de Ruta (decisión pendiente) ni mapa de cartera. En minorista, aplicar si existen `PedidoNuevoView`, `stores` de Pinia y `OfflineIndicator`.

### B.1 Backend

**`app/services/pedido_service.py`**
- `crear_borrador(...)` suma parámetros opcionales: `idempotency_key=None`, `commit=True`, `permitir_inactivos=False`.
  - `permitir_inactivos` deja crear el pedido aunque el cliente esté dado de baja (pedido tomado sin señal y sincronizado después).
  - `idempotency_key` se guarda en `Pedido.idempotency_key`; si hay conflicto de unicidad, corta el loop de reintentos de numeración.
  - `commit=False` hace `flush()` en vez de `commit()` para crear pedido + ítems + confirmar todo o nada.
- `agregar_item(...)` suma `precio_unitario=None` (precio congelado del teléfono; si viene se usa en vez de `_precio_item`) y `permitir_inactivos=False`.
- `confirmar(...)` suma `fecha_visita=None`: la `VisitaCliente` usa `normalizar_fecha_visita(fecha_visita)` (por defecto ahora).

**`app/routers/pedidos.py`**
- Modelos `PedidoOfflineItem` (`producto_id`, `cantidad`, `unidad_pedido`, `precio_unitario` opcional) y `PedidoOfflineCreate` (`idempotency_key` 8–64, `cliente_id`, `items`, `condicion_pago`, `observaciones`, `fecha_entrega`, `lat`, `lng`, `fecha_visita`, `preventista_id`, `pedido_id`).
- Helper `_fecha_visita_offline(valor)`: normaliza a UTC y solo conserva si está entre hace 7 días y ahora (mismo criterio que Autoventa).
- Nuevo `POST /api/pedidos/offline` (antes de `GET /{pedido_id}`):
  1. Si existe `Pedido.idempotency_key == clave`, autoriza y devuelve `{"pedido": ..., "warnings": [], "idempotente": True}`.
  2. Valida cliente/productos/condición/ítems antes de tocar la DB (si un producto no existe → 404 y no crea nada).
  3. Si viene `pedido_id`: verifica que sea propio y esté `BORRADOR`, borra sus ítems, actualiza cliente/lista/condición/nota y reemplaza los ítems con los del payload.
  4. Si no viene `pedido_id`: `crear_borrador(..., commit=False, idempotency_key=clave, permitir_inactivos=True)`.
  5. Aplica `fecha_pedido = fecha_visita` (si es válida), `fecha_entrega`, `lat/lng`, agrega ítems con `precio_unitario` congelado y `commit=False`, y llama `confirmar(..., fecha_visita=fecha_visita)` (un solo commit).
  6. Ante `ValueError`/`IntegrityError` hace rollback y, si la clave ya existe (carrera de dos reintentos), devuelve el pedido existente como idempotente; si no, 400/409.
  7. Audita `pedido_creado` y `pedido_confirmado` con `offline: True`.
  8. Respuesta: `{"pedido": ..., "warnings": [...], "idempotente": bool}`.

### B.2 Frontend

**Nuevo `frontend/src/stores/pedidoNuevo.js`** (Pinia `usePedidoNuevoStore`)
- Helpers exportados: `nuevaKey()`, `codigoOffline()`, `claveListaCliente(cliente)`, `lineaDesdeProducto(prod, unidad, cantidad, opciones)` y `recalcularPedidoLocal(pedido)`.
  - `lineaDesdeProducto` replica la conversión de bulto de grupo a unidades, precios congelados y campos para promos.
  - `recalcularPedidoLocal` usa `calcularBulto` + `calcularOfertas` de `frontend/src/utils/promos.js` para calcular descuentos por línea, bonificaciones, `descuento_detalle`, subtotal/descuento/total igual que el servidor.
- Estado/acciones:
  - `online`, `init(uid)`, `marcarSinRed()`, listeners globales `online/offline`.
  - Cachés IndexedDB (vía `services/offlineDb.js`, claves `pdn:*`): clientes por usuario, catálogo por lista de precios (`claveListaCliente`), habitual por cliente, ofertas; `prepararOffline()` descarga toda la cartera, ofertas y un catálogo por lista (`pdn:meta` con `preparedAt`).
  - Borradores locales por cliente en `localStorage` (`apex-pedido-nuevo-borradores:<uid>`): `guardarBorrador/leerBorrador/borrarBorrador`.
  - Cola por usuario (`apex-pedido-nuevo-cola:<uid>`): `encolarPedido`, `encolarVisita` (con `anular_pedido_id` opcional), `descartar(opId)`.
  - `sincronizarCola({ forzar })`: procesa en orden; pedidos → `POST /api/pedidos/offline` con `idempotency_key`; visitas → `POST /api/pedidos/visitas` + anulación best-effort del borrador; error de red corta y deja `online=false`; 4xx/5xx marca `estado='error'` con `error` visible y sigue con el resto; devuelve `{ subidas, fallidas, errores, avisos }`.
- Emite evento `window 'apex-pedido-nuevo-updated'` al cambiar la cola.

**`frontend/src/views/PedidoNuevoView.vue`**
- Bloque superior con: aviso “Sin conexión” (clase `fa-plug-circle-xmark`), tarjeta **Preparar offline / Actualizar** con `offlineMeta.preparedAt`, y panel de pendientes con **Sincronizar** y **Descartar** inline (confirmación de dos toques) para operaciones en error.
- Selector de clientes: online carga y cachea; sin red o error de red cae a `offline.leerClientesCache()`. Los borradores locales aparecen en `sinTerminar`.
- Al elegir cliente:
  - Si hay borrador local con ítems, se retoma en modo local (`modoLocal=true`) y avisa que se envía al confirmar.
  - `cargarHabitual`, `cargarCatalogo` (por `claveListaCliente`) y `cargarOfertas` usan red + cachean; sin red o error de red leen caché (si no hay caché avisa).
- Carrito local:
  - `agregar`, `_fijarCantidad`, `guardarDatos` usan el flujo online normal si hay red; si no hay red o falla con `esErrorDeRed`, `pasarALocal()` convierte el pedido/borrador actual preservando `server_id` e ids de ítems, y aplica la mutación local (`agregarLocal`, `fijarCantidadLocal`, `guardarDatosLocal`) + `guardarBorradorLocal`.
  - `recalcularPedidoLocal` actualiza totales, descuentos, bonificaciones y `descuento_detalle` en vivo.
- Confirmar:
  - `confirmarFlow`: en modo local/offline va a `doConfirmarLocal`; online mantiene preview `/previsualizar` + confirmación clásica. Si el preview falla por red, pasa a local y confirma offline.
  - `doConfirmarLocal`: arma payload con ítems regulares (sin bonificaciones), precios congelados, `condicion_pago`, `observaciones`, `fecha_entrega`, `lat/lng`, `fecha_visita`, `idempotency_key` y `pedido_id` si había borrador online. Si hay red llama `POST /api/pedidos/offline`; si falla por red encola el mismo payload con la misma clave. Si no hay red encola y muestra éxito “Pedido guardado sin conexión” con número provisional `OFF-XXXXX`; si sincronizó online muestra “Pedido P-X confirmado”.
  - El botón inferior dice **Guardar sin conexión** cuando no hay red.
- “No compró hoy”: offline o ante error de red encola la visita (`encolarVisita`, con `fecha` real, GPS y `idempotency_key`), anula el borrador local y registra el aviso correspondiente; online sigue igual.
- `nuevoPedido` / `limpiarPedido` resetean `modoLocal`, `pedidoOffline` y `numeroLocal`.

**`frontend/src/components/layout/OfflineIndicator.vue`**
- Instancia `usePedidoNuevoStore`, lo inicializa con `auth.currentUser?.id` y escucha `apex-pedido-nuevo-updated`.
- `isOffline` incluye `!pedidosStore.online`; `showIndicator` incluye `pedidosStore.pendientesCount > 0`.
- Texto “N pedido(s) de preventa sin subir” y error “Rechazado/Pedido rechazado” con `primerError`.
- **Sincronizar ahora** ejecuta `sincronizarPendientes({ forzar: true })` + `pedidosStore.sincronizarCola({ forzar: true })` y suma resultados/errores/avisos.
- `autoOcultar` ahora exige también `!pedidosStore.pendientesCount` (un pendiente con acción mantiene el aviso visible).
- En minorista actualizar los tests de contrato que citan la condición exacta de `autoOcultar` (en mayorista: `tests/test_offline_aviso_temporal.py`).

### B.3 Pruebas y verificación

- `tests/test_pedidos_offline.py` (mayorista): creación/confirmación con precio congelado y visita real, idempotencia, retoma de borrador online, bajas aceptadas, validaciones sin residuos, dueño; `tests/test_pedido_nuevo_offline.py`: contrato store/vista/indicador.
- En minorista adaptar nombres de rutas/roles si difieren; correr suite completa, `npm run build` y commitear `dist`.
- E2E local de referencia: preparar offline → cortar red real en Chrome (`Network.emulateNetworkConditions offline`) → elegir cliente/catálogo cacheados → agregar ítems → guardar `OFF-…` → reconectar → sincroniza `P-1` `CONFIRMADO` con total y precios congelados → visita sin compra también encolada y sincronizada.

**Archivos nuevos/tocados por Tramo B (mayorista):**
- `app/services/pedido_service.py`
- `app/routers/pedidos.py`
- `frontend/src/stores/pedidoNuevo.js` (nuevo)
- `frontend/src/views/PedidoNuevoView.vue`
- `frontend/src/components/layout/OfflineIndicator.vue`
- `tests/test_pedidos_offline.py` (nuevo)
- `tests/test_pedido_nuevo_offline.py` (nuevo)
- `tests/test_offline_aviso_temporal.py` (condición `autoOcultar`)
- `PLAN_APP.md`, `PENDIENTES.md`
- `frontend/dist/*`, `frontend/src/version.js`
