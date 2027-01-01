# Pendientes — ApexERP

> **Instrucción para el Agente:** Estado actual, roadmap y changelog del proyecto. Leer al inicio de sesión para saber qué retomar; actualizar al cerrar un hito. Es largo: leer solo secciones relevantes (En curso / Completados recientes).

> Estado actual del proyecto. **Actualizar al final de cada sesión relevante** (en el commit que cierra la jornada o cuando arranca la siguiente).

---

## Contexto de sesión (movido desde CONTEXTO.md)

### 🧠 Conocimiento del dominio

- **Tipo de cambio de día:** Si la caja se abrió ayer y hoy es otro día, `caja_service.caja_abierta()` la cierra automáticamente al consultar el estado
- **Stock en tránsito vs real:** al crear OC, sube `stock_transito`; al recibir, baja tránsito y sube `stock_actual`
- **Soft delete:** Productos, clientes, proveedores no se borran físicamente, se desactivan con `activo=False`
- **Anular venta:** revierte stock (`MovimientoStock` tipo `venta_anulada`), revierte caja, revierte saldo cta. cte.
- **Facturación ARCA:** backend usa `curl` directo (no zeep) por issues SSL con servers legacy; se ejecuta vía `/usr/bin/openssl` y `curl -sk` cuando hace falta CMS
- **Webhooks MP:** validan firma HMAC-SHA256 con `webhook_secret` configurable; el secret se borra desde Ajustes
- **Cta. Corriente:** medio de pago propio del ERP (no MP), incrementa saldo cliente sin pasar por pasarela

### ⚠️ Gotchas recordados

- **No usar zeep para WSFE** — SSL con ARCA legacy rompe. Usar `curl` directo.
- **TRA de AFIP** necesita timezone `-03:00` (Argentina), no UTC.
- **Cert/key de AFIP** se desencriptan y escriben a temp files antes de usar SSL mutuo.
- **CSR de AFIP** debe tener `serialNumber=CUIT` (requerido por ARCA).
- **Webhooks MP:** `order.processed` es el evento, no `payment`. Y no validar firma en webhooks QR según docs.
- **Sandbox MP:** URL = `api.mercadopago.com` (no `sandbox.mercadopago.com` que ya no existe).
- **MP provincia:** 24 valores válidos; default Jujuy / San Salvador. Ciudad debe matchear.
- **MP `unit_measure`** es obligatorio en items de orden o falla.
- **Auto-emisión FE:** `venta_service.confirmar_venta()` consulta `get_factura_auto_por_medio()` antes de emitir — respetá ese toggle.
- **No romper features existentes** — siempre verificar contra `MAESTRO.md` antes de cambiar algo.
- **Build antes de commitear frontend** — `npm run build` + commitear el `dist/` actualizado.
- **Migraciones SQLite:** usar el patrón `PRAGMA table_info` + `ALTER TABLE ... IF NOT EXISTS` (no hay Alembic todavía).

### 🆘 Si algo no anda

1. **Backend no arranca:** ver `iniciar.bat` para stack trace; `app/main.py` es el entry.
2. **Frontend no compila:** `cd frontend && npm run build` para ver error; `dist/` es lo que se sirve.
3. **Endpoint nuevo no aparece:** reiniciar uvicorn (no HMR en backend).
4. **Cambio en schema no se aplica:** `_migrate_new_columns()` en `app/main.py:243-259` — agregar bloque siguiendo el patrón.
5. **Factura rechazada:** revisar `app/services/afip_service.py` y los logs SOAP; el modal muestra el motivo.
6. **Webhook MP no procesa:** ver `MERCADOPAGO.md` troubleshooting + logs en `app/services/mercadopago_service.py`.

### 🟢 Dónde estamos ahora (snapshot 15/12/2026 — último commit `d7606a84`)

**Plan maestro consolidado:** [`PLAN_APP.md`](PLAN_APP.md) — estado y roadmap priorizado de toda la app (ERP base + mayorista + Autoventa + operación). Este archivo queda como changelog y backlog detallado.

**Hecho en la última etapa (diciembre 2026):**
- **Mayorista M0–M5 completos:** listas/precios y bultos, zonas y geolocalización, pedidos de preventa con ATP y promociones, repartos y consolidado de carga, entrega con caja de reparto y documentos. UI de pedido con subzonas, código de cliente, habitual y WhatsApp.
- **Autoventa móvil completa:** backend de venta directa con caja de ruta, pantalla mobile-first, impresora Bluetooth ESC/POS, filtro por zona, búsqueda/paginación server-side de clientes y catálogo, modo offline fase 1 (cache IndexedDB, cola local, precios congelados, alta de clientes offline, ticket provisional, sync idempotente, cierre de ruta bloqueado con pendientes).
- **Grupos de bulto combinables** (muchos-a-uno): `grupos_bulto` + `productos.grupo_bulto_id`, CRUD y pantalla `/grupos-bulto`, cálculo de bultos completos + resto, descuento a nivel venta con detalle JSON, integrado en catálogo, carrito, ticket, boleta y offline de Autoventa. Falta POS y PedidoNuevo.
- **Carga inicial de productos:** 50 productos en 6 categorías nuevas (Agua, Alfajores, Papas Clásicas, Línea Especial, Saborizadas, Otros Snacks), con precio 0, stock 0 y sin grupos. Los nombres/marcas quedan en title case por el modelo.
- **Fix de precios:** editar Precio Venta sincroniza el precio de unidad de la lista default; editar unidad o bulto ya no pisa el otro; la respuesta del `PUT` incluye los precios; la tabla muestra el precio efectivo; el aumento masivo incluye productos sin fila en la lista. Tests en `tests/test_precio_actualizacion.py`.

**Estado de datos del piloto:** 50 productos cargados pero **sin precios reales, stock ni grupos asignados** (solo 2 con precios de prueba). Próxima tarea operativa: cargar precios unidad/bulto, stock y armar grupos en `/grupos-bulto`.

**Pendiente de validación manual en dispositivo real:** prueba offline completa de Autoventa (preparar cache, vender sin red, imprimir ticket provisional por Bluetooth, reconectar y sincronizar sin duplicar) y prueba offline del POS (abrir caja, vender y cerrar sin red).

**Próximo frente sugerido:** cargar precios/stock → M6 (mapa + offline de pedidos) → llevar grupos de bulto a POS/PedidoNuevo → ítems de alta prioridad (`JWT_SECRET`, ítem B, beneficio empleado).

### 📋 Reglas de código & estilo (Project Taste)

1. **Arquitectura:** mantener separación estricta de responsabilidades entre rutas, controladores y servicios.
2. **Manejo de errores:** retornar errores tipados; evitar bloques `try/catch` vacíos o genéricos sin logging.
3. **Librerías:** no agregar nuevas dependencias externas sin confirmación previa del usuario.
4. **Patrones preferidos:** funciones puras, composición sobre herencia, manejo explícito de tipos.

Estrategia: **responsive en las vistas existentes + pantallas dedicadas solo para flujos lineales del piso** (la convención ya existe: `/cobrar`, `/cargar-mercaderia`, `/control-stock` con `meta.bare`). Breakpoint único `md` (768px), CSS para layout y JS solo para features (cámara, sonidos).

### Fase 0 — Hecha ✅
- Shell responsive: sidebar → drawer + bottom-nav (`e2d8c54`)
- Pantallas dedicadas arregladas: escáner, cargar mercadería con `guardar()` real, control stock (`45e8107`)
- PWA base: manifest con shortcuts a Cobrar/Stock, viewport, theme-color

### Fase 1 — Componentes base (mayor ROI: beneficia 12 vistas de una) ✅
- [x] **`BaseTable` con modo cards en <sm**: lista de tarjetas (`sm:hidden`) + tabla (`hidden sm:block`); respeta los slots por columna, `row-click`, `detail`, skeletons y empty state; convenión: primera columna = título de la tarjeta (`primary: true` para elegir otra), `mobile: false` oculta columnas secundarias en la card. Lo usan: Products, Ventas, Clientes, Proveedores, Compras, Caja, Calendario, Usuarios, Auditoría, Licencias, Backups, EtiquetasPrecios
- [x] **`BaseModal` mobile**: `max-h` con `100dvh` (no `100vh` — el URL bar de iOS se comía el footer), paddings compactos `p-4 sm:p-6`
- [x] **Inputs**: `text-[16px] md:text-sm` en BaseInput/BaseSelect (evita el zoom automático de iOS al enfocar), targets ≥44px en BaseButton md/lg e iconOnly md/lg

### Fase 2 — Piso de venta (uso diario del personal)
- [ ] ProductsView — consulta de precios/stock (ya tiene 12 `sm:`, pass corto)
- [ ] POSView — verificar en touch: cantidades, cobro, medios de pago
- [ ] CajaView — apertura/arqueo del cajero en el celular
- [ ] VentasView — historial + detalle de ticket
- [ ] ClientesView

### Fase 3 — Gestión (admin/encargado, uso ocasional)
- [ ] Prioridad real: ReportesView, ComprasView, ProveedoresView, FacturacionView (el dueño las usa fuera del escritorio)
- [ ] Después: DashboardView (ya casi), CalendarioView, PreciosOnlineView, EtiquetasPreciosView, AjustesView, UsuariosView, AuditoriaView, LicenciasView, BackupsView — mínimo: que no se rompan

### Fase 4 — PWA / offline
- [x] Registrar el service worker (se registra en `index.html`: `navigator.serviceWorker.register('/app/sw.js')`) y cachear el app shell — endurecido el 13/10/2026 (network-first shell + versión por deploy, ver sección de fix arriba)
- [x] **Catálogo local para el POS** (nivel 1, 15/10/2026): `GET /api/catalogo/local` + snapshot con fecha en `localStorage` + antigüedad en el aviso. Ver "Nivel 1 del offline del POS" en Completados
- [x] **Eficiencia para que desconectar salga barato** (fase D, 16/10/2026): versión chiquita del catálogo, subida de ventas al abrir CobroMóvil, aviso con monto y poll de caja pausado sin red. Ver "Fase D — eficientizar" en Completados
- [x] **Ciclo completo sin red** (fase E, 16/10/2026): la caja recuerda su estado sin conexión, abrir y cerrar se encolan, y ventas + caja suben juntas **en el orden en que pasaron** y sin duplicar nada. Ver "Fase E — abrir, cobrar y cerrar sin red" en Completados
- [x] **Refresco automático de la pantalla** (16/10/2026): un solo timer de 60 s compartido por POS, CobroMóvil y Caja — sube lo pendiente, refresca la caja y cada 5 min pregunta si cambió el catálogo. CobroMóvil (el celular del cajero) no refrescaba nada
- [x] Extender el patrón de ventas pendientes del POS (`addPendingSale`) a CobroMovil (hecho antes del nivel 1: `crearVenta()` distingue error HTTP de corte de red)
- [ ] Prompt suave de "Agregar a pantalla de inicio"

### Fase 5 — Polish de dispositivo real
- [ ] safe-area en header, `overscroll-behavior`, quirks de teclado virtual
- [ ] Test en mano: iOS Safari + Android Chrome (escáner con BarcodeDetector, `100dvh`, impressión de tickets)

### Definición de done por vista
Usable con el pulgar en 360×740, targets ≥44px, inputs sin zoom, modales full-screen, tablas en cards, y la suite backend en verde si hay contract tests que la parseen.

**Nota:** esta lista de fases mobile quedó como referencia histórica; el roadmap vigente de toda la app está en [`PLAN_APP.md`](PLAN_APP.md).

---

## ✅ Completados recientemente

### Despacho: solapa «Entrego yo» y liberar repartos sin salir (31/12/2026)
- **Zonas nuevas visibles:** `/api/despacho` devuelve todas las zonas activas (`zonas`) y Despacho arma la lista desde ahí, no solo desde los pedidos abiertos. Una zona recién creada aparece con los contadores en 0; "Sin zona" sigue apareciendo solo si hay pedidos sin zona y el mensaje de "No hay pedidos pendientes" queda debajo de la lista cuando no hay ninguno.
- **Cuarta solapa por zona:** Nuevos (`BORRADOR`), Armar (`CONFIRMADO`), Entregar (`PREPARADO`/`REPROGRAMADO` libres + sección informativa "Los llevan otros") y **Entrego yo** (lo mío: `EN_RUTA` en la calle + míos en repartos `PLANIFICADO`/`EN_PREPARACION`/`CARGADO` como "Sin salir"). "Entregar" ya no mezcla pedidos que ya están en la calle; etiquetas cortas en 4 columnas para 360 px.
- **Tarjeta global "Entrego yo":** reemplaza "Los llevo yo" en el inicio y abre la vista de todas las zonas con En la calle, Sin salir, cobranza y *Rendir*. La solapa de cada zona muestra solo lo mío de esa zona; los contadores de zona pasan a 4.
- **Etiquetas y Liberar:** "Los llevan otros" distingue "Lo lleva X · sin salir", "En hoja de ruta #X · sin asignar" y "Lo lleva X" (en ruta). *Liberar* (admin/encargado) funciona también en repartos `PLANIFICADO` y `EN_PREPARACION`; `CARGADO` sigue bloqueado ("volvelo a preparación"). En `EN_PREPARACION` se respeta la regla existente: vuelve a Confirmado si no tenía remito impreso.
- **Pie de Entrego yo:** la vista global y la solapa por zona suman **Mercadería**, **Remitos** y **Mejor ruta**. En Entrego yo, *Mejor ruta* calcula el mejor orden de las paradas pendientes de mis repartos (recorrido aprendido o cercanía), muestra la vista previa con distancia y lo aplica ahí mismo sin ir a Repartos (`/api/despacho/recorrido/preview` y `/recorrido/aplicar`); las paradas ya visitadas no se mueven. En Entregar, *Mejor ruta* sigue creando una hoja de ruta planificada con pedidos libres.
- **Todo el flujo en Despacho:** *Mejor ruta* de Entregar ya no redirige a Repartos: crea la hoja planificada y queda en «Los llevan otros». Los repartos sin salir se ponen en la calle con **Salir** / **Salir a entregar** desde Despacho (`POST /api/despacho/reparto/{id}/salir`): lo puede hacer el repartidor asignado o admin/encargado; si no tenía repartidor, lo toma quien lo hace salir. Abre la caja y pasa los pedidos a `EN_RUTA`. Se reemplazó «Ver en Repartos» por «Salir a entregar».
- **Detalles del ticket:** Ajustes → Ticket suma **Alias**, **Titular** y **Teléfono** (hasta 3 de cada uno, todos opcionales) con claves `ticket_alias_1..3`, `ticket_titular_1..3`, `ticket_telefono_1..3`. Salen al pie del ticket térmico ESC/POS, la vista previa de Autoventa y el modal de ticket antes de la firma; `datos_negocio` devuelve `ticket_aliases`, `ticket_titulares` y `ticket_telefonos` y el cache offline los conserva.
- **Buscador en Entrego yo:** campo de búsqueda fijo arriba de la lista que filtra mis pedidos por cliente, número, dirección, observaciones o producto (sin distinguir mayúsculas ni acentos), con contador de resultados, botón para limpiar y estado “Sin resultados”.
- **Punto de partida en Mejor ruta (Entrego yo):** botón **Usar mi ubicación** (GPS) para recalcular la vista previa desde dónde está el repartidor, y **Usar depósito** para volver al depósito de Ajustes. Las coordenadas viajan como `inicio_lat`/`inicio_lng` a `/recorrido/preview` y `/recorrido/aplicar`; el orden aplicado coincide con la vista previa. Si no hay depósito configurado, un admin puede **Guardar como depósito** la ubicación tomada desde el mismo modal (sin pasar por Ajustes); la vista previa informa `deposito_configurado`.
- **Backend:** `despacho_service.soltar` acepta `EN_RUTA`, `PLANIFICADO` y `EN_PREPARACION`; el router audita el estado real de origen.
- **Verificación:** tests nuevos en `tests/test_despacho.py` y `tests/test_despacho_entrego_yo_ui.py`; contrato de ubicación actualizado en `tests/test_despacho_remitos_bt.py`; suite completa en verde; `npm run build` OK; `impeccable detect` sin hallazgos; verificado en 360×844 y escritorio con datos de prueba.

### Despacho: del pedido a la entrega en una pantalla (30/12/2026)
- `/despacho`: se entra por zona y hay tres solapas (Nuevos, Para armar, Por entregar) con deslizar, botones masivos, lista de mercadería y remitos. Tocar un pedido abre su detalle.
- "Los llevo yo" crea el reparto a nombre de quien toca y lo deja en la calle en un solo paso. Preventista y repartidor ven y llevan pedidos de cualquiera; entregar y rendir, solo lo propio.
- Usa los mismos repartos, entregas y caja de siempre. Pipeline, Repartos y Hoja de Ruta siguen igual.
- **Remitos:** los botones "Remito/Remitos" abren un modal con **PDF** o **Impresora BT** (remito térmico ESC/POS por pedido; al imprimir queda marcado `remito_impreso`). En **Por entregar** cada tarjeta suma un botón chico de ubicación que abre Google Maps.
- **Mejor hoja de ruta:** en **Por entregar** (admin/encargado), "Mejor ruta" muestra una vista previa de las paradas ordenadas, la distancia aproximada y permite asignar repartidor. Crea un reparto **Planificado** y abre Repartos en ese reparto. Ordena por recorrido aprendido de la zona o, si no hay historia, por cercanía (vecino más cercano + 2-opt con las ubicaciones de los clientes). "Los llevo yo" también nace con ese orden y en Repartos está "Mejorar recorrido".
- **Punto de partida:** las coordenadas del depósito se cargan en **Ajustes → Depósito / punto de partida de reparto** (`deposito_lat`, `deposito_lng`; botón "Usar mi ubicación" y enlace a Google Maps). Si están cargadas, el recorrido por cercanía arranca en el depósito y termina en el último cliente (sin volver); si faltan, se calcula como antes. La distancia del modal incluye el tramo depósito → primera parada.
- **Falta:** optimización con calles reales (hoy la cercanía se mide en línea recta), recorrido y ruta, y decidir qué pestañas viejas se ocultan cuando Despacho esté probado.

### UI alineada con Apex Minorista (29/12/2026)

- **Movimiento compartido:** `main.css` suma las transiciones de ventanas (`.ventana-*`), filas de tablas/listas (`.fila-*`) y datos que aparecen (`.datos-listos`), con respeto por `prefers-reduced-motion`. `App.vue` transiciona páginas (con opacidad en pantallas completas) y ya no tapa la pantalla con el velo “Cargando…”.
- **Piezas compartidas:** se portaron `BaseTable` (reintentar error, “sin resultados” vs “vacío”, solo dibuja tarjetas o tabla según ancho, movimiento de filas; se conserva `dense`), `BaseModal` (pila de modales, foco, `fullMobile`, se conserva `hideFooter`), `BaseInput`/`BaseSelect` (`inputAttrs`, `ariaLabel`, `focusEnd`, se conserva slot `hint`), `BaseBadge`, `AnimatedNumber`, `EmptyState` y el botón de acción en toasts.
- **Confirmaciones propias:** se agregaron `ConfirmDialog.vue`, `useConfirmar.js` y `pilaModales.js`; `App.vue` monta el diálogo y se reemplazaron todos los `confirm()` nativos de Ajustes, Backups, Caja, Etiquetas, Pedidos Colgados y POS.
- **Login rediseñado:** `LoginView.vue` toma el diseño premium de minorista (fondo oscuro, tarjeta con halo, estados de licencia/offline/login animados, foco y accesibilidad) con la marca Apex Mayorista. `auth.js` suma `activatingLicense` y `ensureInitialized()` (conserva `permisos`/`tienePermiso`); router y `App.vue` esperan la inicialización y `router.isReady()` antes de mostrar la app, evitando el parpadeo del login al refrescar.
- **Marca y shell:** sidebar con logo `fa-cubes-stacked` y gradiente brand (verde, ver identidad abajo), header sin el viejo selector Simulador/API Real y con títulos de las pantallas mayoristas y `SidebarLink` con `href` real. En mobile la campana de avisos ya no se corta: el título del header cede espacio, los iconos no se achican y el panel de avisos se abre de ancho completo.
- **Menú principal reorganizado (hamburguesa y sidebar):** `DEFAULT_BLOCKS` se agrupa por flujo de trabajo: **Dashboard**, **Comercial** (Autoventa, Nuevo Pedido, Pipeline, Pedidos Colgados, Clientes), **Reparto** (Repartos, Hoja de Ruta, Zonas), **Catálogo y stock** (Productos, Grupos de Bulto, Listas de Precios, Compras, Proveedores), **Caja y facturación** (Arqueos y Caja, Ventas, Facturación) y **Administración** (Reportes, Usuarios, Respaldos, Auditoría, Licencias, Ajustes). Los links operativos dejaron de verse atenuados; los grupos se arman solos según el rol (un preventista ve 6 links y no necesita scroll). Todos los links siguen declarados una vez en `DEFAULT_BLOCKS` para reactivar pestañas ocultas desde `HIDDEN_MVP_LINKS`.
- **Pruebas:** `tests/test_ui_minorista_like.py` (contrato de movimiento, confirmaciones sin `confirm()` nativo, componentes, login/arranque, marca) y `tests/test_menu_navegacion.py` (secciones, orden, links únicos, contraste de operativos); suite completa en verde; E2E local de login → dashboard → productos, dashboard móvil sin errores de consola ni scroll horizontal y menú hamburguesa verificado en 390×844 como admin y preventista.

### Código interno de productos y buscador numérico (30/12/2026)

- **Campo nuevo:** `productos.codigo_interno` (`VARCHAR(50)`, opcional, indexado; migración automática en `_migrate_new_columns` para bases existentes). Se carga/edita desde el formulario de Productos y desde la edición rápida (“Cód. interno”), se ve en el detalle y se puede limpiar dejándolo vacío. No se fuerza unicidad (igual criterio que `sku`).
- **Búsqueda:** lo buscan `/api/productos`, `/api/pedidos/catalogo` (prioriza el código interno exacto antes que coincidencias parciales de nombre/código de barras), el catálogo offline (`snapshot_local`), habituales, grupos de bulto, lotes y recategorización. Los filtros locales de Autoventa, Nuevo Pedido, Cobro Móvil, Control Stock y Productos también lo consideran.
- **Botón calculadora en pedidos:** al lado del buscador de productos de Autoventa y Nuevo Pedido (no en el buscador de clientes ni en la grilla) hay un botón solo-icono `fa-calculator`. Al tocarlo enfoca el buscador, selecciona lo escrito y cambia `inputmode`/`pattern` a numérico para abrir el teclado numérico; al salir del campo vuelve al modo búsqueda normal. Lógica compartida en `useBuscadorCodigo.js` y `utils/busquedaProductos.js`.
- **Grilla de pedidos:** el código interno no se muestra en las tarjetas de Autoventa ni en las filas de Nuevo Pedido; solo se usa para buscar/priorizar.
- **Pruebas:** `tests/test_codigo_interno_productos.py` (alta/edición/limpieza, búsqueda en productos y catálogo, prioridad exacta, snapshot offline, edición rápida, migración) y `tests/test_codigo_interno_ui.py` (calculadora, foco/selección/modo numérico, filtros locales, campo en Productos, grilla sin código). E2E local mobile: botón calculadora enfoca y selecciona, `inputmode="numeric"`, buscar `11107` muestra Papas Jamón Serrano y el código no aparece en la grilla; formulario de Productos con “Código interno”.

### Identidad verde para Apex Mayorista (30/12/2026)

- **Color de marca:** la paleta `brand` de Tailwind pasa del indigo al **verde del ícono PWA actual** (`#059669` / emerald-600, con escala emerald completa). Botones, navegación activa, foco, toggles, badges, links y el logo del sidebar toman el verde automáticamente; el morado/indigo queda reservado para Apex Minorista.
- **Hardcodeados alineados:** `main.css` (variables de foco/anillo/activo y estilos POS), `LoginView.vue` (orbes, halo de tarjeta, botón Ingresar y degradado del título, antes indigo/fucsia), `index.html` (`theme-color` `#059669`), caja de ayuda de `HelpModal`, ícono semanal de `Reportes` y primer color del confeti. El manifiesto PWA y `generate-icons.cjs` ya eran verdes (`#059669` / `#064e3b`).
- **Sin tocar colores semánticos:** categorías, medios de pago (cuentas digitales, crédito/débito) y estados conservan su variedad de colores.
- **Pruebas:** `tests/test_marca_verde_mayorista.py` (paleta, ícono/manifiesto/theme-color, CSS base, login y sidebar); `test_ui_minorista_like.py` actualizado; E2E local de login y dashboard (oscuro/claro) y menú mobile verificados con el verde aplicado.

### Tramo B — pedidos de preventa offline (29/12/2026)

- **Nuevo Pedido sin señal:** `frontend/src/stores/pedidoNuevo.js` cachea en IndexedDB cartera, catálogos por lista de precios, habituales y ofertas; los borradores locales y la cola de envío se guardan por usuario en `localStorage` (sobreviven recargas). “Preparar offline” descarga toda la cartera y un catálogo por lista de precios.
- **Carrito local:** si no hay red (o se corta a mitad de un pedido online) el carrito sigue funcionando en el teléfono con las mismas reglas de bulto combinado/ofertas (`recalcularPedidoLocal` reutiliza `utils/promos.js`); al pasar a local se conserva el borrador online (`server_id`) para retomarlo al sincronizar. El botón cambia a **Guardar sin conexión** y el éxito muestra número provisional `OFF-XXXXX` y “se envía al volver la señal”.
- **Backend `POST /api/pedidos/offline`:** crea —o retoma un borrador propio por `pedido_id`— y confirma todo o nada, idempotente por `Pedido.idempotency_key` (reintento devuelve el mismo pedido sin duplicar visita). Respeta precios congelados del teléfono (`precio_unitario`), `fecha_entrega`, nota, coordenadas y `fecha_visita` real (hasta 7 días, igual que Autoventa); acepta cliente/producto dados de baja después de tomarlo; audita `pedido_creado`/`pedido_confirmado` con `offline: true`. `crear_borrador`/`agregar_item` aceptan `commit=False`/`idempotency_key`/`permitir_inactivos`/`precio_unitario`, y `confirmar` acepta `fecha_visita`.
- **Visitas sin compra offline:** “El cliente no compró hoy” también se encola (con hora real, motivo y GPS si hay) y al sincronizar anula el borrador asociado si existía.
- **Indicador global:** `OfflineIndicator` cuenta pedidos de preventa pendientes, muestra el rechazo si lo hay y los sincroniza con **Sincronizar ahora**; en Nuevo Pedido hay además panel de pendientes con **Sincronizar**, **Descartar** inline por error y **Preparar/Actualizar offline**.
- **Decisión de alcance:** Hoja de Ruta offline (entregas sin señal) **no** entra en este Tramo B; queda pendiente de decisión junto con el formato de impresión (A4 doble A5 vs térmica 80 mm).
- **Pruebas:** `tests/test_pedidos_offline.py` (crea/confirma con precio congelado y visita real, idempotencia, retoma borrador online, acepta bajas, validaciones, dueño), `tests/test_pedido_nuevo_offline.py` (contrato store/vista/indicador); E2E local con Chrome offline real: preparar offline → cliente/catálogo cacheados → 2 unidades → guardar `OFF-…` → reconectar y sincronizar `P-1` `CONFIRMADO` total $2.000 con ítem/precio → visita sin compra encolada y sincronizada; sin errores de consola.

### Tramo C — seguridad y datos (29/12/2026)

- **Clave privada AFIP fuera de la base:** `generar_csr()` devuelve `clave_pem` una sola vez para que el frontend descargue el `.key`; no se guarda en `configuraciones`. Al arrancar se limpia cualquier fila vieja `afip_key` (`_limpiar_clave_afip_en_db`). Se eliminaron `POST /api/facturacion/afip/subir-key` y `GET /api/facturacion/afip/descargar-clave`; `subir-pem` rechaza claves privadas. Se quitó la clave de cifrado hardcodeada `erp-afip-key-encryption-v1`; `get_afip_config()` y `afip_service` leen la clave solo del archivo apuntado por `AFIP_KEY` en el servidor (secrets manager / archivo 600). Ajustes descarga el `.key` al generar el CSR, lo mantiene solo en memoria para reintentar la descarga y actualiza la guía (AFIP directo requiere `AFIP_KEY`; Sistemas360 no).
- **Ajustes más cerrado:** `GET /api/config/ajustes` nunca devuelve `afip_key` y `PUT` lo rechaza; para roles distintos de admin se ocultan también `mercadopago_access_token`, `mercadopago_webhook_secret`, `facturacion_s360_token` y `telegram_bot_token` (el admin sigue viendo los tokens que edita en Ajustes).
- **JWT_SECRET:** `setup-oracle.sh` ahora genera un secreto real en `/etc/apex-mayorista.env` con `chmod 600` y el unit usa `EnvironmentFile=` (antes dejaba `Environment="JWT_SECRET=$(openssl ...)"`, que systemd no ejecuta). En producción se verificó que `/etc/apex-mayorista.env` tiene un secreto real de 64 hex (no el literal). `alta_cliente.py` fuerza `chmod 600` también si el `.env` ya existía.
- **Stock vs lotes:** nuevo `scripts/sincronizar_stock.py`: dry-run por defecto y `--aplicar` para recalcular `productos.stock_actual` desde la suma de lotes activos, solo en productos que controlan stock y tienen lotes (sin tocar productos sin lotes ni lotes/movimientos). `resync_stock_lotes.py` sigue existiendo para el sentido inverso y se actualizó su ruta en el docstring.
- **Pruebas:** `tests/test_tramo_c_seguridad_datos.py` (CSR sin persistir clave, endpoints bloqueados, config sin secretos, lectura de `AFIP_KEY`, setup-oracle, contrato UI) y `tests/test_sincronizar_stock.py` (dry-run, `--aplicar`, idempotencia). Suite completa en verde.

### Tramo A — Pipeline ↔ Repartos ↔ Hoja de Ruta (29/12/2026)

- **Pipeline, detalle del pedido:** `GET /api/pedidos/{id}` agrega `reparto_activo` (`id`, `estado`, `zona_nombre`, `fecha`, `reparto_pedido_id`) usando `reparto_service.reparto_activo_de_pedido`. El detalle muestra “En reparto #X (estado)” con acceso a Repartos para admin/encargado (para otros roles, aviso informativo); al navegar se reemplaza la entrada del overlay en el historial.
- **Hoja de Ruta:** “Cerrar reparto y rendir” ya no usa `confirm()`: abre una confirmación inline con Cancelar / Cerrar reparto y rendir y estado de ocupado. También pasaron a confirmaciones inline el rechazo/reprogramación y la entrega con deuda. Cada parada muestra si el ticket/remito está impreso o sin imprimir (`_rp_to_dict` incorpora `remito_impreso`).
- **Repartos:** las tarjetas resaltan `EN_RUTA` (verde, “En la calle”) y `CARGADO` (celeste, “Listo para salir”); el detalle de un reparto en ruta enlaza a Hoja de Ruta. Los pedidos pendientes distinguen y explican `PREPARADO` (“Remito impreso · va aunque no sea su día de visita”) y `REPROGRAMADO`, y cada parada muestra el estado del remito (se refresca al imprimir los remitos). Pasar a En ruta sin repartidor pide confirmación inline en lugar de `confirm()`.
- **Verificación:** `tests/test_repartos_pipeline_conexion.py` (detalle con reparto activo + `remito_impreso` en la parada, contrato UI de las tres pantallas); suite completa en verde y `frontend/dist` recompilado.

### Flujo 8 — entregar y cobrar (29/12/2026)

- **Todo o nada:** venta, stock, cobro, deuda y devoluciones se guardan juntos. Dos toques o un reintento por mala señal no duplican la entrega; si se perdió la respuesta, la pantalla se da cuenta y avisa.
- **Pago anticipado:** `Pedido.anticipo` y `POST /api/pedidos/{id}/pago` (botón *Registrar pago* en el detalle de Pipeline; admin y encargado). Entra a la caja central y se descuenta de lo que cobra el repartidor. Sirve también para una seña. Un pedido Anticipado sin pago registrado se cobra en la puerta o queda como deuda.
- Si el pedido se rechaza o anula, lo pagado queda a favor en la cuenta del cliente (saldo negativo).
- **Hoja de Ruta:** muestra lo de hoy (día argentino) y lo que sigue en la calle o cargado de otros días. Permite cobrar con dos medios y recibir un pago de un cliente de cuenta corriente.
- El repartidor entra directo a su Hoja de Ruta.
- La foto se achica antes de subirla; no se guarda una firma en blanco.
- Pruebas: `tests/test_flujo_entregas.py`
- **Falta:** entregar sin señal (M6). Hoy lo cargado queda en pantalla para reintentar.
- **Versión de prueba local:** `data/prueba/abrir.bat` (no está en git), puerto 8090.

### Remitos en media hoja (29/12/2026)

- Remitos y resumen salen en A4 apaisada con **dos A5 por hoja** y línea para cortar al medio. Si un pedido no entra, sigue en otra media hoja ("hoja 1 de 2"). El total y la firma van siempre juntos.
- El consolidado de carga sigue en A4 entera: es un solo papel por reparto.

### Flujo 7 — armar y cargar el reparto (29/12/2026)

- **Fecha de entrega:** si el pedido tiene fecha, manda esa fecha: entra al armar ese día (o después, si quedó atrasado) y nunca antes. Sin fecha sigue la regla de siempre (Preparado cualquier día; Confirmado y Reprogramado según el día de visita).
- **Pedidos pendientes** muestra todo lo que se puede cargar, con el motivo de lo que no entró solo. Incluye clientes sin zona y, con "Ver otras zonas", el resto.
- **Armar:** todo o nada. Sin pedidos no crea un reparto vacío; dos personas armando a la vez no ponen un pedido en dos camiones; el mismo cliente queda junto.
- **Reparto ya cargado o en la calle** no acepta pedidos nuevos (antes quedaban perdidos). De Cargado se puede volver a En preparación.
- **Descartar** y **cambiar la fecha** de un reparto que no salió. Uno vacío no avanza.
- **Sin terminar de otros días:** se ven siempre en la lista.
- **Falta de mercadería:** descuenta lo separado para otros repartos (`en_otros_repartos`); prioridad al más adelantado y después al que se armó primero. También avisa al pasar a Cargado.
- Un pedido entregado a medias vuelve a Reprogramado, no a Confirmado (se podía modificar lo ya cobrado).
- **Imprimir:** consolidado de carga (siempre actualizado, mismo número) y remitos en el orden de las paradas.
- El día por defecto es el argentino.
- Pruebas: `tests/test_flujo_repartos.py`
- **A corregir en el flujo 8:** Hoja de Ruta muestra solo los repartos del día y usa la fecha UTC.

### Flujo 6 — revisar e imprimir (29/12/2026)

- **Volver a imprimir:** desde Preparado (todos, con o sin resumen) o desde el detalle de un pedido preparado o en ruta. No cambia el estado (`reimprimir` en `/api/pedidos/pipeline/pdf`). Antes, si fallaba la descarga, el remito no se podía volver a sacar.
- **Hora argentina en los PDF:** el servidor trabaja en UTC; salían con 3 horas de más y, después de las 21, con la fecha de mañana.
- **PDF legible:** los nombres largos bajan de renglón y el bulto dice cuántas unidades trae (`bulto x12`).
- **Stock justo:** "Confirmar solo stock disponible" atiende primero al pedido más viejo (antes, al más nuevo).
- **Pantalla vieja:** mover, anular, confirmar o descartar en lote usan el estado real del pedido. Antes "Descartar todo" podía anular uno recién confirmado por otra persona, y se podía mover uno que ya estaba en ruta.
- **Mientras se imprime** nadie modifica esos pedidos: el papel coincide con lo cargado.
- **Tablero:** se actualiza solo cada minuto si nadie lo usa. De entregados, rechazados y anulados manda los últimos 50, con la cantidad y el importe de todos.
- Pruebas: `tests/test_flujo_revisar_imprimir.py`
- **Para decidir:** el PDF de Confirmados incluye también pedidos con fecha de entrega futura.

### Flujo 5 — Autoventa (29/12/2026)

- **Todo o nada:** pedido, venta, stock y cobro se guardan juntos. Antes un corte a mitad dejaba el pedido sin venta ni cobro, y el reintento contestaba "registrado". `crear_venta`, `agregar_item`, `confirmar_venta`, `registrar_ingreso` y `registrar_cobro` aceptan `commit=False`.
- **Operaciones simultáneas:** `caja_reparto_service.tomar` hace esperar a las demás. Antes se perdían cobros, fallaba la numeración y rendir varias veces a la vez ingresaba la plata más de una vez en la caja central.
- **Cobro de saldo** cortado: se repite con la misma clave y no descuenta dos veces.
- **Ruta de otro día:** sigue visible hasta rendirla (`de_otro_dia`). Una sola ruta abierta por persona.
- **Ruta cerrada desde la oficina** con ventas en el teléfono: entran en la ruta nueva de esa persona (`resolver_ruta`).
- Si la app se cierra mientras manda una venta, la retoma al volver. El carrito vuelve con su cliente.
- Venta sin señal: conserva la fecha en que se hizo (hasta 7 días atrás).
- Solo pedido queda `CONFIRMADO` (antes `REPROGRAMADO`): reserva stock y sigue el camino normal. La entrega parcial sigue en `REPROGRAMADO`.
- "Cerrado" y "Ausente" se guardan como tales. No se vende a clientes ni productos de baja, salvo lo ya entregado sin señal.
- La caja de la ruta se actualiza con cada venta y muestra lo que falta sincronizar.
- El preventista con permiso `gestionar_clientes` ve "Nuevo cliente". El login devuelve `id` y `permisos` (la pantalla usaba siempre el id 1).
- Pruebas: `tests/test_flujo_autoventa.py`
- **Falta:** no hay carga de camioneta: lo vendido baja del stock general y no se puede controlar lo que vuelve. Cobrar un saldo necesita señal.
- **Misma falla, a corregir en el flujo 8:** `entrega_service` guarda la venta y el cobro por separado.

### Flujo 4 — tomar pedidos (28/12/2026)

- **Toques rápidos en "+1" perdían unidades** (los pedidos simultáneos se pisaban). Ahora el servidor toma el pedido antes de modificarlo (`pedido_service._tomar_pedido`) y la pantalla manda los cambios de a uno, en orden.
- Elegir un cliente ya no crea un pedido vacío: se crea con el primer producto. Si quedó uno sin confirmar, se retoma.
- **Modificar un pedido confirmado:** `POST /api/pedidos/{id}/reabrir` (vuelve a Nuevos, libera stock, desmarca el remito). No se puede si está preparado o en un reparto.
- Fecha de entrega y nota por pedido; la nota sale en el remito y en Hoja de Ruta. Al entregar, `fecha_entrega` pasa a ser la real.
- Se ven todos los clientes y productos (antes, los primeros 200). Filtro "Visita de hoy".
- Pruebas: `tests/test_flujo_pedidos.py`
- **Modo sin conexión:** resuelto en Tramo B (29/12/2026): Nuevo Pedido funciona offline con cola idempotente; ver “Tramo B — pedidos de preventa offline”.

### Flujo 3 — precios y promociones (28/12/2026)

- **Una sola regla de promociones** (`promo_service.py`, espejo en `frontend/src/utils/promos.js` para Autoventa sin señal). Si se cambia una, cambiar la otra: `tests/test_flujo_precios.py` compara las dos.
- Autoventa ahora aplica ofertas y bonificaciones; Nuevo Pedido ahora aplica los grupos de bulto.
- Las ofertas miden en unidades sueltas (un bulto de 12 cuenta 12) y se calculan sobre el precio ya con descuento de bulto. Con varias ofertas vigentes gana la que más conviene al cliente.
- Una oferta con fecha de fin hacía fallar la venta y la entrega. Corregido. Las fechas del formulario ahora se guardan en UTC.
- El cupo (`max_unidades`) se respeta y cuenta lo vendido con la oferta más lo prometido en pedidos.
- Un producto que falta en la lista del cliente usa el precio de la lista general; lista desactivada = general; el aumento de la general mueve también el Precio Venta.
- No se puede vender un producto sin precio cargado (salvo lo ya vendido sin señal).
- **Falta:** pantalla para poner el precio de un producto puntual en una lista que no sea la general; al anular una venta no se devuelve el cupo de la oferta.

### Compras, stock y proveedores — 28/12/2026
- **Stock duplicado al recibir:** el lote ya recalcula `stock_actual` y además se sumaba aparte. Ahora sale solo de los lotes (`compra_service._ingresar_mercaderia`). También faltaba `flush` al bajar stock (`SessionLocal` usa `autoflush=False`: las pruebas nuevas usan lo mismo)
- **Recepción parcial** se puede completar; **anular** según estado: pedido, faltante o compra recibida (solo con lotes intactos y sin pagos)
- **Pago con la caja** salda la deuda de la compra; el saldo del proveedor ya no resta dos veces los pagos; un pago cargado desde Caja también baja la deuda
- **Pantallas:** carga por bulto o unidad, "Recibir después", precio de venta que sí se guarda, cuenta del proveedor (deuda, pagos, anular). Repositor ve Compras en solo lectura
- Pruebas: `tests/test_flujo_compras.py`

### Carga inicial: roles, dirección y lista de clientes — 28/12/2026

- **Usuarios:** no se podían crear preventistas, repartidores ni administrativos (los rechazaba la pantalla y el servidor). Los roles válidos salen ahora de `ROLES` en `app/auth/permisos.py`; la matriz suma Repartos y Autoventa.
- **Clientes:** la ficha no tenía **dirección**, que es la que ve el repartidor. La lista mostraba solo los primeros 50 sin avisar; ahora trae hasta 1000 e informa el total.
- **Falta:** importar clientes desde Excel, cargar la deuda inicial y dar de baja un cliente desde la pantalla.
- **Tests:** `tests/test_carga_inicial.py`.

### Repartos: recorrido aprendido por zona — 24/12/2026

- **Aprende solo:** cada entrega guarda la hora (`reparto_pedidos.entregado_en`). `recorrido_service.py` calcula el orden habitual con los últimos 6 repartos de la zona, por mayoría; no hay tabla del recorrido.
- **Qué no cuenta:** reprogramados, Autoventa y los días en que se cargó todo junto (mediana menor a 60 s entre paradas).
- **Clientes nuevos:** van donde menos desvían (línea recta), con la ubicación de la ficha, de una entrega anterior o del pedido tomado en el local. Sin ubicación quedan al final, marcados.
- **Pantallas:** *Armar automático* ya sale ordenado y *Ordenar recorrido* lo reaplica (`POST /api/repartos/{id}/ordenar-recorrido`, antes de salir). Si se acomodó a mano, agregar pedidos no lo cambia. Hoja de Ruta muestra el número de visita real.
- **Tests:** `tests/test_recorrido_aprendido.py`.

### Productos: edición rápida y filtro por marca — 24/12/2026

- **Edición rápida:** botón en Productos (admin/encargado, no en celular) que vuelve editable la grilla: nombre, código, marca, costo, precio unitario y de bulto, unidades por bulto, stock y categoría. Tab avanza, Enter baja, Esc deshace, Ctrl+S guarda. Nada se guarda hasta confirmar.
- **Guardado:** `POST /api/productos/edicion-rapida` recibe solo lo cambiado; una fila con error no frena las demás. El stock genera movimiento y no se pisa si cambió mientras se editaba.
- **Marca:** filtro con buscador (`BaseCombobox.vue`), con cantidad por marca y "Sin marca".
- **Tests:** `tests/test_edicion_rapida.py`.

### Reparto: reprogramar, cobro en la puerta, cierre y repartidor — 22/12/2026

- **Reprogramar** registraba la venta completa, descontaba stock y sumaba el cobro. Ahora no entrega nada (el servidor ignora cantidades y cobros), y el pedido queda para otro reparto.
- **Cobro:** sin cobro informado se asumía pago total en efectivo. Ahora lo que no se paga en contra entrega queda como deuda (venta en cuenta corriente con pago a cuenta), los anticipados no se cobran de nuevo y no se acepta cobrar de más.
- **Descuentos:** la venta de una entrega ignoraba las promociones y el descuento por bulto del pedido. Se prorratean en `entrega_service.descuentos_unitarios()`; la pantalla usa `precio_neto`.
- **Cierre:** un reparto con la caja abierta solo se cierra al rendir. Los que quedaron cerrados sin rendir se pueden rendir igual.
- **Repartidor:** el encargado lo elige al armar y lo puede cambiar antes de salir (`GET /api/repartos/repartidores`, `PUT /api/repartos/{id}/repartidor`).
- **Pendiente de decidir:** los reprogramados reaparecen en Repartos solo el día de visita del cliente.
- **Tests:** `tests/test_reparto_cobros_y_cierre.py`.

### Reportes: bultos, trimestre anterior y datos de ejemplo — 22/12/2026

- **Bultos:** `semanal`, `mensual`, `trimestral`, `resumen`, `por-categoria`, `stock-por-velocidad` y el top de Telegram contaban un bulto como una unidad: rankings mal ordenados y costo subestimado. La pantalla Reportes mostraba mal las unidades; la ganancia mal calculada viajaba en la API pero no se muestra ahí.
- **Trimestre anterior:** se comparaba contra el trimestre de otro año, y algunos trimestres abarcaban 4 meses. Ahora usa `_add_meses`.
- **Sin base previa** la variación es `None` ("sin datos") en vez de un porcentaje gigante.
- **Pantalla:** se quitaron las cifras y productos de ejemplo que aparecían si no había ventas o fallaba la API; "Datos sincronizados" ya no sale si algo falló.
- **Tests:** `tests/test_reportes_bultos.py`.

### Dashboard mayorista — 22/12/2026

- **Pedido del dueño:** el Dashboard seguía siendo el del comercio minorista (picos por hora, recargas, efectivo/transferencia). Se rehízo sobre el ciclo preventa → reparto → cobranza. Detalle de pantalla en `MAESTRO.md` §3.
- **Backend:** `GET /api/dashboard/mayorista` y `app/services/dashboard_mayorista_service.py`. Los endpoints anteriores se conservan (los usan otras vistas).
- **Bultos:** cantidades y costos se convierten con `venta_service.unidades_base()` / `costo_vendido()`, regla única también para los endpoints viejos.
- **Frontend:** gráficos SVG propios sin dependencias nuevas, transiciones que respetan `prefers-reduced-motion`, y sin `mockData`: si la API falla se avisa en vez de mostrar cifras inventadas.
- **Verificación:** `tests/test_dashboard_mayorista.py`; suite completa solo con las 3 fallas preexistentes; prueba en navegador con base sembrada aparte en 360/390/1366 px, claro y oscuro, como admin, preventista y repartidor.

### Arquitectura Pipeline ↔ Repartos ↔ Hoja de Ruta: puente de Preparados y reglas de estado — 22/12/2026

- **Flujo completo:** Nuevos (`BORRADOR`) → Confirmado (`CONFIRMADO`, compromete ATP) → **PDF pedidos** (marca `remito_impreso` y pasa a `PREPARADO`) → **Repartos** arma la hoja de ruta de la zona (`PLANIFICADO → EN_PREPARACION → CARGADO → EN_RUTA`; al pasar a `EN_RUTA` se abre la caja del reparto y los pedidos pasan a `EN_RUTA`) → **Hoja de Ruta** entrega por parada (genera Venta, descuenta stock FEFO, cobra en caja del reparto, boleta/remito) y deja el pedido `ENTREGADO` / `REPROGRAMADO` / `RECHAZADO`; al cerrar el reparto se rinde la caja. Los reprogramados vuelven a estar disponibles para otro reparto.
- **Arreglo del puente:** `reparto_service.pedidos_pendientes_para_zona` no incluía `PREPARADO`, así que los pedidos recién impresos en Pipeline desaparecían de “Pedidos pendientes” y de “Armar automático”. Ahora los `PREPARADO` entran siempre para su zona (ya tienen ticket y están listos para despachar, sin depender del día de visita); `CONFIRMADO`/`REPROGRAMADO` mantienen la regla de zona + día de visita. `/api/repartos/pendientes` ya devolvía `estado` y la lista de Repartos muestra el chip Preparado/Confirmado/Reprogramado.
- **Estados coherentes:** volver un reparto de `EN_PREPARACION` a `PLANIFICADO` ya no baja a `CONFIRMADO` los pedidos con remito impreso (conservan `PREPARADO`; los que no tienen remito sí vuelven a `CONFIRMADO`).
- **Guardas de integridad:** un pedido que está en un reparto activo (parada pendiente en `PLANIFICADO`/`EN_PREPARACION`/`CARGADO`/`EN_RUTA`) no se puede anular (ni por Pipeline, ni por `/anular`, ni en el descarte masivo de colgados) ni bajar de Preparado a Confirmado desde Pipeline: el servicio responde con el número de reparto y pide quitarlo primero desde Repartos. `reparto_service.reparto_activo_de_pedido` es la consulta compartida.
- **Verificación:** `tests/test_repartos_pipeline_conexion.py` (pendientes/armado con preparados de otro día, conservación de Preparado con remito, bloqueo en reparto activo, flujo completo Preparado→Reparto→EN_RUTA→entrega en Hoja de Ruta→Venta/ENTREGADO/stock, contrato UI); E2E local Repartos: 6 pedidos `PREPARADO` salieron en pendientes y “Armar automático” los cargó en el reparto (paradas P-5..P-10, consolidado, pendientes vacío); `EN_PREPARACION → PLANIFICADO` conservó P-5/P-7..P-10 en Preparado con remito (P-6 sin remito volvió a Confirmado). Suite completa solo con las 3 fallas preexistentes. Sin errores de consola.

### Pipeline: PDF de pedidos confirmados (con o sin resumen) → pasan a Preparado, y sin barra inferior de Caja — 22/12/2026

- **Menú “...” en Confirmado:** igual que en Nuevos, al lado del badge de cantidad; opciones **PDF pedidos** y **PDF pedidos + resumen**. Genera un PDF A4 con un ticket/remito por cada pedido confirmado visible (cliente, dirección, teléfono, pedido, zona, vendedor, condición de pago, entrega, ítems, descuento, total y firma). Con **+ resumen** antepone una página “RESUMEN DE PEDIDOS CONFIRMADOS”: listado de pedidos con zona, pago, ítems y total + total general, y tabla “Productos a preparar” con cantidades agregadas (incluye bonificaciones).
- **Backend:** `POST /api/pedidos/pipeline/pdf` (`PipelinePdfRequest`: `pedido_ids`, `incluir_resumen`) valida dueño y que sigan CONFIRMADO (los demás se omiten), genera el PDF en memoria (`documentos_pdf.pedidos_confirmados_pdf`), y recién si salió bien pasa los incluidos a `PREPARADO`, les marca `remito_impreso = True` y audita `pedido_estado_pipeline` (`lote: pdf_pedidos`) y `pedido_remito_impreso`. Si reportlab no está disponible responde 503 sin tocar estados. Nombre `pedidos_confirmados[_resumen]_AAAAMMDD_HHMM.pdf`.
- **Frontend:** descarga por blob, toast con los pedidos que pasaron a Preparado, recarga el tablero y refresca el detalle si estaba abierto; spinner en el “...” de la columna mientras genera.
- **Barra inferior:** se quitó el ítem **Caja** de `TheBottomNav.vue` (en el MVP era el único visible y solo ocupaba lugar; Caja sigue en el menú lateral) y la barra no se renderiza si no quedan ítems visibles.
- **Verificación:** pytest (`tests/test_pipeline_pdf.py` con pypdf: 2-4 páginas, contenido, resumen, permisos, 503 sin reportlab, transición y auditoría; contrato en `tests/test_pipeline_pdf_confirmados.py`) y E2E móvil 390×844 / escritorio 1280×900: sin barra inferior, menú en Confirmado, descarga `pedidos_confirmados_...pdf` (3 tickets) → Confirmado 0 / Preparado +3 con remito impreso, luego `pedidos_confirmados_resumen_...pdf` (resumen + 2 tickets) → Preparado 6; capturas revisadas. Suite completa solo con las 3 fallas preexistentes. Sin errores de consola.

### Autoventa: vista de lista con la fila de Nuevo Pedido — 30/12/2026

- **Lista:** usa `ProductoFila.vue` (tocar el precio suma, la cantidad se escribe) con la foto del producto (`conImagen`). La foto o el dibujo de reemplazo salen de `components/ui/ProductoImagen.vue`, compartido con la grilla. `ProductCard.vue` queda solo para la grilla.
- **Bultos combinables:** en la lista se pueden cargar por bulto; se guardan como unidades sueltas y se muestran como bultos completos más sueltas.
- **Fix Habituales:** los productos agregados desde ahí entraban al carrito sin sus ofertas y sin foto.
- Pruebas: `tests/test_autoventa_vista_lista.py`.

### Nuevo Pedido: productos en solapas — 30/12/2026

- **Solapas:** las mismas de Autoventa (`ProductosPorCategoria.vue`) más **Promos** si hay ofertas activas. Reemplazan los botones Habitual / Todo / Promos / Carrito; al carrito se entra por la barra de abajo. Se arman con el catálogo ya descargado, con y sin conexión.
- **Búsqueda:** siempre visible y en todo el catálogo.
- **Buscador fijo en celular:** el encabezado `sticky` no funcionaba por el `overflow` del marco de `App.vue`; en las pantallas `sinBarraMovil` ahora es `clip`. Queda fijo solo el buscador; la ficha del cliente se desplaza.
- Pruebas: `tests/test_pedido_nuevo_lista.py`.

### Autoventa: productos en solapas — 30/12/2026

- **Solapas:** reemplazan la tira horizontal de categorías. Orden: **Habituales del cliente** (abierta al elegir cliente si ya compró en 90 días), categorías con productos activos y **Todos los productos**. Se abre una por vez; en celular el título de la abierta queda fijo bajo el encabezado para poder cerrarla desde cualquier punto. Componente `components/ui/ProductosPorCategoria.vue`.
- **Búsqueda:** siempre en todo el catálogo, sin importar la solapa abierta; al limpiarla vuelve la solapa que estaba. `_categoriaFiltro()` en `stores/autoventa.js`, igual con y sin conexión.
- **Respuestas viejas:** `cargarCatalogo` descarta la respuesta si ya se abrió otra solapa o cambió la búsqueda.
- Pruebas: `tests/test_autoventa_categorias.py`.

### Autoventa: botón atrás de Android cierra los sheets apilados — 21/12/2026

- **Problema:** con el listado de clientes, el carrito, la ficha del cliente o sus sub-sheets abiertos, el botón atrás salía de Autoventa (o se iba más atrás de lo debido).
- **Fix:** nuevo composable compartido `frontend/src/composables/useOverlayHistory.js`: mantiene una pila global de overlays (Autoventa + sub-sheets de la ficha) y una marca `__overlayHist` en el historial (misma URL, una entrada por overlay). Al presionar atrás se cierra el overlay de arriba (p. ej. picker → ficha → historial: atrás 1 cierra historial, atrás 2 la ficha, atrás 3 el picker, atrás 4 vuelve a Dashboard). Al cerrar con X/backdrop se saca la entrada con `history.back()`; las transiciones carrito → éxito o carrito → “No compró” reutilizan la misma entrada sin parpadeo ni carreras (los `history.back()` pendientes se esperan antes de empujar nuevas entradas). Al desmontar por navegación se limpia la marca sin llamar `history.back()`.
- **Cobertura:** `AutoventaView.vue` registra carrito, clientes, filtros, info, noCompra, impresora, offline, caja, cobrarSaldo, éxito, ticket, stockConfirm y reintentar; `ClientInfoSheet.vue` registra dirección, cuenta corriente, edición e historial.
- **Verificación:** E2E local Chrome móvil 390×844: picker→ficha→historial (atrás cierra de a uno y vuelve a Dashboard al final), carrito+ficha y carrito+picker (atrás cierra el de arriba y mantiene el carrito), carrito→NoCompra y carrito→éxito (una sola entrada, atrás cierra el sheet y quedás en Autoventa). Sin errores de consola. Tests en `tests/test_autoventa_back_overlays.py`; suite completa solo con las 3 fallas preexistentes.

### Pipeline: el detalle bloquea el scroll de fondo y el botón atrás lo cierra — 21/12/2026

- **Scroll de fondo:** `PipelineView.vue` usa `useScrollLock` cuando hay un overlay abierto (detalle, warnings, descartar, descartar todo o resultado de lote): bloquea html/body y el contenedor scrolleable del shell, y el panel de detalle conserva su propio scroll con `overscroll-contain`. Antes, al llegar al final del detalle o deslizar sobre él, se movía la pantalla de atrás.
- **Botón atrás de Android:** cada overlay abierto empuja una entrada al historial (misma URL, estado `__pipelineOverlay`); al presionar atrás se cierra el overlay de arriba (primero un modal si hay uno sobre el detalle, después el detalle) sin salir de Pipeline. Al cerrar con X/backdrop/Entendido se saca esa entrada con `history.back()` para que el siguiente atrás siga el curso normal (vuelve a Dashboard). Si se navega a Hoja de Ruta desde el detalle, la entrada se reemplaza (`router.replace`) y se limpia la marca del historial para que atrás desde Hoja de Ruta vuelva a Pipeline.
- **Verificación:** E2E local Chrome móvil 390×844 y escritorio 1280×900: detalle con 20 ítems (scroller 1449 px) → rueda hasta el fondo sin mover `window.scrollY` (342 px) y con body/html/shell en `overflow: hidden`; atrás cierra el detalle y queda en `/app/pipeline`; X limpia la entrada y el atrás siguiente va a Dashboard; con modal sobre detalle, atrás 1 cierra el modal, atrás 2 el detalle, atrás 3 Dashboard; ídem warnings sobre detalle; “Ir a Hoja de Ruta” → `/app/hoja-ruta` sin marca residual y atrás vuelve a Pipeline. Sin errores de consola. Tests en `tests/test_pipeline_overlay_scroll_back.py`.

### Pipeline: columna Nuevos, swipe de tarjetas, acciones en lote y remito impreso — 21/12/2026

- **Estado BORRADOR → Nuevos:** la columna y el badge pasan a mostrarse como “Nuevos” (singular “Nuevo”); el estado interno sigue siendo `BORRADOR` para no romper datos ni transiciones. También en el historial del cliente.
- **Swipe de tarjetas (`PipelineView.vue`):** en táctil (y con mouse en pantallas angostas) deslizar a la derecha confirma el pedido en Nuevos (o lo pasa a Preparado desde Confirmado) y a la izquierda abre el descarte (pasa a Anulado, pide motivo opcional). Fondo verde/rojo con la acción mientras se desliza, umbral 72 px, vibración al superarlo y no dispara el detalle al soltar. En pantallas < 1024 px el tablero muestra una columna por vez con pestañas por estado (así el swipe no pelea con el scroll horizontal); en escritorio sigue el tablero con arrastrar y soltar nativo entre columnas.
- **Menú “...” en la columna Nuevos:** al lado del badge de cantidad abre **Confirmar todo**, **Confirmar solo stock disponible** (confirma solo los que tienen stock para todos sus ítems y muestra un modal con los omitidos y el motivo) y **Descartar todo** (con confirmación). Backend: `POST /api/pedidos/pipeline/lote` (`confirmar_todos` / `confirmar_con_stock` / `descartar_todos`) procesa cada pedido por separado, respeta dueño (preventista solo los propios), audita cada cambio (`lote: accion`) y devuelve confirmados, descartados, omitidos y confirmados con avisos. “Confirmar todo” confirma aunque haya faltante de stock y lista los avisos en el modal de resultado.
- **Remito impreso:** nueva columna `pedidos.remito_impreso` (BOOL, default 0, migración en `_migrate_new_columns`), expuesta en pedidos/pipeline/detalle. Endpoints `POST /api/pedidos/{id}/remito-impreso` (marcar/desmarcar) y `POST /api/pedidos/remitos-impresos` (lote diario), con auditoría `pedido_remito_impreso`. En Pipeline la tarjeta muestra el chip **IMPRESO** y el detalle permite marcar/desmarcar el remito (listo para cuando se defina el formato de impresión: A4 con original+duplicado o térmico).
- **Tests:** `tests/test_pipeline_lote_remito.py` (lote, stock disponible, descarte, permisos, remito individual/lote, etiqueta Nuevos) y `tests/test_pipeline_swipe_lote_remito.py` (contrato UI/backend). Verificación E2E local en Chrome móvil 390×844 y escritorio 1280×900: swipe derecha confirma, swipe izquierda descarta con modal, menú de columna con las tres acciones y modales de resultado, chip IMPRESO persistente tras recargar; sin errores de consola.

### Aviso superior de sin conexión: se oculta solo a los 3 segundos — 21/12/2026

- **Problema:** al quedarse sin wifi (mientras el celular pasaba a datos móviles), el banner rojo fijo de `OfflineIndicator.vue` (`fixed top-0`) tapaba el encabezado con botones e info de uso.
- **Fix:** el aviso informativo (sin conexión o catálogo desactualizado sin pendientes) se muestra 3 segundos y se oculta solo (`AVISO_MS = 3000`, `avisoVisible` + `watch([showIndicator, autoOcultar])`). Si sigue sin conexión y cambia el contador de pendientes no reaparece. Los avisos ámbar con acciones (ventas/caja sin subir o venta rechazada: Sincronizar / Descartar) siguen visibles hasta resolverse. Si la conexión vuelve a cortarse, se muestra de nuevo por 3 s.
- **Verificación:** Chrome móvil (390×844): rojo visible a los 0,35 s y 1,85 s, oculto a los 3,65 s; reaparece al cortar de nuevo; ámbar con venta rechazada sigue visible a los 4,2 s y desaparece al resolverse. Tests en `tests/test_offline_aviso_temporal.py` + los existentes de indicadores (114 en verde). Build OK.

### Service worker: aviso de versión nueva en vez de recargar la app sola — 21/12/2026

- **Qué pasaba:** al abrir la app después de un deploy, el SW nuevo se instalaba apenas cargaba la página (`install` hacía `skipWaiting()` y `activate` hacía `clients.claim()`), disparaba `controllerchange` y `App.vue` recargaba la página entera a los pocos segundos (lo que tarda en bajar e instalar el shell). Confirmado en los logs de nginx: cada vez que cambiaba `sw.js` (stamp por commit) la apertura siguiente hacía `sw.js` + `cache.addAll` + recarga 1-5 s después; en aperturas sin deploy nuevo no pasaba.
- **Fix:** el SW ya no hace `skipWaiting()` al instalar: la versión nueva queda esperando y `App.vue` muestra un aviso flotante “Nueva versión disponible” con botón **Actualizar** y otro para descartarlo. Solo se recarga si la persona toca **Actualizar** (manda `SKIP_WAITING`, espera `controllerchange` y recarga una vez, con red de seguridad de 2,5 s). Si se descarta o no hay ninguna ventana abierta, el navegador activa la versión nueva solo al próximo arranque. Se revisa si hay actualización al volver a la pestaña (throttle 30 min) y el registro usa `updateViaCache: 'none'`.
- **Verificación:** E2E local con Chrome: primera instalación sin recarga; bump de `sw.js` → aviso a los ~3 s sin recargar (la app sigue funcionando); clic en Actualizar → una sola recarga, SW nuevo activo y caché vieja borrada; reapertura sin aviso ni recarga; descartar → sin recarga y al reabrir se activa la versión nueva automáticamente. Tests en `tests/test_sw_actualizacion.py`.

### Autoventa: confirmar pedido sin entrega (“solo pedido”) y visita sin compra — 21/12/2026

- **Solo pedido (`autoventa_service.py`):** si ningún ítem se pasa a **Entrega ahora**, `POST /api/autoventa` crea solo el `Pedido` (estado `REPROGRAMADO`, `fecha_entrega` vacía, `cantidad_entregada = 0`) sin `Venta`, boleta, ticket, cobros, caja, cuenta corriente ni movimientos de stock. No exige caja abierta ni forma de pago; los cobros recibidos se ignoran. La respuesta incluye `solo_pedido: true`, `venta: null`, `ticket: null` y el pedido con sus totales. El remanente se puede cargar después en un reparto y entregar.
- **Visitas:** toda venta (completa o parcial) y todo solo pedido registran una `VisitaCliente` `COMPRO` asociada al pedido (clave idempotente `autoventa-pedido-{id}`). La visita sin compra usa `POST /api/pedidos/visitas` con motivo (`sin_plata`, `sin_stock`, `sin_espacio`, `precio_alto`, `cerrado`, `ausente`, `otro` + detalle opcional; `otro` exige detalle) y resultado `NO_COMPRO`. El endpoint acepta `fecha` real, `idempotency_key` (un reintento no duplica aunque la ruta se haya cerrado después), `reparto_id` y coordenadas; valida que la ruta sea de autoventa, esté `EN_RUTA` y pertenezca al usuario. Nuevas columnas `visitas_cliente.reparto_id` e `idempotency_key` (con migración en `_migrate_new_columns`).
- **Carrito (`CartSheet.vue`):** con ítems en Pedido y nada en Entrega ahora, el pago se oculta, se muestra “Total del pedido” y el botón cambia a **Confirmar pedido** / **Guardar pedido offline**. El botón **No compró** está en la barra inferior, en el encabezado del carrito y en el menú del header; la barra y el resumen desktop aclaran “Solo pedido · sin entrega ahora”. La pantalla de éxito (`SaleSuccessSheet.vue`) muestra “Pedido registrado” / “Pedido guardado offline”, el número de pedido, Total pedido, Sin entrega / Sin cobro, oculta impresión y “Ver ticket”, y el botón pasa a “Seguir vendiendo”.
- **Visita sin compra (`NoCompraSheet.vue`):** sheet con los motivos en chips, detalle opcional (obligatorio para Otro), aviso si hay productos en el carrito que se descartan, pista offline y bloqueo de scroll (`useScrollLock`). Al registrar: toast, se cancela el intento pendiente, se limpia el cliente/carrito y se abre el selector de clientes. Offline se encola como `tipo: 'visita'` con la hora real del teléfono y `idempotency_key`; al volver la conexión se sincroniza antes de permitir cerrar la ruta (junto con ventas y pedidos). La hoja **Modo offline** lista pedidos/ventas/visitas pendientes con cliente y motivo. Se cambiaron los íconos inexistentes `fa-wifi-slash` por `fa-plug-circle-xmark` en los avisos sin conexión.
- **Tests:** `tests/test_autoventa.py` (solo pedido sin venta ni movimientos, idempotencia, visita COMPRO en venta y parcial, remanente entregable) y `tests/test_visitas_autoventa.py` (fecha real, dedupe, ruta inactiva, dueño, reintento con ruta cerrada); contrato de UI/cola en `tests/test_autoventa_solo_pedido_visita.py`; `NoCompraSheet.vue` sumado a `tests/test_scroll_lock_autoventa.py`. Suite completa: solo las 3 fallas preexistentes conocidas.
- **Verificación:** Chrome móvil (390×844) y desktop (1280×900), online y offline: pedido sin entrega (3 pedidos `REPROGRAMADO`, `fecha_entrega` nula, 0 ventas, stock intacto, caja $0), visita sin compra desde la barra, el menú y el carrito (motivos, validación de Otro, aviso de carrito), pedido y visita encolados offline con hora real y sincronizados al volver sin duplicar (6 visitas: 3 `COMPRO` + 3 `NO_COMPRO`), sin scroll horizontal ni errores de consola. Build OK.
- **Revisión posterior:** las ventas y pedidos offline ahora mandan `fecha_visita` (hora del teléfono al confirmar) y la visita `COMPRO` la conserva en vez de usar la hora de sincronización; la visita sin compra offline también captura las coordenadas GPS si están disponibles. La resolución de reintentos por `idempotency_key` se unificó en `_resultado_existente_por_clave` y la migración crea ambos índices de `visitas_cliente` (`reparto_id` e `idempotency_key`) también en bases existentes. Tests nuevos: `test_autoventa_offline_preserva_fecha_visita_compra` y `test_router_autoventa_acepta_fecha_visita_offline`.

### Autoventa: botón Lista / Grilla con preferencia guardada en el usuario — 21/12/2026

- **UI:** al lado de **Filtrar y ordenar** hay un botón que alterna entre grilla y lista (ícono y texto cambian según el modo actual; `aria-label` y `title` explican la acción). En modo lista `ProductCard` se compacta a una fila horizontal con miniatura, nombre/marca, precios, stock, selector U/B, stepper/Agregar; el skeleton de carga también respeta el modo. En mobile (390 px) y desktop no genera scroll horizontal.
- **Persistencia en el usuario:** nueva columna JSON `usuarios.preferencias` (migración SQLite en `_migrate_new_columns`) y endpoints autenticados `GET/PUT /api/auth/preferencias` (el PUT valida `autoventa_vista` = `grilla|lista` y fusiona cambios parciales); `/api/auth/me` también las devuelve. Nuevo store `frontend/src/stores/userPreferences.js`: la fuente de verdad es la cuenta, con caché por `username` en localStorage para arrancar rápido y seguir sin conexión; si se cambia offline queda `pendiente` y se empuja al servidor en la próxima carga. Un contador de versión evita que una respuesta vieja pise un click reciente.
- **Tests:** `tests/test_usuario_preferencias.py` (aislamiento por usuario, merge parcial, validaciones, JSON corrupto, migración) y contrato de UI en `tests/test_autoventa_vista_lista.py`.
- **Verificación:** Chrome móvil (390×844) y desktop (1280×900): botón al lado del filtro, cambio a lista con tarjetas de 366×89 px en mobile, persistencia en backend (`{"autoventa_vista":"lista"}`), recarga borrando la caché local y recuperando lista desde el usuario, vuelta a grilla guardada en backend. Sin errores de consola. Build OK. Suite completa: solo las 3 fallas preexistentes conocidas.

### Autoventa: entrega parcial con carrito Pedido / Entrega ahora — 21/12/2026

- **Carrito (`CartSheet.vue`):** debajo de los productos pedidos se agrega el separador `--- entrega ahora ---`. Manteniendo presionado un producto (touch o mouse, ~180 ms) se lo arrastra con feedback visual y auto-scroll hacia/desde Pedido o Entrega ahora. También hay botones de respaldo (`Entregar`, `A pedido`, `Entregar todo` / `Volver todo a pedido`) y los steppers permiten entregar solo una parte: el resto queda prometido en la misma línea (se muestra en ambas secciones).
- **Totales y pago:** se muestran por separado subtotal pedido, descuento bulto pedido, total pedido, subtotal entregado, descuento bulto entregado y total a cobrar ahora. Las sugerencias de efectivo incluyen **Total entregado** y **Total pedido** además de `$5.000`, `$10.000` y `$20.000`; el vuelto, los cobros, la caja de ruta y la cuenta corriente se calculan solo sobre lo entregado. El botón confirma “parcial” cuando queda pendiente.
- **Backend (`crear_autoventa`):** cada ítem acepta `cantidad_entregada` (por defecto la cantidad pedida). El `Pedido` guarda lo pedido y lo pendiente con `cantidad_entregada` por ítem y queda `REPROGRAMADO` si falta entregar; la `Venta`, el stock FEFO, la caja de ruta, la boleta y la cta. corriente se mueven solo por lo entregado. El descuento por bulto del pedido y el de la entrega se calculan por separado; la boleta usa el descuento entregado. El remanente puede incorporarse a un reparto y entregarse después.
- **Offline e idempotencia:** el payload encolado incluye `cantidad_entregada` y los descuentos congelados de pedido y entrega; el ticket provisional muestra solo lo entregado. La respuesta idempotente devuelve estado y totales del pedido. La pantalla de éxito avisa “Entrega parcial registrada/guardada offline” y el saldo prometido.
- **Tests:** seis casos nuevos en `tests/test_autoventa.py` (multi-ítem, cta. corriente, validaciones, idempotencia, stock solo entregado, remanente en reparto), tres en `tests/test_bulto.py` (descuento recalculado, bulto completo, offline) y contrato de UI/payload en `tests/test_autoventa_entrega_parcial.py`.
- **Verificación:** Chrome móvil (390×844) y desktop (1280×900) con long-press drag real por touch y mouse, ajuste de cantidad 3 → 2 pendientes + 1 entregada, sugerencias de pago ($1.000 entregado / $3.500 pedido), venta parcial confirmada: Venta $1.000, Pedido $3.500 `REPROGRAMADO`, stock solo bajó lo entregado, caja $1.000 y boleta generada. Sin errores de consola. Build OK.

### Autoventa: bloquear scroll del fondo al abrir ficha del cliente y sheets — 19/12/2026

- **Bug:** al hacer swipe con la ficha del cliente abierta en mobile, el fondo seguía scrolleando porque los sheets de Autoventa no bloqueaban el scroll de la página.
- **Solución:** nuevo composable `frontend/src/composables/useScrollLock.js` con contador de bloqueos (soporta submodales apilados) que bloquea `html`/`body` (overflow hidden + overscroll-behavior none), bloquea los contenedores scrolleables del shell (`#app .overflow-y-auto` / `overflow-auto`) y restaura estilos/scroll al cerrar. Se aplicó a ficha, dirección, cuenta corriente, edición, historial, picker, carrito y cobro de saldo. Además las áreas scrolleables de los sheets usan `overscroll-contain` para evitar scroll chaining.
- **Verificación:** con Chrome mobile emulado (390×600) un swipe en el fondo movió la página (0 → 310), y con la ficha abierta el `scrollY` quedó fijo en 310; al abrir/cerrar el submodal de dirección el bloqueo siguió activo y se liberó recién al cerrar la ficha (`overflow` volvió a `visible`). Sin errores de consola. Test `tests/test_scroll_lock_autoventa.py`. Build OK.

### Autoventa: botón Historial en la ficha del cliente con pedidos, fechas, cantidades e importes — 19/12/2026

- **Botón Historial:** agregado al pie de la ficha del cliente (junto a Cerrar). Abre `ClientHistorySheet.vue` (z-index sobre la ficha, bottom sheet en mobile / card en desktop).
- **Resumen:** pedidos no anulados, importe total, ticket promedio y fecha del último pedido.
- **Más pedidos:** top 5 productos por cantidad de pedidos e importe facturado.
- **Lista de pedidos:** número, estado con badge (Entregado/Confirmado/Preparado/En ruta/Reprogramado/Rechazado/Anulado), fecha de pedido y entrega, origen, condición de pago, cantidad de ítems e importe total. Cada pedido se expande para ver sus productos, cantidades con unidad, precio unitario, subtotales, bonificados, descuentos y total.
- **Backend:** nuevo `cliente_historial_service.historial_cliente` y endpoint `GET /api/clientes/{cliente_id}/historial?limite=50` (excluye borradores; incluye anulados en la lista pero no en el resumen; 404 si el cliente no existe).
- **Offline/local:** muestra aviso claro en lugar de intentar cargar el historial. Estado vacío “Sin pedidos registrados.”
- **Tests:** `tests/test_cliente_historial.py` (resumen, top productos, límite/hay_mas, endpoint/404) y contrato en `tests/test_autoventa_info_cliente.py`. Verificado en navegador PC y mobile sin errores ni desbordes. Build OK.

### Autoventa: botones de edición por sección en la ficha del cliente + fila Dirección siempre visible — 19/12/2026

- **Fila Dirección siempre visible:** antes se ocultaba si el cliente no tenía `direccion` ni coordenadas (`v-if`); ahora la sección Contacto se muestra siempre con “Sin cargar” / “Sin dirección cargada”. Si no hay dirección, tocar la fila abre directamente la edición de contacto para agregarla.
- **Botones de edición (lápiz):** visibles para admin/encargado en cada segmento de la ficha: datos del cliente (nombre/documento), contacto (teléfono/email/dirección), visita y datos (zona/subzona, día, frecuencia, categoría, orden, notas) y lista/crédito (límite y lista de precios). También lápiz en el submodal de Dirección.
- **Nuevo `ClientEditSheet.vue`:** submodal de edición por sección (z-index sobre ficha/dirección/cuenta), con formulario precargado, validación básica, estado offline/sin conexión, guardado vía `PUT /api/clientes/{id}`, avisos y actualización inmediata de la ficha.
- **Sincronización:** al guardar se actualiza la ficha, la barra del cliente seleccionado (store), la fila del picker (`ultimaEdicion`) y los catálogos de zona/subzona/lista. Se respetan los permisos del backend (solo admin/encargado ven los lápices).
- **Tests:** contrato ampliado en `tests/test_autoventa_info_cliente.py`; verificado en navegador desktop y mobile (agregar dirección a cliente vacío, editar visita/notas/crédito/nombre, sincronización del picker, sin errores ni desbordes). Build OK.

### Autoventa: submodal de dirección y cuenta corriente con desglose de deuda — 19/12/2026

- **Submodal de dirección (`ClientAddressSheet.vue`):** al tocar la fila de dirección en la ficha del cliente se abre un sheet con la dirección completa (o “Sin dirección cargada”), coordenadas GPS si existen, botón **Copiar dirección** (Clipboard API con fallback `execCommand`, feedback “¡Copiada!”) y botón **Abrir en Maps** (Google Maps por coordenadas o por dirección). z-index sobre la ficha, mobile bottom sheet / desktop card.
- **Cuenta corriente clickeable:** la tarjeta de cuenta corriente de la ficha ahora es un botón con chevron y texto “Ver detalle y cobrar” / “Ver detalle”. Abre `ClientCuentaCorrienteSheet.vue` (z-index sobre la ficha).
- **Modal de cuenta corriente y cobro:** muestra deuda total, límite/uso, y el desglose por pedidos/ventas en cuenta corriente con fecha, número, origen, ítems (producto, cantidad, unidad, precio, descuento, subtotal, bonificados), total, pagado y pendiente. Incluye saldo anterior/sin pedidos si la deuda supera los documentos; imputa pagos FIFO a los documentos más antiguos. Permite saldar parcial o totalmente con medio de pago, usando la caja de la ruta; funciona también para un cliente abierto desde la lista (no solo el seleccionado).
- **Backend:** nuevo `cuenta_corriente_service.desglose_deuda` y endpoint `GET /api/clientes/{cliente_id}/cuenta-corriente` (403/404 según corresponda, permiso autenticado). El saldo real sigue siendo `Cliente.saldo_cta_corriente`; el desglose es una apertura explicativa. `store.cobrarSaldo` acepta `clienteId` y `saldoActual` para cobrar a cualquier cliente y actualiza caja/cache/seleccionado correctamente.
- **Sincronización UI:** tras cobrar se actualiza la ficha, el saldo del cliente seleccionado, la fila del picker (`ultimoCobro`) y se recarga el desglose en el modal.
- **Tests:** `tests/test_cuenta_corriente_cliente.py` (desglose, FIFO, fallback venta sin pedido, endpoint) y contrato ampliado en `tests/test_autoventa_info_cliente.py`. Build OK.

### Autoventa: icono de inicial del cliente abre su ficha de información — 19/12/2026

- **ClientBar (cliente seleccionado):** el círculo con la inicial ahora es un botón con insignia `i` que emite `info` y abre la ficha; el nombre/“Cambiar” sigue abriendo el selector de clientes. Funciona también en la barra compacta del carrito.
- **ClientPickerSheet (lista de clientes):** la fila se separó en avatar clickeable (`verInfo(c)`) y botón de selección (`elegir(c)`), sin botones anidados; tocando la inicial se ve la info sin elegir al cliente.
- **Nuevo `ClientInfoSheet.vue`:** bottom sheet en mobile / card centrada en desktop (z-index sobre picker y carrito). Muestra cuenta corriente y uso del límite de crédito, lista de precios, contacto (teléfono con acciones de llamar/WhatsApp, dirección, email), zona/subzona, día de visita, frecuencia, categoría, documento, código, última visita, notas y enlace a mapa si tiene coordenadas. Si está online refresca con `GET /api/clientes/{id}`; offline o cliente local muestra los datos guardados con aviso.
- **Tests:** `tests/test_autoventa_info_cliente.py` de contrato. Build OK.

### Tipos de venta por producto (unitaria / bulto) + columna Precio por bulto — 19/12/2026

- **Producto:** nuevas columnas `venta_unidad` y `venta_bulto` (booleanas, `NOT NULL DEFAULT 1`, migración SQLite automática). Todos los productos existentes y los nuevos arrancan con **ambos tipos prendidos**. No se permite apagar los dos a la vez.
- **Modal Editar/Nuevo Producto:** bloque **Tipos de venta** con dos toggles (`Venta unitaria` y `Venta por bulto`), badge resumen (`Ambos` / `Solo unitaria` / `Solo por bulto`). Al apagar un tipo se deshabilitan los campos de precio que no aplican y se aclara en el hint. Se renombró el selector unidad/kilo a **Unidad de medida** para evitar confusión.
- **Lista de productos:** nueva columna **Precio por bulto** (precio total del bulto con sufijo `xN`, o `No` si la venta por bulto está desactivada) y la columna de precio unitario se rotuló **Precio unit.**
- **Catálogos y ventas:** `/api/pedidos/catalogo`, habituales, snapshot local y `ProductoOut` exponen los flags. Autoventa (`ProductCard`), Nuevo Pedido (habitual, grilla y detalle) ocultan las opciones de unidad/bulto deshabilitadas. Los servicios de pedidos, autoventa y ventas rechazan el tipo apagado; en productos de grupo de bulto no se permite apagar la venta unitaria.
- **Tests:** `tests/test_tipos_venta.py` (flags, validaciones, catálogo, pedido, autoventa, contrato UI). Build OK.

### Rediseño del modal de producto (PC y celular) + precio del bulto total claro — 18/12/2026

- **Modal `Editar/Nuevo Producto`:** pasa a `size=3xl` con layout en dos columnas en desktop y una en mobile, secciones en tarjetas: identidad/imagen arriba, precios + stock/control + clasificación + etiqueta y notas; tabs **Datos generales / Proveedores / Lotes** al editar (los managers se cargan al entrar a su tab). Footer fijo con Cancelar/Guardar; en tabs secundarios Volver a datos/Cerrar.
- **Precios:** costo y venta con prefijo `$` y badge de margen calculado; precios por lista con **Precio unitario de lista**, **Unidades por bulto** y **Precio del bulto (total)** destacado. Ayuda explícita de que se carga el total del bulto y panel calculado: si hay precio de bulto muestra el equivalente por unidad; si está vacío muestra `unidad × N` sugerido.
- **BaseInput/BaseSelect:** ahora renderizan de verdad el slot `#hint` (antes los hints del modal se ignoraban).
- **Incluye:** búsqueda de código, quick-create de categoría/sector/proveedor integrados, toggle de controlar stock, tipo de venta segmentado Unidad/Kilo, y la edición rápida de imagen de la lista.
- **Tests:** `tests/test_producto_modal_ui.py` de contrato. Build OK.

### Imágenes de producto: cambio rápido desde la lista + deduplicación por hash y cache — 18/12/2026

- **Productos → lista:** click en la miniatura de la imagen (o en el placeholder) abre directamente el selector de archivo y sube la imagen al instante, sin abrir el modal de edición; muestra spinner en la miniatura, valida tipo/tamaño, actualiza la lista y avisa por toast. El modal sigue teniendo vista previa, URL externa y quitar.
- **Deduplicación por contenido:** las imágenes locales ahora se guardan como `<sha256>.<ext>` en `data/productos_imagenes`. Si varias presentaciones (ej. 23/53/100/200 g) suben la misma imagen, se escribe una sola vez y todas apuntan a la misma URL. Reemplazar/borrar una imagen solo elimina el archivo si ningún otro producto la referencia (`eliminar_si_local(url, db)`).
- **Cache:** `/media/productos/{filename}` responde `Cache-Control: public, max-age=31536000, immutable`; al ser nombres por hash nunca cambian, así el navegador y el service worker la reutilizan sin descargarla de nuevo.
- **Tests:** `tests/test_producto_imagen.py` ampliado (deduplicación, borrado seguro con imagen compartida). Build y tests relacionados en verde.

### Impresión de Autoventa lista para impresora real (hardening) — 17/12/2026

Preparación para la impresora que llega el lunes. La impresión Bluetooth ESC/POS ya existía; se corrigieron los puntos que fallan en una térmica real y se reforzó el flujo:

- **Ticket ESC/POS (`useBluetoothPrinter.js`):**
  - Se eliminó el modo 2x2 (`GS ! 0x11`) que duplicaba el ancho y partía en dos líneas las filas de 32/48 columnas (nombre del negocio y TOTAL). Ahora usa doble altura (`GS ! 0x01`), que mantiene el ancho de columna.
  - Selección de página CP850 (`ESC t 2`) cuando “Acentos y ñ” está activo.
  - Impresión del detalle de descuento por grupo (`descuento_detalle`: grupo, bultos, monto).
  - **BLE:** chunks de **20 bytes** (MTU por defecto) con 20 ms de pausa; se agregaron servicios comunes (`ffe0`, `fee7`) y se priorizan características de escritura conocidas; escritura con/sin respuesta según `properties`.
- **PrinterSheet:** al conectar queda la impresora activada para las próximas ventas; al conectar o reconectar silenciosamente imprime automáticamente los tickets pendientes de la cola. Aviso de que requiere Chrome Android + HTTPS.
- **TicketPreview:** nuevo botón **Sistema** con fallback de impresión por diálogo del navegador (`window.print()` formateado a 58 mm) para impresoras USB/red o PDF, además del botón Bluetooth existente.
- **Tests:** `tests/test_impresora_autoventa.py` (4) de contrato; verificación con Node de `buildEscPos` (sin 0x11, doble altura sí, CP850 sí, líneas exactas de 32 y 48 columnas). Suite completa: solo las 3 fallas preexistentes.
- **Navegador (390 px):** la hoja de impresora abre sin errores, muestra secciones y persiste el cambio 58/80 mm.
- **Pendiente para el lunes:** probar con la impresora física (modelo/conexión a confirmar), emparejar, imprimir prueba y una venta real; verificar acentos y ancho de papel.

### Cobro de saldos pendientes en la ruta de Autoventa + Abonar con caja central — 16/12/2026

Cierra el círculo de cobranza del preventista: además de vender, puede cobrar deuda de cuenta corriente de un cliente en la calle y ese dinero entra a la caja de su ruta.

- **Backend:**
  - Tabla nueva `cobros_saldo` (`CobroSaldo`, se crea con `Base.metadata.create_all`): cliente, reparto, preventista, sucursal, monto, medio, saldo anterior/nuevo, descripción, coords, `idempotency_key` única y fecha.
  - `autoventa_service.cobrar_saldo()`: valida medio (no acepta `cta_corriente`), monto > 0 y ≤ saldo pendiente, ruta AUTOVENTA `EN_RUTA` y caja de ruta `ABIERTA`; baja `Cliente.saldo_cta_corriente`, suma el cobro a `CajaReparto` con `caja_reparto_service.registrar_cobro` (misma transacción), guarda `CobroSaldo`, audita `cobro_saldo_ruta` y es idempotente por clave (devuelve `idempotente: true`). Respuesta con `cobro`, `cliente` y `caja` actualizada.
  - `POST /api/autoventa/cobro-saldo` (admin/preventista), valida que el `reparto_id` opcional sea del preventista (si no es admin) y que siga activo; si no se manda, usa la ruta activa.
  - `POST /api/clientes/{id}/abonar` ampliado: campos opcionales `medio_pago` y `registrar_en_caja` (default `false`). Si se marca, valida medio y **caja central abierta** y registra `MovimientoCaja` ingreso con `referencia_tipo="abono_cliente"` (sin abrir caja rechaza sin tocar el saldo). Sin marcar, comportamiento anterior.
- **Frontend:**
  - `ClientBar.vue`: muestra el saldo pendiente aunque el cliente no tenga límite de crédito y agrega botón **Cobrar saldo** (también en `CartSheet`).
  - Nuevo `CobrarSaldoSheet.vue`: deuda actual, monto editable con atajo “Cobrar todo”, queda debiendo / saldo saldado, medios (efectivo, transferencia, débito, crédito, QR/MP), aviso sin conexión y confirmación. Actualiza el saldo del cliente en el store, la caja de la ruta y el cache offline de clientes.
  - `stores/autoventa.js`: método `cobrarSaldo()` con `idempotency_key`, guardado de la caja actualizada y actualización del cache de clientes. Solo online (no encola cobros offline).
  - `ClientesView.vue`: modal **Cobrar deuda** consulta `/api/caja/estado`; si la caja central está abierta muestra checkbox **Registrar ingreso en caja central** (marcado por defecto) y selector de medio de pago; si está cerrada el checkbox queda deshabilitado y solo baja la deuda.
- **Tests:** `tests/test_cobro_saldo.py` (15): cobro parcial/total, ruta activa implícita, idempotencia, montos inválidos, medio `cta_corriente` rechazado, sin ruta, rendición al cerrar la ruta junto con los cobros, endpoint y ruta ajena 403, Abonar con/sin caja y con caja cerrada. Suite completa: solo las 3 fallas preexistentes.
- **Verificación en navegador (mobile 390 px):** con cliente de prueba y ruta de prueba, “Cobrar saldo” abrió el modal, cobró $400 por transferencia, actualizó la barra a saldo $600 y la caja de la ruta a $400, sin errores de consola ni overflow. Datos de prueba eliminados de la base (`integrity_check = ok`).

### Caja central para mayorista con preventistas: cajas en la calle, rendición y permisos — 15/12/2026

Adaptación de **Arqueos y Caja** al modelo de un mayorista: caja central + cajas de ruta (preventistas en Autoventa y repartidores en Hoja de Ruta) que rinden contra la central. El preventista sigue pudiendo cobrar en mano (Autoventa no se restringió).

- **Backend:**
  - `caja_reparto_service.listar_abiertas()` + `GET /api/caja-reparto/abiertas` (admin/encargado/cajero): devuelve las `CajaReparto` en estado `ABIERTA` de la sucursal con origen (`AUTOVENTA`/`REPARTO`), repartidor, fecha, fondo inicial, cobros por medio, total y `abierta_desde`.
  - `POST /api/caja-reparto/reparto/{id}/cerrar` ahora permite también a **cajero** (además de admin/encargado/repartidor) y registra auditoría `rendicion_caja_reparto` con reparto, origen, total y medios.
  - `caja_service.cajas_ruta_abiertas()` y `_exigir_sin_cajas_ruta_abiertas()`: `cerrar_metodo()` y `cerrar_todo()` rechazan el cierre de la caja central si hay cajas de ruta abiertas, nombrando a los responsables y pidiendo rendirlas desde “Cajas en la calle”. Los arqueos de sesiones ya auto-cerradas (`cerrar_metodo_sesion`) no se bloquean.
  - **Permisos alineados:** `encargado` puede abrir/cerrar caja, hacer arqueos, movimientos, retiros, pagos a proveedores, confirmar/conciliar y rendir cajas de ruta; `cajero` puede ver calendario, día, movimientos, reportes, diferencias, arqueos de sesión y leer la config de caja. Matriz de `app/auth/permisos.py` actualizada (incluye nueva acción “Ver y rendir cajas de ruta”).
- **Frontend (`CajaView.vue`):**
  - Título “Caja central, rendiciones y arqueo” y avisos acordes.
  - Nuevo panel **“Cajas en la calle”**: cantidad sin rendir, total en la calle, tarjetas por caja con nombre, origen (`Autoventa`/`Reparto #id`), badge “Día anterior” si quedó abierta de otro día, hora de apertura, fondo inicial, cobros por medio y botón **Rendir** con confirmación. El botón se deshabilita si la caja central está cerrada y hay cobros para ingresar.
  - Al intentar cerrar la caja central con cajas de ruta abiertas se avisa con toast, se hace scroll al panel y no se abre el modal de cierre (además de la validación del backend).
  - Tras rendir se refrescan cajas, movimientos, resumen, historial y diferencias.
  - Al cerrar la caja central **ya no se cierra la sesión** del usuario (tesorería/encargado sigue operando); se refresca el estado en pantalla.
  - Ruta `/caja`, enlace del sidebar y bottom nav habilitados para `encargado` (además de admin/cajero).
- **Tests:** `tests/test_caja_mayorista.py` (8): listado de rutas abiertas con fondo/cobros, cierre y desaparición del listado, aislamiento por sucursal, bloqueo de `cerrar_todo` y `cerrar_metodo`, cierre normal tras rendir, endpoint de abiertas y rendición por encargado con auditoría. Suite completa: solo las 3 fallas preexistentes de fechas hardcodeadas.
- **Verificación en navegador:** `/app/caja` muestra “Cajas en la calle” con las 3 cajas reales abiertas (2 de días anteriores con $1.100 y una de hoy sin cobros), botones deshabilitados cuando corresponde, sin errores de consola y sin overflow horizontal en 390 px. No se rindió ninguna caja real desde la prueba.

### Fix: error al entrar a Caja y Arqueo + warnings de consola — 15/12/2026

- **`ContadorBilletesModal.vue`:** `onMounted` registraba `onKeydown` pero la función no existía (se había reemplazado por `onInputKeydown` en un commit anterior), lo que tiraba `ReferenceError: onKeydown is not defined` al montar el modal dentro de CajaView. Se restauró el handler de Escape en fase capture (mismo patrón que `ContadorTransferenciasModal`), porque el BaseModal tiene `close-on-esc="false"`.
- **`BaseModal.vue`:** acepta la prop `hideFooter` (la usaban CajaView, AperturaCajaModal y POSView, pero al no estar declarada caía como atributo al root `Teleport` y generaba warnings de Vue).
- **`App.vue`:** el `router-view` de rutas `bare` se envolvió en un `div` con slot props para que no quede como hijo directo del `Transition` (warning de Vue Router).
- Verificado en navegador: entrar a `/app/caja`, abrir Apertura de Caja y el contador de billetes sin errores ni warnings de consola. Build OK.

### POS y calculadora flotante desactivados por flags (reversibles) — 15/12/2026

Se agregó `frontend/src/config/features.js` con dos flags para el MVP mayorista, sin borrar código:

- **`POS_HABILITADO = false`**
  - `/pos` agregado a `HIDDEN_MVP_LINKS` (se oculta del sidebar, bottom nav y editor de menú de Ajustes).
  - Guard en el router: entrar a `/pos` por URL redirige a `/dashboard`.
  - Se quitaron/ocultaron: atajo **F2**, comandos “Abrir POS de Ventas” y “Nueva venta” de la paleta, tarjetas de Ajustes **POS — Preferencias Visuales** y **Carritos del POS**, y bloque de ayuda “POS de Ventas — Escáner”.
  - Al reactivarlo: `POS_HABILITADO = true` vuelve a mostrar todo (el código de `POSView` queda intacto).
- **`CALCULADORA_HABILITADA = false`**
  - `mostrarCalculadora` en `App.vue` devuelve `false`: no se monta `CalculadoraFlotante` aunque el alcance guardado sea `global`.
  - Se oculta la sección **Calculadora Flotante** en Ajustes.
  - El fix de render/acciones de la calculadora queda en el código para cuando se quieran terminar los detalles y reactivarla con `CALCULADORA_HABILITADA = true`.
- **Verificación en navegador (con calculadora configurada global):**
  - Sidebar sin POS; bottom nav mobile solo muestra Caja.
  - F2 no navega; paleta sin POS (sí Pipeline); `/app/pos` redirige a `/app/dashboard`.
  - Ajustes sin “Preferencias Visuales”, “Carritos del POS” ni “Calculadora Flotante”.
  - Ayuda sin bloque de POS; calculadora no montada; consola sin errores ni warnings propios.
  - Build OK y `tests/test_permisos.py` verde.

### Autoventa: catálogo visible sin cliente + imágenes de productos en el ABM — 15/12/2026

**1 · Autoventa muestra productos antes de elegir cliente**
- **Backend:** `GET /api/pedidos/catalogo`, `/catalogo/marcas` y `/catalogo/precios` aceptan `cliente_id` opcional; sin cliente usan la **lista de precios default** (`precio_service`) y el stock general. Servicio `catalogo_para_cliente`/`catalogo_por_ids`/`_catalogo_filas` aceptan `cliente=None`.
- **Store Autoventa:** `cargarCatalogo` ya no retorna sin cliente; `_catParams` omite `cliente_id` si no hay cliente; `cargarMarcas` también funciona sin cliente; `limpiarCliente()` ahora es async y recarga catálogo/categorías/marcas con la lista general (para “Nueva venta”).
- **UI Autoventa:** al iniciar/entrar con ruta activa carga el catálogo sin cliente; aviso “Mostrando precios de la lista general y stock disponible…”. Se eliminó el estado que ocultaba los productos (“Elegí un cliente”). Si se toca **Agregar** sin cliente, se abre el selector de cliente con toast “Elegí un cliente para agregar productos”. La barra de cliente sin cliente ahora dice “Elegir cliente para vender con su lista de precios”.
- **Verificación:** desktop y mobile con ruta activa sin cliente → 40 cards visibles, banner, imagen cargada y selector de cliente al tocar Agregar; consola sin errores.

**2 · Imágenes de producto desde el ABM (no solo por código)**
- **Backend:**
  - Nuevo `producto_imagen_service.py`: guarda en `data/productos_imagenes`, valida MIME + firma mágica (JPG/JPEG/PNG/WebP/GIF) y tamaño máximo **5 MB**; devuelve URL `/media/productos/<archivo>`; permite borrar archivos locales.
  - `POST /api/productos/{id}/imagen` (admin/encargado, multipart `archivo`): sube/reemplaza la imagen, actualiza `producto.imagen_url`, borra la anterior local y audita `producto_imagen_actualizada`.
  - `GET /media/productos/{filename}` sirve la imagen (con protección de path traversal); `main.py` monta la ruta. Vite proxy agregado para `/media` en desarrollo.
  - `PUT /api/productos/{id}` ahora permite **setear, cambiar o quitar** `imagen_url` (antes ignoraba `null`).
- **Frontend Productos:**
  - Modal de alta/edición con sección **Imagen del producto**: preview 80×80, botón **Subir imagen** (input file), **Quitar**, campo opcional de **URL externa**; valida tipo y 5 MB; al guardar sube el archivo con `api.postForm` (FormData) y actualiza la fila.
  - La tabla de Productos muestra la miniatura real en la columna de imagen (antes era siempre un ícono genérico).
  - `api.js` soporta `FormData` sin `Content-Type` manual y nuevo método `postForm`.
- **Autoventa:** `ProductCard` achica la imagen de `aspect-square` a `h-28 sm:h-32` (112/128 px) con `object-cover`; el fallback de emoji baja a `text-3xl`. La imagen se ve en card, detalle y tabla.
- **Tests:** `tests/test_catalogo_sin_cliente.py` (precio de lista default sin cliente + router) y `tests/test_producto_imagen.py` (validación/guardado/servido/borrado + set/clear de `imagen_url`). Verificación real de subida, `/media` por backend y Vite, quitar imagen desde el modal y miniaturas en tabla; producto de prueba limpiado (`integrity_check = ok`).

### Autoventa: shell en desktop + restyle alineado al Pipeline — 15/12/2026

- **Mobile-first intacto:** en pantallas `< 768px` Autoventa sigue siendo una ruta `bare` full-screen (sin sidebar/header del shell ni bottom nav), pensada para vender en la calle.
- **Desktop con shell:** nueva meta `shellOnDesktop` en `/autoventa`; `App.vue` detecta el breakpoint (`matchMedia`) y, en escritorio, renderiza Autoventa dentro del layout normal (sidebar + header + footer). El botón de volver se oculta en desktop (la navegación queda en el sidebar).
- **Scroll infinito:** el catálogo ahora escucha el contenedor de scroll del shell en desktop y la ventana en mobile, para que “cargar más” funcione en ambos.
- **Restyle estilo Pipeline/Halden:**
  - Header-card desktop con eyebrow “Ventas · Calle”, título `Autoventa`, subtítulo y chips Online/Offline y Ruta activa.
  - Bento de 3 tarjetas en desktop: **Caja de la ruta**, **Catálogo** (cantidad + categoría activa) y **Carrito** (total, ítems y descuento de bulto), clickeables.
  - Rail de categorías segmentado tipo Pipeline (píldora activa blanca con sombra) y buscador + barra de cliente en grilla de 2 columnas.
  - Grilla de productos responsive: 2 columnas en mobile, 3 en `sm`, 4 en `lg`, con hover en las cards.
  - Barra inferior “Continuar”: fija abajo en mobile; en desktop pasa a sticky, centrada, con borde redondeado y sombra dentro del área de contenido.
- **Verificación en navegador:** desktop con ruta activa y cliente → sidebar, hero, bento, 4 columnas y barra sticky; mobile → sin shell, 2 columnas, flecha volver y barra fija; sin errores de consola (solo el warning preexistente de `router-view` en rutas `bare`). Datos de prueba de la ruta limpiados (`integrity_check = ok`). Build OK.

### Fix: Calculadora flotante rompía el render (errores en cascada en consola) — 15/12/2026

**Síntoma:** en consola aparecía `Property "posicion" was accessed during render but is not defined` y `TypeError: Cannot read properties of undefined (reading 'x')` en `CalculadoraFlotante.vue`, seguido de errores en cascada de Vue (`Cannot read properties of null (reading 'shapeFlag')`, `parentNode`, `router-view`). Al tener la calculadora configurada como **global** se montaba también en el login y rompía la vista.

**Causa y arreglo:**
- El template usaba `posicion`, pero el `<script setup>` no la exponía. Ahora el estado se toma del store con `storeToRefs` (`posicion`, `minimizada`, `expresion`, `resultado`, `historial`, `maximoHistorial`).
- Los botones `=`, `C` y `AC` llamaban a `window[accion]()`, que no existe en módulos; ahora usan un dispatcher `ejecutarAccion()` a las funciones del componente.
- Click para expandir asignaba `minimizada = false` a un computed de solo lectura; ahora usa `expandir()` / `minimizar()` y persiste la config.
- El panel expandido ahora se puede arrastrar por el header (se conectó `onMouseDownHeader`, que no estaba bindeado).
- El teclado global ya no intercepta atajos cuando el foco está en un `<input>`, `<textarea>`, `<select>` o editable; se limpian listeners de drag/teclado al desmontar.
- `App.vue`: `mostrarCalculadora` ahora devuelve `false` sin sesión y en rutas `meta.guest` (login), además de respetar el alcance configurado (`global` / `pos-productos`).
- **Verificación:** sin errores ni warnings en consola con alcance `global` en login (no aparece) y en Dashboard (expandir, botones C/AC/+, minimizar, historial). Build OK y `tests/test_permisos.py` verde.

### Pipeline de pedidos (Kanban estilo CRM) — 15/12/2026

Se agregó la vista **`/pipeline`** (admin/encargado/preventista/administrativo) para gestionar los pedidos como tablero, inspirada en la estética de la demo Halden (sin copiar código ni assets).

- **Backend:**
  - `GET /api/pedidos/pipeline`: devuelve columnas por estado (`BORRADOR`, `CONFIRMADO`, `PREPARADO`, `EN_RUTA`, `REPROGRAMADO`, `ENTREGADO`, `RECHAZADO`, `ANULADO`), tarjetas con cliente/zona/preventista/ítems/vencimiento y un `resumen` (abiertos, monto, atrasados, en ruta, entregados, anulados). Filtros `all | mine | atrasados | colgados`, `zona_id`, `preventista_id` y `search`; el preventista solo ve sus pedidos.
  - `POST /api/pedidos/{id}/estado`: movimientos directos permitidos: BORRADOR → CONFIRMADO (usa `confirmar`, devuelve warnings de stock/crédito), CONFIRMADO → PREPARADO, PREPARADO → CONFIRMADO, y → ANULADO (libera ATP). `EN_RUTA`, `ENTREGADO`, `RECHAZADO` y `REPROGRAMADO` se rechazan con mensaje claro porque los opera Repartos/Hoja de Ruta. Auditoría con `pedido_id` en `detalle`.
  - **Fix de auditoría en pedidos:** los endpoints de pedidos pasaban `pedido.id` como `venta_id` (FK a `ventas`), lo que en producción daba **500 al crear, confirmar o anular** un pedido. Ahora `venta_id` va en `NULL` y el `pedido_id` queda en `detalle` (mismo patrón recomendado por `auditoria_service`). Corrige también el alta desde `PedidoNuevo`.
  - Se agregaron `cliente_direccion`, `cliente_telefono`, `cliente_zona_nombre` y `preventista_nombre` a la serialización de pedidos (aditivo).
- **Frontend (`PipelineView.vue`):**
  - KPIs tipo bento: pedidos abiertos y monto, atrasados, en ruta y entregados.
  - Barra de filtros segmentada (Todos/Míos/Atrasados/Colgados), búsqueda con debounce y filtro por zona.
  - Tablero horizontal con columnas de estado, tarjetas con número, cliente, zona, preventista, fecha de entrega relativa (Hoy/Mañana), total, ítems y condición de pago; badges ATRASADO/HOY.
  - **Drag & drop** entre columnas con validación (las columnas inválidas explican el motivo); **menú por tarjeta** para mobile con las acciones permitidas; modal de confirmación con warnings de ATP/crédito (“Confirmar igual”); modal de anulación con motivo.
  - **Panel lateral de detalle**: datos del cliente, contacto y WhatsApp, fechas, ítems con bonificaciones, totales, acciones de movimiento y link a Hoja de Ruta / Nuevo pedido para el cliente.
  - Entrada en el sidebar (`Pipeline`) y en la paleta de comandos; ruta `/pipeline`.
- **Tests:** `tests/test_pipeline_pedidos.py` (5): transiciones y auditoría sin tocar stock/caja, bloqueo de estados de reparto y borrador vacío, agrupación + resumen + filtros, aislamiento del preventista, endpoint de estado con warnings y error 400. Suite completa: solo las 3 fallas preexistentes. Build OK.
- **Verificación en navegador:** pedido de prueba P-5: confirmar con modal de warnings → mover por drag a Preparado → abrir detalle con ítems → anular. Datos de prueba limpiados de la base (`integrity_check = ok`).

### Menú mayorista: pestañas minoristas ocultas para el MVP — 15/12/2026

Se ocultaron del menú las pestañas heredadas del ERP minorista que no se usan en el MVP mayorista, **sin borrar rutas ni vistas** (se pueden recuperar cuando se necesiten):

- **Ocultas:** Calendario, Recategorizar, Etiquetas, Precios Online, Cobro Móvil, Cargar Mercadería, Control Stock y Sectores.
- **Visible en el menú mayorista:** Dashboard, POS, Autoventa, Nuevo Pedido, Productos, Grupos de Bulto, Arqueos y Caja, Ventas, Compras / Stock, Proveedores, Clientes y Ctas. Ctes, y la sección Gestión (Respaldos, Facturación, Usuarios, Reportes, Listas de Precios, Zonas, Pedidos Colgados, Repartos, Hoja de Ruta, Licencias, Ajustes, Auditoría).
- **Implementación:** nueva configuración central `frontend/src/config/navegacion.js` con `LINK_META`, `DEFAULT_BLOCKS`, `HIDDEN_MVP_LINKS` y `prepararBloques()`. La usan el sidebar, el bottom nav mobile, el editor de menú de Ajustes y la paleta de comandos. Al quedar sin links, se eliminan solos el subtítulo “Vista Móvil” y los separadores sobrantes.
- **De paso:** el editor de Ajustes ahora usa los mismos bloques por defecto que el sidebar (antes “Restaurar” devolvía el menú minorista viejo y se perdían Autoventa, Nuevo Pedido, etc.). Las pestañas ocultas tampoco aparecen en el selector de links del editor ni en la paleta de comandos.
- **Qué se guarda y qué no:** las rutas siguen en el router; solo se ocultan del menú. Para mostrar una pestaña de nuevo, basta con quitar su path de `HIDDEN_MVP_LINKS`.
- **Verificación:** build OK; `tests/test_permisos.py` verde; probado en navegador (sidebar y bottom nav mobile): no aparecen las ocultas ni quedan títulos vacíos.

### Precios: guardado correcto de Precio Venta, unidad y bulto — 15/12/2026

**El bug:** al editar un producto, el formulario mandaba **Precio Venta** nuevo pero también **Precio por unidad (lista)** con el valor viejo (0). El backend guardaba ese 0 en `precio_productos` y, como la lista tiene prioridad sobre `precio_venta`, el catálogo, Autoventa y POS seguían mostrando $0 aunque el Precio Venta sí se hubiera guardado. Además, editar solo el precio de unidad **borraba el precio por bulto**, la respuesta del `PUT` devolvía los precios de lista en `null`, y el aumento porcentual ignoraba los productos sin fila en la lista (casi todos los recién cargados).

**Lo que se hizo:**
- **Frontend (`ProductsView.vue`):** si se cambia Precio Venta y el precio de lista lo espejaba (eran iguales), el de lista lo acompaña; si era un override distinto a propósito, se respeta. La columna **Precio** muestra el precio efectivo de la lista (`precio_unidad ?? precio_venta`).
- **Backend:** `precio_service.guardar_precio()` con sentinela `SIN_CAMBIO` para no pisar el otro precio; `producto_service.actualizar_producto()` sincroniza la lista default al cambiar solo `precio_venta`; la respuesta del `PUT` adjunta `precio_unidad`/`precio_bulto`; `previsualizar_aumento()`/`aplicar_aumento()` incluyen todos los productos activos con precio (fallback `precio_venta`) y crean la fila al aplicar.
- **Datos reparados:** Mega Negro 100 G (unidad 2000, bulto 1900) y Triplazo Choc./Limón 100 G (unidad 2200, bulto 2000) recuperaron su precio de unidad; se conservó el bulto cargado. El producto “2 L” usado para pruebas se revirtió a 0.
- **Tests:** `tests/test_precio_actualizacion.py` (7): sincronización, conservación de bulto, edición individual, respuesta del `PUT` y aumento masivo con productos sin fila.
- **Suite:** solo las 3 fallas preexistentes. Build OK. Commit `d7606a84`.

### Autoventa: grupos de bulto combinables (muchos-a-uno) — 11/12/2026

Se agregó el modelo de **bultos mixtos** acordado con el piloto: productos de una misma familia suman unidades para completar un bulto y acceder al precio de bulto por unidad.

- **Modelo:** tabla `grupos_bulto` (`nombre`, `unidades_por_bulto`, `activo`) + `productos.grupo_bulto_id` (muchos-a-uno, un grupo por producto). Migraciones en `_migrate_new_columns()`; `descuento_detalle` JSON en `pedidos` y `ventas`.
- **Gestión:** endpoints `/api/grupos-bulto` (CRUD) y `/api/grupos-bulto/{id}/productos` (asignar en bloque / quitar); pantalla **Grupos de Bulto** (`/grupos-bulto`, admin/encargado) con búsqueda y selección múltiple, entrada en sidebar.
- **Cálculo (`bulto_service`):** los productos del grupo suman unidades; **bultos completos a precio bulto + resto a unidad**; las unidades del bulto se prorratean proporcionalmente entre las líneas; `precio_bulto_unidad = precio_bulto / unidades_por_bulto`. Grupos inactivos no combinan.
- **Venta:** el descuento se guarda a nivel pedido/venta + detalle JSON (grupo, unidades, bultos, monto). La autoventa valida cobros contra el total con descuento. Ticket y boleta PDF muestran el descuento; el stock se descuenta por producto.
- **Catálogo/Autoventa:** filas con `grupo_bulto_id`, `grupo_bulto_nombre`, `grupo_bulto_unidades`, `precio_bulto_unidad`; cards con “MIXTO” y sin selector B; carrito con progreso del grupo (“X/N”, faltan) y descuento; barra inferior con total con descuento.
- **Offline:** el descuento se calcula local con los precios cacheados y se envía congelado (`descuento_bulto`, `descuento_detalle`) con `offline_sync`.
- **Alcance:** integrado en Autoventa. POS y PedidoNuevo todavía no combinan grupos (el servicio y los campos del catálogo quedan listos).
- **Tests:** `tests/test_bulto.py` (6): cálculo 10+4, sin grupo, venta mixta, descuento offline, catálogo con grupo y CRUD/asignación. Probado en runtime (crear/eliminar grupo). Commits `9fd91c6a` y `f47d985a`.

### Autoventa móvil completa + modo offline — 11/12/2026

- **Backend (`9853d7a2`):** venta directa con caja/ruta flotante (`/api/autoventa/ruta`, `/ruta/iniciar`, `/ruta/cerrar`, `POST /api/autoventa`), ticket config, idempotencia y `forzar_stock`.
- **UI (`ae7e87dc`):** pantalla mobile-first full-screen tipo catálogo: buscador superior, slider de categorías, filtros/orden, stepper por card, carrito con pago, cierre de ruta, impresora térmica Bluetooth 58 mm (Web Bluetooth + ESC/POS, cola, fallback).
- **Clientes y catálogo:** filtro por zona en el selector de clientes (`29ee784d`); búsqueda y paginación server-side de clientes y catálogo (`ccdfbb85`); contrato actualizado (`2578424e`).
- **Offline fase 1 (`926bdba6`):** preparar offline descarga clientes, zonas, listas, negocio y catálogo por lista en IndexedDB (fallback localStorage); venta con precios congelados, cola local (`apex-autoventa-cola`), alta de clientes offline encolada antes de la venta, ticket provisional `OFF-xxxxx`, sincronización idempotente con `offline_sync=true` y `forzar_stock=true`, estados `REVISAR` con reintento, cierre de ruta bloqueado con ventas pendientes o sin red. Si la ruta se cerró en otro dispositivo, la venta queda en revisión; el cache se actualiza manualmente.
- **Fix ventas (`9c80d268`):** el stock se descuenta una sola vez al confirmar y anular.
- **Dev server/PWA (`d8c23ba7`):** arranque del dev server y assets PWA.

### Carga inicial de 50 productos — 11/12/2026

- Creadas 6 categorías: **Agua** (id 8), **Alfajores** (9), **Papas Clásicas** (10), **Línea Especial** (11), **Saborizadas** (12), **Otros Snacks** (13).
- Cargados **50 productos** por API con nombre, marca, categoría, `unidades_por_bulto` de la tabla (`-` → 1), `precio_venta=0`, `precio_costo=0`, `stock_actual=0`, `controla_stock=true`, código de barras autogenerado y **sin grupo de bulto**. Total del sistema: 51 (incluye “Recarga Sube”).
- Los validadores del modelo aplican title case: “500 ml” → “500 Ml”, “45 g” → “45 G”, “Crema Y Cebolla” → “Crema y Cebolla”.
- Script idempotente (saltea por nombre + marca): `C:\Users\maxib\AppData\Local\Temp\opencode\cargar_productos.py`. No es un cambio de código versionado.

### Adaptación mayorista M0–M5 + UI de pedido — 03–04/12/2026

- **M0 (`9c4693b6`):** modelos y tablas nuevas, migraciones, seed de Lista general + backfill de precios, helper de numeración, `busy_timeout`.
- **M1 (`83e0bfd8`):** precios por lista (`precio_unidad`/`precio_bulto`), venta por bulto, aumento masivo con preview.
- **M2 (`87941c9c`):** zonas y clientes geolocalizados; luego subzonas, reasignación masiva por zona (`72c58092`).
- **M3 (`f7372b69`):** pedidos de preventa, estados, ATP (`comprometido`/`disponible`), promociones, visita cliente y pedidos colgados.
- **M4 (`284908df`):** repartos y consolidado de carga con aviso de faltantes.
- **M5 (`2e573597`):** entrega total/parcial/rechazo, `Venta` generada, caja de reparto/rendición, boleta/remito/consolidado PDF y devoluciones/canje.
- **UI de pedido (`e3825104` y siguientes):** subzonas, código de cliente, habitual, WhatsApp; ajustes de clientes (documento opcional, alta rápida de zona/subzona, modales, teléfono `+549`, 409 claro por documento duplicado). Pestañas Etiquetas y Precios Online ocultas en el menú (`ffe9074d`).
- Documentación de referencia: `FASE_MAYORISTA.md`, `PROMPT_M0.md`–`PROMPT_M5.md`, `PROMPT_UI_PEDIDO.md`.

### Cargar Mercadería: proveedor al vuelo, pago desde la caja y bandeja de etiquetas — 29/11/2026

**Tres huecos del flujo diario**, todos en el camino "voy a comprar mercadería → la cargo → la pago → le pongo etiqueta":

**1 · Proveedor que no está registrado.** El select solo listaba los existentes; si era un proveedor nuevo había que abandonar la carga, ir a Proveedores, crearlo y volver. Ahora hay un **botón +** al lado del select con la misma **alta rápida** que ya usa Productos (nombre + celular opcional). El proveedor creado **queda seleccionado** y la carga sigue como estaba. Igual en `ComprasView` (PC) y `ComprasMovilView` (piso).

**2 · El pago con plata de la caja había que cargarlo a mano.** El backend ya tenía `caja_service.registrar_pago_proveedor()` (lo usa el arqueo del cierre), pero Compras no lo llamaba: la plata salía del cajón y el arqueo seguía esperándola, cerrando con una diferencia que nadie podía explicar. Ahora:
- Checkbox **"Pagarla con plata de la caja"** en el formulario, con el medio de pago (efectivo, débito, cuentas digitales) y el total a la vista.
- `POST /api/compras` acepta `pagar_con_caja` + `medio_pago_caja`; al confirmar registra el egreso como `pago_proveedor` (con el proveedor en `referencia_id` y el número de compra en la descripción), así baja el esperado del medio y aparece en el arqueo.
- **La caja cerrada no bloquea la compra**: el check queda deshabilitado y, si igual llega con `pagar_con_caja`, la mercadería se guarda y el mensaje avisa que el pago no se registró. Perder la carga por no poder pagar sería peor.
- Queda auditado (`pago_proveedor_caja` con `origen: compras`).

**3 · Etiquetas: faltaba la vista de "qué me falta etiquetar".** Había un filtro por fecha, que responde "qué cambió entre el 1 y el 15", pero no respondía "qué tengo pendiente": un precio cambiado hace dos meses y nunca reimpreso no aparecía con el preset de 30 días. Nueva **bandeja "Sugerencias para imprimir"** arriba de Etiquetas:
- `GET /api/etiquetas/pendientes` → `sin_etiqueta` (nunca impreso) y `precio_cambiado` (venta ≠ último impreso), **sin ventana de fechas**, con la diferencia de precio por fila.
- Reutiliza `construir_filas_etiquetas`, así las variantes de un grupo salen en una sola fila y una variante ya cubierta no se sugiere sola.
- **"Imprimir todo"** o tildar filas e "Imprimir N": genera el PDF y **marca impreso** lo que salió, así la fila deja la bandeja. Sin ese paso la sugerencia volvería para siempre.
- No arrastra los filtros de la pantalla (categoría/sector): si viajaran, el backend armaría menos filas que los ids y se marcaría impreso algo que no salió en el PDF.
- Si un grupo tiene variantes con precios distintos pide confirmación antes de imprimir (la etiqueta lleva un solo precio).

Tests: `tests/test_compras_pago_y_etiquetas.py` (13). Suite completa: las 3 fallas preexistentes por fechas hardcodeadas (`test_caja_reportes_historial`, `test_planes_licencia`, `test_salud_backup`), el resto en verde.

### Caja: el monto de apertura arrastraba el esperado, y lo cobrado sin cargar no se veía — 29/11/2026

**Los dos reportes**: (1) el día terminaba con $54.500 en el cajón pero la apertura siguiente pedía $50.000; (2) esos $4.500 de ventas cobradas y no registradas no aparecían en ningún lado —ni como plata ni como stock—, así que se perdían como dato.

**Causa raíz (1)**: el cierre total guardaba en `saldo_efectivo` el efectivo **esperado** por el sistema (`desglose.saldo_efectivo`), no el que el operador contó. Como la apertura siguiente toma ese campo como sugerencia de "Conté en el cajón", el error se arrastraba jornada a jornada. El dato real **sí estaba** guardado: en el `cierre_parcial` de efectivo de cada sesión. La inconsistencia se ve en que las cuentas digitales ya usaban lo real (`obtener_saldos_cuentas_sugeridos` lee el `cierre_parcial`); solo el cajón leía el esperado.

**Causa raíz (2)**: la diferencia esperado/contado no se persistía a nivel de sesión. Solo se podía leer parseando el texto libre de `descripcion` en `/reportes` — frágil, y por eso nadie lo miraba.

Lo que se hizo:

- **`efectivo_contado_desde_apertura()`** (`caja_service`): lo que quedó físicamente en el cajón de una sesión, tomado de su `cierre_parcial` de efectivo, descontando las extracciones registradas **después** del conteo (contar y después llevarse plata deja menos). `None` si se cerró sin arquear
- **`saldo_efectivo` = lo contado** en los tres caminos que lo escriben: `cerrar_todo`, `cerrar_sesion_anterior_automaticamente` y `_recalcular_cierre` (que además ahora corre al arquear una sesión cerrada, no solo al extraer). Sin arqueo de efectivo se mantiene el esperado como fallback
- **`obtener_ultimo_cierre()` prioriza el `cierre_parcial`** por sobre la columna: así los cierres viejos, ya escritos con el esperado, dejan de arrastrar el error a las aperturas nuevas — **sin necesidad de reparar la base para que el fix sirva**
- **`monto_esperado` se persiste en los `cierre_parcial`** (la columna ya existía, estaba vacía para ese tipo): las diferencias se leen de datos, no de parsear descripciones
- **`GET /api/caja/diferencias?fecha_inicio=&fecha_fin=`** + `obtener_diferencias_arqueo()`: por sesión y por medio, esperado/contado/diferencia, y totales (sobrante, faltante, neto, sesiones con diferencia, sesiones repartidas)
- **Panel "Diferencias de arqueo"** en `/caja` (colapsable, rangos Hoy/Semana/Mes): el sobrante de efectivo como señal de venta cobrada sin cargar, y el badge **"Medios cruzados"** cuando la sesión cierra en cero pero los medios no (la venta existe, mal imputada). Es **informativo**: no inventa ventas ni ajustes
- **`scripts/reparar_saldo_efectivo_cierres.py`** (dry-run por defecto, `--aplicar`): reescribe el `saldo_efectivo` de los cierres viejos con lo contado de su sesión. Idempotente. No es imprescindible para el fix (la apertura ya prioriza el arqueo), pero deja la columna coherente
- Lo que **no** se toca: un faltante real no se registra como venta (impactaría stock, IVA y facturación), y el stock de esas ventas no cargadas sigue sin descontarse — es información para corregir a mano, no un dato que el sistema pueda inventar

Tests: `tests/test_caja_saldo_efectivo.py` (14) + `tests/test_caja_diferencias_endpoint.py` (4). Suite de caja completa en verde. Nota: `test_caja_reportes_historial.py::test_una_apertura_posterior_marca_sin_cierre` falla **antes y después** de este cambio (preexistente, ajeno a este fix).

### Producto invisible que bloquea el código de barras (`activo` NULL) — 24/11/2026

**El reporte**: el `7794110097205` no lo encontraba el POS al escanear ni aparecía en el buscador de Productos, pero al darlo de alta respondía **"ya existe"**.

**Causa**: `productos.activo` se creó en el DDL como `BOOLEAN` **nullable y sin default** (`create_all` de una columna con `default=True` de Python no escribe `DEFAULT`). Una fila insertada sin el campo por SQL crudo o un restore viejo quedó con `activo = NULL`, y `PUT /api/productos/{id}` con `{"activo": null}` también la dejaba así. Esa fila cae en un limbo: **todos los listados filtran `activo == True`** (Productos, POS, catálogo central, `/lookup`), así que no se ve en ninguna pantalla — pero el `UNIQUE` de `codigo_barras` la sigue contando, así que el alta choca contra el constraint. Es el mismo síntoma de la Fase H con otra causa (ahí era un borrado real, acá es un estado nulo).

Lo que se hizo:

- **`normalizar_activo_nulo(db, codigo_barras=None)`** (`producto_service`): devuelve al catálogo las filas con `activo` NULL (`NULL` ≠ `False`: el soft delete siempre escribe 0, así que un NULL es "nunca se le puso estado"). Completa además `ia_analizado` si quedó en NULL — sin eso, la fila recién normalizada **rompía el listado entero** con un `ValidationError` de `ProductoOut`, que exige bool
- **Los tres caminos de alta la normalizan antes de tocar el código**: `_alta_producto` (alta manual y POS), `guardar_desde_lookup` y la carga de mercadería en Compras. El lookup del POS (`POST /api/productos/lookup`) también, así que **escanear el código la devuelve al catálogo** en el acto
- **El origen cerrado**: `actualizar_producto` ignora `{"activo": null}` (conserva el estado que tenía) en vez de escribir NULL
- **Barrido idempotente al arrancar** (`_normalizar_productos_sin_estado` en `main.py`): corrige las filas viejas sin intervención manual
- **`liberar_codigo_de_borrados` sigue mirando sólo `activo == False`**: si tratara el NULL como borrado, le cambiaría el código a un producto que en realidad nunca se borró y crearía un duplicado
- **`scripts/productos_invisibles.py`** (dry-run por defecto, `--aplicar` para escribir): lista los `activo = NULL` que bloquean el alta y, aparte, los `codigo-barras-borrado-id` de los borrados reales (que **no** son bug), para no confundirlos

Tests: `tests/test_producto_activo_nulo.py` (8). Suite: 3 fallas preexistentes por fechas hardcodeadas (`test_caja_reportes_historial`, `test_planes_licencia`, `test_salud_backup`), el resto en verde.

### Fix `BaseSelect`: "Todos/Todas" enviaba el texto como filtro — 11/11/2026

- `BaseSelect` emitía `e.target.value`; para opciones con `value: null` Vue borra el atributo y el DOM devuelve el **texto** de la opción, así que en Etiquetas mandaba `sector_id=Todos` / `categoria_id=Todas` y el backend respondía 422 `int_parsing`.
- Ahora el select usa un índice interno y emite el valor real de la opción (`number`, `null`, `string` o `boolean`), y muestra la opción correcta también cuando el valor es `null`. Arregla de paso los filtros de Productos proveedor/categoría.

### Comparación de precios por proveedor + PDF de reposición — 11/11/2026

- **Ficha del producto**: `GET /api/productos/{id}/proveedores` ahora devuelve `ultimo_precio_pagado`, `ultima_fecha_pago` y `ultima_compra_numero` por proveedor (se derivan de `compra_items` recibidas/parciales). El manager muestra "Últ. pago" con fecha y badges **Último** (compra más reciente) y **Más barato** (menor último precio pagado), y rotula el costo manual como "Costo de lista". Un producto comprado a dos proveedores se ve en ambos.
- **Auto-vínculo**: al recibir una compra se crea la fila en `producto_proveedor` si no existía (no pisa `costo`; queda principal si es el primer vínculo activo). Backfill idempotente al arrancar (`_backfill_vinculos_proveedor`) para las compras históricas.
- **PDF de reposición**: `GET /api/proveedores/stock-bajo/pdf` (global, con resumen y una sección por proveedor) y `GET /api/proveedores/{id}/stock-bajo/pdf` (un proveedor). Agrupa con `stock_service.filtro_reposicion` y suma proveedores con vínculo activo **o** con compras recibidas/parciales; los productos sin proveedor van a "Sin proveedor". Columnas: código, producto, marca, stock, mínimo, reponer, últ. pago, últ. compra, costo lista y venta. Botón global y botón por fila en Proveedores.
- **Tests**: `tests/test_proveedor_reposicion.py` (agrupación, último precio, anuladas, faltante, auto-vínculo, PDF). Suite completa: 2 fallas preexistentes por fechas hardcodeadas (`test_planes_licencia`, `test_salud_backup`).

### Filtro por proveedor, Compras (subtotal ↔ unitario + borrador) y Etiquetas (orden por precio + grupos de variantes) — 01/11/2026

- **Productos → filtro por Proveedor**: select junto al de categorías; `GET /api/productos` ahora trae `proveedor_ids` (de `producto_proveedor`). Cuenta en "filtros activos" y lo limpia "Limpiar filtros".
- **Compras → Cargar Mercadería**: (1) el **subtotal** de cada ítem es editable: si se escribe, el precio unitario se calcula (`subtotal / cantidad`, sin redondear) y se mantiene al cambiar la cantidad; si se escribe el unitario, el subtotal se calcula como siempre. (2) **Borrador**: autoguardado en `localStorage` (`compras_borrador_v1`), botón "Guardar borrador", restauración al reabrir con aviso y "Descartar" con confirmación, etiqueta "Borrador" en el botón de la pantalla. Vive en el navegador: **no se comparte entre dispositivos** (si hace falta, pasarlo al backend).
- **Etiquetas → orden por precio**: `precio_asc` / `precio_desc` (backend `etiquetas_service` + schema + router + selector).
- **Etiquetas → grupos de variantes** (Ades 1 L en 4 sabores = 1 etiqueta): columnas `productos.grupo_etiqueta` y `productos.etiqueta_propia` (migración automática); `construir_filas_etiquetas()` agrupa; una variante con otro precio dispara la advertencia "Precios distintos" (se resuelve corrigiendo el precio o con "Etiqueta propia"; el PDF pide confirmación); una variante nueva en un grupo ya etiquetado con ese precio no vuelve a pedir etiqueta; el grupo no lleva código de barras; "Marcar impreso", asignar sector y descripción se aplican a todas las variantes. Agrupar/desagrupar desde la barra de selección de Etiquetas (admin/encargado) y campo "Grupo de etiqueta" + "Etiqueta propia" en el modal de Producto. Detalle en `MAESTRO.md` → "Etiquetas de Precios".
- **Bug corregido de paso**: el front mandaba `productos_ids` a `generar-pdf` pero el backend lo ignoraba (imprimía todo lo filtrado en el rango, no la selección ni lo visible). Ahora se respeta.
- **Validación manual pendiente**: crear un grupo con 3-4 sabores y generar el PDF; cambiar el precio de uno y ver la advertencia/"Etiqueta propia"; agregar un sabor nuevo a un grupo ya impreso (no debería aparecer); probar la selección en el PDF; probar el borrador de Compras cerrando y reabriendo el modal.

### Alta manual para cajeros y carritos abandonados que se descartan — 26/10/2026

**Los dos reportes**: (1) un cajero no podía crear el producto manual que estaba vendiendo; (2) la pestaña Auditoría tenía una cantidad exagerada de "carritos abandonados" viejos y el botón **Descartar** decía que descartaba pero al refrescar volvían.

**Alta manual (1)**: `POST /api/productos` exige admin/encargado, así que el POS le respondía 403 al cajero y la venta quedaba a medias. Se agregó **`POST /api/productos/pos`** (admin/encargado/cajero) que fuerza `fuente='manual'` y **siempre** registra auditoría `producto_manual_creado`: si lo hizo un cajero queda **sospechoso** (pendiente), si lo hizo el dueño o un encargado queda normal. La pantalla de Productos sigue restringida a admin/encargado y la matriz de permisos lo documenta. También se corrigió el modal rápido del POS, que emitía `resp.data` (undefined) y terminaba agregando un producto con un id falso `Date.now()`: la venta de ese producto después daba 400.

**Carritos abandonados (2)**: se generaban al vuelo en cada GET con `id = abandon_<venta>`. No eran filas de la tabla, así que no respetaban la paginación, se repetían en cada carga (55 carritos históricos en producción) y el frontend solo cambiaba la fila en memoria; el PATCH no tenía nada que actualizar. Ahora:
- Se registran **una sola vez** como eventos reales de `auditoria` (`carrito_abandonado`), con `venta_id` y detalle.
- Solo se miran los últimos **7 días** (y más de 10 min sin confirmar): los carritos de junio a octubre dejaron de ser alertas.
- El **Descartar/OK/Fraude** usa el mismo PATCH que cualquier evento y el estado sobrevive al refresco. El filtro por estado ahora se aplica en SQL.
- En la vista se sacaron los 20 eventos de demo que aparecían cuando la API devolvía vacío, se definió `suspiciousToday` (se usaba en el template y no existía) y el filtro por área ahora mapea los tipos del backend (`venta_confirmada` → Ventas, etc.); antes cualquier filtro daba cero.

Tests: `tests/test_producto_pos_y_auditoria.py` (19). Suite: **1018 en verde**.

### Venta offline con producto manual: se terminó el 422 silencioso — 26/10/2026

**El reporte**: se estaba cobrando con internet, se cortó la red, el cajero siguió atendiendo y apareció el badge de ventas offline. Al volver la conexión quedó "1 venta sin subir". Al tocar **Sincronizar ahora** no se veía actividad y la consola se llenaba de `POST /api/ventas/859/items 422 (Unprocessable Entity)`.

**Causa**: los productos que no estaban en el catálogo (alta manual `*Nombre*Precio` o traídos de una fuente externa como Open Food Facts) se agregan al carrito con un id temporal `Date.now() + Math.random()`. Ese número **tiene decimales**; el backend lo valida como `int` y responde 422 ("Input should be a valid integer, got a number with a fractional part"). Como el 422 no es un error de red, `useOfflineSync` lo contaba como fallido y lo reintentaba cada 60 s **sin mostrar el motivo**: la venta no avanzaba nunca y nadie sabía por qué.

Lo que se hizo:

- **La cola guarda el producto completo** (`producto_nuevo`) cuando el id es temporal, y `subirVenta` lo crea con `POST /api/productos` **antes** de mandar el ítem. Si un intento anterior ya lo había creado (se cortó entre el alta y el ítem), se busca por código en `/api/productos/lookup` y se reusa: el sync sigue siendo reanudable.
- **También en el camino con red**: el alta del producto temporal ya no depende de `_pending` ni de tener el producto en memoria. El carrito se persiste en el navegador, así que tras un refresco el producto temporal desaparece de `products` pero el ítem sigue en el carrito: ahora se recrea con los datos del ítem.
- **El body se normaliza** antes de salir (números, `importe` > 0, `peso`/`cantidad`): un campo vacío o `0` ya no genera un 422.
- **El rechazo se ve**: la venta queda marcada con `ultimoError`, el aviso muestra el motivo y **Sincronizar ahora** avisa con un toast. El refresco automático deja de reintentar los 4xx permanentes (sí sigue con 5xx, timeout y 429); el botón fuerza el intento.
- **Los 422 se leen**: `api.js` convierte la lista de FastAPI (`[{loc, msg}]`) en `producto_id: Input should be...` en vez de `[object Object]`.
- **Un detalle del reporte**: el botón "Sincronizar ahora" no aparecía cuando el catálogo había quedado sin actualizar (`productosStore.sinRed`); ahora está en esa rama también, que es justo cuando hay que reintentar.

Tests: `tests/test_offline_venta_manual.py` (19). Suite: **999 en verde**.

> Nota para el caso ya encolado antes de este fix: esa cola no guardó el nombre del producto temporal, así que si el ítem era manual el sync ahora lo dice con un mensaje claro en vez de reintentar en silencio; hay que volver a cargar esa venta. Las ventas nuevas sí se resuelven solas.

### Fase G2 — Réplica en vivo de la base con Litestream — 25/10/2026

**Qué es**: el primer escalón de la continuidad (ver `FASE_G_CONTINUIDAD.md`). Litestream va subiendo la base a R2 **en vivo** —cada pocos segundos mientras hay ventas y un snapshot cada 15 minutos aunque no haya—, para que el día que se caiga la principal la secundaria restaure la última foto y siga cobrando.

Lo que se hizo:

- **Litestream 0.5.17** en la principal: binario descargado de GitHub y verificado contra su `checksums.txt`, config en `/etc/litestream.yml` (lee las credenciales R2 de la base, queda `root:erp` 640 — **sin secretos en el repo**) y `litestream.service` con `Restart=always`. Réplica en `s3://<bucket>/replica/<machine_id>/`
- **La base pasó a WAL**: era `delete` y Litestream sólo puede replicar en WAL; además los lectores dejan de esperar al que escribe. `app/database.py` lo fija en cada conexión para que una base nueva también arranque así. Verificado: `PRAGMA journal_mode` → `wal`, `/docs` 200 después del cambio
- **Snapshots cada 15 min con retención de 24 h** (~200 MB en el bucket de 10 GB): siempre hay un archivo fresco aunque de noche nadie venda
- **Chequeo de salud de la réplica**: `salud_service.problemas_de_replica()` entra en el mismo aviso de Telegram de los respaldos (avisa si no hay archivos, si R2 no está configurada o si lleva más de 45 min quieta) y aparece en el resumen diario ("Réplica en vivo: al día, hace X min"). Se prende por servidor con **`LITESTREAM_HABILITADO=true`** en el unit file, así una máquina sin litestream no manda alertas falsas
- **Verificación en prod**: `litestream status` → `ok`, objetos en R2 con segundos de antigüedad, journal sin errores

Tests: `tests/test_replica_salud.py` (10). Suite: **960 en verde**.

### Fase H — Un producto borrado no te bloquea el código — 24/10/2026

**El reporte**: el dueño no podía cargar el `7790895000997`. No aparecía ni en el buscador de productos ni en el POS; al crearlo respondía "ya existe"; y el lookup le completaba el formulario con "origen: demo" sin que ese producto estuviera en ninguna lista.

**Causa**: al arrancar con la base vacía se sembraron 4 productos de demo con `fuente="demo"` (uno era ese código: "Coca Cola 2.25L"). Al "eliminar" un producto sólo se pone `activo = false`: **la fila sigue ahí con su código de barras, que es UNIQUE**. El listado, el catálogo del POS y `/api/productos` no lo muestran, pero `obtener_por_barcode` sí lo devolvía — un producto invisible que bloqueaba el alta y confundía el lookup.

Lo que se hizo:

- **`liberar_codigo_de_borrados()`**: al crear un producto, si el código lo tiene un borrado, **el borrado pierde el código** (`codigo-borrado-id`, único y con rastro de cuál tenía) y el nuevo se queda con el real. Vale para los tres caminos de alta: alta manual, `guardar_desde_lookup` y la creación al vuelo desde Compras
- **El alta sólo se frena con un producto activo**, y el mensaje dice cuál es el que lo tiene
- **El lookup saltea los borrados**: se acabó el "origen: demo"
- **Compras ya no le suma stock a un producto borrado** (antes la mercadería se iba a una fila que nadie ve)
- **Grilla de Productos: botón "Borrados"** → `GET /api/productos?solo_activos=false` con badge rojo "Borrado" y el mismo menú de acciones. Es la única pantalla desde la que se puede ver un producto borrado
- **Los datos de demo ya no se cargan solos**: `SEED_DEMO` (apagado por defecto) y el bloque mudado a `app/services/demo_service.py`. Un negocio real no tiene que arrancar con cuatro productos falsos adentro

Tests: `tests/test_producto_borrado.py` (8). Suite: 950 en verde.

### Respaldos livianos para un hotspot limitado — 24/10/2026

El dueño: *"no sé si hacer respaldos continuamente me sea eficiente, ya que yo no necesito el último estado de hace 15 minutos para funcionar, necesito que al final del día cuando vuelva oracle, las ventas se unan y poder conciliar el día"*. Hay que separar dos cosas que el pedido mezcla:

- **La cola offline** —las ventas del cajero que se suben apenas hay red— es la que hace que el día se concilie cuando vuelve el servidor. No depende de los respaldos, no cambió y sigue subiendo cada venta sola apenas puede.
- **El respaldo** sólo sirve ante la catástrofe de que la máquina entera no vuelva (o de que la base se corrompa). Ahí sí importa cuánto se pierde.

Lo que se hizo:

- **La subida a la nube queda cada hora** (`SUBIR_A_R2_CADA_MIN = 60`) en vez de cada 15 minutos: ~33 MB/día (≈ 1 GB/mes) contra ~3 MB/día por el hotspot. Lo local sigue saliendo cada 15 minutos: cuesta un archivo rotado (máximo 5) y no toca la red
- **Si la subida falla, el próximo respaldo reintenta** — la marca de hora de la última subida *buena* no se anota
- **El snapshot salió consistente**: por el backup API de SQLite (`Connection.backup`) y no copiando el archivo a mano, que con el POS vendiendo en ese instante puede agarrar la base a mitad de una escritura y dejar un .gz que no abre
- **Bug que apareció al verificar en el servidor**: la lista de respaldos de R2 traía sólo la primera página (50 archivos = los **más viejos**, porque los nombres ordenan por fecha). Con 144 objetos en la nube, el chequeo de salud iba a jurar "la nube no tiene respaldos frescos" mientras afuera subían los nuevos: **alerta falsa**. Ahora pagina con la continuation token (hasta 1000 objetos). Verificado en producción: las dos páginas se traen y lo más nuevo queda primero
- Queda anotado como pendiente menor: R2 no tiene rotación (con una subida por hora tardaría años en llenar los 10 GB del tier gratis, pero conviene ponerle fecha de vencimiento)

Tests: `tests/test_backups_eficientes.py` (6) y uno más en `tests/test_salud_backup.py` (12 en total).

### Mini dashboard del POS cerrado por defecto — 24/10/2026

El dueño: *"un cajero ni cuenta se daría del cambio, salvo que tenga el mini dashboard del pos de ventas desplegado, podemos dejarlo por defecto minimizado?"*. El panel de la derecha del POS tiene los KPIs del día (ventas, efectivo, cajón, cuentas digitales) y las últimas transacciones: **si el servidor se cae o se pasa a otra máquina, esa pantalla es la única que delata el cambio** (números viejos o vacíos en plena jornada).

- **El panel arranca cerrado**: default `false` en las preferencias del navegador, en el POS, en Ajustes y en el endpoint de config
- **El default de Ajustes ya no le pisa la elección al cajero**: `showStatsPanelTocado` sólo se prende cuando el usuario lo cambia a mano. Sin eso, como las preferencias se guardan enteras cada vez que se sincronizan los medios de pago, no había manera de distinguir "nunca lo toqué" de "lo abrí yo" — y el cajero se quedaba con el panel abierto en cada carga
- Queda el botón de chevron para abrirlo cuando se lo necesite
- En el servidor hay que apagar la fila `pos_show_stats_panel` (queda en el paso de deploy)

Tests: `tests/test_pos_panel_cerrado.py` (3).

### Respaldos automáticos y alertas de salud — 23/10/2026

El dueño avisó que Oracle Cloud free tier se cae, y al mirar el servidor apareció lo gordo: **los respaldos automáticos estaban apagados**. El sistema ya existía (`backup_service` + scheduler + subida a Cloudflare R2, y R2 ya estaba configurado en la base), pero `BACKUP_INTERVAL_MIN` estaba en 0 — o sea que **nunca corrió**. En `/opt/erp-comercio/backups` había **dos archivos manuales**, del 28/6 y del 9/10. Si Oracle no devolvía la máquina, el último dato serio tenía cuatro días.

Lo que se hizo:

- **El respaldo automático está prendido por defecto: cada 15 minutos** (`BACKUP_INTERVAL_MIN`, se puede apagar con la variable de entorno). Local + subida a R2 si está configurado. La base pesa 2,2 MB, así que el costo es nulo
- **Nuevo `services/salud_service.py`**: cada 30 minutos (y a los 3 minutos de arrancar) chequea que **haya respaldo de menos de 24 h**, que **el .gz abra** —lo descomprime y le pasa `PRAGMA integrity_check`, porque un respaldo que no se puede abrir no es un respaldo— y que **R2** (si está configurado) tenga los frescos. Si algo falla manda un aviso por Telegram con **guarda de 12 h por tipo**, para no repetir el mismo reclamo cada vuelta
- **Resumen diario "todo bien"** a las 21:00 (hora del negocio) con el último respaldo, el peso y si la base abre: es la única manera de saber que el canal de avisos anda — si no llega ese mensaje, tampoco va a llegar la alerta de una caída. Se apaga desde Ajustes → Avisos (toggle nuevo)
- **La pantalla de respaldos muestra la hora bien**: `listar_backups_locales` devolvía la hora *naive* de la máquina (3 h corridas en Argentina); ahora es UTC con zona
- **Tests:** `tests/test_salud_backup.py` (11). Suite: **932 passed**
- **Queda pendiente del lado del dueño**: crear el bot con @BotFather y poner token + chat ID en Ajustes → Avisos (la UI ya existía), y abrir una cuenta en **UptimeRobot** para el "se cayó Oracle" — ese aviso es externo por definición: una máquina no puede avisar que ella misma se cayó. Después: DNS a Cloudflare free (hoy TTL de 4 h con Hostinger) y el standby (servidor local en el negocio o segunda máquina en otra nube)

### Fase E — abrir, cobrar y cerrar sin red — 16/10/2026

Con la Fase D la pantalla ya dejaba de morir al desconectar y las ventas ya se encolaban. Lo que faltaba era **el día entero sin conexión**: la caja se abría, se cobraba… y a la hora de cerrar no había forma. Cuatro piezas, todas en el navegador (el backend no cambió):

- **La caja recuerda su estado.** `stores/caja.js` guarda el último estado que pudo ver (`apex-caja-estado`) y lo restaura apenas se arma el store. Sin esto, refrescar la página sin internet mostraba **"CAJA CERRADA"** y el POS/CobroMóvil no dejaba cobrar aunque la caja estuviera abierta en el negocio — era la pieza que hacía imposible el día sin conexión. **Se restaura solo si es del mismo día**: el servidor da por cerrada una apertura de ayer (cambio de día), y restaurarla abierta dejaría el POS cobrando contra una sesión que ya no existe
- **Una sola cola para abrir y cerrar** (`composables/useOfflineCaja.js`, `postear()`): si la red no contesta, la operación queda anotada **y se aplica en el navegador al momento** (la caja queda abierta/cerrada como quedó en el negocio). Si el servidor la rechaza (400/403), el error se propaga y se ve: eso no es "sin conexión". **Solo se encolan tres operaciones** — apertura, arqueo por método y cierre total — porque son las únicas que se pueden **reconciliar contra el estado real**. Ingresos, egresos y extracciones no se encolan: no hay forma de saber si ya se registraron, y **duplicar plata es peor que mostrar el error**
- **Un solo punto de subida** (`composables/useOfflineSync.js`): las ventas y las operaciones de caja se mezclan y se suben **en el orden en que pasaron**, no en dos tandas sueltas. La venta necesita la caja abierta y el cierre necesita las ventas adentro: subirlas por separado dejaba o la venta sin caja, o el cierre sin la venta. Si se corta la red a mitad, **se deja de subir todo** (lo que sigue tampoco entraría, y seguir intentando son pantallas de 30 s); si el servidor rechaza algo puntual, ese queda encolado y se sigue. Al terminar refresca la caja. `syncPendingSales()` dejó de existir: era un segundo punto de subida y en algún caso no iba a respetar el orden
- **No se hace nunca dos veces.** Antes de reintentar se le pregunta al servidor en qué está la caja y se decide: apertura con la caja ya abierta → ya estaba hecha; cierre con la caja ya cerrada → ya estaba hecha; arqueo de un medio ya arqueado → ya estaba hecho. Esa reconciliación existe porque el servidor **no** es idempotente: `abrir_caja()` tira *"Ya hay una caja abierta"* y `cerrar_todo()` *"No hay caja abierta"*, que es un error distinto de "ya estaba hecho" (hay tests que fijan los dos mensajes). Y el estado no se mira una sola vez sino que **va evolucionando**: si se mirara siempre el estado inicial, una cola con apertura y cierre saltaría el cierre ("la caja ya está cerrada") y la jornada quedaría abierta para siempre
- **Se ve.** `OfflineIndicator` ahora cuenta también los movimientos de caja sin subir y los muestra en las tres ramas del aviso; `CajaView` sube lo encolado **antes** de pedir el historial (sino la pantalla mostraba los movimientos sin las aperturas y cierres que faltaban)
- **Pulido posterior al probarlo (16/10/2026): un solo refresco automático.** El dueño probó la venta sin conexión y anduvo, pero notó que **nada se actualizaba solo**. Estaba desparejo: `CajaView` y `POSView` refrescaban la caja cada 60 s con **cada una su timer armado a mano**, y `CobroMovilView` —la pantalla que más mira el cajero en el celular— **no refrescaba nada**: lo único que se actualizaba era lo que se tocaba. Ahora hay un `composables/useRefrescoPeriodico.js` que comparten las tres y que por tick: **(1)** sube lo que quedó sin conexión (si no hay nada pendiente **no hace ni un request**, así que el 99 % de los ticks sale gratis — y es el respaldo del evento `online`, que algunos navegadores no disparan bien con el hotspot), **(2)** refresca el estado de la caja, **(3)** cada 5 ticks pregunta si cambió el catálogo (~100 bytes) y solo baja si cambió. Con la red caída no se reintenta nada (son hasta 30 s de espera cada 60 s): se pausa sola y se reanuda con el evento `online` o cuando alguien pide el estado a mano
- **Prueba 2 del dueño (19/10/2026) — dos bugs y los dos arreglados:**
  1. **Con la caja abierta, refrescar sin internet mostraba "CAJA CERRADA".** Causa: el service worker tenía cacheado el estado de la caja y, sin red, le devolvía la respuesta de **antes de abrir**; `fetchEstado` la tomaba como verdad, **pisaba el estado local** (que sí sabía que la caja se había abierto sin conexión), la volvía a guardar y hasta reactivaba el refresco. Arreglado sacando ese endpoint de la caché del SW —el estado vive en `apex-caja-estado`, que además tiene la fecha— y haciendo que la restauración caiga a `guardadoEn` si la hora del servidor no se puede leer, en vez de quedarse sin caja en silencio
  2. **Desde el celular se cerraba/abría la caja casi sin confirmar nada**: era un `confirm()` de un toque en el chip del header, sin ningún dato. Ahora cerrar abre un modal con **efectivo en cajón, total y desde cuándo está abierta** + botón rojo explícito ("Sí, cerrar la caja"); abrir sigue pidiendo el monto inicial en su modal
- **Seguimiento de la Prueba 2 (20/10/2026) — en la PC seguía saliendo "CAJA CERRADA" y se cerraron los dos caminos que faltaban:**
  1. **Abrir la caja con red no la dejaba guardada en el navegador**: `postear` solo aplicaba el estado local **al encolar**, así que con red la apertura quedaba anotada recién cuando salía el `fetchEstado` que seguía; si ese no salía, la pantalla seguía viendo la caja abierta **y al refrescar salía "CAJA CERRADA"**. Ahora los dos caminos (con red y sin red) usan la misma `aplicarLocal()`, así el estado se guarda en el momento en que cambia
  2. **La caja de otro día ahora lo dice en vez de cambiar sola**: se cierra con el cambio de fecha (es diseño — el cierre de ese día queda registrado), pero antes la pantalla pasaba a "CAJA CERRADA" sin explicación. El chip del POS ahora dice **"CAJA ABIERTA · desde hoy 08:15"** y, si había una caja abierta guardada de otro día, **"CAJA CERRADA (la de otro día)"** en amarillo con el motivo al pasar el mouse; el modal de cierre del celular muestra **"Abierta desde"**
- **Hallazgo en producción al revisar el log (20/10/2026): borrar una extracción respondía 500.** `DELETE /api/caja/retiro-cierre/672` → `sqlite3.IntegrityError: FOREIGN KEY constraint failed`. Causa: `auditoria.venta_id` es clave foránea **hacia `ventas.id`** y en la caja le metían el id de un movimiento de caja o de un pago (6 llamados: cerrar un medio, cargar/borrar extracción, confirmar cierre, pagar/borrar a proveedor). Si en `ventas` no había ninguna fila con ese número, SQLite rechazaba la auditoría y el endpoint devolvía **500 *después* de que la extracción ya se había borrado** — el dueño veía un error sin saber si había salido, y si reintentaba le respondían *"La extracción no existe"*. Y cuando sí pasaba (el número coincidía con una venta), la auditoría quedaba enlazada a una venta que no tenía nada que ver. Ahora `venta_id` va `None` y el id del movimiento va en `detalle` (`movimiento_id` / `retiro_id` / `pago_id`); en `routers/ventas.py` sigue siendo `venta.id`, lo único que corresponde. **No lo agarraba ningún test** porque los fixtures crean su engine sin `PRAGMA foreign_keys=ON`, y `app/database.py` sí lo prende en producción — el nuevo `tests/test_auditoria_caja.py` lo prende igual que producción
- **Prueba 3 del dueño (20/10/2026) — tres bugs del tab POS, los tres en `POSView.vue`:**
  1. **El botón "Abrir caja" no hacía nada y no tiraba error**: `<AperturaCajaModal>` estaba en el template **sin importarlo**, y el proyecto no tiene auto-import de componentes, así que Vue lo trataba como una etiqueta HTML desconocida — no se renderizaba ningún modal y el click quedaba sin destino (sólo un warning en la consola). El tab Caja sí lo importaba, por eso ahí funcionaba. Ahora está importado, y hay un test que revisa **todos** los `.vue` del proyecto por ese mismo olvido
  2. **"Últimas Transacciones" quedaba vacía al recargar la página**: el panel pedía `GET /api/ventas?estado=completada` y `Venta.estado` sólo acepta `pendiente | confirmada | anulada`, así que el filtro devolvía cero filas. Lo único que se veía era lo que el POS agregaba a mano en memoria después de cobrar
  3. **Los medios de pago no se adaptaban**: el grid venía con `grid-cols-7` fijo y, al deshabilitar la mayoría en Ajustes, los que quedaban se achicaban y sobraba la fila entera. Ahora las columnas salen de cuántos hay habilitados (tope 3 en el celular), el atajo anuncia `1-<n>` y la tecla que sobraba ya no deja `medio_pago` en undefined
- **Prueba 3, bug 4 — "no hay manera de editar las ventas": cerrado con la opción A (20/10/2026).**
  - **A (hecho): corregir el medio de pago de una venta ya cobrada.** `PUT /api/ventas/{id}/medio-pago` + botón "Corregir medio" en la lista de ventas. No anula ni rehace nada: mueve los ingresos que esa venta dejó en caja al medio nuevo —si la venta era mixta, la parte en efectivo sigue en efectivo porque esa plata está en el cajón— y exige **caja abierta** y que la venta sea **de la jornada** (si no, estaría reescribiendo el arqueo de un día ya cerrado). Deja la bandera `ventas.modificada_en` (etiqueta "corregida" al lado del medio en la fila) y el evento `medio_pago_corregido` en Auditoría como **pendiente de revisión**: Auditoría es sólo del admin, que es justo el que la tiene que ver. Puede corregir el mismo que puede anular (admin, encargado, cajero o permiso `anular_ventas`)
  - **B (planificado)**: cambio de mercadería sobre una venta cobrada — quedó en Pendientes de alta prioridad
  - **Dos bugs que había detrás de "no hay manera de editar"**: (1) los botones de la lista miraban `row.estado === 'Completada'` y el backend devuelve `confirmada` — no se rendereaba **ninguno**: ni Anular, ni Facturar, ni EMITIR, ni Editar; (2) `executeAnular` **no le pegaba al backend**: sólo hacía `sale.estado = 'Anulada'` en memoria y avisaba "Venta anulada", sin anular ni el stock ni la caja
- **Prueba 3, seguimiento (20/10/2026) — dos respuestas del dueño: una ya estaba y la otra se implementó:**
  1. **"Sí, el cajero puede corregir, mismo que anular, sólo lo del día"**: así estaba desde el arranque — corregir puede el mismo que anula (admin, encargado, cajero o permiso `anular_ventas`) y exige caja abierta + que la venta sea de la jornada. No hubo que tocar nada
  2. **"Últimas Transacciones: sólo las del día."** El panel pedía las 5 últimas ventas confirmadas **sin fecha**, así que mezclaba días. Ahora manda `fecha_desde=` con el día de hoy en hora del negocio, y `GET /api/ventas` acepta `fecha_desde`/`fecha_hasta` como **día argentino (YYYY-MM-DD)**: el backend lo convierte al rango UTC que le corresponde, porque un "hoy" argentino son dos días UTC distintos (00:00-03:00 AR = 03:00-06:00 UTC) — con la fecha UTC cruda se perdía la madrugada de hoy y se colaba la noche anterior. Fecha mal escrita → 400 con el formato esperado, no un 500
- **Tests:** `tests/test_fase_e.py` (33) + `tests/test_auditoria_caja.py` (3) + `tests/test_prueba3_pos.py` (4) + `tests/test_correccion_medio_pago.py` (16) + `tests/test_ventas_del_dia.py` (5) + `tests/test_refresco_periodico.py` (9) y ajustes en `tests/test_fase_d.py` por el cambio de nombre del punto de subida. Suite: **921 passed**

### Fase D — eficientizar: que desconectar salga barato — 16/10/2026

El negocio trabaja casi siempre con internet por **hotspot limitado**, tiene **un día sin internet**, y el dueño quiere que **si él se va el negocio siga andando** sin que el cajero esté "recargando todo el tiempo". La eficiencia acá no es un fin en sí misma: es lo que hace que desconectar sea un **no-evento** y no un "modo" aparte con sus bugs. Cuatro cosas:

- **Refrescar ya no cuesta bajar el catálogo entero.** Nuevo `GET /api/catalogo/version` (~100 bytes, `catalogo_local.version_local`): cuenta de productos/categorías/ofertas + `max(updated_at)` + **el total de unidades de los lotes**. Ese último es la red de seguridad: una venta mueve un lote **sin tocar `productos.updated_at`**, así que mirando solo productos la versión diría "no cambió nada" y el POS se quedaría con un stock que ya no existe (el error feo, porque no se nota hasta que alguien se queda sin mercadería). `stores/productos.js` ahora: si **no hay señal, no se intenta nada**; si hay, pregunta la versión y **solo baja si cambió** (1 request en vez de 3); si no pudo confirmar, **baja igual** — ante la duda se refresca, nunca se queda viejo por ahorrar bytes. El snapshot guardado lleva su `version` **calculada antes de listar**: si se calculara después, un cambio que llegara mientras se armaba quedaría registrado como "ya está al día" y no se volvería a bajar nunca (hay test que lo vigila con `monkeypatch`). `Categoria` no tiene `updated_at` (solo `created_at`), así que su firma mira las categorías enteras —son 10 y cambian poco—: cualquier alta, baja o renombre se detecta sin hacer una migración
- **El celular sube las ventas al abrir.** `CobroMóvilView` no llamaba `syncPendingSales()`: solo se sincronizaba con el evento `online`, que dispara **solo si antes estuvo desconectado** — quien llega a su casa con el wifi ya encendido no subía nada y la plata quedaba quieta hasta apretar "Sincronizar ahora". Ahora se sube al montar; si no hay pendientes **no hace ni un request**, así que cuesta cero
- **Se ve cuánto hay en juego.** "3 ventas sin subir" no decía si eran $3.000 o $300.000. `useOfflineSales` exporta `totalDeVenta()` (guarda el `total` al encolar y recalcula el de las colas viejas desde los items, menos descuento) y `OfflineIndicator` muestra **"$X sin subir"** en las tres ramas del aviso
- **El poll de caja se pausa cuando la red falló.** `stores/caja.js` marca `sinRed` solo ante **error de red** (un 401 o 500 no significa que no haya red) y expone `refrescarPeriodicamente()`, que es lo que ahora llaman los timers de 60 s de `POSView` y `CajaView`. `fetchEstado()` **a mano sigue pidiendo siempre** — es lo que hace que entrar a una pantalla nunca quede con datos viejos por un corte que ya se superó, y un pedido que sale bien reabilita el poll. El evento `online` también lo reanuda
- **Bonus encontrado al revisar CobroMóvil**: `POST /api/catalogo/descargar` exige `admin`/`encargado`, y CobroMóvil lo llamaba **en cada apertura** sin el rate limit de 1 h que sí tenían `App.vue` y `POSView` — o sea un **403 silencioso para todo cajero**, y como estaba **dentro del `await Promise.all`**, frenaba el momento en que el cajero ve los productos. Ahora es una función aparte con el mismo rate limit de 1 h, solo para quien puede pedirlo, y fuera del await
- **Tests:** `tests/test_fase_d.py` (15) + `tests/test_catalogo_local.py` (30, con la nueva clase `TestVersion`). Suite: **851 passed**

### Nivel 1 del offline del POS: catálogo guardado en el navegador — 15/10/2026

Hasta hoy, cuando se cortaba la internet el navegador se quedaba **sin catálogo**: el service worker cacheaba `/api/productos` solo si esa URL exacta se había pedido antes, y **sin fecha**, así que no había forma de saber si los precios que se estaban cobrando eran los de hoy o de hace dos meses. Entrar sin red ya funcionaba (Fase C2), pero no había con qué vender. Esto es el **nivel 1** del offline completo.

- **Nuevo `GET /api/catalogo/local`**: productos + categorías + ofertas en **una sola respuesta con una sola fecha** (`generado`). Reutiliza los mismos serializadores que los endpoints normales (`producto_service.listar_productos`, `_oferta_to_dict`, `CategoriaOut`), así que **lo que se ve offline es idéntico a lo que se ve online**: si no lo fuera, el catálogo offline sería una segunda verdad que eventualmente contradice a la primera — y a diferencia de un error de precio a la vista, esa contradicción se descubre cobrando mal. Mismos roles que `/api/productos`. Con los 567 productos activos de hoy pesa ~0,4 MB
- **El stock sale de los lotes, no de la columna**: `listar_productos` recalcula `stock_actual` como suma de lotes activos, así que el snapshot no arrastra la columna desfasada (169 de 549 productos la tienen desfasada en producción, ver pendiente de `productos.stock_actual`)
- **`stores/productos.js` persiste y restaura**: el catálogo se guarda en `localStorage` (`apex-catalogo-local`) después de cada carga exitosa, y se restaura (a) apenas se arma el store — para que el POS no arranque con la grilla vacía mientras llegan los datos — y (b) cuando no llegan productos. Si el navegador no deja guardar (cota llena, pestaña privada) no explota: se sigue con lo que hay en memoria. `fetchAll` sigue tolerando que fallen las otras dos llamadas por separado, como antes
- **El aviso superior muestra la antigüedad**: "Modo offline — trabajando con los datos de la última sesión. **Catálogo de hace 3 h**" y, si hay red pero no se pudo actualizar, "No se pudo actualizar el catálogo — se vende con los datos de hace 40 min". Ese es el dato que importa sin red: si el precio que se cobra es el de hoy o el de ayer
- **Tests:** `tests/test_catalogo_local.py` (18), incluidos los de "offline igual que online" que comparan el snapshot carácter por carácter con la salida real de los endpoints normales. Suite: **824 passed**

### Fase C4 de la ronda de 19 bugs: permisos — una sola lista de quién puede qué — 15/10/2026
El **18**. El problema no era "falta una pantalla de permisos": era que la lista de **quién puede qué estaba escrita a mano en tres sitios distintos** —los `require_role(...)` de cada router, los `meta.roles` del router del frontend y el `allowed()` del sidebar— y **ya habían divergido en 14 puntos concretos**:

- el **repositor** ve "Cargar Mercadería" y el backend le devuelve 403 al confirmar
- el **cajero** abre la pantalla de Caja, pero los reportes de caja lo rechazan
- el **sidebar** trataba a un usuario sin datos cargados como **`admin`** y le mostraba todo el menú de administración
- el **encargado** ve el POS en todos lados, pero `POST /api/ventas` es solo admin/cajero

**Lo que quedó:**

**1. Una sola tabla** — `app/auth/permisos.py`, con los 4 roles, las 7 áreas del sistema y los permisos especiales. De ahí sale todo: ya no hay tres listas que se puedan desincronizar.

**2. `GET /api/permisos`** (solo el dueño) devuelve la matriz completa. La pestaña de Usuarios tiene el botón **"Qué puede hacer cada rol"**, que la muestra en modo lectura: área, acción y un ✓ por rol. Las acciones que además se le pueden dar a una persona puntual llevan una llavecita ámbar.

**3. Permisos especiales por persona** — 4 pases sueltos, con checkbox en el modal de "Nuevo/Editar usuario" y con badge en la columna **"Permisos extra"** de la tabla:
- `ver_reportes` → ver la pantalla de Reportes
- `gestionar_clientes` → dar de alta y editar clientes (ver la lista puede cualquiera, porque el POS la necesita para cobrar)
- `ver_caja` → ver el calendario, el día y los movimientos de caja
- `anular_ventas` → anular una venta cobrada

**4. `require_role` acepta permisos** — `require_role("admin", "encargado", permiso="ver_reportes")` deja pasar al rol **o** a quien tenga el pase. El **dueño (admin) siempre entra**, así que no existe forma de que se quede afuera de su propio sistema por un detalle de carga.

**5. Arreglos que salieron del mapeo:**
- el **fallback `'admin'`** del sidebar y del bottom nav pasó a **`'repositor'`** (el rol con menos derechos); antes, mientras el store se hidrataba, se veía todo el menú de administración
- `Usuario.permisos` es una columna nueva (`TEXT NOT NULL DEFAULT '[]'`) con su migración en `_migrate_new_columns`; las filas viejas quedan sin permisos extra, o sea el comportamiento exacto de antes
- un permiso viejo que ya no exista **no cuelga**: se ignora. Y si el dueño manda uno inventado, el backend responde 400 con su nombre
- los permisos se **validan en backend** al crear y al editar

**Ojo con esto:** para que el checkbox signifique algo, 2 endpoints de Reportes y el de anular ventas pasaron de "cualquiera autenticado" a "admin, encargado o el permiso". En la práctica **no cambia para nadie** que hoy lo usaba: esas pantallas ya estaban restringidas en el frontend, así que un cajero o un repositor nunca las vieron.

**Tests:** `tests/test_permisos.py` (29). Suite: **806 passed**

### Fase C2 de la ronda de 19 bugs: modo offline que no corta el trabajo — 15/10/2026
El **19**. La app ya era PWA (service worker cacheando el shell), ya tenía la cola de ventas pendientes y el indicador de "sin conexión" — pero **el arranque la tiraba al piso cada vez que se cortaba el internet**. Los 4 bloqueos:

- **`checkLicense()` sin red** fallaba y la pantalla de login se volvía la de **activación de licencia**, como si el comercio no tuviera licencia
- **`checkAutoLogin()` sin red** fallaba y hacía `clearToken()`: te borraba la sesión. **Cada corte de internet desloguaba a todos**
- **`api.js` no distinguía** "se cortó la red" de "sesión vencida": el `TypeError` de `fetch` salía crudo y sin status, así que no se podía decidir nada en función del motivo
- **`navigator.onLine`** solo sabe si hay tarjeta de red: con el wifi levantado y sin internet no aparecía ningún aviso

**Qué quedó:**
- `api.js` envuelve los errores de red con `status: 0` y exporta `esErrorDeRed()`. Un 401 real sigue echando al usuario igual: eso sí es sesión vencida de verdad
- **Última licencia y última sesión guardadas en `localStorage`** (`apex-licencia-cache`, `apex-sesion-offline`). Si el fallo es de red, se entra con eso y se sigue trabajando con lo cacheado. `logout()` borra la sesión cacheada, porque cerrar sesión es una decisión y no se debe poder volver a entrar a la fuerza
- Sin tarjeta de red no se esperan los 30 s del timeout: se va directo al caché
- **"Modo offline — trabajando con los datos de la última sesión"** en el indicador superior, que ahora también mira `auth.offline` y no solo `navigator.onLine`. Las ventas pendientes se siguen avisando
- Al volver la internet (`window online`), `auth.revalidar()` vuelve a preguntar licencia y token: sale el modo offline y se ve si algo cambió mientras estuvimos caídos
- La pantalla de login avisa que **sin el servidor no se puede confirmar la clave**, en vez de fallar recién al clickear
- **A propósito NO se cacheó `/api/auth/me` ni `/api/licencia/estado` en el service worker**: cachear autenticación hace que la app diga "estás adentro" con datos viejos y sin forma de enterarse de que el servidor ya no lo acepta. La caché vive en `localStorage`, es explícita y solo se usa cuando el fallo es de red
- **Tests:** `tests/test_modo_offline.py` (12). Suite: **777 passed**

### Fase C1 de la ronda de 19 bugs: lo que se le compró a cada proveedor — 15/10/2026
La Fase C traía 4 ítems (15, 16, 18, 19) y se dividió en **C1 = 15**, **C2 = 19 (offline)**, **C4 = 18 (permisos)**. El **16 —beneficio de compra del empleado— quedó pendiente** a pedido del dueño (ver "Pendientes activos").

**15 · Proveedores → ver lo que se le compró**
- Botón 🧺 **"Ver compras"** en cada fila de `ProveedoresView.vue`: abre un modal con **compras realizadas · total comprado · última compra**, la tabla **Fecha · OC · Producto · Cant. · $ Unit. · Subtotal** (la lista aplanada de los ítems de cada orden, de más reciente a más vieja) y el bloque **"Comentarios del proveedor"** con las notas de cada OC, con fecha y autor
- **Sin endpoint nuevo**: todo sale de `GET /api/compras?proveedor_id=`, que ya devolvía items y notas
- Las órdenes **anuladas** no se listan ni suman (queda un aviso con cuántas hay); sus comentarios sí aparecen, marcados como anulados, porque lo que avisó el vendedor sirve aunque después se haya anulado

**3 arreglos que salieron del mapeo**
- **Editar un usuario sin tocar la contraseña fallaba** con 422 y la vista decía "no se pudo guardar" sin motivo: el form manda `password: ""` y el backend exigía 4 caracteres. Ahora clave vacía (o de solo espacios) = "no cambiarla", y la vista solo la manda si se escribió una nueva
- **El toggle activar/desactivar ignoraba el body** que mandaba la vista y simplemente negaba el estado actual: dos clicks rápidos sobre la misma fila terminaban dejando al usuario como estaba. `PATCH /api/usuarios/{id}/toggle` ahora respeta `{activo: ...}` (y si no viene nada, invierte)
- **"Desactivar" en la pestaña de licencias no hacía nada**: llamaba a `PATCH /api/licencia/{id}/toggle`, que **no existía** (estaba documentado en `MAESTRO.md` igual). Se creó el endpoint, y además **no se puede apagar la única licencia vigente de esta máquina**: el login arranca pidiendo licencia válida, así que se quedaría todo el mundo afuera y sin nadie para reactivarla. Una licencia vencida o de otra máquina se puede apagar sin problema
- **Tests:** `tests/test_correcciones_admin.py` (15). Suite: **765 passed**

### Ronda de 19 bugs — Fase A (rápidos) + Fase B (caja/POS) — 15/10/2026
El dueño mandó 19 arreglos y mejoras. Se trabajaron en dos fases y **ambas quedaron cerradas**. Queda abierta la **Fase C (15, 16, 18, 19): hay que sentarse a decidir el diseño antes de tocar código**.

**Fase A — rápidos (6, 7, 10, 11, 12, 13, 14, 17)**

- **6 y 7 · Sidebar:** "Cargar Mercadería" y "Sectores" se mudaron de Gestión a la sección **Vista Móvil**, que es donde viven realmente las pantallas de piso
- **10 · Fecha de los movimientos:** la tabla "Movimientos del Día" mostraba el ISO crudo de la DB en UTC (`2026-10-14T15:32:00Z`). Pasa por `formatFechaHora` (hora Argentina)
- **11 · "Hoy" en el Calendario:** `/dia` comparaba contra la fecha UTC, así que a las 20:00 AR "hoy" seguía siendo ayer y el día se veía vacío. `_OFFSET_LOCAL = +3h` aplicado en **las dos ramas** del endpoint y `formatDate` con `toLocaleDateString('sv')` para que el input reciba `yyyy-mm-dd`
- **12 · "Productos modificados":** el candidato era cualquier `updated_at` movido (también lo que mueve el stock al vender) y la columna de *qué cambió* leía `code`, un campo que el backend no manda, así que salía siempre vacía. Ahora se cruza con la **auditoría** (`producto_actualizado` / `producto_desactivado`): entra si hubo edición real o si no se vendió en el período, se explica con `cambio` y los productos desactivados también cuentan
- **13 · Sectores en Compras:** `fetchSectores()` no se llamaba en `onMounted`, así que los select de sector de cada item arrancaban vacíos
- **14 · Alta rápida de proveedor:** pedía CUIT en un campo de celular. `newProvCelular` reemplaza a `newProvCuit` y guarda `telefono`
- **17 · Desactivar usuarios:** se podía dejar al **admin** (o a uno mismo) sin acceso. `_validar_desactivacion` lo prohíbe, existe `PATCH /{id}/toggle`, la fila mapea `role/active/lastAccess`, el rol se pinta en minúsculas y la acción desaparece sobre el admin protegido

**Fase B — caja y POS (1, 2, 3, 4, 5, 8, 9)**

- **1, 2, 3 · Un solo modal de apertura (`components/caja/AperturaCajaModal.vue`):** el POS tenía su propio modal, desactualizado (sugiere `ultimoCierre.monto`, que **incluye** las cuentas digitales que no están en el cajón, y no tiene "Contar billetes"). Ahora es el mismo componente en Caja y en POS. El aviso aclara que el último cierre es **solo el efectivo del cajón**, y el sugerido usa `saldo_efectivo`. El flujo quedó en lo que el dueño lo pensó: **"Conté en el cajón"** → **"Dejo en caja (fondo)"** → **"Te llevás (retiro)"** calculado solo; "Dejo" arranca igual a lo contado, así que confirmar sin mirar no retira nada. Las cuentas digitales siguen abriendo en 0, con el saldo de ayer al lado como referencia y un clic para copiarlo
- **4 · La doble resta del retiro:** el form mandaba `monto_inicial = contado − retiro` **y además** `monto_retiro`, y el backend creaba el egreso encima → el arqueo nacía esperando el retiro restado dos veces (ningún test lo cubría, porque `monto_retiro > 0` no se probaba). Ahora manda `monto_inicial = max(contado, dejo)` y `monto_retiro = max(0, contado − dejo)`, así que el esperado arranca igual al fondo. Además: NaN en el arqueo cuando el efectivo esperado coincidía con "Dejo", y el `:disabled` de **"Registrar pago" estaba negado** — el botón salía apagado cuando el form estaba completo y encendido cuando no, donde la función lo ignora. Nunca llegó a registrarse
- **5 · Egresos que no afectan a las cajas:** nueva columna `movimientos_caja.afecta_caja` (migración en `_migrate_new_columns`, `DEFAULT 1` = todo lo viejo queda como estaba). En **Nuevo Movimiento → Egreso** aparece "¿Sale de una caja del sistema?". Si la respuesta es "No" (pago particular, paga patronal, giro desde cuenta propia), el movimiento queda en el historial con badge **externo** pero **no baja el esperado de ningún medio**: si lo bajara, el cajero cerraría con una diferencia de plata que nunca estuvo en el cajón. El filtro está en los 4 cálculos de saldos (`_saldos_de_sesion`, `obtener_saldo_por_medio`, `obtener_resumen_por_medio_pago`, `obtener_detalle_medio_sesion`), en los reportes de `/reportes` y `/dia`, y en `egresos_totales` del Calendario
- **8 · Medios de pago en mobile:** el POS mostraba solo siglas ("EFP", "DÉB"). Grid `grid-cols-3 sm:grid-cols-7` con las etiquetas siempre visibles y los números ocultos en pantalla chica
- **9 · Configuración del POS con una sola verdad:** `GET/PUT /api/config/pos` pasó a claves camelCase, se agregó `calculadoraAlcance` / `calculadoraHistorial` y es accesible para el cajero (antes exigía admin, así que el POS no podía leerla). El POS la trae en `onMounted` y la manda a `posPrefs.setEnabledPaymentMethods`; un `watch` sobre `mediosPago` baja del carrito un medio que quedó apagado. El localStorage quedó como **caché**, no como fuente
- **Tests:** 12 nuevos (`tests/test_caja_egresos_externos.py` + las guardas de contrato de ArqueoMedios y del modal de apertura). Suite: **750 passed**

### Historial de Caja: sesiones mal agrupadas y filtro de fechas corrido — 15/10/2026
El dueño reportó el resumen del Historial de Caja con datos imposibles: una sesión con Apertura $0 y Cierre $156.000 (que no le correspondía), otras "Abierta" con Ingresos $0 pese a ventas reales. Causa raíz y fix:

- **`GET /api/caja/reportes` iteraba los movimientos en orden DESC** pero la agrupación (apertura → ingresos/egresos → cierre) asume orden cronológico. Contra los datos reales: el cierre de la sesión de las 09:40 se asignaba a la apertura de las 22:19, los ingresos/egresos de la sesión quedaban huérfanos (`sesion_actual` en `None`) y las sesiones sin cierre aparecían "Abierta" eternamente. Ahora itera en ASC (`created_at, id`) y revierte la lista para mostrar la más reciente arriba
- **Estado "sin_cierre"**: una sesión reemplazada por una apertura posterior sin cierre ya no muestra "Abierta" (que en la práctica nunca se puede cerrar) sino **"Sin cierre"** en rojo — con el auto-cierre desactivado en el server, es la única forma de ver esas jornadas olvidadas
- **Totales para toda sesión**: antes solo se calculaban al momento del cierre; las sesiones abiertas o sin cierre mostraban Ingresos y Egresos en $0
- **Fechas en hora local (AR)**: `/reportes`, `/dia` y `/calendario` convierten los límites de fecha local argentina a UTC con **+3h** (00:00 AR = 03:00 UTC). Los dos últimos **restaban** 3h y su ventana quedaba corrida 6 horas: cortaba las tardes/noches (donde caen los cierres de las 22:00) y el último día del mes en el calendario perdía la noche. En el frontend: `calcularFechasFiltro` manda fechas locales en vez de `toISOString()` (a las 23:59 AR ya era el día siguiente en UTC), y `verDetalleSesion`/el título del modal usan `fechaLocalAR()` en vez de la parte de fecha del ISO en UTC (una sesión abierta 22:19 AR mostraba el día siguiente)
- **Verificado contra la DB real**: la sesión 13/10 09:40 ahora muestra Cerrada con cierre $156.000 = $33.900 + $135.100 − $13.000 ✓; 12/10 y 13/10 22:19 como "Sin cierre"; 14/10 cerrada con $123.550 ✓. De paso quedaron a la vista discrepancias reales que el bug ocultaba (p. ej. 10/10: cierre $50.200 vs. saldo $83.950 — eso es un tema de la operatoria, no del sistema)
- **10 tests nuevos** (`tests/test_caja_reportes_historial.py`, 738 en total): regresión del cierre mal asignado, sesiones sin cierre, totales sin cierre, orden, rango de fechas en hora AR y cierre automático en el historial

### Fix: la app se colgaba tras volver de un rato / deploy nuevo — 13/10/2026
Dos causas raíz del "vuelvo a la app y queda todo colgado hasta hard refresh":

- **Service worker con versión congelada**: `CACHE_VERSION` estaba hardcodeado (`apex-erp-v5`) y nunca se bumpceaba; el `index.html` cacheado seguía referenciando chunks hasheados borrados del server tras cada deploy → el import lazy del router fallaba en silencio y la navegación se trababa. Ahora: **network-first para el shell** (navegaciones + `index.html`), cache-first solo para assets hasheados (inmutables), y `postbuild.cjs` stampa `dist/sw.js` con el commit (`apex-erp-<sha>`) para que cada deploy instale el SW nuevo y limpie los caches viejos
- **Token JWT (20 h) sin manejo global de 401**: `authenticated` quedaba `true` en memoria y todas las llamadas fallaban en silencio. Ahora `api.js` intercepta 401 (excepto `/api/auth/*`) → evento `apex:session-expired` → logout + redirect a `/login` + toast; más revalidación silenciosa del token al volver a la pestaña (`visibilitychange`, throttle 5 min)
- **Timeout de 30 s en todo fetch** (`AbortSignal.timeout`): un fetch colgado tras despertar de sleep ya no deja la vista en loading eterno
- **`router.onError`**: ante un chunk 404 post-deploy recarga una sola vez (flag en `sessionStorage`, sin loops)
- **`controllerchange` del SW** → reload automático cuando se instala una versión nueva (solo si ya había un SW controlando)
- De paso: bug en `PreciosOnlineView` — el PDF de análisis de precios pasaba `{ responseType: 'blob' }` como `params` (el 2do argumento de `api.get`), el botón nunca funcionó. Commit `633589d+1`

### Sectores mobile: ubicar productos escaneando con la cámara — 13/10/2026
Asignar sectores estando en el local seguía siendo de PC (Etiquetas). Ahora se recorre el estante con el celular apuntando a los códigos.

- **`/sectores`** (nueva vista mobile, admin/encargado/repositor): elegir el sector donde estás parado con botones grandes que muestran cuántos productos tiene cada uno, y se abre la cámara de una (iOS exige toque para dar acceso)
- **Escaneo continuo** con el composable `useBarcodeScanner` existente (BarcodeDetector en Android/Chrome, ZXing en iOS/Safari), cámara a pantalla completa con guía, cooldown 1,2 s
- Cada código leído se **asigna al toque** vía el bulk `POST /api/productos/asignar-sector` con un solo id; el lookup es local sobre el store de productos, así que no hay round-trip por escaneo
- **Lista de lo escaneado en la vuelta** con la marca "venía de X" para los que cambiaron de sector; **Deshacer último** (revierte al sector anterior, o a "sin sector") y **Limpiar**
- Feedback para el que está con las manos ocupadas: vibración al acertar, flash verde con el nombre del producto, flash rojo + toast si el código no existe (queda en una lista "no encontrados" de la vuelta)
- **Sector ya asignado** → aviso suave "ya estaba acá", no duplica la lista
- Entrada manual de código por si la cámara no lee algo
- Contadores por sector ajustados en vivo con lo asignado en la sesión
- Entradas de descubrimiento: link **"Sectores (móvil)"** en el sidebar (igual que Cargar Mercadería) y **"Sectores"** en el menú hamburguesa de las 3 vistas mobile
- Sin cambios de backend: reutiliza `GET /api/sectores`, el store de productos y `POST /api/productos/asignar-sector`. Commit `fdd3b03`

### Etiquetas: asignar sector rápido — 13/10/2026
Asignar sectores desde Etiquetas era inviable: había que tildar producto por producto de un listado de hasta 500, con la selección escondida en un card del panel izquierdo.

- **Buscador instantáneo** sobre lo ya cargado (nombre, código, marca o categoría, sin tildes, mismo criterio que Productos) y chip **"Sin sector (N)"** que muestra de una cuántos quedan sin ubicar. El flujo completo quedó en 4 clics: filtrar → "Seleccionar todo lo filtrado" → elegir sector → Asignar
- **Seleccionar todo lo filtrado**: el tilde del header y el botón trabajan sobre lo que se ve, no sobre el listado entero; si el filtro cambia, lo que quedó afuera se deselecciona solo, así "Asignar a N" nunca agarra productos invisibles
- **Sector editable en la fila**: un select compacto por producto que guarda al toque, para arreglos sueltos sin selections ni modales
- **La asignación masiva actualiza en pantalla sin recargar**: si el filtro "sin sector" está activo, los recién asignados se van solos de la lista y ya se agarra el próximo grupo
- **Generar PDF y marcar impreso usan lo que se ve** (selección, o filtrado si no hay selección): nunca imprimen productos escondidos por el filtro
- **`BaseTable`:** slot por encabezado de columna (`header-<key>`), retrocompatible con todas las tablas existentes
- Sin cambios de backend: se reutiliza `POST /api/productos/asignar-sector`. Commit `8c4f895`

### Aviso proactivo por Telegram — 13/10/2026
Además de la campana, el ERP avisa sin que nadie abra el sistema.

- **`avisos_service.py`:** una vez por día, a la hora que se elige en Ajustes → Avisos, manda al canal el mismo listado de la campana (mismas palabras, `mensaje_bajo` compartido). El chequeo corre cada 10 minutos con APScheduler —mismo patrón que los backups— y **lee la config en cada vuelta**: la hora y el token se cambian sin reiniciar, y si el servicio estaba caído a la hora pierde, el aviso sale igual más tarde
- **Cuándo no manda:** si el switch está apagado, si falta el token o el chat ID, si todavía no llegó la hora, o si no hay ningún producto bajo mínimo (y en ese caso no anota el envío, así si algo se cae a cero a la tarde avisa ese mismo día)
- **`POST /api/avisos/probar`** (solo admin) manda un mensaje de prueba ahora, para confirmar que el bot y el canal están bien antes de encender el switch. Todo queda en auditoría (`aviso_stock_telegram`, `aviso_stock_telegram_prueba`)
- **Ajustes → Avisos:** switch, hora (Argentina), token del bot (@BotFather) y chat ID del canal (@userinfobot)
- 13 tests (`tests/test_avisos.py`). Suite: **728 passed**. Commit `e0b062d`
- **Para activarlo:** crear el bot con `@BotFather`, sumarlo al canal del negocio, y pegar token + chat ID en Ajustes. Hasta entonces no manda nada

### Las horas de la DB se ven en hora Argentina — 13/10/2026
La base guarda UTC sin zona, y JavaScript tomaba esos strings como hora local de la máquina de quien mira: un evento de las 09:00 UTC se veía 06:00 en Argentina, y el "hace X min" de Auditoría mentía por 3 horas.

- **`useUtils`:** `parseFechaUTC` pone la `'Z'` a mano a los strings naive y respeta los que ya traen zona; `formatDateShort` / `formatDateTime` / `formatTimeShort` formatean en `America/Argentina/Buenos_Aires`; las fechas **sin hora** (`YYYY-MM-DD`, vencimientos de lotes y CAE) se quedan en UTC para que no se corra un día; `timeAgo` y `esHoy` compartidos
- **Auditoría:** el timestamp de la tabla, el "hace X min" y los minutos del carrito abandonado
- **Caja:** los formateadores de fecha/hora de las sesiones y movimientos, y el "es de hoy"
- **Compras, POS, Calendario, Facturación, Backups, Etiquetas de precios, FacturaDetalleModal y Productos:** mismos helpers en lugar de `new Date()` a secas
- **No se tocaron** los Date armados en el navegador (calendarios, rangos del día del Cierre, tickets del POS): ahí el valor ya es local y no tenía bug. Commit `b63c84f`

### Campana de avisos (stock bajo y novedades) — 13/10/2026
El sistema empieza a avisar en lugar de esperar a que alguien abra el Dashboard.

- **Salen del criterio único:** los avisos usan `filtro_reposicion` (bajo ∪ agotado, el mismo helper del KPI del Dashboard y del chip de Productos), así la campana y la pantalla no pueden contradecirse
- **`stock_service.detalle_reposicion`** arma el mensaje de cada producto: "Stock 2 / mínimo 8 — Proveedor: Carrefour — compra $1,500.00 — venta $2,500.00". El proveedor sale de la última compra no anulada (`CompraItem`→`Compra`→`Proveedor`) y si no hay compras, del proveedor principal en `producto_proveedor`; el precio de venta es el del producto
- **Un aviso por día, no uno por clic:** `Notificacion` lleva una `clave` (tipo + fecha) y `generar` no duplica si el estado sigue igual; a los 30 días se borran solos. La lectura se guarda en `NotificacionLeida`, con `usuario_id` NULL = "leído para todos"
- **Dos switches en Ajustes → Avisos:** `avisos_lectura` (usuario | global) decide si cada uno tiene la campana suya o si lo que lee uno le sirve a todos; `avisos_granularidad` (tipo | producto) decide si el bajo stock llega como un aviso con el listado adentro o como un aviso por producto para ir tildando
- **Tipos que salen:** stock bajo, sin stock, caja abierta, lotes vencidos, lotes por vencer (7 días) y licencia por vencer
- **Frontend:** campana en el header con badge de no leídas, panel con "Marcar todas como leídas", y el click lleva a la vista que corresponde (los de stock abren Productos con `?stock=bajo`, filtro que ya se lee solo)
- 11 tests (`tests/test_notificaciones.py`). Suite: **715 passed**. Commit `87b5de0`

### Un criterio único de "stock bajo" — 13/10/2026
Había tres reglas distintas para lo mismo: el chip de Productos marcaba ~319 productos con `stock_minimo || 5` mientras el Dashboard marcaba 18 con `stock_minimo > 0`.

- **Regla única** (`stock_service.filtro_bajo`): activo + controla stock + mínimo definido (`stock_minimo > 0`) + stock alcanzado o pasado. Con mínimo en 0 no hay aviso: significa "no definí mínimo", no "está al límite". Acompañan `filtro_agotado` (stock ≤ 0) y `filtro_reposicion` (bajo ∪ agotado, que es el alcance de `/productos/stock-bajo`)
- **Backend:** el KPI "Stock Crítico", el detalle de stock crítico, `sin_stock` y `GET /api/dashboard/alertas` pasaron al helper; `/api/productos/stock-bajo` dejó de recalcular lotes producto por producto (549 queries por request) y ahora usa el mismo criterio que el resto
- **Frontend:** `services/stock.js` con `esStockBajo`/`esAgotado` reemplaza el `stock_minimo || 5` en el chip, el filtro, el badge y el KPI del detalle de producto. Los agotados sin mínimo ahora se marcan con badge "Sin stock" en vez de quedar invisibles
- **Borrado:** `LOW_STOCK_THRESHOLD` de `app/config.py`, que se leía y no se usaba en ningún filtro
- 11 tests (`tests/test_stock_bajo.py`) que además verifican que KPI, alertas y endpoint digan lo mismo. Suite: **704 passed**

### IA habilitada en producción (smoke end-to-end) — 12/10/2026
La capa de IA pasó de "código listo" a **andando contra el proveedor real** en el server.

- **Carga de la key:** `EnvironmentFile=-/etc/erp-comercio/ia.env` agregado al unit (`98584ea`/`34fdf30`), archivo `600` de `erp`. El cliente además guardó la key como **BYOK** desde Ajustes (`auditoria: ia_api_key_guardada {"origen":"ajustes"}`), así que manda la de la DB por precedencia `DB > env`. Los dos orígenes apuntan a la misma key de Groq
- **`scripts/smoke_ia.py`**: imprime el snapshot de config, hace el ping y pide un lote con `sugerir_con_ia` (mismo endpoint que el panel). Dos flags que nacieron de problemas reales:
  - `--env-file /etc/erp-comercio/ia.env` — correrlo a mano (ssh/sudo) **no hereda** el entorno que systemd arma para el servicio, así que decía "IA deshabilitada" mientras la app sí la tenía. Se lee **antes** de importar `app.config`, que congela `IA_DEFAULT_API_KEY` en el import
  - `--aplicar` (dry-run por defecto, criterio de `normalizar_productos_titlecase.py`): escribe solo las propuestas cuya categoría destino difiere de la actual — el mismo filtro del panel — y registra auditoría `recategorizacion_producto` con `origen: scripts/smoke_ia.py --aplicar`
- **Modelo:** `llama-3.3-70b-versatile` devuelve **404 model_not_found** en el Free tier (el catálogo del dashboard lo muestra, pero `/v1/models` no lo incluye para esa key). Default en `registro.py` → `openai/gpt-oss-120b`, test y placeholder de Ajustes actualizados; `ia_model` en la DB también (`98584ea`)
- **Resultado:** ping `Conectado con openai/gpt-oss-120b`, lote de 10/556 candidatos → **2 aplicados** (391 "2 por Mil" → Otros, 308 "7 Seven Violet Cherry" → Bebidas), 8 ya estaban en la categoría propuesta, 0 errores, 0 categorías creadas; uso 4/1000. Auditoría `2352`
- Commits: `d64d3ef` (script), `34fdf30` (`--env-file`), `98584ea` (modelo + `--aplicar`), `1d40e41` (auditoría). Suite: **666 passed**
- **Al correr scripts en el server:** siempre `sudo -u erp` + `DATABASE_URL=sqlite:////data/erp/erp_comercio.db` (sin env, el default `sqlite:///erp_comercio.db` es otra DB) y `--env-file` para la key

### Panel de recategorización: selección global, escaneo incremental y colores — 12/10/2026
Los tres arreglos que seguían al criterio de la IA (sección de arriba), en orden.

**2 · "Seleccionar todo" alcanza todas las páginas** (`9ae8896`)
- El problema real: la selección se caía al paginar (`cargar()` filtraba `marcados` contra la página visible) y el botón "Todo" sólo marcaba las filas visibles.
- `GET /api/productos/sugerencias/ids` devuelve todos los ids del filtro; el servicio extrajo `_query_candidatos()` para que la lista paginada y los ids midan exactamente lo mismo.
- `datosPorId` acumula las filas cargadas **y** las que devuelve la IA, así la lista de confirmación puede listar productos que la persona nunca abrió. Para eso `SugerenciaIA` ahora manda `nombre`, `categoria_actual_id` y `categoria_actual`: antes Pydantic los descartaba (el `for item in lote` del router los escribía para nada).
- `confirmarAplicar` manda los cambios de a lotes de **500**, que es el máximo que acepta el backend, y suma todo en un solo toast.
- La selección ahora se limpia al cambiar de filtro (modo o búsqueda), no al paginar.

**3 · Escaneo incremental (`ia_analizado`)** (`faea18e`)
- `sugerir_con_ia` llama a `marcar_analizados()` después de interpretar la respuesta: lo que la IA miró no vuelve a aparecer. Si la respuesta es ilegible o el proveedor falla, no se marca nada.
- Modo **"Nuevos para la IA"** en el panel: filtra `ia_analizado IS NOT true` — `IS NOT` y no `== False` porque las filas previas a la migración quedaron en NULL.
- `scripts/marcar_analizados.py` (dry-run por defecto, `--aplicar`): corrido en prod → **569 marcados**, y el rerun confirma que es idempotente.

**4 · Color por categoría**
- `categorias.color` (`#RRGGBB` o NULL) + migración en `_migrate_new_columns`. Aprovechó para agregar la migración de `productos.ia_analizado`, que **no estaba** (en prod existía sólo por un ALTER manual hecho a mano).
- Los defaults viven en `frontend/src/services/categorias.js`: si la base no tiene color, la pantalla usa el del rubro → **todas las categorías ya se ven con color sin escribir nada**, y las nuevas también.
- Puntito de color en la columna Categoría de **Productos** y junto a la categoría actual en **Recategorizar**. Editor `<input type="color">` por categoría en **Ajustes → Categorías y colores**, que escribe `color` y tapa el default.
- 10 tests (`tests/test_categorias_color.py`). Suite: **693 passed**

**Precisión medida a ciegas — `scripts/precision_ia.py`** (`ad1d4ff`/`32c30d5`)
Clasifica una muestra con seed fijo y `prompt_ia(..., incluir_actual=False)` (el modelo no ve la respuesta), y compara contra la categoría actual.

| muestra | propuestas | aciertos | ≥ 0.8 (lo que preselecciona la UI) | no propuso |
|---|---|---|---|---|
| seed 42 | 38 | 32 = 84,2% | 32/37 = **86,5%** | 2 |
| seed 7 | 34 | 29 = 85,3% | 29/34 = **85,3%** | 6 |
| **total** | **72** | **61 = 84,7%** | **61/71 = 85,9%** | **8** |

- **Las "discrepancias" casi siempre eran la IA teniendo razón**: de las 11, casi todas proponían sacar algo que estaba mal categorizado — desodorante en Almacén → Perfumería, papel higiénico → Limpieza, bebida energizante → Bebidas, té y café → Cafetería, tapa de lasaña y manteca en Frescos → Almacén, pan → Frescos. O sea: 86% es un **piso**, no un techo.
- La cobertura subió al 92%/85% con el prompt nuevo (regla de "no adivinar"): el modelo se anima más porque ahora tiene cómo decir "no sé" sin mandar cualquier cosa.


### Criterio de la IA: más contexto y "no adivinar" — 12/10/2026
El panel mostraba la propuesta de la IA **con el mismo peso para todo**, y con un prompt que le daba poco de qué agarrarse. Se cambió el criterio de punta a punta.

- **Prompt con todas las pistas:** `prompt_ia()` manda `id | nombre | marca | código de barras | categoría actual | descripción[:120]` (antes id/nombre/marca/descripción). El catálogo dejó de ser `id | nombre` solo: cada categoría del nuevo diccionario **`RUBROS`** (golosinas, almacén, bebidas, frescos, limpieza, papelería, cafetería…) lleva `| qué entra: ...`, para que el modelo sepa qué significa el nombre
- **No adivinar:** `SISTEMA_IA` ahora pide **`confianza` entre 0 y 1** por sugerencia y agrega la regla central: si ninguna categoría encaja claramente, devolver `categoria_id` **null** — mejor no proponer que meter mal un producto. Además prohíbe inventar ids fuera del catálogo y desalienta las categorías de relleno (General/Otros/Varios). Cuatro ejemplos few-shot, incluido un caso ambiguo ("2 por Mil") con confianza 0.2
- **Confianza en el flujo:** `interpretar_ia()` la lee con default **0.5** (si el modelo no la manda o manda basura) y la recorta a `[0,1]`; nuevo campo `confianza` en `SugerenciaIA`
- **UI:** `UMBRAL_CONFIANZA = 0.8` en `RecategorizarView.vue`. La propuesta se muestra igual, pero **solo se preselecciona si llega ≥ 0.8** (antes se marcaba todo sin mirar). El % aparece al lado del badge en la columna Sugerencia (verde ≥ 0.8 / ámbar debajo) y el toast resume cuántas se preseleccionaron y cuántas quedaron sin marcar
- **`incluir_actual=False`:** flag en `prompt_ia()` para esconder la categoría actual, que es lo que necesita medir la precisión a ciegas (paso siguiente)
- **Tests:** 8 nuevos (`TestConfianzaIA`, `TestPromptIA`, +1 endpoint que verifica que la confianza llega al JSON de respuesta). Suite: **674 passed**

### Title Case en el modelo (nivel 1) — 12/10/2026
El protocolo de Title Case del catálogo pasó a vivir **en los modelos**, así que lo cumplen también los caminos que no pasan por `producto_service` (seeds, imports de catálogo, scripts, endpoints nuevos).

- `@validates` en `Producto(nombre, marca, descripcion)`, `Categoria(nombre)` y `Sector(nombre)` aplicando `title_case_es`; no-op si el valor no es string. El import va **adentro** del validador: `texto_service` cuelga de `app.services`, cuyo `__init__` importa `producto_service`, que importa los modelos — importarlo arriba rompe en el orden `import app.models` primero (que es el de los tests)
- Ya estaba cubierto a nivel servicio: `normalizar_producto_campos()` se llamaba en `crear_producto`, `actualizar_producto` y `guardar_desde_lookup` (alta manual, alta desde Compras, edición y auto-lookup). Lo que faltaban eran los caminos que se salteaban el servicio
- Bonus: `categorias.nombre` es `unique`, así que dos altas del mismo concepto con distinto casing ahora **chocan** en vez de crear una categoría duplicada silenciosa. Y los nombres guardados pasan a ser los mismos que devuelve `_map_categoria()`, que es lo que compara el `find(c => c.nombre === resp.categoria)` de Products/Compras/QuickCreate
- **Nivel 2 (también hecho):** el chequeo de duplicados comparaba contra el **input crudo**, así que con una variante de casing ("golosinas" con "Golosinas" existiendo) el chequeo no choca y el `INSERT` sí → 500. Normalizado con `title_case_es` antes del chequeo en `categorias.crear` (:42) y en `producto_service._obtener_o_crear_categoria` (:237), y agregado el chequeo que **faltaba en `categorias.actualizar`** (renombrar a una variante de otra categoría tiraba 500; ahora 400, igual que sectores). `categorizacion_service._obtener_o_crear_categoria` ya comparaba con `normalizar()` (sin tildes ni mayúsculas) y no tenía el problema
- **Tests:** 15 nuevos (`tests/test_titlecase_modelos.py`); ajustados 4 que asercionaban el casing crudo del input (2 en `test_recategorizar`, 1 en `test_sectores`). Suite: **666 passed**

### IA con gating por plan — A1+A2+A3+B+C hechos — 12/10/2026
Nuevo eje de trabajo: **IA/LLM con plan de licencia**, **Sectores** para impresión de etiquetas y **panel de recategorización**. Orden decidido: IA → Sectores → Panel.

**A1 — Capa de IA (`app/services/ia/`)**
- `proveedor.py`: ABC `ProveedorIA.completar(sistema, usuario, como_json, ...) → IARespuesta(texto, tokens_in, tokens_out, modelo, reintentos)`; errores tipados `IADeshabilitada`, `LimiteAgotado`, `ErrorProveedor`
- `openai_compat.py`: `ProveedorOpenAICompat` sobre `{base_url}/chat/completions`; retries con backoff acotado + `Retry-After` (statuses {408,409,425,429,500,502,503,504}, `dormir()` único punto mockeable); `extraer_json()` con escaneo balanceado (respeta strings/escapes/anidamiento)
- `limites.py`: contador mensual en `configuraciones` (`ia_uso_YYYY_MM`); `verificar` chequea ANTES de llamar
- `registro.py`: claves `ia_habilitada/ia_provider/ia_api_key/ia_base_url/ia_model/ia_limite_mes`; catálogo `PROVEEDORES` (groq/openai/deepseek/custom); `obtener`, `configuracion` (enmascarado, write-only), `completar` (punto único: gating+límites+registro), `probar`
- Config solo por env: `IA_DEFAULT_API_KEY/BASE_URL/MODELO`, `IA_TIMEOUT`, `IA_MAX_REINTENTOS`. **La key de mi cuenta nunca va a la DB**; el BYOK del cliente sí (precedencia DB > env)
- 57 tests (`tests/test_ia_proveedor.py`): `extraer_json`, reintentos, parseo de usage, enmascarado, precedencia, límites

**A2 — Gating por plan**
- `Licencia.plan` (`trial|basico|pro|enterprise`) + `Licencia.limite_ia_mes` (override por cliente); migración en `main.py` (las existentes quedan `pro` para no romper la instalación actual; inserts nuevos nacen `trial`)
- `app/services/planes_service.py`: catálogo `PLANES` con `features` (`ia` solo en pro/enterprise; `sectores` en todos); `plan_de`, `features_de`, `tiene_feature`, `limite_ia_de` (licencia > config > default)
- `app/auth/dependencies.py`: `requiere_feature(feature)` → **402 Payment Required** si el plan no lo incluye (el frontend distingue "no incluido en tu plan" de un error genérico)
- `GET /api/licencia/estado` ahora expone `plan`, `planes`, `features`, `ia_disponible`, `ia_configurada`, `ia_uso {llamadas, limite}` — la misma respuesta consume `stores/auth.js`
- `crear_licencia(..., plan=...)` y `POST /generar` aceptan plan; historial incluye plan
- 40 tests (`tests/test_planes_licencia.py`)

**A3 — UI de IA**
- `app/routers/ia.py`: `GET/PUT /api/ia/config` (admin/encargado y admin), `POST /api/ia/probar` con `requiere_feature("ia")` → **402 si el plan no incluye IA**. El snapshot trae `plan`, `plan_incluye_ia`, `disponible`, `limite_configurado`, `limite_mes` (efectivo), `uso_mes` — nunca la key cruda
- `registro.guardar(db, cambios)` recibe **solo los campos enviados** (`model_fields_set`), así un campo ausente jamás se pisa con `None`; `api_key: ausente = no tocar, "" = borrar`
- `AjustesView.vue` sección "Inteligencia Artificial": badge de estado en el header (Activa / Sin API key / Deshabilitada / Plan sin IA), banner violeta cuando el plan no incluye IA, medidor de uso del mes con barra (ámbar >80%), toggle, proveedor (al cambiarlo resetea URL/modelo a los del proveedor), API key write-only con máscara+origen y botón de borrar, URL base, modelo, límite mensual, y "Guardar y probar conexión" (guarda antes de probar)
- `LicenciasView.vue`: columna **Plan** con badge, y select de plan en el modal de generación (catálogo desde `GET /api/licencia/estado`). También se arregló `loadLicenses`, que metía el JSON crudo y dejaba la tabla con fechas/estado vacíos
- 17 tests (`tests/test_router_ia.py`). Total suite: **571 passed**

### C — Panel de recategorización con IA — 12/10/2026
Nada se mueve solo. `categorizacion_service.aplicar()` es **el único punto de escritura** y recibe lo que eligió una persona; la IA y las keywords solo proponen.

- `app/services/categorizacion_service.py`
  - `sugerir_local()`: diccionario `SINONIMOS` del rubro argentino (almacén/kiosco) + detección de que el **nombre de una categoría** esté escrito en el producto. Confianza 0.92 si aparece la categoría, 0.75 si la pista está en el nombre, 0.60 si solo en la descripción. Nunca sugiere `General` ni lo que el producto ya tiene
  - `_resolver()`: casa el nombre canónico contra el catálogo real del cliente (igualdad, y contención solo si el canónico tiene ≥4 letras, para que "Pan" no capture "Panadería")
  - `candidatos(modo, q, page, page_size)`: `pendientes` (sin categoría **o** en General), `sin_categoria`, `general`, `todos`; excluye inactivos y ya calcula `destino_id`
  - `prompt_ia()` / `interpretar_ia()`: prompt en español con el catálogo real y JSON estricto; la respuesta se filtra (ids pedidos, `categoria_id` inventado → null, `nueva_categoria` cortada a 60 y descartada si es neutra, basura de tipos ignorada)
  - `TAMANO_LOTE_IA = 20`; `aplicar()` crea/reutiliza categorías (dedup por nombre sin tildes ni mayúsculas), reactiva una inactiva y devuelve `{aplicados, categorias_creadas, errores}`
- `app/routers/recategorizar.py`
  - `GET /api/productos/sugerencias/candidatos` (admin/encargado) → `RespuestaData[CandidatosPage]` con `items/total/page/page_size` **adentro** del payload (si no, `api.js` desenvuelve el `data` y se pierde el total)
  - `POST /api/productos/sugerencias/ia` con `requiere_feature("ia")` → **402** sin IA configurada, **409** límite agotado, **502** proveedor/respuesta ilegible; recorta el lote a 20
  - `POST /api/productos/aplicar-sugerencias` → escribe y registra auditoría `recategorizacion_producto`; máximo 500 por llamada
  - Registrado en `main.py` **antes** que `productos.router`, para que `/sugerencias/*` nunca caiga en un `/{producto_id}` genérico
- `frontend/src/views/RecategorizarView.vue` + ruta `/recategorizar` + entrada en el sidebar (admin/encargado)
  - filtros por modo y búsqueda, contador sin categoría / categorizadas, paginación
  - **"Analizar con IA"** en lotes de 20 con barra de progreso; los resultados se pre-seleccionan para revisión
  - cada fila tiene su select de destino (incluye `Nueva: X` cuando el modelo propuso una categoría inexistente) — elegir algo distinto de lo actual es la confirmación explícita
  - botón "Aplicar N" → **modal de confirmación** con el detalle antes de escribir; los seleccionados sin cambio se descartan y se informan
- 49 tests (`tests/test_recategorizar.py`). Total suite: **651 passed**

**Script one-time ejecutado (12/10/2026):** `scripts/normalizar_productos_titlecase.py --aplicar` contra `/data/erp/erp_comercio.db` → 486 de 569 productos (599 campos: 466 `nombre`, 132 `marca`, 1 `descripcion`), 0 de 9 categorías. Verificado idempotente (segunda corrida: 0 cambios) y diff columna por columna sobre una copia: solo toca `nombre`/`marca`/`descripcion`; códigos de barras, precios e stock intactos (el único efecto colateral es `updated_at`, por el `onupdate` de SQLAlchemy). Backup: `/data/erp/erp_comercio.db.bak-20261012-titlecase`.

El script quedó endurecido en `a39615f`: **dry-run por defecto** y exige `--aplicar`, imprime la DB real que va a usar y se niega a escribir si la URL sigue siendo el default `sqlite:///erp_comercio.db` (relativa al cwd, no es la de producción). `--db` se resuelve antes de importar `app.database`, porque ese módulo arma el engine en el import.

### B — Sectores (ubicación física) para etiquetas y cargas — 12/10/2026
Los sectores son **categorías físicas de ubicación** ("Golosinas", "Bebidas frías", "Estantería 3") y no entran en el módulo de Categorías. El feature `sectores` está en **todos los planes**.

- `app/models/sector.py`: `nombre` (index, **sin unique en DB** — se valida en el router solo contra activos, así un sector borrado no bloquea recrear el nombre), `orden`, `activo`, `created_at`; relationship `productos`
- `app/models/producto.py`: `producto.sector_id` (FK a `sectores`, nullable, index) + `producto.sector`
- `app/routers/sectores.py`: `GET` (activos, un solo query de conteos), `POST` (**upsert**: activo existente → lo devuelve; borrado → lo reactiva), `PUT /{id}`, `DELETE /{id}` → **soft-delete + `sector_id = NULL` en sus productos** (sin estados colgantes; reactivar no restaura productos, devuelve `productos_afectados`)
- `POST /api/productos/asignar-sector`: asignación **bulk** `{productos_ids, sector_id}` (valida sector activo, solo productos activos) — usado por la herramienta de la vista de Etiquetas
- `app/schemas/producto.py` + `producto_service`: `sector_id` en create/update. **`actualizar_producto` ignora `None`** en su loop `updatable`, así que `sector_id` se maneja **fuera** del loop para poder limpiarlo
- `compras.py`: al cargar mercadería, `items[].sector_id` **reubica productos existentes** y se aplica a los nuevos (`null` = no tocar)
- `etiquetas`: filtro `sector_id`, orden `sector` (Sector.orden → Sector.nombre → Producto.nombre con `nullslast()`) y `sector_id`/`sector_nombre` en `EtiquetaProductoOut`
- **UI**
  - `ProductsView`: select **Sector** con botón "+" (quick-create inline) en la fila Categoría | Proveedor | **Sector** (`sm:grid-cols-3`); `form.sector_id` en defaults, en la carga del producto (no debe filtrarse entre productos) y normalizado en `saveProduct`
  - `ComprasView`: fila 2 de cada item con select **Sector** + "+" (quick-create con foco automático); por defecto trae el sector actual del producto y al guardar reubica
  - `EtiquetasPreciosView`: filtro **Sector**, orden **Sector (ubicación)**, columna Sector en la tabla y herramienta **"Asignar sector a la selección"** (bulk)
- 31 tests (`tests/test_sectores.py`). Total suite: **602 passed**

### Rediseño de Etiquetas de Precios — 09/10/2026
- **Layout de dos paneles** (desktop): controles a la izquierda (340px), tabla de preview a la derecha; en mobile se apilan
- **Presets de fecha** (Hoy / 7 días / 30 días / 90 días) como pills clickeables; al cambiar las fechas a mano se marca "Personalizado"
- **Preview visual de la etiqueta**: réplica CSS de cómo se ve la etiqueta real (marca, línea, descripción, código de barras simulado, precio grande, fecha, código) — cambia con el tamaño seleccionado (70×35 o 60×40) y muestra el primer producto seleccionado
- **Badges de motivo** en la tabla: cada producto muestra si es "Nuevo", "Precio" (cambió), o "Nuevo + Precio" — el backend ahora devuelve campo `motivo` en `EtiquetaProductoOut`
- **Historial colapsable**: se movió de card principal a un botón en el header que abre un modal con las últimas 5 impresiones
- **Action bar prominente**: botón "Generar PDF" a todo el ancho con el conteo de selección integrado (`Generar N etiqueta(s)`), Marcar impreso + Seleccionar todo como grid de 2
- **Selectores de formato como cards** con aspect ratio visual, no un dropdown plano
- **Tabla mejorada**: nombre + categoría/código debajo, badge de motivo, descripción inline, stock con color semántico

### Historial de compras vinculado en detalle de producto + modal detalle de compra — 09/10/2026
- **`info-detallada` enriquecido:** el historial de compras ahora incluye `compra_id` y `estado` de cada orden; ahora incluye compras **parciales** (antes solo recibidas); historial de ventas ahora trae `detalle` (últimas 50 filas: venta_id, numero, fecha, cantidad, precio_unitario, subtotal, medio_pago)
- **Modal "Detalle del Producto" rediseñado:** tipografía compacta (text-lg en KPIs, no text-4xl), header con identidad del producto (imagen, marca, código de barras, badges de estado), 4 KPIs compactos (stock/precio/margen/total vendido), historiales de compras y ventas como **tablas lado a lado** (fecha, proveedor/venta, N°, cantidad, $/u, subtotal), proveedores como lista compacta. Compras clickeables → navegan a `/compras?detalle=<id>` con el modal de detalle de compra abierto
- **Modal "Detalle de Compra" (`ComprasView`):** nuevo modal accesible desde el botón ojo en la columna acciones (y por deep-link `?detalle=`). Muestra header (proveedor, fecha, estado, total), tabla completa de items (producto, cant. pedida, recibida con color, precio unitario, subtotal), totales (subtotal/IVA/total) y notas. Usa `GET /api/compras/{id}` (endpoint ya existente pero que nadie llamaba)
- **Deep-link:** al llegar a `/compras?detalle=<id>` abre el modal de esa compra y limpia la query (compartible/bookmarkeable)
- **BaseModal:** size `4xl` agregado (max-w-4xl)

### Modo offline end-to-end (web + celular) — 09/10/2026
- **Fuentes e iconos self-hosted:** el CDN de Google Fonts y Font Awesome es cross-origin y el SW no lo cachea (respuesta opaca) → offline la app quedaba sin un solo icono y con tipografía fallback. Ahora `@fontsource/*` + `@fortawesome/fontawesome-free` se empaquetan en el build (14 woff2 con hash, cacheados por el SW); links CDN borrados de index.html
- **`useOfflineSales` blindado:** flag anti-concurrencia (dos syncs en paralelo = ventas duplicadas), listener `'online'` a nivel de módulo (una sola vez, y sincroniza aunque no abran el POS), id con `crypto.randomUUID()`, y **reanudación**: se persiste `ventaId` + `itemsEnviados` entre pasos — si el sync se corta a mitad de los items, el reintento continúa desde ahí sin crear una venta duplicada
- **Cola completa:** el payload encolado ahora replica el flujo online (oferta_info, importe, medio_pago_carga, efectivo_pagado, comprador_cuit) — antes se perdían kilos, ofertas y pago mixto al sincronizar
- **Cobro Móvil encola offline:** `crearVenta()` diferencia error HTTP (toast) de corte de red (cola + vacía carrito); solo se encolan cortes de red, no rechazos del servidor
- **OfflineIndicator útil:** botón "Sincronizar ahora" + auto-sync al evento `'online'` desde cualquier vista (antes solo al abrir el POS)
- `sw.js` a `apex-erp-v5` (limpia caches viejas al deployear)

### Etiquetas de Precios: 3 bugs + UX — 09/10/2026
- **Nunca mostraba productos (bug principal):** `api.js` desenvuelve `{data: [...]}` y devuelve el array, pero la vista hacía `data.data || []` sobre ese array → siempre vacío. Ahora con unwrap robusto (`Array.isArray`)
- **Día "hasta" excluido (backend):** el servicio comparaba `updated_at`/`created_at` (DateTime con hora) con `between(desde, hasta)` donde `hasta` es medianoche — en SQLite la comparación string dejaba fuera todo lo del día hasta (casi siempre "hoy"). Bound superior ahora es `hasta + 1 día` (exclusivo); 6 tests nuevos en `test_etiquetas_fechas.py`
- **409 STOCK_CERO roto:** el frontend chequeaba `e.data.codigo` pero el detalle venía anidado (y como string crudo en el path blob); además "Generar igual" re-lanzaba el mismo 409 en loop porque el backend no tenía forma de forzar. Nuevo flag `forzar` en `GenerarPDFRequest` + `parsearDetalle409()` que parsea ambos formatos
- **UX:** título con icono (antes no tenía), modal propio para stock cero (antes `confirm()` nativo), EmptyState con acción "Ver todo el catálogo" (desactiva los dos checkboxes de filtro y recarga), carga inicial sin toast, toast de "marcar impreso" con el conteo real, sin `console.error`

### Escáner de cámara en el POS de Ventas — 09/10/2026
- **Botón de cámara** en el suffix del campo Código de Barras (ícono `fa-camera`; al activarse pasa a `fa-camera-rotate` con estado resaltado). Usa el mismo composable `useBarcodeScanner` (BarcodeDetector) que las vistas mobile de piso, en **modo continuo con cooldown de 600ms**: el operador escanea varios códigos seguidos sin reabrir nada y cada lectura dispara el mismo `triggerPOSLookup` del input (alta local, búsqueda externa o alta rápida `*Nombre*Precio`)
- **Vista inline, no modal:** el preview ocupa todo el ancho bajo el input (no tapa el carrito mientras se escanea); se corta con el toggle de cámara del suffix. Si el navegador no soporta BarcodeDetector o niega el permiso, el composable avisa con toast y muestra el error bajo el input

### UX del escáner POS: preview grande, flash verde y sin teclado — 09/10/2026
- **Preview a todo el ancho** (`aspect-[4/3]` en mobile, `aspect-video` en desktop): se quitó el texto explicativo y el botón "Detener" de al lado; se corta con el mismo botón de cámara (toggle) del suffix del input
- **Flash verde al leer:** el composable expone `detectedFlash` (350ms) y el POS lo muestra como overlay emerald sobre el video — feedback claro de que el código se procesó
- **Sin teclado virtual después de cada lectura:** `refocusBarcode()` no enfoca el input si la cámara está abierta, y al detectar se blurrea el `document.activeElement` por si el input ya tenía foco (el foco reenfocado post-lectura era lo que abría el teclado en mobile)
- **Foco/imagen:** constraints de cámara ahora piden 1280×720 ideales + `focusMode: 'continuous'` (mejor nitidez para ZXing y enfoque continuo donde el navegador lo soporta; se ignoran si no)

### Fallback ZXing para escáner de cámara en desktop e iOS — 09/10/2026
- **Problema:** `BarcodeDetector` (Shape Detection API) solo existe en Chrome Android/ChromeOS. Chrome desktop (cualquier versión) y Safari/iOS **nunca** lo implementaron, así que el escáner fallaba con "navegado no soportado" en PC e iPhone
- **Solución:** `useBarcodeScanner` ahora elige motor: `BarcodeDetector` si existe; si no, carga **`@zxing/browser` + `@zxing/library`** bajo demanda (`import()` dinámico → chunk separado de ~458 kB que solo baja quien escanea desde un navegador sin soporte nativo) y decodifica el mismo `MediaStream` con `decodeFromStream`. Sin dep de WASM
- **CobroMovilView migrado al composable:** borradas ~65 líneas de escáner duplicado que tenía el mismo bug del early-return; mantiene su UX single-shot (`continuous: false`: cierra la cámara tras cada lectura y procesa). El POS y las vistas de piso siguen en continuo
- Compila y los 451 tests siguen verdes; pendiente de verificación en Chrome desktop, iPhone Safari (iOS 26) y Chrome Android

### Fase 1 del roadmap mobile: componentes base responsive — 09/10/2026
- **`BaseTable` con modo cards en <640px:** el mismo componente renderiza, según breakpoint, una lista de tarjetas (título = primera columna + `dt/dd` con label/valor por columna) o la tabla de siempre. Sin tocar ninguna de las 12 vistas que lo usan: Products, Ventas, Clientes, Proveedores, Compras, Caja, Calendario, Usuarios, Auditoría, Licencias, Backups y EtiquetasPrecios quedaron con vista mobile de una. Respeta slots por columna, `row-click`, fila `detail` expandible, skeletons y empty state. Columnas secundarias se ocultan con `mobile: false`; título alternativo con `primary: true`
- **`BaseModal`:** `max-h` calculado con `100dvh` (con `100vh` el URL bar de iOS tapaba el footer y los botones quedaban fuera de pantalla), paddings `p-4 sm:p-6` y header/footer compactos en chico
- **`BaseInput` / `BaseSelect`:** `text-[16px] md:text-sm` en los tamaños sm/md — iOS hace zoom automático cuando el input tiene <16px, y el zoom rompía el layout de todos los modales
- **`BaseButton`:** targets táctiles ≥44px en md/lg e iconOnly md/lg (`min-h-[44px] md:min-h-0`)
- Verificado: build OK, 451 tests en verde. Pendiente de la Fase 2: pass por vista (Products, POS, Caja, Ventas, Clientes) para ajustar qué columnas van en la card

### Pantallas mobile exclusivas arregladas (cargar, control stock, cobro) — 09/10/2026
- **El problema:** `/cargar-mercaderia` y `/control-stock` "no andaban como si no estuvieran terminadas" — y literalmente no lo estaban. En ambas el botón **Escanear** tiraba `ReferenceError` (llamaban `abrirScanner`, el composable `useBarcodeScanner` expone `openScanner`). `/cargar-mercadería` montaba con error (`productosStore.fetchCategorias` no existe — `fetchAll` ya trae las categorías), **`guardar()` era una función vacía** ("Guardar y recibir" no hacía nada), la lista de items escaneados **nunca se renderizaba** (solo el header "Items (N)" y los computeds de totales estaban sin usar), y usaba el precio de venta como precio de compra
- **`/cargar-mercaderia` terminada:** lista de items con cantidad −/+, precio de compra editable (default `precio_costo || precio_venta`), quitar/vaciar, totales de und. e importe; `guardar()` valida proveedor + items, `POST /api/compras` con `recibir_directo: true` (mismo payload que ComprasView: producto, codigo_barras, cantidad, precio, precio_venta, categoria_id), limpia el carrito y refresca el catálogo; botón con estado de carga
- **`/control-stock`:** escanear ya no re-sincroniza todo (antes bajaba productos + lotes + catálogo entero en cada lectura, con spinner de por medio); ahora filtra en local y solo refresca productos+lotes si el código no está. Quitado el `overflow-y-auto` anidado que rompía el scroll
- **Ambas:** toasts placeholder `'ok'`/`'err'` reemplazados por mensajes reales, sin re-descarga de catálogo en cada sync (App.vue ya lo hace cada 1h), `tabActivo` correcto en Cargar (`'cargar'`, antes `'cobro'`), `auth.currentUser?.` con optional chaining
- **`/cobrar` (el más completo):** el filtro muerto de medios de pago (`mercadopago_pos` no estaba en la lista) eliminado; los flujos QR ahora chequean caja abierta **antes** de abrir el modal (antes se abrían los dos modales a la vez si la caja estaba cerrada)

### Shell responsive: sidebar-drawer + bottom-nav en mobile — 09/10/2026
- **El problema:** el `aside` del sidebar era fijo (`w-64`, sin hamburguesa) y en un celular comía la pantalla entera — ninguna vista se podía usar en el teléfono aunque sus clases fueran responsive. Arranque del plan "toda la app en mobile" (híbrida: responsive + pantallas dedicadas para flujos de piso como ya son `/cobrar`, `/cargar-mercaderia`, `/control-stock`)
- **`TheSidebar.vue` en mobile (<768px):** se vuelve drawer off-canvas (`fixed`, `-translate-x-full` ↔ `translate-x-0`) con overlay oscuro atrás; se cierra con tap en el overlay, botón ✕, `Escape` o al navegar. En desktop el comportamiento colapsable es idéntico al anterior (`showCollapsed` ignora el colapso en mobile)
- **`TheBottomNav.vue` (nuevo):** barra fija inferior `md:hidden` con las 5 acciones del piso (POS, Cobrar, Cargar, Stock, Caja) filtradas por rol, `pb-[env(safe-area-inset-bottom)]` para el home-indicator de iOS. No aparece en las rutas `bare` (las pantallas mobile dedicadas se quedan full-screen)
- **`TheHeader.vue`:** hamburguesa `md:hidden` a la izquierda (`toggle-menu`), breadcrumb/API-toggle/dot de red ocultos en mobile, padding compacto. **`App.vue`:** estado `menuAbierto`, se cierra al cambiar de ruta, contenido con `pb-24 md:pb-8` para no quedar debajo de la bottom-nav, footer oculto en mobile
- **Verificación:** build OK, 451 tests en verde. Probar en el celular: las vistas desktop quedaron usables (tablas aún apretadas — el paso 2 es el modo cards de `BaseTable`)

### Detalle de un medio en el arqueo + limpieza del commit `6c58510` — 09/10/2026
- **El problema que motivó el revisar:** el cierre mostraba "Efectivo esperado: $30.000" pero no había forma de ver **de qué se componía** ese número. El commit `6c58510` agregó el badge ámbar de métodos pendientes, pero su PENDIENTES.md se commiteó corrupto y el WIP del detalle quedó a medio hacer (el `ArqueoMedios.vue` no compilaba: `function bloqueado()` sin cuerpo, segundo bloque `<template>` raíz y la firma del service mal pasada)
- **Endpoint nuevo `GET /api/caja/medio/{medio_pago}/detalle?cierre_id=`:** devuelve apertura, ingresos, egresos, esperado y cada movimiento de la sesión. **Sale del mismo rango de movimientos con el que se calcula el arqueo** (`_movimientos_de_sesion` / `_movimientos_sesion_abierta`), así que la suma del detalle coincide con el esperado de la fila. Sin `cierre_id` describe la sesión abierta; con él, la de ese cierre — antes el WIP ignoraba el `cierre_id` y en una sesión vieja devolvía las ventas de hoy
- **Permisos:** sin `cierre_id` cualquier autenticado (el cajero lo usa al cerrar); con `cierre_id`, admin/encargado, igual que `GET /cierre/{id}/arqueo`
- **UI en `ArqueoMedios.vue`:** botón de lista junto al Esperado abre un modal (dentro del template raíz, con `BaseModal` y su footer slot) con las 4 mini-cards de resumen y la lista de movimientos: número de ticket + cliente para los ingresos de venta, descripción para el resto, hora argentina (`fecha` se serializa con `Z`: la DB guarda UTC naive) e importe con signo según tipo
- **Sesión correcta por dónde se abre el componente:** la conciliación de una sesión cerrada pasa `:cierre-id="cierreSesionId"`, el cierre de la caja abierta no lo pasa (detalle = sesión actual)
- **Limpieza del commit `6c58510`:** artefacto de lectura `(Showing lines 1-63 of 480...)` que se había commiteado dentro de `PENDIENTES.md` (partía la entrada de carritos en dos) y la sección "Acceso de emergencia" insertada en el medio de esa entrada; eliminados `metodosCompletados`/`metodosCerrados` (sin uso) y los ~10 `console.log` de debug de `confirmarCierreCaja`; el manejo de error volvió a `e?.data?.detail` (`api.js` es fetch puro, no axios — `e.response` no existe)
- **13 tests nuevos** (`tests/test_caja_detalle_medio.py`, 451 en total): totales idénticos a los del arqueo (abierto y cerrado), que el efectivo no se filtre al detalle de otro medio, cuentas digitales con su propia apertura, egresos de otra sesión fuera, cierres parciales ignorados y sesión inexistente como error

### El cierre automático de caja no se podía completar: faltaba arqueo, extracción y conciliación — 01/10/2026
- **El síntoma:** al cambiar el día, `caja_service.caja_abierta()` registra el cierre de la jornada anterior con el monto que calculó el sistema, pero desde el Historial de Caja solo se podía "confirmar" un número suelto. No había forma de contar el cajón, cargar el saldo real de las cuentas digitales ni registrar la plata que se lleva. El operador se quedaba con un cierre sin conciliar y la diferencia de siempre
- **Las tres trabas, todas en el mismo lugar:** `cerrar_metodo()` exigía la caja abierta (imposible para una sesión ya cerrada), `registrar_egreso()` también, y el arqueo se armaba con `obtener_saldo_por_medio()`, que calcula "desde la última apertura" — o sea, de la sesión de hoy, no de la de ayer
- **El arqueo ahora se acota a la sesión:** `obtener_sesion_por_cierre()` camina hacia atrás desde el cierre hasta encontrar su apertura, y `_saldos_de_sesion()` suma solo lo que pasó entre esas dos. Por eso se puede conciliar aunque haya otra caja abierta: el arqueo de ayer no se mezcla con lo que se vendió hoy
- **Los movimientos que se registran para una sesión cerrada quedan "afuera" del rango** (tienen id mayor al del cierre), así que `_movimientos_de_sesion()` los reincorpora por su `referencia_id`. Sin esto, registrar la extracción hacía que el cajón esperado volviera al valor previo a extraerla y el arqueo quedara descuadrado
- **Extracción de efectivo al cerrar:** `POST /api/caja/retiro-cierre` deja el monto como egreso de la sesión (`referencia_tipo="retiro_cierre"`) y recalcula el monto esperado del cierre. Con `cierre_id` pertenece a esa sesión cerrada; sin él, a la sesión abierta. Se puede deshacer con `DELETE /api/caja/retiro-cierre/{id}`. El efecto contable es el que se pidió: extraés $25.000 de un cajón que esperaba $30.000, ahora espera $5.000 y el operador cuenta $5.000 — la diferencia real no cambia, y por eso la cuenta digital sigue cuadrando con lo que muestra la app
- **Conciliación completa desde el Historial:** el botón ✓ de las sesiones con cierre automático abre el arqueo de esa sesión (GET `/api/caja/cierre/{id}/arqueo`), deja precargado lo ya contado, exige todos los medios con saldo (`medios_pendientes`) y al confirmar archiva el resultado. Una vez conciliada la sesión es inmutable: ni arqueos ni extracciones la tocan
- **El modal de arqueo se unificó en `ArqueoMedios.vue`**, que usan tanto el cierre de la caja abierta como la conciliación diferida. Se fue la tarjeta "Cerrar por Método" suelta: cerrar un medio suelto a mitad de jornada se hacía con el arqueo del cierre final, y mantener las dos pantallas hacía que el esperado se mostrara distinto según dónde
- **Bug de UI que destapó esto:** `abrirContadorBilletes(contexto)` ignoraba su segundo argumento, así que el botón "Contar billetes" del efectivo en el arqueo abría el contador pero no escribía el total. El contexto ahora se guarda como `{ contexto, metodo }`
- **La apertura sugiere el efectivo, no el total.** El total del cierre suma las cuentas digitales, que van por su cuenta: sugerirlo como "monto inicial" mandaba al cajón una plata que nunca estuvo ahí. El cierre ahora guarda `saldo_efectivo` (columna nueva con su migración en `app/main.py`, que llenan el cierre manual y el automático)
- **Saldo de la sesión abierta:** las extracciones anotadas con `cierre_id` pertenecen a la sesión de ese cierre, así que `obtener_saldo_por_medio()` las ignora. Sin eso, conciliar la sesión de ayer le restaba esa plata al cajón de hoy
- **Tests:** 23 nuevos en `tests/test_caja_cierre_sesion.py` (250 en total), con el recorrido completo — extraer, contar, conciliar — y la garantía de que la caja de hoy queda intacta


### 502 en producción: reportlab faltaba en el venv del server — 29/09/2026
- **El síntoma:** 502 en toda la app tras el deploy manual (git pull + `systemctl restart`). En el journal: `ModuleNotFoundError: No module named 'reportlab'`, y el servicio en loop de restart (`restart counter is at 40`)
- **La cadena que se caía:** `app.main` → `app.routers.productos` → `analisis_precios_pdf` importan reportlab **duro, a nivel de módulo**. Sin reportlab, ningún import de ese árbol podía cargar, así que uvicorn no arrancaba y nginx respondía 502 en todo
- **No fue culpa del último commit:** el deploy fue frontend-only (`ec64cc3`). El servicio venía corriendo con código viejo en memoria desde antes de que existiera la ficha PDF; el primer restart lo obligó a importar todo de cero y destapó una deuda de muchos commits: `reportlab>=4.0` estaba en `requirements.txt` pero **nunca se instaló en el venv**
- **El fix inmediato** (corrido a mano en el server): `sudo -u erp bash -c 'source venv/bin/activate && pip install "reportlab>=4.0"'` + `systemctl restart erp-comercio`. Se instaló solo reportlab, no el `requirements.txt` entero, para no mover versiones de otras deps
- **El fix estructural (este commit):** una librería de PDF no puede tirar abajo el POS.
  - `analisis_precios_pdf.py` importa reportlab en `try/except ImportError`: la app arranca igual sin ella y solo la ficha PDF falla, con `ReportlabNoDisponible` que dice exactamente qué instalar y cómo reiniciar
  - Los estilos (`C_10`, `ANCHO_UTIL`, etc.) se usan como **default de argumento** en helpers, y los defaults se evalúan al importar → sin reportlab reventaban con `NameError` y la app seguía sin arrancar. Ahora valen `None` cuando falta la librería, y hay guard que lo prueba con `ImportError` simulado
  - El router traduce la falta a **503** con el mensaje accionable, no a un traceback de uvicorn
  - **3 tests nuevos** (`test_arranque_sin_reportlab.py`, 221 en total) que corren en un **subproceso** a propósito: importar `app.main` en el proceso de tests toca la DB y recargar `app.*` resetea el cache global de `lookup_service` que usan otros tests
- **`DEPLOY.md` ahora tiene el paso `pip install -r requirements.txt` obligatorio** tras el pull y antes del restart (antes no existía), más una sección de diagnóstico para 502 (dónde mirar el error real, qué significa `restart counter` y la tabla síntomas/causa/acción)

### Mini-dashboard del POS: "Ventas Hoy" en $0 con ventas en el día — 29/09/2026
- **El síntoma:** en el mini-dash del POS, `Ventas Hoy $0, 0 tickets, Ticket Prom. $0`, pero `Efectivo`, `Cajón` y `Cuentas digitales` con montos reales. El usuario reportó que quedó así "después de algún deploy"
- **El porqué es un síntoma que engaña:** el mini-dash arma 3 KPIs desde `/api/dashboard/resumen` y los 3 restantes desde `/api/caja/*`. Como `fetchPOSStats` atrapa el error **por endpoint** (`.catch(() => null)`), si el endpoint de dashboard devolvía datos "vacíos" solo se veían en cero las ventas; los de caja seguían andando. No era la caja la que estaba mal
- **La causa real (zona horaria, no un crash):** el dashboard cortaba "el día" a medianoche **UTC** (`_inicio_dia()` truncaba `datetime.now(timezone.utc)`), mientras los `fecha` de las ventas se guardan en UTC. En Argentina (UTC-3) el día UTC empieza a las **21:00 local**: a las 22:04 local del 29/09 (que en UTC ya es 30/09 01:04) el "hoy" del dashboard llevaba 1 hora de vida, así que todas las ventas del día quedaban fuera de `ventas_hoy`. Con el 502/health del día siguiente los KPIs de caja sí mostraban el acumulado local. Se reprodujo con un script local contra DB limpia: el endpoint anda bien; el límite de día estaba mal
- **El fix (este commit):** el "día" de negocio ahora es la **zona horaria Argentina (UTC-3)**, igual que el cierre de caja (`caja_service` ya tenía `TZ_AR`). Los 4 helpers `_inicio_dia/_inicio_mes/_inicio_semana/_inicio_trimestre` computan el corte en hora local y convierten a UTC para comparar contra la DB, y `/api/dashboard/trimestral` usa el trimestre local también. Afecta a `ventas_hoy`, tickets, ticket promedio, margen hoy, alertas de "ventas anuladas hoy" y al reporte trimestral
- **6 tests nuevos** (`test_dashboard_dia_local.py`, 227 en total): el caso exacto reportado (22:00 local = día siguiente en UTC cae en el mismo "hoy"), medianoche local arranca día nuevo, mes/trimestre locales, y una integración de `resumen()` con ventas de la mañana y de la noche en DB en memoria

### El carrito del POS se perdia al cambiar de tab, y no habia forma de tener varios carritos a la vez — 29/09/2026
- **El carrito se perdia al navegar.** `cart` era un `reactive()` declarado adentro de `POSView`, sin `keep-alive` en el router. Al ir a la tab de Productos, Vue destruia el componente y el carrito con el. No era un bug de sincronizacion: el carrito nunca existio fuera de esa pantalla. Ahora vive en un store de Pinia y sobrevive al route change y al F5
- **No se podian tener dos carritos abiertos.** El "Hold" que existia guardaba y **vacia**, y recuperar se negaba si el carrito actual no estaba vacio. Servia para liberar la pantalla, no para atender a dos personas
- **Se unifico todo en carritos con nombre.** "Mesa 1", "Mesa 2" y "Mostrador" son carritos con nombre, no una entidad nueva. Apartar y recuperar quedan subsumidos: cambiar de carrito ya guarda el anterior solo
- **Al vaciar un carrito sobrevive el nombre**, que es lo que sirve para una mesa que sigue abierta
- **Al editar una venta** que ya estaba cobrada, si el carrito activo tenia algo sin cobrar se aparta antes con el sufijo "(sin cobrar)", para no pisarlo
- **Al cerrar la caja** ahora se listan los carritos con productos sin cobrar, con nombre, items y total, en vez de un conteo generico de "tickets apartados"
- **Se conserva la migracion de los tickets apartados** de la version anterior: se importan una sola vez como "Apartado 1", "Apartado 2", etc. Quien los use no pierde nada
- **Se conserva la auditoria** en la misma clave, con los eventos `HOLD`, `RENAME`, `CLOSE`, `DELETE_HELD`, `RECALL` y ahora `ORPHAN`

- **Store defensivo:** normaliza lo que lee de localStorage. Un `items` que no es array, un `total` no numerico o un `activoId` colgado se corrigen en vez de romper el POS
- **`useHeldTickets.js` eliminado.** Sus dos consumidores (POSView y CajaView) ahora usan el store, asi que hay una sola fuente de verdad
- **45 verificaciones** del store en Node (credenciales para no perder carritos, persistencia, migracion, datos corruptos, sospechosos, auditoria). No se commitearon porque el frontend no tiene arnes de tests
- **Limite conocido:** los carritos viven en localStorage, no en el servidor. No sobreviven cambiar de terminal. Si alguna vez hace falta que dos terminales compartan carritos, hay que backend + tabla

### Acceso de emergencia sin Oracle Cloud Console: Serial Console (Console Connection) — 08/10/2026
- **Problema:** El servidor se "clava" (freeze), SSH no responde, Oracle Cloud Console inaccesible (credenciales perdidas/soporte no responde). El operador queda ciego sin poder reiniciar ni ver logs.
- **Solución:** **Console Connection (Serial Console)** — acceso directo al kernel via puerto serial (ttyS0), independiente de SSH, systemd, networkd, firewall, Oracle Cloud Console web.
- **Configuración (5 min, una sola vez):**
  1. `ssh-keygen -t ed25519 -f ~/.ssh/oracle-emergency -N ""`
  2. Oracle Console → Instance → Console Connections → Create → SSH Key → pega `~/.ssh/oracle-emergency.pub`
  3. Guarda el comando SSH que te den en `~/emergency-ssh.sh`
- **Uso:** `~/emergency-ssh.sh` → acceso directo al kernel (ttyS0) aunque SSH caiga, kernel panic, etc. Funciona sin password, sin Oracle Console, sin SSH daemon.
- **Fix preventivo:** Watchdog automático (`/etc/watchdog.conf` + health endpoint `/health`) + monitoreo externo (UptimeRobot gratis) + script `~/emergencia.sh` con todas las opciones de recuperación.

### Carrefour Maxi (comerciante.carrefour.com.ar): el sitio es B2B con login, no sirve como fuente — 29/09/2026
- **Se investigo** el portal de compras por volumen de Carrefour, que tiene precios distintos y a veces mejores que el de consumo
- **El catalogo se puede leer por API** (`GET /products?method=productsList&currentUrl=...`): trae EAN, nombre y sector
- **Los precios no.** En los 12 productos que devuelve la búsqueda el atributo viene literalmente como `data-price="private"`, y la página de producto no tiene precio. El sitio lo dice en pantalla: "Te pedimos por favor que ingreses tus datos para poder ver el precio y stock disponible"
- **No se implemento, y no es un bug pendiente:** es un portal B2B con acceso por cuenta, no un obstáculo técnico. Agregarlo exigiría una cuenta de comercio mayorista y guardar credenciales, que es otra decisión
- **De paso se arreglo un bug general que ese sitio destapo:** el scraper pedía `Accept-Encoding: br` y `brotli` no esta instalado, asi que cuando un servidor responde brotli `requests` NO lo descomprime ni tira error, devuelve los bytes crudos. Cualquier sitio que respondiera brotli nos daba basura en silencio, con un error de parseo que no decia nada del Encoding. Ahora se pide `gzip, deflate`
- **3 tests nuevos** (218 en total) para que ninguna fuente vuelva a pedir brotli

### Las promos por cantidad de MasOnline no se detectaban: no estan en el HTML — 29/09/2026
- **Por qué:** el codigo esta hecho para detectar promociones, ofertas y descuentos, y en MasOnline seguia reportando el precio de lista. La Coca Zero de la URL de arriba devolvia $5.899 cuando en 3x2 sale $3.932,86
- **Causa raíz:** no es un bug de parseo, es que la promo **no esta en ningun lado del HTML**. El precio se arma por JS (`priceBehavior: "async"`), el HTML no lo renderiza, y en el estado de VTEX el offer llega con `teasers: []` y `discountHighlights: []` vacios, con `price == priceWithoutDiscount`. No hay nada que parsear
- **La unica fuente es la simulacion de carrito** (`GET /api/checkout/pub/orderForms/simulation`), que devuelve el precio por unidad ya con la promo aplicada segun la cantidad. Ahi se ve que baja recien en 3
- **A diferencia de Vea**, que ya publica el precio descontado en el JSON-LD. Mismo grupo, distinta implementacion
- **El precio de una unidad no baja:** 3932.86 es lo que se paga comprando 3. Por eso va `cantidad_minima` en la respuesta y la card y el PDF lo dicen. Sin eso, un 3x2 se lee como una bajada de precio que no existe para quien compra una
- **Se usa el precio que devuelve la simulacion, no `lista * 2/3`**: la cuenta da 3932.67 y VTEX devuelve 3932.86
- **No se consulta el carrito para todo.** Solo si el producto no tiene ya descuento del JSON-LD y esta en un cluster con multi-compra explicito (`3x2- Bebidas`, no `Oferta` ni `- OP`). Medido: bebidas 7/8 pasan el filtro, pero limpieza, panaderia y alimentos dan 0/5, o sea el gasto extra se concentra donde estan las promos
- **43 tests nuevos** (215 en total), con la pagina real como fixture
- **Pendiente:** solo se simulan cantidades 2 y 3, asi que un 6x5 se escapa. Si aparece alguna, se suman en `_CANTIDADES_MASCULINAS`

### Las promos de Vea/MasOnline nunca se detectaron: se leia el precio de lista — 29/09/2026
- **Por qué:** el código de barras está pensado para detectar promociones, ofertas y descuentos, pero en la práctica no lo hacía. Reportaba el precio **sin** promo y encima marcaba `activo: True` con los dos precios en `None`, o sea un badge de oferta con los números vacíos
- **Causa raíz:** Vea/MasOnline emiten **dos bloques JSON-LD del mismo producto**. El primero trae `offers.lowPrice` = precio **de lista**. El de `id="structured-data-schema"` trae `offers.price` = lo que se paga por unidad **con la promo aplicada**, más `priceSpecification.price` (lista) y `priceValidUntil` (vigencia). `_extract_json_ld` devolvía el primer bloque que parseaba, así que nunca veía el bueno
- **Verificado contra la página real** (Coca Cola Zero 2,25 L): `offers.price` = **3926.67**, `priceSpecification.price` = 5890. $5.890 × 2/3 = $3.926,67 → es una **3x2**, tal cual se ve en el artículo
- **Arreglo:** `_extract_json_ld` puntúa los bloques y gana el correcto (`_puntaje_json_ld`), así que el orden en la página deja de importar. El descuento sale de `_descuento_de_json_ld` (JSON-LD), y el estado de VTEX queda solo como fallback
- **La etiqueta de multi-compra se deduce del ratio exacto**: 2x1, 3x2 y 4x3. Un descuento común (5890 → 5000) no matchea ninguna proporción y queda sin etiqueta, que es lo correcto
- **Corregido también el estado imposible:** un descuento sin los dos precios ya no se marca como activo, y la card muestra la lista tachada, el ahorro en pesos y la vigencia ("hasta el 01/10")
- **Comprobado con red sobre 6 productos reales de la sección bebidas: 4 tienen promo**, detectadas las cuatro (2 de ellas con etiqueta de multi-compra)
- **26 tests nuevos** (167 en total), con la página real guardada como fixture en `tests/fixtures/vea_promo_real.html` (solo los bloques ld+json, no los 3 MB de HTML)
- **Pendiente:** el mismo análisis para **Carrefour** y **MasOnline**, que pueden tener la estructura de oferta distinta a la de Vea. Y sigue abierta la pregunta de si el barcode matchea siempre el mismo producto entre fuentes

### Validación con red real: 3 de 4 fuentes andan, Supercoco marcada experimental — 29/09/2026

- **Por qué:** los tests corren con `sin_red`, o sea que el scraping llevaba commits entero sin verificarse contra los sitios reales. Con red se probaron 6 EAN-13 extraídos de la home de Vea
- **`vea`, `masonline` y `carrefour` funcionan**: devuelven precios, ordenan y detectan ofertas. 2-3 resultados por código, ~9 s por búsqueda
- **Supercoco devuelve 0 siempre, y no es un bug de parseo**: la página de búsqueda renderiza por JavaScript y devuelve el mismo HTML (~393 KB) para cualquier consulta, sin los productos adentro. El parser busca algo que el documento nunca va a traer. La API estilo VTEX da 404 y no hay `__PRELOADED` / `__NEXT_DATA__` / `__NUXT__`
- **Quedó activa, marcada `(experimental)`**, no apagada: apagarla esconde el síntoma en vez de documentarlo. El nombre en pantalla, en el PDF y en el payload (`nombre_fuente`) avisa que el precio no es confiable, y la card suma un aviso "el precio puede no corresponder al mismo producto"
- **`FUENTES` pasó de lista a registro** con nombre canónico y flag `experimental`. El nombre vive en el backend: antes estaba duplicado en el frontend y el PDF hacía `str(fuente).upper()` → "SUPERCOO"
- **Nuevo `SCRAPER_FUENTES_OFF`**: apagar una fuente que rompió no obliga a tocar código ni redeploy. Hay tests de que una fuente apagada no genera ni un request
- **Pendiente para cuando haya tiempo:** el fetch de Supercoco contra la llamada real (pide DevTools), y **el desajuste de precios y nombres entre fuentes** — para `7797750980852`, Vea y Carrefour dan $999.999 pero MasOnline $679.999, y los títulos difieren bastante para el mismo código. Si dos fuentes matchean productos distintos, "el más barato online" compara cosas distintas

### Análisis de Compra: lo que pagaste, a quién y cuándo salió más barato — 29/09/2026
- **Por que:** `/precios-online` decía "acá está más barato" online, pero no contestaba la pregunta que de verdad importa al comprar: **¿cuánto pagué yo la última vez, a quién, y cuándo fue que más barato?** El dato existía (compras + `producto_proveedor`), nunca se había mostrado junto a los precios online
- **`app/services/analisis_precios_service.py`**: historial de compras del producto, costo de lista actual por proveedor, último precio pagado a cada uno, mejor costo histórico **con proveedor y fecha**, ahorro contra la referencia y margen con el precio online más bajo
- **Sin tabla nueva.** El historial sale de `compras` + `compra_items`. Migración: ninguna
- **Las compras anuladas quedan excluidas** (`ESTADOS_VALIDOS = ("recibida", "parcial")`): si no, una compra cancelada figuraría como "el precio más bajo que jamás conseguiste" y la pantalla perdería credibilidad al primer dato raro. Las `pendiente` se ignoran porque todavía no se pagó nada
- **Ficha PDF** (`analisis_precios_pdf.py`, ReportLab, A4 horizontal) con la fila más barata resaltada en cada tabla. Landscape porque en vertical el historial se parte en 3 páginas. Empieza con una frase de recomendación, que es lo primero que se lee
- **38 tests nuevos** (125 en total): orden del historial, exclusión de anuladas, que una anulada no pueda ser el "mejor precio", proveedor/fecha del mínimo, productos sin historial, y que el PDF renderice con y sin datos, escapando `&`/`<`/`>`
- **Bug encontrado al escribir los tests:** `db.query(Entidad, tabla_core)` **aplana la tabla Core a sus columnas**: la fila devolvía 11 valores en vez de 2 y el `for proveedor, vinculo in filas` tiraba `ValueError: too many values to unpack`. Resuelto con `select()` de columnas explícitas

### Tests de los 4 scrapers + 3 bugs que rompian en silencio — 29/09/2026
- **Por que:** el scraping es la unica parte del ERP que puede fallar **sin fallar visiblemente**. Si Carrefour cambia su markup, `comparar_precios` devuelve `[]` y la pantalla dice "no lo encontramos", indistinguible de "el producto no esta en esa tienda". El resto del ERP es SQL CRUD donde un error se ve al instante. El repo no tenia **ningun** test
- **Refactor fetch/parse** en `lookup_service.py`, sin cambiar comportamiento: `_lookup_supercoco` / `_lookup_carrefour_api` / `_scrape_fuente` hacen red; `_parse_supercoco` / `_parse_carrefour` / `_parse_vea` parsean y son testeables
- **81 tests** en `tests/`: parseo de las 4 fuentes, cableado fetch->parse con `requests.get` simulado, TTL de caché, orden de precios, y casos límite
- **Fixture autouse `sin_red`** que bloquea cualquier socket: la suite corre en 0.47s y por construcción no puede pegarle a Carrefour/Vea — si lo hiciera, quemaría el rate limit de las fuentes a las que les scrapeamos todos los días
- `requirements-dev.txt` separado para que **pytest no entre al deploy** del servidor

**Bugs reales que aparecieron al escribir los tests:**

1. **Llaves dentro de strings JSON desbalanceaban el parser.** `_extract_state` contaba `{` y `}` a ciegas. Una descripción de producto con `{}` adentro (ej. "envase de 1 kg {sellado}") cerraba el objeto antes de tiempo, `json.loads` fallaba y **el scrape entero devolvía `None`**. Reemplazado por `_scan_json_object`, que ignora llaves dentro de strings y respeta escapes
2. **El regex de Super Coco cortaba en la primera `}...)`.** Con `(\{.*?\})\s*\)` no-greedy, cualquier `})` dentro de un string del payload (ej. "pack de 2 })") truncaba el JSON y la fuente devolvía `None` para siempre. Ahora usa el mismo scanner balanceado
3. **El botón "Ver en Super Coco" llevaba a la página de búsqueda, no al producto.** `url` era la `search_url`; ahora se arma con el `slug` del payload

Además, dos guards defensivos: `_clean_name` y `_map_categoria` reventaban con `AttributeError` si VTEX cambiaba `categories` de lista de strings a lista de dicts (mismo error, dos funciones).

- **Pendiente:** la tabla de `_map_categoria` no cubre segmentos compuestos como "Café molido", así que el café cae en una categoría propia en vez de "Almacén". Documentado en `test_categoria_usa_el_ultimo_segmento`, pero decidirlo es вопрос de producto

### Gatear el scraping + single-flight — 29/09/2026
- **Mi propuesta original era incorrecta y la corregí antes de tocar código.** Iba a gatear los 2 endpoints que disparan scraping con `require_role`. Al implementarlo encontré que `POST /api/productos/lookup` lo llaman **POS, Compras, Cobro Móvil y Productos**, y que las ventas son `require_role("admin", "cajero")` → gateearlo sin cajero **rompía el POS**, que es la caja. Además el sistema tiene exactamente 4 roles, así que un `require_role` con los 4 es idéntico a `get_current_user`: cero valor de seguridad
- **Lo que sí quedó:** `GET /api/productos/precios-online/{barcode}` gateado a `admin, encargado, repositor`, los mismos roles que la tab en `TheSidebar` y en el `meta` del router. El cajero no tiene UI para esa pantalla
- **La defensa real es mecánica, no por roles:** `threading.Semaphore(SCRAPER_MAX_CONCURRENT=8)` para acotar el scraping saliente
- **Single-flight por `(fuente, barcode)`:** la caché sola no cubría el *stampede* — N requests del mismo barcode al mismo tiempo fallaban la caché a la vez y **los N salían a scrapear**. Con lock por clave, 6 requests simultáneos hacen **1** scrape y los otros 5 leen la caché. Hay test de concurrencia con threads reales que lo verifica
- Los locks se liberan en `finally` (no se acumulan si el scrape revienta) y hay test de que el dict queda vacío tras 50 barcodes

### Precios Online: la pantalla no mostraba precios + caché de scraping — 29/09/2026
- **Bug crítico:** la vista leía `r.precio_referencia || r.precio_venta`, pero `comparar_precios` devuelve el campo `precio` → **todos los precios online salían como "—"** y el bloque "Precio más bajo" nunca se renderizaba (su computed siempre daba `null`)
- **Bug crítico:** las 3 llamadas iban dentro de un solo `try`. El 404 de `POST /api/productos/lookup` (cuando el producto no está en la BD local) cortaba la cadena **antes** de `GET /precios-online` → no se comparaba nada, que es justamente el caso de uso principal. Ahora cada paso tiene su propio `try` y el 404 se trata como información ("no está en tu catálogo"), no como error
- **Datos que ya se scrapeaban y se descartaban:** `comparar_precios` sacaba `marca` e `imagen_url` de los resultados aunque `_scrape_producto` ya las tenía → ahora se incluyen
- **Caché de scraping** (`lookup_service.py`): se cachea por `(fuente, barcode)` porque una búsqueda disparaba hasta 3 rondas completas de scraping (`/lookup` compara precios internamente y la vista además llama a `/precios-online`). 4 fuentes secuenciales con timeout de 20 s podían tardar ~135 s
  - Aciertos: 15 min · **fracasos: 120 s** (si no, un timeout de red quedaba cacheado como "no encontrado" 15 minutos)
  - `threading.Lock`, purga al superar 500 entradas, TTL configurable con `SCRAPER_CACHE_TTL`
  - El timeout ahora sale de `settings.SCRAPER_TIMEOUT` en vez de estar hardcodeado (15/20) en cada scraper
- **Orden y highlights:** resultados ordenados de menor a mayor; la fila más barata con fondo verde + badge "Más barato"
- **KPIs de decisión de compra** (solo si el producto está en el catálogo local y hay resultados): precio de venta local, mejor precio online y **ganancia por unidad** (`precio_local - mejor_precio`). El backend ahora manda `diferencia_vs_local` y `porcentaje_vs_local` por resultado
- **Fix de badges:** `BaseBadge` recibía clases Tailwind (`bg-blue-500`) en `variant` en vez de un variant válido → los badges de fuente salían sin color. Ahora cada fuente tiene su variant (`info`/`danger`/`success`/`brand`)
- **Fix de clave de fuente:** el mapa tenía `masonline` pero el backend devuelve `masonline` → caía al fallback y mostraba el nombre crudo sin icono ni color
- **UX:** modo dark completo (58 clases `dark:`), skeletons en vez de spinners manuales, guard de reentrada (doble clic ya no dispara dos búsquedas), `window.open` con `noopener,noreferrer`, reuso de `formatDateShort` en vez de `formatFecha` duplicado, key por fuente en vez de por índice, handlers en línea extraídos a funciones
- **Convención:** 0 `console.error`, 0 comentarios HTML, toasts con el `detail` real del backend (`e?.data?.detail || e.message`) en vez de mensajes genéricos
- **Backend:** imports function-local redundantes eliminados; `GET /api/proveedores/{id}/productos` ahora usa `_suma_lotes_activos()` — antes devolvía la columna legacy y el modal mostraba un stock distinto al de la card "Stock Bajo" de la misma pantalla
- **Verificado:** caché (0 scrapes extra en la 2ª llamada), TTL positivo/negativo, orden por precio, `marca`/`imagen_url` presentes, `diferencia_vs_local` / `porcentaje_vs_local` / URL de fallback, y que sin producto local no se inventen diferencias
- **Pendiente:** ninguno de esta feature

### Control de stock opcional + reporte de vendido por peso — 29/09/2026
- **Nuevo campo `controla_stock` en productos** (default `True`, así nada cambia para los productos existentes):
  - Desactivado → vender **no** descuenta lotes, **no** genera `MovimientoStock` y **no** marca déficit; `anular_venta()` tampoco reingresa
  - Ideal para fraccionados (panadería, fiambre): el stock en kg se desincroniza solo, lo que interesa es lo vendido
  - Sigue guardando `peso` y `subtotal` de cada venta, así el análisis no se pierde
- **Migración:** `ALTER TABLE productos ADD COLUMN controla_stock BOOLEAN NOT NULL DEFAULT 1` + índice, en `_migrate_new_columns()` (`app/main.py`)
- **Backend:** campo en `ProductoBase`/`ProductoUpdate`/`ProductoOut`/`ProductoLookupResponse`, editable en `actualizar_producto()`; `GET /api/productos/stock-bajo` excluye los productos sin control
- **UI:** toggle "Controlar stock" en el modal de producto; badge `s/ctrl` en la tabla de Productos y en la grilla del POS; el POS no avisa "stock insuficiente" ni marca `_revision` en estos productos; los filtros y contadores "Stock bajo"/"Sin stock" los excluyen
- **Reporte nuevo "Vendido por Peso"** en `ReportesView.vue` (full width, antes de Stock por Lote): rango de fechas (últimos 30 días por defecto), KPIs de $ / kg / operaciones / productos, tabla por producto con kg, rango min–max, precio promedio por kg, operaciones e importe, y pie con totales
- **Endpoint nuevo** `GET /api/reportes/vendido-por-peso?desde=&hasta=&producto_id=` (`app/routers/reportes.py`, primer router de reportes, registrado en `app/main.py`). Cualquier usuario autenticado; solo ítems `por_kilo` de ventas **confirmadas** (anuladas y pendientes fuera)
- **Tests:** migración sobre base vieja (productos existentes quedan en 1), venta por kg sin control no mueve stock ni marca déficit, con control descuenta bien, anulación no reingresa de más, reporte agrega solo confirmadas y rechaza fechas inválidas
- **Pendiente:** replicar el campo Importe en `CobroMovilView.vue`; el flujo offline (`useOfflineSales.js`) sigue sin persistir items (ver abajo)

### Cobro por importe en productos fraccionados (panadería) — 29/09/2026
- **Problema:** en productos por kilo solo se podía cargar el peso, y con 2 decimales el subtotal redondeaba (0,333 kg × $3.000 = $999 en vez de $1.000)
- **Nuevo campo "Importe" ($)** en cada item por kilo del carrito del POS: se tipea lo que se cobra y el peso se calcula solo (`importe / precio_por_kilo`, 3 decimales)
  - Los dos campos quedan sincronizados: escribir el peso deriva el importe, escribir el importe recalcula el peso
  - El subtotal de la línea usa el importe tipeado, así el total y el ticket cuadran con lo cobrado
- **Backend:** `POST /api/ventas/{id}/items` acepta `importe`; si viene, el `subtotal` es ese importe exacto y el `peso` se recalcula. `precio_unitario` sigue siendo el precio de lista por kg (no se distorsiona el análisis)
- **Análisis:** `_venta_to_dict` ahora devuelve `por_kilo` y `peso` en cada ítem (antes no venían), y el ticket muestra los kg en la columna Cant
- **Pendiente:** replicar el campo Importe en `CobroMovilView.vue` (misma lógica de kg, hoy solo peso)

### Denominaciones de efectivo configurables desde Ajustes — 29/09/2026
- Las denominaciones del contador de caja dejan de estar hardcodeadas: ahora se administran en **Ajustes → Denominaciones de Efectivo**
- **Nueva tabla `denominaciones`** (`valor` único, `tipo` = billete/moneda, `activo`) + `app/services/denominacion_service.py` con la lista por defecto de Argentina
  - Siembra automática: `_seed_denominaciones()` en `app/main.py` (la tabla la crea `create_all`, no hace falta migración manual)
- **Endpoints nuevos** en `app/routers/denominaciones.py`:
  - `GET /api/denominaciones?incluir_inactivas=` — cualquier usuario autenticado (lo consume el contador, que también usan los cajeros)
  - `POST`, `PUT /{id}`, `DELETE /{id}` y `POST /restaurar-defaults` — solo `admin`
  - Validaciones: valor > 0, sin denominaciones duplicadas, tipo válido
- **UI en `AjustesView.vue`:** tarjeta colapsable con una fila por denominación (valor editable, select Billete/Moneda, toggle habilitar/deshabilitar, quitar), botón "Agregar denominación", "Restaurar por defecto" y "Guardar" (borrados +actualizados +nuevos en una sola acción)
- **`ContadorBilletesModal.vue`:** carga las habilitadas al abrir, separa billetes/monedas, y si no cubren todo el monto avisa cuánto quedó sin asignar; fallback a la lista por defecto si la API falla
- Deshabilitar una denominación la saca del contador sin borrarla de la configuración

### Contador de billetes por denominación (efectivo) — 29/09/2026
- Nuevo componente `frontend/src/components/caja/ContadorBilletesModal.vue`: conteo por denominación con auto-suma
- Denominaciones AR: billetes $100.000 / $50.000 / $20.000 / $10.000 / $5.000 / $2.000 / $1.000 y monedas $500 / $200 / $100 / $50 / $20 / $10 / $5 / $1
- Botón "Contar billetes" en los 3 puntos de carga de efectivo de `CajaView.vue`:
  - Modal **Apertura de Caja** → escribe en `monto_inicial`
  - **Cerrar por Método** (cuando el método es efectivo) → escribe en `monto_real`
  - Modal **Cierre de Caja (Arqueo)** → escribe en el Monto Real del método efectivo
- UX: precarga greedy del monto ya cargado, subtotales por fila, total con piezas + total billetes + total monedas, botón "Limpiar", `Esc` cierra solo el modal de conteo
- **Solo frontend**: el total se escribe en los campos existentes, sin cambios de API ni migraciones
- **Pendiente opcional:** replicar el botón en el modal de Apertura del POS (`POSView.vue`) y en el de CobroMovil (`CobroMovilView.vue`)

### Fix Arqueo de Caja — 14/09/2026
- **Bug:** al cerrar caja daba error "método ya fue cerrado en esta sesión" cuando en realidad no había cierre previo (tomaba `cierre_parcial` de sesiones anteriores como de la sesión actual)
- **Fix backend (`caja_service.py`):**
  - `cerrar_metodo()`: el chequeo de sesión ahora camina desde el `cierre_parcial` hacia registros más viejos (apertura/cierre total) en vez de desde el más nuevo
  - `obtener_resumen_por_medio_pago()`: ahora cuenta solo la sesión actual (antes sumaba ventas de todas las sesiones) y `total_egresos` ya no devolvía siempre 0
- **Fix frontend (`CajaView.vue`):** confirmación explícita al cerrar sin montos en ningún método + `fetchEstado()` al cerrar o ante error para no quedar con estado desactualizado

### Precarga de Código de Barras en Nuevo Producto — 11/08/2026
- Mejora en el flujo de creación de productos:
  - Al escanear un código en el buscador de productos y no encontrar resultados, al hacer clic en "Nuevo Producto" se precarga automáticamente el código escaneado en el modal
  - El botón "Nuevo Producto" ahora pasa el código buscado (si existe) al modal de creación
  - Facilita el flujo de trabajo con lector de código de barras: escanear → no encontrado → nuevo producto → código ya cargado

### SmartPoint como Medio de Pago — 11/08/2026
- Agregado "SmartPoint" como nuevo medio de pago en el POS de ventas
- Seleccionable en la grilla de medios de pago (ahora 6 opciones en lugar de 5)
- Funciona como medio de pago directo sin integración con API (para dispositivos físicos prestados)
- Atajo de teclado actualizado: tecla 6 para seleccionar SmartPoint
- Las ventas con SmartPoint se registran normalmente en el sistema sin flujo especial de pago

### Precios Online con Info de Proveedores — 10/08/2026
- **Mejora en vista "Precios Online":**
  - Al buscar un producto local, ahora muestra info detallada:
    - **Última fecha de compra** (con número de orden)
    - **Lista de proveedores** con costo y badge "Principal"
    - Al hacer clic en un proveedor → modal con todos sus productos asociados
  - Backend: nuevo endpoint `GET /api/productos/{id}/info-detallada`
  - Backend: nuevo endpoint `GET /api/proveedores/{id}/productos`
  - Al hacer clic en un producto del modal del proveedor, busca precios online automáticamente

### Precios Online con Stock Bajo — 10/08/2026
- **Mejora en vista "Precios Online":**
  - Nuevo botón "Stock Bajo" que muestra productos sin stock o con stock mínimo
  - Lista de productos con stock bajo con imagen, nombre, marca, código de barras, stock actual/mínimo y precio local
  - Al hacer clic en un producto de la lista, busca automáticamente los precios online
  - Backend: nuevo endpoint `GET /api/productos/stock-bajo` que devuelve productos con stock <= stock_minimo o sin stock
  - Ordenados por stock ascendente (los más urgentes primero)

### Precios Online — 10/08/2026
- **Nueva vista "Precios Online"** para comparar precios en supermercados online
- **Backend:**
  - Nuevo endpoint `GET /api/productos/precios-online/{barcode}` que busca en todas las fuentes externas (Carrefour, Vea, Mas Online, Super Coco)
  - Devuelve precios, nombres, imágenes y URLs directas a cada fuente
- **Frontend:**
  - Nueva vista `PreciosOnlineView.vue` con búsqueda por código de barras
  - Muestra info del producto local si existe (nombre, marca, precio, stock)
  - Lista de precios online con imágenes, precios y badges de fuente
  - Destaca el precio más bajo en verde
  - Botón "Ver en [fuente]" que abre la URL directa del producto en el supermercado
  - Soporte para descuentos/ofertas visibles
- **Sidebar:** nuevo tab "Precios Online" entre Compras y Proveedores

### Reportes de Caja (Historial de Sesiones) — 10/08/2026
- **Backend:**
  - Nuevo endpoint `GET /api/caja/reportes` con filtros por fecha (fecha_inicio, fecha_fin)
  - Agrupa movimientos en sesiones (apertura → cierre)
  - Calcula totales de ingresos/egresos por sesión
  - Detecta discrepancias en cierres por método (esperado vs real)
  - Incluye información de cierres automáticos
- **Frontend:**
  - Nueva sección "Historial de Caja" en CajaView
  - Filtros rápidos: Hoy, Semana, Mes, Personalizado
  - Tabla con sesiones: fecha, usuario, apertura, cierre, ingresos, egresos, estado, discrepancias
  - Badges para cierres automáticos y sesiones con discrepancias
  - Modal de detalle con:
    - Info de apertura y cierre (fechas, usuarios, montos, descripciones)
    - Resumen: total ingresos, egresos, saldo final
    - Cierres por método con expected vs real vs diferencia
    - Lista de movimientos (ingresos y egresos) con descripciones

### Mejoras de Caja (Apertura/Cierre) — 10/08/2026
- **Cierre automático con saldo real:**
  - Backend calcula saldo actual antes de cerrar automáticamente
  - Usa zona horaria Argentina (UTC-3) para determinar el "día"
  - Descripción incluye fecha del día que corresponde
- **Nuevo endpoint `/api/caja/ultimo-cierre`:**
  - Devuelve monto, fecha (UTC y local), si fue automático
- **Apertura mejorada:**
  - Modal con monto inicial sugerido (del último cierre)
  - Campo opcional para retiro de efectivo
  - Campo para motivo del retiro
  - Cálculo reactivo: monto final = inicial - retiro
  - Si hay retiro, crea egreso automáticamente vinculado a la apertura
- **Fix botón login bloqueado:**
  - `loggingIn` se reseteaba solo en error, no en éxito
  - Ahora se resetea en ambos casos

### Sincronización entre POS y Products — 10/08/2026
- **Store Pinia de productos:**
  - Nuevo store `productos.js` con `productos`, `categorias`, `ofertas`
  - Funciones: `fetchAll`, `refreshProductos`, `refreshOfertas`
- **POSView y ProductsView usan el store compartido:**
  - Después de confirmar venta en POS → `productosStore.refreshProductos()`
  - Después de guardar/eliminar producto → refresh del store
  - Ambas vistas ven los cambios inmediatamente
- **Fix reactividad:**
  - Cambiado de `storeToRefs` a `computed` properties para mejor reactividad después de logout/login

### POS: buscador de texto null-safe — 10/08/2026
- El buscador de texto en POS fallaba silenciosamente con campos null (marca/codigo_barras)
- Fix: usar `(p.marca || '').toLowerCase()` en lugar de `p.marca.toLowerCase()`

### POS: lookup de barcode devolvía precio en blanco — 10/08/2026
- `POST /api/productos/lookup` omitía `precio_venta` y `stock_actual` cuando encontraba producto local
- El POS interpretaba `precio_referencia` (null/0) como precio_venta=0 y mostraba panel de carga manual
- Fix: schema `ProductoLookupResponse` ahora expone `id`, `precio_venta`, `stock_actual`
- Frontend: si el lookup devuelve `id` (producto real en DB), auto-agrega al carrito
- POS `onMounted` ahora pide `page_size=200` para que la mayoría de productos queden en caché local

### BaseModal scroll fix — 10/08/2026
- `frontend/src/components/ui/BaseModal.vue`:
  - `max-height: calc(100vh - 3rem)` en el contenedor (deja margen para el `py-6` del wrapper)
  - `flex flex-col` con header `shrink-0` y body `overflow-y-auto flex-1 min-h-0` (el `min-h-0` es clave para que flex children puedan shrinkear y permitir scroll)
  - Nuevo `<slot name="footer">` con border-top y bg distinto para botones fijos abajo
- `frontend/src/views/ProductsView.vue`: movidos los botones Cancelar/Crear al footer slot del modal de producto y del modal de oferta (siempre visibles al scrollear). Submit pasa a `@click.prevent` (botón fuera del form).

### ProductsView bug fix + UX — 10/08/2026
- **Bug real del buscador:** cuando la API devolvía campos con tipo raro (BigInt/Number/Object), `(p.nombre || '').toLowerCase()` tiraba TypeError. Vue 3 en computeds que lanzan excepción mantiene el valor anterior sin re-renderizar → parecía que el filtro "no aplicaba".
- Fix: helper `safeStr(v)` que convierte cualquier tipo a string limpio, `Number(v)` para campos numéricos, todos los filtros blindados con `if (!p) return false`. Wrap de `filteredProducts` y `tableRows` en try/catch que loggea y devuelve fallback sensato. Cambiados `} catch {}` por `} catch (err) { console.error(...) }` en `fetchProductsData` y `syncProducts`.
- UX: debounce 200ms en searchInput → searchQuery, botón X para limpiar, búsqueda ahora en 5 campos (nombre, marca, código, **categoría**, **observaciones**), filtros independientes (sin exclusión mutua), botón "Limpiar filtros" con badge de cantidad + "N filtros activos" en el contador.

### Lotes + FEFO (MVP + UI rica) — 09/08/2026
**Decisiones de diseño cerradas:** todos los productos usan lotes · 1 lote por item en recepción · FEFO automático en ventas/ajustes/anulación · `fecha_vencimiento` vive solo en lote (se elimina del producto).

**Backend:**
- Modelos: `Lote` (producto_id, codigo_lote, fecha_fabricacion, fecha_vencimiento, cantidad_inicial/actual, costo, activo, notas, compra_id, compra_item_id) y `VentaItemLote` (trazabilidad por item — un item puede consumir de varios lotes)
- `MovimientoStock.lote_id` para vincular movimientos a lote específico
- Migración auto al arrancar: cada producto con `stock_actual > 0` recibe un "Lote inicial" (sin vencimiento, costo=precio_costo) para preservar el stock preexistente
- `lote_service.py`: CRUD, FEFO (`descontar_fefo`, `reingresar_en_lote`), alertas (`lotes_por_vencer`, `lotes_vencidos`), resumen por producto
- `stock_service.ajustar_stock_por_lote()`: entradas crean lote "AJUSTE", salidas aplican FEFO
- `venta_service.confirmar_venta()`: usa FEFO y registra `VentaItemLote` por item
- `venta_service.anular_venta()`: revierte consumo lote por lote
- `compra_service.recibir_compra()`: crea lote con `fecha_vencimiento` informada, acepta `vencimientos` por item
- `PUT /api/productos/{id}/ajustar-stock` ahora usa FEFO via `ajustar_stock_por_lote`
- Endpoints: `GET /api/lotes`, `GET /api/lotes/alertas`, `GET /api/lotes/{id}`, `POST /api/lotes`, `PUT /api/lotes/{id}`, `POST /api/lotes/{id}/desactivar`, `GET /api/lotes/producto/{id}/resumen`, `GET /api/lotes/reporte/stock-por-lote`, `GET /api/dashboard/alertas-lotes`
- `PUT /api/compras/{id}/recibir` ahora acepta `vencimientos: {item_id: iso_date}` opcional

**Frontend:**
- `ProductoLotesManager.vue` integrado en el modal de edición de producto: lista de lotes con badges de vencimiento (vencido/Xd), resumen (vencidos + por vencer 30d), botones editar/desactivar (con confirmación), sub-modales de edición y creación manual de lote (mermas, ajustes)
- `ComprasView.vue`: nueva columna "Vencimiento" (date input) en el modal de Recepción con hint visible sobre FEFO
- `DashboardView.vue`: alertas arriba (vencidos y por vencer 7d en rojo, 15d en amarillo)
- `ReportesView.vue`: nueva card "Stock por Lote" con buscador + KPIs (productos con stock, lotes activos, valorización total) + lista con chips coloreados

**Pendiente refinar (no bloqueante):** bloquear venta de lotes vencidos en POS · edición inline de codigo_proveedor por lote · exportar reporte stock-por-lote a CSV · deshabilitar lotes en el POS al confirmar venta vencida.

### Producto ↔ Proveedor (UI rica) — 09/08/2026
- Componente `ProductoProveedoresManager.vue` (`frontend/src/components/products/ProductoProveedoresManager.vue`)
  - Lista de proveedores asignados al producto con badge "Principal" e "Inactivo"
  - Inline: toggle de principal (estrella), toggle de activo, botones editar/quitar
  - Sub-modal de edición con `codigo_proveedor`, `costo`, `plazo_entrega_dias`, `es_principal`, `activo`, `notas`
  - Sub-modal de confirmación para quitar
  - Select inline de "Agregar proveedor" filtrado por disponibles
- `ProductsView.vue`: en modo edición, el `<select>` simple se reemplaza por el manager (full-width debajo del grid)
- En modo creación se mantiene el `<select>` simple + quick-create (post-save el manager se ocupa)
- `codigo_proveedor`, `costo`, `plazo`, CUIT y notas se muestran en cada item

### Producto ↔ Proveedor (backend, relación rica) — 08/08/2026
- Migración: tabla puente `producto_proveedor` extendida con `codigo_proveedor`, `costo`, `plazo_entrega_dias`, `es_principal`, `activo`, `notas`, `created_at`, `updated_at` (`app/main.py:246-259`)
- Endpoint `PUT /api/productos/{id}/proveedores/{pid}` para editar la relación (`app/routers/productos.py:400-447`)
  - Marcar `es_principal=true` desmarca los demás del mismo producto (transaccional)
- `GET /api/productos/{id}/proveedores` ahora devuelve los metadatos de la relación (`app/routers/productos.py:344-374`)
- `ProductsView`: buscador con null-safety y persistencia de proveedor al editar (`frontend/src/views/ProductsView.vue:163, 320-336`)
- **Falta UI** para gestionar múltiples proveedores por producto y editar los nuevos campos (ver "Pendientes" abajo)

### Facturación Electrónica ARCA / AFIP — julio 2026
- `AjustesView`: sección colapsable "Datos de Facturación" con campos del emisor (Razón Social, Domicilio, Condición IVA, Ingresos Brutos, Fecha Inicio)
- Toggle `facturacion_provider` s360 / afip en Ajustes (`app/services/s360_service.py` + `afip_service.py`)
- Generación de clave RSA + CSR desde el ERP (`app/services/afip_csr_service.py`)
- Upload de archivos `.key` / `.crt` / `.csr` / `.pem` en Ajustes con endpoints `/subir-key` y `/subir-pem`
- WSFE vía `curl` (sin zeep, sin WSDL dinámico) — fix de múltiples problemas SSL con servers legacy ARCA
- Tipo de comprobante 11 (Factura C) para no-RI; Factura A con array Iva
- Campos según spec ARCA: `ImpIVA`, `ImpOpEx`, `CondicionIVAReceptorId`
- Generador de QR para facturas electrónicas (`app/services/factura_pdf.py`)
- Modal de factura electrónica con PDF, impresión y WhatsApp (`FacturaDetalleModal.vue`)
- Toggle de factura automática por medio de pago (7 medios, default QR MP / POS MP ON) — `app/services/config_service.py:get_factura_auto_por_medio()`
- `venta_service.confirmar_venta()` consulta el toggle antes de emitir FE
- UI: CAE en una línea, box factura 8mm, vencimiento en una línea
- Impresión en ventana nueva con `qr.drawOn` (no `drawAt`)
- Botón "Re-emitir facturas rechazadas"
- Botón "Descargar `.key`" para guardar clave privada AFIP localmente

### MercadoPago — julio 2026
- API `v1/orders` (`app/services/mercadopago_service.py`)
- Creación de store / POS desde Ajustes
- Modo QR híbrido: fijo + dinámico, con QR fijo colapsable por defecto
- Smart Point (POS MP) integrado
- Webhooks con validación HMAC-SHA256 + `webhook_secret` configurable
- Eventos correctos según docs MP (`order.processed`)
- Procesa webhook aunque la orden no esté en MP, usando `external_reference` directo
- Botón borrar clave webhook en Ajustes
- Sandbox URL = `api.mercadopago.com` (no `sandbox.mercadopago.com`)
- Provincia como select con 24 valores válidos para MP; default Jujuy / San Salvador
- `mercadopago_user_id`, `store_id`, `external_store_id` en `get_mercadopago_config`
- Auto-guardado de store y caja en config al crearse
- `caja` usa `external_id` de store (no store_id numérico)
- Polling consulta estado de venta en DB, no en API de MP
- `unit_measure` faltante agregado a items de orden MP
- Mapping español → inglés de modo QR (`dinamico` → `dynamic`)
- `MERCADOPAGO.md` con info de integración y troubleshooting

### Sesión 30/06/2026 (previo, ya documentado)
- WhatsApp en Clientes con mensaje prellenado de deuda
- WhatsApp en Compras (proveedores)
- Estado "parcial" en Compras
- Modal de arqueo en Cierre de Caja
- Logout automático tras cierre-total de caja
- Validación de token con `/api/auth/me` en auto-login
- Columnas Compras: Total brand-600, Canti., Pendiente, icono Comentarios
- Comentarios en Compras con fecha/hora y autor
- Fix: items se guardan al crear OC
- Endpoints `POST /api/compras/{id}/comentario` y `POST /api/clientes/{id}/abonar`

---

## ✅ Completados recientemente

### Entrada manual `*Nombre*Precio` del POS + 3 bugs POS/Productos + Carritos por defecto — 01/10/2026
- **Commits:** `50df07f` (entrada manual), `eac78f6` (3 bugs: menú carritos cortado, vida carrito heredada, 500 al convertir producto), `c9fb3d0` (flechas para recorrer carritos abiertos)
- **Entrada manual `*Nombre*Precio`:** el alta se confirma al pausar 700ms (no al escribir el 2do `*`); input no se borra a medias; aviso solo en Enter explícito conservando texto; códigos `GEN-` derivados de timestamp (no secuencia filtrada)
- **Bug 1 - Menú carritos cortado:** `BaseCard` recibe prop `overflow` (default true); card del POS usa `:overflow="false"` para que el panel absolute se vea completo
- **Bug 2 - Vida carrito heredada:** `/api/caja/estado` expone `sesion_id` y `sesion_inicio` (UTC con Z); `cajaStore.fetchEstado()` llama `carritoStore.sincronizarSesion()`: al abrir caja nueva, carritos abiertos reinician reloj con ella; sesión vigente en `localStorage` (`apex-pos-carritos.sesionId`) sobrevive a reload
- **Bug 3 - 500 al convertir a sin stock:** modal no toca código de producto existente; `_generar_codigo_barras()` asigna `MAN-XXXXXXXXXX` si campo vacío; IntegrityError → 409 con mensaje legible
- **Carritos por defecto:** botón `+` del header del POS → chevrons para recorrer carritos abiertos (anterior/siguiente, circular); crear carrito nuevo sigue en panel del chevron inferior
- **Tests:** 258 tests (5 nuevos código barras, 3 identidad sesión) + build OK

### Precios Online + Control Stock + Lotes FEFO + ProductsView + BaseModal — 29/09/2026 (validación completada)
- **Precios Online:** precios con cifras reales, imagen/marca, badge "Más barato" verde, 3 KPIs (precio local, mejor online, ganancia/unidad), diff vs local con color, caché 15 min noticeably más rápido 2da búsqueda, aviso "no en catálogo" sin error rojo, Stock Bajo → click → busca y cierra, chip proveedor → modal con stock correcto, modo oscuro legible, doble clic no dispara 2 búsquedas
- **Control stock + Vendido por Peso:** toggle "Controlar stock" persiste, badge `s/ctrl` en tabla, no suma en "Stock bajo/Sin stock", POS sin aviso stock insuficiente ni marca revisión, venta con control y stock 0 sigue avisando déficit, reporte "Vendido por Peso" calcula kg/$ correcto vs tickets, venta anulada desaparece del reporte
- **Lotes + FEFO:** "Lote inicial" creado en primer arranque para stock preexistente, recepción OC con columna Vencimiento crea lote, venta POS consume por FEFO (lote más próximo a vencer), anulación revierte al mismo lote, lote vencido con borde rojo en manager + alerta Dashboard, reporte "Stock por Lote" con KPIs y chips coloreados
- **ProductsView buscador:** debounce 200ms (no re-render por tecla), botón X limpia, búsqueda parcial (ej: `coca`, `779`), búsqueda en categoría, filtros combinables (sin exclusión mutua), botón "Limpiar filtros" resetea todo
- **BaseModal scroll:** modal Nuevo/Editar Producto scrollea en pantalla chica, botones Cancelar/Crear fijos abajo (footer slot), funciona en modal Oferta y Eliminar

**Control de stock por producto + Vendido por Peso** (29/09/2026):
- [ ] Editar un producto fraccionado (panadería) → desactivar "Controlar stock" → guardar y recargar: el flag persiste
- [ ] En `/products`, el producto aparece con badge `s/ctrl` en la columna Stock y no suma en "Stock bajo" / "Sin stock"
- [ ] En el POS, vender por kilo ese producto: no aparece el aviso de "Stock insuficiente" ni queda marcado en revisión
- [ ] Vender un producto **con** control y stock 0 → debe seguir apareciendo el aviso y la bandera de déficit (comportamiento viejo intacto)
- [ ] En `/reportes` → card "Vendido por Peso": cambiar el rango, "Calcular", y contrastar los kg/$ con el ticket de las ventas del período
### Lotes + FEFO — Refinamientos
- Bloquear venta de lotes vencidos en POS (validación backend al confirmar)
- Edición inline de `codigo_proveedor` por lote (en ProductoLotesManager)
- Exportar reporte stock-por-lote a CSV
- Deshabilitar lotes inactivos en UI de recepción
- Auditoría: registrar eventos `lote_creado`, `lote_desactivado`, `lote_modificado`

---

## 📋 Pendientes activos

### Alta prioridad
- **Cambio de mercadería sobre una venta cobrada ("ítem B")** — Prueba 3, bug 4, 20/10/2026. El dueño eligió **sólo la opción A (corregir el medio de pago), que ya está hecha** (ver Completados). **B queda planificado**: alguien compra algo creyendo que es otra cosa —el caso fue una lata de agua tónica comprada como gaseosa— y vuelve a cambiarlo. Eso implica devolver los ítems al stock (FEFO al revés), rehacer la venta y marcar el evento para revisión: **mueve stock y caja**, por eso se diseña aparte. Hoy existe a medias el botón "Editar" de la lista de ventas (anula la venta y la recarga en el POS); está **apagado a propósito** en `VentasView.vue`, con un comentario que apunta a este ítem
- **Ronda de 19 bugs — ítem 16: beneficio de compra del empleado** (diseño ya acordado con el dueño el 15/10/2026, **falta implementar**): cuando un **cajero atiende su propia compra** en el POS puede aplicar un beneficio. El dueño le otorga en la ficha del usuario: **% máximo por compra + tope mensual en $**, y elige si es **general o solo para rubros** marcados (el árbol de `Categoria` ya tiene jerarquía padre/hijo). Dos botones en el POS: el descuento (limitado al %) y **"Al costo"** con `Producto.precio_costo` (los productos sin costo cargado no se pueden vender al costo, hay que avisar y no cobrar 0). **Se valida en backend** al confirmar la venta, no solo ocultando el input: hoy `PUT /api/ventas/{id}/confirmar` acepta cualquier descuento y `agregar_item` acepta cualquier precio. Ojo: la lógica del carrito está **duplicada** en `POSView.vue` y `CobroMovilView.vue`, hay que tocar las dos. Migración de columnas en `usuarios` (hoy no hay ningún campo de permisos ni de descuento). **Dato que apareció al hacer el nivel 1 del offline:** `precio_costo` **ya viaja** en `GET /api/productos` (y ahora también en `GET /api/catalogo/local`), así que cualquier usuario logueado puede leerlo hoy — **decisión de trabajo (16/10/2026): que no le llegue al celular**: el servidor no lo manda a quien no lo usa, y si el cajero aprieta "Al costo" bajan solo los rubros habilitados de ese usuario. Falta confirmar si el dueño quiere algo distinto. **Los ítems 15, 18 y 19 de esa ronda quedaron cerrados el 15/10/2026** (ver "Completados recientemente": Fase C1, C2 y C4)
- **Modo offline completo del POS** — **fases D (eficiencia) y E (ciclo sin red) hechas y desplegadas el 16/10/2026**, ver "Fase D — eficientizar" y "Fase E — abrir, cobrar y cerrar sin red" en Completados. Plan acordado con el dueño en 3 fases: **D = eficientizar (hecha)**, **E = ciclo sin red (hecha)**, **F = APK**. Nivel 1 (catálogo en el navegador) hecho y desplegado el 15/10/2026; **nivel 2** (cobrar sin red) y **nivel 3** (abrir y cerrar caja sin red) cerrados con la Fase E, incluida la reconciliación al volver **sin duplicar**. **Decisión del dueño (16/10/2026): ese día no se factura**, así que **no** hay emisión diferida de comprobantes: los que requieren red (ARCA, MercadoPago, Telegram, backups, precios online) quedan marcados "necesita red" y se resuelven después con conexión. Quedan:
  - **Pasar el día sin internet en mano (último paso de E)**: con el wifi apagado, abrir caja, vender y cerrar en un dispositivo real, y ver que al reconectar sube todo solo y sin duplicar. Los caminos están cubiertos por `tests/test_fase_e.py`, pero es la prueba que le importa al dueño
  - **APK para tablets/mostrador (Fase F): sigue en pendiente** — vía Capacitor, empaqueta el mismo build de Vue, no hay que reescribir nada. Conviene recién cuando se pida instalar en un dispositivo sin navegador. **Escritorio descartado**: agrega mantenimiento y cero funcionalidad (salvo driver de hardware puntual). Falta saber si en los mostradores usan tablets o PCs
  - Si el catálogo crece y el JSON deja de caber en `localStorage` (~5 MB compartidos; hoy 0,4 MB con 567 productos), moverlo a **IndexedDB**
- **MercadoPago: select de ciudad por provincia** — `app/services/mercadopago_service.py` ya tiene provincia como select (24 valores válidos); falta el segundo select de ciudad/localidad que dependa de la provincia elegida, porque MP rechaza si el `city_name` no es válido
### Media prioridad
- **Etiquetas: sugerencias automáticas de grupos con IA** — pantalla que detecta variantes por nombre (mismo comienzo + misma marca/categoría + mismo tamaño: "Ades 1 L Manzana/Naranja/…") y **propone** grupos para aceptar, editar el nombre, sacar un producto o rechazar (lo rechazado no vuelve a aparecer; los productos que ya tienen grupo se ignoran). Idea: reutilizar la IA del parser de tickets. **Riesgo acordado con el dueño (01/11/2026): depende del prompt y del modelo, puede funcionar muy bien o mal**, por eso nunca crea grupos solo y exige el mismo tamaño ("Coca 500 ml" y "Coca 1,5 L" no se juntan). Hoy los grupos se arman a mano desde Etiquetas (selección → nombre → Agrupar) o desde el modal de Producto
- **Multi-cliente / venta del ERP a terceros (Fase 1 — Docker multi-instance)** — diseño cerrado e **implementado/ensayado el 26/10/2026**; falta definir la VM definitiva de clientes. Un contenedor + una SQLite + un subdominio + una licencia **por cliente**, en una **VM dedicada a clientes** (la actual `E2.1.Micro` de 1 GB no alcanza). El ERP del dueño **queda en systemd y fuera de Docker** para no tocar Litestream ni la Fase G. Diseño, arquitectura, licencias y runbooks en **`MULTITENANT.md`**. **Implementado el andamiaje el 26/10/2026:** parametrización por entorno (`MACHINE_ID`, `BACKUP_DIR`, `LICENCIA_SECRET`, `LICENCIA_AUTO`, `LICENCIA_GESTION_LOCAL`, `ADMIN_PASSWORD_INICIAL`), `/health`, `.dockerignore` + Dockerfile endurecido, `scripts/seed_licencia_cliente.py` y `deploy/clientes/` (alta, renovación, actualización y suspensión). **Probado localmente sin Docker:** una instancia con `LICENCIA_AUTO=false` y `LICENCIA_GESTION_LOCAL=false` responde `/health`, ve la licencia `trial` como válida, deja entrar con `ADMIN_PASSWORD_INICIAL`, devuelve **403** en `/generar` y escribe el respaldo en `BACKUP_DIR`; no crea la demo `pro`. Suite: **980 passed**. **Ensayo en la VM (26/10/2026):** imagen `erp-comercio:3dfa92d` construida (474 MB), `cliente-demo` en el puerto 5101 con 256 MB (129 MB reales, 0,34 % CPU), `/health` y `/app` 200, bases aisladas (demo 1 producto vs. dueño 624), `machine-id=cliente-demo`, licencia renovada a `pro` hasta 2027-10-26 y el ERP siempre en 200. El demo se detuvo y Docker quedó deshabilitado. **Hallazgo:** la VM real es `VM.Standard.E2.1.Micro` (**1/8 OCPU**, **1 GB**), no la A1 del doc; **no alcanza para clientes en producción**. Se agregaron 2 GB de swap. **Pendiente:** definir una VM aparte para clientes (A1.Flex free si hay capacidad, o paga), build multi-arch si es ARM, y el primer cliente real. Detalle en `MULTITENANT.md` §9 y §13.
- **Impresión de tickets** — `TicketModal.vue` ya tiene preview 80/58mm; falta:
  - PDF descargable (no solo ventana de impresión)
  - Impresora térmica (ESC/POS o similar)
  - Formato fiscal simplificado
- **Reportes exportables (CSV/PDF)** — los reportes en `/reportes` se ven en pantalla pero no se exportan
- **Notificaciones (campana)** — lista y desplegada (`87b5de0`): avisos de stock bajo con el proveedor de la última compra y los precios de compra y venta, sin stock, caja abierta, lotes vencidos/por vencer y licencia por vencer. Dedup diario, lectura por usuario o global y granularidad "un aviso por día" | "uno por producto", las dos elegibles en Ajustes → Avisos
- **Aviso por Telegram** — `avisos_service.py` desplegado (`e0b062d`): una vez por día, a la hora elegida en Ajustes → Avisos, manda al canal el mismo listado de la campana (producto, stock/mínimo, proveedor de la última compra, precios). Chequeo cada 10 minutos con APScheduler, reintentos si falla, y botón "Probar envío". **Configuración del usuario: RESUELTA el 24/10/2026** — el dueño creó su bot con `@BotFather`, lo sumó al canal y su `/start` responde; los avisos de salud y el resumen diario llegan
- **Agrupar el bajo stock por lugar de compra** — en la campana y en el detalle del Dashboard, juntar los productos bajo mínimo por el proveedor de su última compra ("Carrefour: 7 productos") para salir a comprar o armar la compra online de una
- **Compras: producto similar o discontinuo** — al recibir, poder reemplazar un producto pedido por otro similar; marcar ítems como "no enviado / discontinuo"; registrar qué se recibió en lugar de qué se pidió
- **Disponibilidad: continuidad automática (Fase G)** (23-24/10/2026, discutido con el dueño). **Hecho**: respaldos automáticos cada 15 min + subida a la nube cada hora + alertas de salud por Telegram (ver Completados 23 y 24/10). **El plan completo, con los datos del entorno, los criterios de aceptación y las preguntas abiertas, está en `FASE_G_CONTINUIDAD.md`** — ese es el archivo con el que se arranca en un chat nuevo. En resumen, en este orden:
  1. **G1 — Cloudflare free**: DNS con TTL de 5 min (hoy el de Hostinger está en 4 h, lo que anula cualquier cambio de servidor) + Worker de mantenimiento. Antes de tocar el DNS, UptimeRobot (gratis) como segunda red de alerta
  2. **G2 — Litestream — ✅ HECHA (25/10/2026)**: réplica continua del SQLite de la principal hacia R2, con chequeo de frescura agregado al `salud_service` (ver Completados y `FASE_G_CONTINUIDAD.md`)
  3. **G3 — La secundaria**: 2da micro always free **en Santiago y en la misma cuenta** (las 2 micros gratis sólo existen en la home region; **2 cuentas de Oracle descartada** por riesgo de ToS y cierre en cascada), `ROL_SERVIDOR=principal|secundaria` (**si no es principal, no cobra**) y banner "mantenimiento programado" en el POS
  4. **G4 — Vigilante + salto automático**: desde la secundaria, 3 min sin respuesta de la principal → restaura la réplica, asume el rol, cambia el DNS por la API de Cloudflare (segundos) y manda aviso por Telegram
  5. **G5 — Retorno a las 06:00 AR**: foto de la base de la secundaria → la principal la restaura por encima de la suya → `integrity_check` y conteo de ventas → vuelve el DNS → aviso. **Si la verificación falla no devuelve el DNS y alerta**
  6. **G6 — Ensayo real**: apagar la principal y ver que todo pase solo
  - **Invariante: una sola base a la vez.** Si un traspaso fallara, la cola offline de la Fase E es el salvavidas: las ventas suben solas al volver

### Baja prioridad
- **Multi-sucursal** — modelos `Sucursal` ya existen; falta que cada caja/usuario vea solo su sucursal
- **Migración PostgreSQL + Alembic** — **no se hace hoy**: la Fase 1 multi-cliente usa SQLite por cliente. Los disparadores y la corrección técnica (base por cliente antes que schema; `schema_translate_map` en vez de `SET search_path` sobre un pool; MySQL HeatWave no es PostgreSQL) están en `MULTITENANT.md` §10. Alembic es prerrequisito si algún día se comparte una base.
- **Instalador Windows (.exe)** — NSIS o Inno Setup, empaqueta Python + deps + app
- **Dashboard multi-negocio (admin central)** — dueño con varios `machine_id` necesita vista global. Dos opciones:
  - **A)** App separada que lee backups de R2 de todos los machine_id
  - **B)** El admin del ERP actual puede "importar" backups de otros (endpoint `GET /api/admin/backups/todos` + drill-down)
- **`auditoria.venta_id` histórico de los eventos de caja** — las 6 acciones de caja que le metían un id de movimiento a `venta_id` (arregladas el 20/10/2026) dejaron filas apuntando a una venta que no les corresponde. **No se ve en ninguna pantalla** —Auditoría muestra `venta_numero`, que en esos eventos es `NULL`— así que es cosmético: un solo `UPDATE` que lo deja en `NULL` y lo mueve a `detalle`
- **Rotación de respaldos en R2** — el bucket acumula todo lo que sube (144 objetos al 24/10/2026). Con una subida por hora son ~8 por día ≈ 2,8 MB, así que el tier gratis de 10 GB dura años, pero conviene ponerle vencimiento (borrar los de más de 30 días desde `backup_automatico`, o una regla de vida del bucket desde la consola de Cloudflare)

---

## 💡 Backlog (ideas sin priorizar)

- Auditoría de carritos sospechosos (> 2h) — ya hay banner, falta reporte histórico en vista Auditoría
- Catálogo central cross-tenant (compartir entre sucursales)
- Integración con balanza / lector de código de barras por USB
- App mobile companion para el dueño (consultar ventas en vivo)
- Exportar productos a Excel/CSV desde Productos
- Importar productos desde Excel (masivo)

---

## 🗒️ Cómo mantener este archivo

1. Al **cerrar una sesión relevante** (no cada commit chico), agregar entrada a "Completados recientemente" con la fecha
2. Si algo queda a medias, mover a "En curso" con bullets claros de qué falta
3. Si aparece algo nuevo, agregar a "Pendientes activos" en la prioridad que corresponda
4. Si se descarta o se vuelve irrelevante, **borrarlo** (no acumular) — el historial está en `git log`
