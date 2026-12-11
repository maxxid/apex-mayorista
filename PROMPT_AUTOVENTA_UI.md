# Autoventa móvil — Necesidades de UI y prompt para el agente frontend

> **Estado:** el backend ya está implementado y commiteado (`9853d7a2`, `9c80d268`).
> **Alcance de este documento:** solo frontend. El agente que lo implemente **no debe tocar backend ni inventar endpoints**.
> **Referencia funcional:** `C:\Users\maxib\.commandcode\plans\autoventa-bt-printer.md`.
> **Proyecto:** `E:\PREVENTISTAS\apex-mayorista` → carpeta `frontend/`.

---

## 1. Resumen ejecutivo

Hay que construir una pantalla **mobile-first, full-screen** (`meta.bare`) para que el dueño venda desde la camioneta:

- Abre la app en el celular, inicia la ruta del día con un monto inicial de caja.
- Elige un cliente (siempre visible arriba) o lo crea al vuelo.
- Busca productos con un buscador superior, navega por un **slider horizontal de categorías**, filtra y ordena dentro de la categoría.
- Agrega productos por **unidad o bulto** con un **selector de cantidad en la misma card**.
- Ve siempre una **barra inferior fija** con ítems, subtotal y botón **Continuar**.
- Revisa el carrito, elige medio de pago, cobra y confirma.
- Imprime el ticket en una **impresora térmica Bluetooth 58 mm** (o lo deja en cola).
- Vuelve al siguiente cliente sin salir de la pantalla.
- Al final del día cierra la ruta y rinde la caja.

La lógica de navegación debe sentirse como una app de consumo masivo tipo Coca-Cola: **buscador arriba, categorías en slider, cards grandes, carrito persistente abajo**. No copiar identidad visual ni marca; sí la lógica de navegación.

**Objetivo de UX:** vender en menos de 60 segundos por cliente, con una mano, a pleno sol, sin perder ventas por fricción.

---

## 2. Usuario y contexto de uso

- **Quién:** dueño/preventista, de pie en la calle, con camioneta cargada.
- **Dispositivo:** Android + Chrome, pantalla de 360–430 px, una mano.
- **Conectividad:** puede ser mala o intermitente.
- **Impresora:** térmica portátil Bluetooth 58 mm, ESC/POS.
- **Cliente:** muchos no son clientes habituales o hace meses que no compran.
- **Pago:** efectivo, transferencia, débito/crédito (registro manual), QR/MP o cuenta corriente.
- **Ticket:** interno, no fiscal. El backend genera además una boleta PDF; esta pantalla imprime el ticket de entrega.

### Necesidades concretas a cubrir (checklist funcional)

| # | Necesidad | Requisito |
|---|---|---|
| FR-01 | Buscador superior siempre visible | Buscar por nombre, marca, código de barras o SKU. Sticky arriba. |
| FR-02 | Slider de categorías | Rail horizontal con “Todo”, “Habituales”, categorías y “Promos” opcional. |
| FR-03 | Filtrar dentro de la categoría | Solo con stock, con oferta, por marca, con stock bajo. |
| FR-04 | Ordenar dentro de la categoría | Nombre, precio ascendente/descendente, stock, más vendido/habitual. |
| FR-05 | Agregar desde la misma pantalla | Botón/stepper en cada card, sin abrir otra pantalla. |
| FR-06 | Cambiar cantidad o quitar desde la misma pantalla | Stepper `− / cantidad / +`; bajar a 0 quita. |
| FR-07 | Selector de cantidad por artículo | Stepper visible en cada card cuando el producto está en el carrito. |
| FR-08 | Barra inferior siempre visible | Ítems, subtotal y botón **Continuar**. Respeta `safe-area`. |
| FR-09 | Carrito para revisar y confirmar | Pantalla/sheet full-screen con líneas, totales, pago y confirmación. |
| FR-10 | Selector de cliente arriba siempre visible | Barra sticky con cliente actual y botón “Cambiar”. También dentro del carrito. |
| FR-11 | Toggle de impresora portátil | En el header; estados off/on/conectada/error; hoja de impresora. |
| FR-12 | Mobile-first moderno | 360 px, targets de 44 px, dark mode, transiciones suaves, sin tablas de admin. |

---

## 3. Stack y convenciones del proyecto

- **Vue 3** `<script setup>`, **Vite**, **Tailwind CSS**, **Pinia**, **Vue Router**, FontAwesome.
- Usar los componentes existentes:
  - `frontend/src/components/ui/BaseButton.vue`
  - `BaseInput.vue`, `BaseSelect.vue`, `BaseModal.vue`, `BaseToggle.vue`, `BaseBadge.vue`, `BaseSkeleton.vue`, `EmptyState.vue`
  - `frontend/src/stores/toasts.js` → `useToastStore()`
  - `frontend/src/composables/useUtils.js` → `formatCurrency`, `formatDateTime`, `formatDateShort`
  - `frontend/src/composables/useBarcodeScanner.js` (opcional para escanear con cámara)
  - `frontend/src/composables/useSounds.js` (opcional: beep al agregar/confirmar)
- **API:** `frontend/src/services/api.js`.
  - `api.get/post/put/delete` ya **desenvuelven `data`**. No usar `resp.data` salvo en endpoints que devuelven una lista cruda.
  - Errores: `err.status`, `err.message`, `err.data`.
  - Errores de red: `err.status === 0` / `err.red`.
- **Moneda:** `formatCurrency(v)` → `$ 1.234,50`.
- **Fechas:** `formatDateTime(v)` maneja UTC → hora Argentina.
- **Layout:** la ruta debe ser `bare: true` para que `App.vue` no renderice sidebar/header/bottom-nav. La vista maneja su propio shell.
- **Toast/Offline global:** `ToastContainer` y `OfflineIndicator` están fuera del router-view; se pueden usar.
- **Build:** `cd frontend && npm run build`. El prebuild actualiza `src/version.js`; el postbuild estampa `dist/sw.js`. El repo versiona `frontend/dist`, así que **incluir el build en el commit**.
- **No agregar dependencias** para Bluetooth: usar Web Bluetooth nativo y `crypto.randomUUID()`.

---

## 4. Contrato de backend disponible (no cambiar)

### 4.1 Ruta / caja flotante

| Método | Endpoint | Roles | Body | Respuesta |
|---|---|---|---|---|
| GET | `/api/autoventa/ruta` | admin, preventista | — | `null` o `{reparto_id, estado, fecha, caja}` |
| POST | `/api/autoventa/ruta/iniciar` | admin, preventista | `{monto_inicial: number}` | `{reparto_id, estado, fecha, caja}` |
| POST | `/api/autoventa/ruta/cerrar` | admin, preventista | — | `{reparto_id, estado, monto_inicial, totales_por_medio, total, cerrado_at, rendicion_movimiento_caja_id}` |

`caja`:
```json
{
  "reparto_id": 12,
  "estado": "ABIERTA",
  "monto_inicial": 5000.0,
  "totales_por_medio": {"efectivo": 12500.0, "transferencia": 3000.0},
  "total": 15500.0,
  "cerrado_at": null,
  "rendicion_movimiento_caja_id": null
}
```

> `caja.total` es **solo lo cobrado**. El monto inicial se muestra aparte. No sumarlos en el badge de “cobrado”.

- `GET /ruta` devuelve `null` si no hay ruta activa **del día local**.
- `POST /ruta/iniciar` devuelve 200 con la ruta existente si ya había una (`message: "Ya tenés una ruta activa"`).
- `POST /ruta/cerrar` devuelve 400 si no hay ruta activa o si la caja de la sucursal está cerrada. Mostrar el `detail` tal cual.

### 4.2 Venta directa

`POST /api/autoventa`

```json
{
  "cliente_id": 42,
  "items": [
    {"producto_id": 1, "cantidad": 2, "unidad_pedido": "bulto"},
    {"producto_id": 5, "cantidad": 3, "unidad_pedido": "unidad"}
  ],
  "condicion_pago": "CONTRA_ENTREGA",
  "cobros": [
    {"medio_pago": "efectivo", "monto": 4800}
  ],
  "lat": -24.18,
  "lng": -65.30,
  "idempotency_key": "uuid-v4",
  "forzar_stock": false
}
```

Respuesta 200:
```json
{
  "venta": {"id": 850, "numero": "V-00000850", "total": 4800.0},
  "pedido": {"id": 120, "numero": "P-120"},
  "ticket": {
    "negocio_nombre": "Distribuidora Apex",
    "negocio_direccion": "Av. Siempre Viva 123",
    "negocio_telefono": "3884000000",
    "fecha": "2026-12-11T14:30:00-03:00",
    "venta_numero": "V-00000850",
    "pedido_numero": "P-120",
    "cliente_nombre": "Kiosco El Sol",
    "cliente_codigo": "Z2-01",
    "items": [
      {
        "nombre": "Coca 500ml",
        "cantidad": 2,
        "unidad": "bulto",
        "unidades_por_bulto": 12,
        "precio_unitario": 1200,
        "subtotal": 2400
      },
      {
        "nombre": "Alfajor",
        "cantidad": 3,
        "unidad": "unidad",
        "unidades_por_bulto": null,
        "precio_unitario": 800,
        "subtotal": 2400
      }
    ],
    "subtotal": 4800,
    "descuento": 0,
    "total": 4800,
    "medio_pago": "efectivo"
  },
  "warnings": []
}
```

Reglas:
- `items[].unidad_pedido` es `"unidad"` o `"bulto"` (minúscula).
- **Los cobros deben sumar exactamente el total** (tolerancia $0.01). Si el cliente paga $10.000 por un total de $6.500, el cobro que se manda es **$6.500**; el vuelto se calcula solo en la UI.
- Para `condicion_pago: "CUENTA_CORRIENTE"` no se mandan cobros. El backend suma al saldo del cliente y **no valida límite de crédito**; la UI debe avisar si se pasa.
- `forzar_stock: true` solo se manda cuando el usuario confirma una venta con faltante.
- `idempotency_key`: UUID estable por intento de venta. Si se repite, el backend devuelve la venta original con `"idempotente": true`.

Errores:
- **400** `detail` string: validación (cobros no coinciden, sin ruta, etc.). Mostrar `err.message`.
- **409** `detail` objeto:
```json
{
  "message": "Hay productos con stock insuficiente",
  "warnings": ["Stock de Coca 500ml insuficiente: disponible 1, se venden 24 u."],
  "requiere_confirmacion": true
}
```
  `api.js` no arma bien el mensaje para `detail` objeto: hay que leer **`err.data.detail`** y mostrar `warnings`.
- **401** → el shell global maneja sesión expirada.
- **status 0** → sin red/timeout. Si fue después de un POST, **no asumir que no se guardó**: ofrecer reintentar con la **misma `idempotency_key`**.

### 4.3 Ticket para reimpresión

`GET /api/autoventa/{venta_id}/ticket` → mismo objeto `ticket`.

### 4.4 Catálogo (paginado y con búsqueda en servidor)

`GET /api/pedidos/catalogo?cliente_id=42&page=1&page_size=40&search=&categoria_id=&marca=&solo_stock=&stock_bajo=&orden=nombre_asc`

Requiere cliente. Devuelve una lista paginada; el sobre incluye `data`, `total`, `page` y `page_size`. Cada fila:

```json
{
  "id": 1,
  "nombre": "Coca-Cola 500ml",
  "marca": "Coca-Cola",
  "sku": "CC500",
  "codigo_barras": "7790895001234",
  "imagen_url": null,
  "categoria_id": 3,
  "categoria_nombre": "Bebidas",
  "categoria_color": "#22c55e",
  "tipo_venta": "unidad",
  "unidades_por_bulto": 12,
  "precio_unidad": 1200.0,
  "precio_bulto": 13200.0,
  "disponible": 45.0,
  "proyectado": 45.0,
  "controla_stock": true
}
```

Parámetros:
- `search`: nombre, marca, código de barras o SKU.
- `categoria_id`, `marca`.
- `solo_stock`, `stock_bajo`.
- `orden`: `nombre_asc` (default), `nombre_desc`, `precio_asc`, `precio_desc`, `stock_desc`.
- `page`, `page_size` (máx. 200).

Notas:
- `disponible` puede ser `null` (sin control de stock) o `0`/negativo.
- La UI **no debe cargar todo**: buscar/filtrar/ordenar en el servidor y paginar (scroll infinito o “Cargar más”).
- `imagen_url` puede venir `null`; usar placeholder por categoría si falta.
- Los precios ya vienen resueltos por la lista del cliente. **No recalcular precios en el frontend.**

Endpoints auxiliares:
- `GET /api/pedidos/catalogo/marcas?cliente_id=42&search=&categoria_id=` → marcas distintas para el filtro.
- `GET /api/pedidos/catalogo/precios?cliente_id=42&producto_ids=1,2,3` → filas puntuales para repreciar el carrito cuando cambia el cliente.

### 4.5 Clientes

`GET /api/clientes?search=&page=1&page_size=50&order_by=codigo&zona_id=&sin_zona=`

Devuelve clientes paginados (`data`, `total`, `page`, `page_size`) con: `id`, `nombre`, `codigo_cliente`, `numero_documento`, `telefono`, `direccion`, `saldo_cta_corriente`, `limite_credito`, `zona_id`, `zona_nombre`, `subzona_id`, `subzona_nombre`, `lista_precio_id`, `lista_precio_nombre`, `categoria_comercio`, `dia_visita`, `lat`, `lng`, `tiene_geo`.

- `search` cubre nombre, documento, teléfono, email y **código de cliente** (compuesto por zona + subzona + orden).
- `zona_id` filtra una zona; `sin_zona=true` trae los clientes sin zona.
- La UI debe buscar/paginar en el servidor, no filtrar una lista capada.

`POST /api/clientes` (alta inline):
```json
{
  "nombre": "Kiosco El Sol",
  "telefono": "3884123456",
  "direccion": "San Martín 123",
  "zona_id": 2,
  "subzona_id": null,
  "categoria_comercio": "kiosco",
  "lista_precio_id": 1,
  "numero_documento": null
}
```
- Requiere rol `admin`/`encargado` **o** permiso `gestionar_clientes`.
- Un `preventista` sin ese permiso recibe 403. La UI debe mostrar “Nuevo cliente” solo para `admin`/`encargado` (el store `auth.currentUser` solo trae `rol`, no `permisos`).
- Documento duplicado → 409 con `detail` string; mostrar `err.message`.
- El teléfono se normaliza con prefijo `+549`; el usuario carga área + número.

`GET /api/clientes/{id}/habitual?dias=90` (opcional, chip “Habituales”):
devuelve `producto_id`, `producto_nombre`, `marca`, `rubro`, `unidades_por_bulto`, `precio_unidad`, `precio_bulto`, `veces_pedido`, `ultima_cantidad`, `ultima_unidad`, `ultima_fecha`, `disponible`, `proyectado`.

`GET /api/zonas?solo_activas=true` y `GET /api/subzonas?zona_id=&solo_activas=true` para el alta de cliente.

### 4.6 Categorías y ofertas

- `GET /api/categorias` → `[{id, nombre, color, cantidad_productos}]`.
- El catálogo solo trae `categoria_nombre`; para el rail usar las categorías presentes en el catálogo y, si se quiere color/orden, cruzar por nombre normalizado con `/api/categorias`.
- `GET /api/ofertas/activas` existe, pero **el backend de autoventa resuelve precio de lista, no precio de oferta**. En v1:
  - No mostrar precios tachados ni descuentos.
  - Si se muestra un badge “Promo”, que sea **informativo** y no altere el total.
  - Lo más seguro es **no incluir “Promos”** en v1 para no prometer un precio que el backend no cobra.

---

## 5. Flujo y pantallas

### 5.1 Arranque

1. Al montar: `GET /api/autoventa/ruta`.
2. Mientras carga: skeleton del shell (header + barra de cliente + grid).
3. Si `ruta === null`: modal **no descartable** “Iniciar ruta del día”:
   - Explicar: “Vas a abrir una caja flotante para cobrar en la calle”.
   - Input numérico `monto_inicial` (cambio inicial; 0 permitido).
   - Botón “Iniciar ruta” → `POST /api/autoventa/ruta/iniciar`.
   - Si falla, mostrar error y permitir reintentar.
4. Si hay ruta: mostrar shell completo. La venta no se habilita hasta elegir cliente.

### 5.2 Shell principal (wireframe 360 px)

```
┌───────────────────────────────────────────┐
│ ☰  Autoventa     [💵 15.500] [🖨] [🛒 3] [⋮]│  sticky, blur
│ 🔍 Buscar producto, marca o código        │  sticky
│ 👤 Kiosco El Sol · Z2-01 · Lista Mayorista│  sticky
│    Saldo $12.000 / Límite $50.000 [Cambiar]│
├───────────────────────────────────────────┤
│ (Todo) (Habituales) (Bebidas) (Almacén) → │  rail horizontal
│ [Filtrar] [Ordenar]       42 productos    │
│ ┌───────────┐ ┌───────────┐               │
│ │  imagen   │ │  imagen   │               │
│ │ Coca 500  │ │ Alfajor   │               │
│ │ u $1.200  │ │ u $800    │               │
│ │ b×12 $13k │ │           │               │
│ │ Stock 45  │ │ Stock 8   │               │
│ │ [− 2 +]   │ │ [ Agregar]│               │
│ └───────────┘ └───────────┘               │
│                                           │
├───────────────────────────────────────────┤
│ 3 ítems · $4.800        [ Continuar → ]   │  fixed bottom
└───────────────────────────────────────────┘
```

- Header: título “Autoventa”, chip compacto de **caja cobrada** (ej. `$15.500`, abre el resumen de ruta), toggle de impresora, botón carrito con badge, menú `⋮` con “Cerrar ruta”, “Ver caja”, “Cambiar cliente”. En 360 px el chip de caja puede mostrar solo el icono + monto corto.
- **Buscador sticky** debajo del header. Input grande, icono de lupa, botón de limpiar y botón de cámara (opcional, `useBarcodeScanner`).
- **Barra de cliente sticky** debajo del buscador. Si no hay cliente: CTA dashed “Elegir cliente para ver precios y stock”. Si hay: avatar con inicial, nombre, código, zona, lista de precio, chip de saldo/límite y botón “Cambiar”.
- **Rail de categorías** horizontal con scroll; chips con emoji/icono y color. “Todo” primero; “Habituales” si hay cliente; luego categorías. Estado activo con color de marca.
- **Barra de filtros/orden** solo cuando hay categoría activa o búsqueda: “Filtrar”, “Ordenar”, contador de resultados, chip “Limpiar”.
- **Grid** de 2 columnas a 360 px; 3 columnas desde 640 px; cards con imagen/placeholder, nombre, marca, precio unidad, precio bulto (si `unidades_por_bulto > 1`), stock, badge promo (opcional) y stepper.
- **Barra inferior fija**: `N ítems · $subtotal` + “Continuar”. Deshabilitada si no hay cliente o carrito vacío. `pb-[env(safe-area-inset-bottom)]`.
- El contenedor scrolleable debe tener padding inferior suficiente para que la barra no tape la última fila.

### 5.3 Selector de cliente (siempre visible)

**Barra sticky** (no modal cerrado) con:
- Avatar circular con inicial (color estable por cliente).
- Nombre, `codigo_cliente`, `zona_nombre`/`subzona_nombre`.
- `lista_precio_nombre` (importante: define los precios).
- Chip de cuenta corriente: `Saldo $X` y, si `limite_credito > 0`, barra/indicador de uso (verde/ámbar/rojo).
- Botón “Cambiar”.

Al tocar “Cambiar” → **sheet full-screen**:
- Buscador por nombre, código, documento o teléfono: **consulta al servidor** con debounce 300 ms, paginada (50 por página + scroll/“Cargar más”).
- Combobox de zona con “Todas las zonas”, cada zona y “Sin zona”.
- Lista de resultados con nombre, código, zona, saldo, lista.
- Botón “Nuevo cliente” (solo admin/encargado; ver 4.5).
- Al seleccionar: cerrar sheet, cargar catálogo del cliente, recalcular precios del carrito.

**Cambio de cliente con carrito cargado:**
- Mantener las líneas y repreciar con `GET /api/pedidos/catalogo/precios?cliente_id=&producto_ids=...`.
- Si un producto ya no existe (o está inactivo), quitarlo y avisar con toast.
- Si cambia el precio, mostrar un toast “Precios actualizados para el nuevo cliente”.
- No vaciar el carrito salvo que el usuario lo pida explícitamente.

### 5.4 Búsqueda, categorías, filtros y orden (todo server-side)

- **Búsqueda:** debounce 250–300 ms y `GET /api/pedidos/catalogo?search=...`. Nunca filtrar solo la página visible.
- **Categorías:** rail horizontal desde `GET /api/categorias` (todas las categorías, no solo las de la página). “Todo” = sin `categoria_id`.
- **Filtros (sheet):**
  - “Solo con stock” → `solo_stock=true`.
  - “Stock bajo” → `stock_bajo=true`.
  - “Marca” → `marca=` con las marcas de `/api/pedidos/catalogo/marcas`.
- **Orden:** `orden=nombre_asc|nombre_desc|precio_asc|precio_desc|stock_desc` en el servidor.
- **Paginación:** `page`/`page_size`; scroll infinito o botón “Cargar más”. Mostrar “X de Y productos”.

- **Orden (sheet):**
  - Nombre A–Z / Z–A.
  - Precio unidad menor → mayor / mayor → menor.
  - Stock mayor → menor.
  - “Habituales primero” (si se cargó `/habitual`).
- Mostrar chips de filtros activos y un botón “Limpiar”.

### 5.5 Card de producto

- **Imagen:** `imagen_url` no viene en el catálogo. Placeholder: tile con color de categoría (o color derivado del nombre) e inicial/emoji. Mantener proporción 1:1.
- Nombre en 2 líneas máximo; marca en gris.
- Precio unidad grande y en `font-mono-data`.
- Precio bulto solo si `unidades_por_bulto > 1`: `b × 12 · $13.200`.
- Stock: `Stock 45`, `Stock bajo`, `Sin stock` o `∞` si `controla_stock === false`. Colores verde/ámbar/rojo.
- **Selector de unidad** (si aplica): segmented control `U` / `B`.
- **Stepper:** si el producto+unidad no está en el carrito, botón “Agregar” o `+`. Si está, `− [n] +`. Bajar a 0 quita la línea.
- Si el producto está en ambas unidades, mostrar un chip discreto `u: 2 · b: 1` y el stepper de la unidad seleccionada.
- Al agregar: feedback inmediato (pulso/scale, badge del carrito, opcional beep), sin llamada al backend.
- Si `disponible <= 0`, permitir agregar igual; el backend responderá 409 y la UI pedirá confirmación.

### 5.6 Carrito (pantalla/sheet full-screen)

```
┌───────────────────────────────────────────┐
│ ←  Carrito                      [Vaciar]  │
│ 👤 Kiosco El Sol · Z2-01       [Cambiar]  │
├───────────────────────────────────────────┤
│ [img] Coca 500ml              [− 2 +] 🗑  │
│       u $1.200 · Subtotal $2.400          │
│ [img] Alfajor                 [− 1 +] 🗑  │
│       b ×12 · Subtotal $8.000             │
├───────────────────────────────────────────┤
│ Subtotal                          $10.400 │
│ Descuento                             $0  │
│ TOTAL                             $10.400 │
├───────────────────────────────────────────┤
│ Pago                                      │
│ [Efectivo] [Transferencia] [Débito] ...   │
│ Paga con $15.000        Vuelto $4.600     │
├───────────────────────────────────────────┤
│ [ Confirmar venta ]                       │
└───────────────────────────────────────────┘
```

- El **selector de cliente** debe estar arriba, siempre visible y cambiable (FR-10).
- Cada línea: imagen/placeholder, nombre, unidad (`u`/`b`), precio unitario, stepper, subtotal y tacho.
- El stepper del carrito y el de la card comparten el mismo estado.
- “Vaciar” pide confirmación.
- Totales: subtotal, descuento (0 por ahora), total.
- Botón “Seguir comprando” (vuelve al catálogo sin perder estado).

### 5.7 Pago

Medios disponibles (mapear a los valores del backend):

| UI | `condicion_pago` | `cobros[].medio_pago` |
|---|---|---|
| Efectivo | `CONTRA_ENTREGA` o `EFECTIVO` | `efectivo` |
| Transferencia | `TRANSFERENCIA` | `transferencia` |
| Débito | `DEBITO` | `debito` |
| Crédito | `CREDITO` | `credito` |
| QR / MercadoPago | `MERCADOPAGO_QR` | `mercadopago_qr` |
| Point / MP POS | `MERCADOPAGO_POS` | `mercadopago_pos` |
| Cuenta corriente | `CUENTA_CORRIENTE` | — (sin cobros) |

- **Efectivo:** input “Paga con” + botones rápidos (exacto, $5.000, $10.000, $20.000). Calcular `vuelto = paga_con − total`. El `cobro` que se envía es **el total**, no `paga_con`.
- **Transferencia/Débito/Crédito/QR:** un solo cobro por el total. No integra terminal: solo registra el medio.
- **Pago mixto:** agregar filas `medio + monto`; la suma debe ser igual al total. Mostrar “Falta $X” / “Sobra $X” y deshabilitar confirmar hasta que cuadre.
- **Cuenta corriente:**
  - Mostrar saldo actual, límite y saldo resultante.
  - Si `limite_credito > 0` y `saldo + total > limite`, mostrar advertencia roja y pedir confirmación explícita (el backend no bloquea).
  - No enviar cobros.
- **Descuento:** el backend no expone descuento en autoventa; no inventar. Mostrar $0 o directamente omitir la fila.
- El botón “Confirmar venta” debe mostrar el total y quedar deshabilitado si falta cliente, carrito vacío, pago inválido o no hay red.

### 5.8 Confirmación y éxito

Al confirmar:
1. Generar `idempotency_key = crypto.randomUUID()` (si no existe para este intento).
2. Opcional: capturar `lat/lng` con `navigator.geolocation.getCurrentPosition` (timeout 3–5 s) y mandarlos; si falla, seguir sin coordenadas.
3. `POST /api/autoventa` con el payload.
4. Loading bloqueante con mensaje “Registrando venta…”.
5. Si 409 → modal de stock:
   - Lista de `warnings`.
   - “Volver” (no envía nada) y **“Confirmar igual”** → reintentar con `forzar_stock: true` y la **misma** `idempotency_key`.
6. Si 400 → toast/error y volver al carrito (no perder el carrito).
7. Si status 0/timeout → modal “No sabemos si se registró” con “Reintentar” (misma key) y “Cancelar”. No borrar el carrito hasta confirmar.
8. Si 200 → pantalla de éxito:
   - Check grande, “Venta registrada”.
   - `Venta V-00000850`, `Pedido P-120`, total, medio de pago y vuelto (si es efectivo).
   - Botones: **“Imprimir ticket”** (si impresora activa), “Ver ticket”, **“Nueva venta”**.
   - “Nueva venta”: limpiar carrito y cliente, mantener la ruta, volver al catálogo con el buscador vacío.
   - Si la impresora está activa y conectada: imprimir automáticamente. Si falla: toast + encolar.
   - Si la impresora está apagada: no imprimir; dejar “Ver ticket / Imprimir” disponible unos segundos.

### 5.9 Cierre de ruta

En el menú `⋮`:
- “Caja de la ruta”: muestra `monto_inicial`, `totales_por_medio`, `total cobrado`, estado.
- “Cerrar ruta”: confirmación con resumen. `POST /api/autoventa/ruta/cerrar`.
  - Si 400 (caja de sucursal cerrada), mostrar el `detail` y no cerrar.
  - Al cerrar: volver al estado “sin ruta” o mostrar pantalla de resumen con “Iniciar nueva ruta”.
- Después de cerrar, la venta queda deshabilitada hasta iniciar otra ruta.

### 5.10 Estados vacíos / error / offline

- **Sin cliente:** catálogo bloqueado con `EmptyState`: “Elegí un cliente para ver precios y stock” + botón.
- **Sin ruta:** modal de inicio.
- **Catálogo vacío:** “No hay productos que coincidan” + limpiar filtros.
- **Búsqueda sin resultados:** mismo estado.
- **Sin red:** banner “Sin conexión: las ventas se guardan y se sincronizan al volver”.
  El carrito permite “Guardar venta offline” con precios congelados; la cola se
  sincroniza al reconectar. Para vender offline el cliente debe tener catálogo
  cacheado (acción “Preparar modo offline”).
- **Error de catálogo:** toast + botón “Reintentar”.
- **Sesión expirada:** el shell global lo maneja; no duplicar.

---

## 6. Dirección visual (moderna, mobile-first, tipo Coca-Cola)

- **Concepto:** catálogo de consumo masivo, no una tabla de administración. Cards grandes, precios protagonistas, navegación por categorías, carrito siempre a mano.
- **No copiar** la identidad de Coca-Cola (rojo, tipografía, logo). Inspirarse en la **lógica**: search-first, category rail, product grid, sticky cart.
- **Paleta:** usar `brand` (indigo) existente; acentos por categoría con colores suaves. Mantener dark mode.
- **Tipografía:** `Plus Jakarta Sans` para títulos, `Inter` para texto, `JetBrains Mono` para precios/cantidades (clase `font-mono-data`).
- **Superficies:** fondo `slate-50` / `slate-950`; cards blancas/`slate-900` con `rounded-2xl`, borde sutil y sombra suave. Evitar exceso de gradientes.
- **Header:** translucent blur (`bg-white/90 backdrop-blur`), altura 56 px, título compacto.
- **Buscador:** pill grande, `rounded-2xl`, icono de lupa, sombra interna; 48 px de alto.
- **Categorías:** tiles/chips de 64–72 px de alto, icono/emoji + label, scroll horizontal con `snap-x`, borde activo de marca.
- **Cards:** 2 columnas a 360 px; imagen 1:1 con placeholder; nombre 2 líneas; precio unidad 18–20 px bold; bulto en 11 px; stock 11 px; stepper 40 px de alto.
- **Bottom bar:** fixed, `z-30`, blur, borde superior, total en `font-mono-data` 18–20 px, botón “Continuar” 48 px de alto, `pb-[env(safe-area-inset-bottom)]`.
- **Sheets:** full-screen en mobile (`inset-0`), `rounded-t-3xl` en desktop; transición slide-up 250 ms; backdrop `bg-black/40`.
- **Micro-interacciones:** scale 0.98 al presionar, badge del carrito con bounce, stepper con transición, toast de agregado. Respetar `prefers-reduced-motion`.
- **Accesibilidad:** targets ≥ 44 px, `aria-label` en iconos, foco visible, contraste AA, no depender solo del color para stock.
- **Safe areas:** `pt-[env(safe-area-inset-top)]`, `pb-[env(safe-area-inset-bottom)]`.
- **Teclado Android:** el buscador y los inputs no deben quedar tapados por la bottom bar; usar `scroll-margin` y `visualViewport` si hace falta.

---

## 7. Impresora Bluetooth portátil (Web Bluetooth + ESC/POS)

### 7.1 Restricciones reales

- Solo **Android Chrome** (y Chrome desktop para probar). **iOS Safari no soporta Web Bluetooth.**
- Requiere **HTTPS** o `localhost`.
- `navigator.bluetooth.requestDevice` **requiere un gesto del usuario**; no se puede conectar silenciosamente al cargar.
- Auto-reconexión: intentar `navigator.bluetooth.getDevices()` y buscar el `id` guardado; si no está disponible o falla, el usuario debe tocar “Conectar”.
- La impresora debe estar encendida, con papel y en modo emparejable.

### 7.2 Composable `useBluetoothPrinter.js`

Contrato sugerido:

```js
export function useBluetoothPrinter() {
  return {
    supported,        // boolean
    connected,        // boolean
    connecting,       // boolean
    deviceName,       // string
    error,            // string
    connect,          // () => Promise<void>  (debe llamarse desde un click)
    disconnect,       // () => Promise<void>
    printTicket,      // (ticket) => Promise<void>
    testPrint,        // () => Promise<void>
    pendingCount,     // ref<number>
    printPending,     // () => Promise<void>
    enqueue,          // (ventaId, ticket) => void
    dequeue,          // (ventaId) => void
  }
}
```

- `connect()`:
  - `navigator.bluetooth.requestDevice({ acceptAllDevices: true, optionalServices: SERVICE_UUIDS })` (más compatible que filtrar por nombre; algunas impresoras no anuncian nombre).
  - `device.gatt.connect()`.
  - Buscar una characteristic escribible:
    1. Probar UUIDs conocidos.
    2. Si no, recorrer `getPrimaryServices()` y sus characteristics y quedarse con la primera con `write` o `writeWithoutResponse`.
  - Guardar `device.id` y `device.name` en localStorage.
- UUIDs comunes a probar:
  - Servicios: `000018f0-0000-1000-8000-00805f9b34fb`, `49535343-fe7d-4ae5-8fa9-9fafd205e455`, `0000ff00-0000-1000-8000-00805f9b34fb`, `e7810a71-73ae-499d-8c15-faa9aef0c3f2`.
  - Escritura: `00002af1-0000-1000-8000-00805f9b34fb`, `49535343-8841-43f4-a8d4-ecbe34729bb3`, `0000ff02-0000-1000-8000-00805f9b34fb`.
- `print(bytes)`:
  - Partir en chunks de **120–180 bytes**.
  - Usar `writeValueWithoutResponse` si existe; si no, `writeValue`.
  - `await` entre chunks con 20–50 ms de delay.
- `disconnect()`: `device.gatt.disconnect()`; actualizar estado.

### 7.3 Ticket ESC/POS (58 mm, 32 caracteres)

- Comandos:
  - Init: `\x1B\x40`
  - Align: `\x1B\x61\x00` izquierda, `\x01` centro, `\x02` derecha.
  - Bold: `\x1B\x45\x01` on, `\x1B\x45\x00` off.
  - Size: `\x1D\x21\x00` normal, `\x1D\x21\x11` doble.
  - Feed: `\x1B\x64\x03`.
  - Cut: `\x1D\x56\x00`.
- Layout:
```
        DISTRIBUIDORA APEX
      Av. Siempre Viva 123
         Tel. 3884000000
--------------------------------
Ticket interno  V-00000850
11/12/2026 14:30
Cliente: Kiosco El Sol (Z2-01)
--------------------------------
Coca 500ml
  2 b x 12 u    $1.200   $2.400
Alfajor
  3 u             $800   $2.400
--------------------------------
Subtotal                 $4.800
Descuento                    $0
TOTAL                    $4.800
Efectivo                 $5.000
Vuelto                     $200
--------------------------------
       ¡Gracias por su compra!
```
- Ancho configurable 32 (58 mm) o 48 (80 mm); default 32.
- Codificación: **CP850/CP437** para acentos y `ñ`. Implementar una tabla mínima de caracteres españoles (`áéíóúÁÉÍÓÚñÑ¿¡°`). Si la impresora no los soporta, ofrecer “Sin acentos” en la hoja de impresora.
- `fecha` viene ISO con `-03:00`; formatear a `dd/mm/yyyy HH:mm` en hora local.
- Si un nombre es muy largo, truncar a 32 caracteres o partir en 2 líneas; nunca desbordar el ancho.
- No imprimir datos fiscales ni AFIP; es un ticket interno.

### 7.4 Toggle y hoja de impresora

- **Toggle en el header**, siempre visible:
  - Off: icono gris.
  - On desconectada: ámbar.
  - Conectando: spinner.
  - Conectada: verde + nombre corto (en pantallas anchas).
  - Pendientes: badge con cantidad.
- Persistir `apex-autoventa-impresora` (`true`/`false`).
- Tocar el toggle abre una **hoja**:
  - Switch “Impresora portátil”.
  - Estado y nombre del dispositivo.
  - “Conectar” / “Desconectar”.
  - “Imprimir prueba”.
  - “Pendientes: N” + “Imprimir pendientes”.
  - Ayuda corta: “Android Chrome · Bluetooth encendido · impresora 58 mm”.
- Si el toggle está **off**, no intentar imprimir ni pedir conexión.
- Si está **on** pero no conectada, al confirmar la venta:
  - No bloquear la venta.
  - Mostrar “Conectar impresora” y “Imprimir después”.
  - Encolar el ticket.

### 7.5 Cola de impresión

- Clave: `apex-autoventa-pendientes-imprimir`.
- Item: `{venta_id, ticket, creado}`.
- Deduplicar por `venta_id`.
- Máximo 50; si se supera, descartar los más viejos con aviso.
- “Imprimir pendientes”: iterar, imprimir, quitar los exitosos; los fallidos quedan.
- Si falta el `ticket`, pedirlo a `GET /api/autoventa/{venta_id}/ticket`.
- Mostrar contador en el header y en la hoja.
- Al conectar la impresora, ofrecer “Imprimir N pendientes” (no imprimir automáticamente sin gesto).

### 7.6 Fallback en pantalla

- “Ver ticket” abre un sheet con el mismo layout en HTML (reutilizar el estilo de `frontend/src/components/layout/TicketModal.vue`).
- Botón “Imprimir por Bluetooth” y, si no hay soporte, “Imprimir con el navegador” (como fallback secundario).
- El ticket en pantalla sirve para verificar el contenido aunque no haya impresora.

---

## 8. Estado sugerido (Pinia)

Crear `frontend/src/stores/autoventa.js`:

```js
export const useAutoventaStore = defineStore('autoventa', () => {
  const ruta = ref(null)
  const cargandoRuta = ref(true)
  const cliente = ref(null)
  const catalogo = ref([])
  const habituales = ref([])
  const cargandoCatalogo = ref(false)
  const busqueda = ref('')
  const categoriaActiva = ref('todo')
  const filtros = reactive({ soloStock: false, stockBajo: false, marcas: [] })
  const orden = ref('nombre')
  const carrito = ref([]) // {producto_id, unidad, cantidad, precio_unitario, ...}
  const impresora = reactive({ enabled: false, connected: false, name: '', pendingCount: 0 })
  const ventaEnCurso = ref(false)

  const itemsCount = computed(() => carrito.value.reduce((n, l) => n + l.cantidad, 0))
  const subtotal = computed(() => carrito.value.reduce((s, l) => s + l.cantidad * l.precio_unitario, 0))

  // acciones: cargarRuta, iniciarRuta, cerrarRuta, seleccionarCliente,
  // cargarCatalogo, agregar, cambiarCantidad, quitar, vaciar,
  // confirmarVenta, reimprimir, encolarTicket...
})
```

Persistencia recomendada:
- `apex-autoventa-carrito` → `{routeId, clientId, items, savedAt}`; restaurar solo si coinciden ruta y cliente.
- `apex-autoventa-impresora` → bool.
- `apex-autoventa-impresora-id` / `-nombre` → último dispositivo.
- `apex-autoventa-pendientes-imprimir` → cola.

Si se restaura el carrito, volver a pedir el catálogo y repreciar; si un producto ya no existe, quitarlo con aviso.

---

## 9. Archivos a crear / modificar

### Crear

| Archivo | Contenido |
|---|---|
| `frontend/src/views/AutoventaView.vue` | Pantalla principal, shell, orquestación. |
| `frontend/src/stores/autoventa.js` | Estado de ruta, cliente, catálogo, carrito, impresora. |
| `frontend/src/composables/useBluetoothPrinter.js` | Web Bluetooth + ESC/POS + cola. |
| `frontend/src/components/autoventa/ClientBar.vue` | Selector de cliente sticky. |
| `frontend/src/components/autoventa/ClientPickerSheet.vue` | Buscador/alta de cliente. |
| `frontend/src/components/autoventa/CategoryRail.vue` | Slider de categorías. |
| `frontend/src/components/autoventa/FilterSortSheet.vue` | Filtros y orden. |
| `frontend/src/components/autoventa/ProductCard.vue` | Card con imagen, precios, stock y stepper. |
| `frontend/src/components/autoventa/QuantityStepper.vue` | Stepper reutilizable. |
| `frontend/src/components/autoventa/CartSheet.vue` | Carrito full-screen. |
| `frontend/src/components/autoventa/PaymentSection.vue` | Medios, efectivo/vuelto, mixto, cta cte. |
| `frontend/src/components/autoventa/SaleSuccessSheet.vue` | Éxito, ticket, imprimir, nueva venta. |
| `frontend/src/components/autoventa/PrinterSheet.vue` | Conexión, prueba, pendientes. |
| `frontend/src/components/autoventa/RouteModal.vue` | Iniciar/cerrar ruta. |
| `frontend/src/components/autoventa/TicketPreview.vue` | Ticket en pantalla (fallback). |

### Modificar

| Archivo | Cambio |
|---|---|
| `frontend/src/router/index.js` | Agregar ruta `/autoventa` con `meta: { bare: true, mobile: true, roles: ['admin', 'preventista'] }`. |
| `frontend/src/components/layout/TheSidebar.vue` | `LINK_META['/autoventa']` + `{ type: 'link', to: '/autoventa' }` después de `/pos`. |
| `frontend/src/services/api.js` | Opcional: mejorar `detalleDeError` para `detail` objeto (`detail.message`). Si no, manejar `err.data.detail` en la vista. |

Ruta:
```js
{
  path: '/autoventa',
  name: 'autoventa',
  component: () => import('@/views/AutoventaView.vue'),
  meta: { bare: true, mobile: true, roles: ['admin', 'preventista'] },
},
```

Sidebar:
```js
'/autoventa': { icon: 'fa-truck-fast', label: 'Autoventa', roles: ['admin', 'preventista'] },
```
```js
const DEFAULT_BLOCKS = [
  { type: 'link', to: '/dashboard' },
  { type: 'link', to: '/pos' },
  { type: 'link', to: '/autoventa' },
  { type: 'link', to: '/pedidos/nuevo' },
  // ...
]
```

> Si la instalación ya tiene una configuración de sidebar guardada en `configuraciones`, `DEFAULT_BLOCKS` no se usa. No romper esa configuración: el admin puede agregar el link desde Ajustes. El código debe quedar igual.

---

## 10. Criterios de aceptación / QA

### Funcional
- [ ] Sin ruta: aparece el modal de inicio; al iniciar se ve la caja con `monto_inicial`.
- [ ] Sin cliente: catálogo bloqueado con CTA; al elegir cliente se cargan precios y stock.
- [ ] El selector de cliente está siempre visible arriba y también dentro del carrito.
- [ ] Buscador filtra por nombre, marca, código y SKU.
- [ ] El rail de categorías cambia el grid; “Todo” vuelve al inicio.
- [ ] Dentro de una categoría se puede filtrar y ordenar.
- [ ] Agregar por unidad y por bulto; el stepper cambia la cantidad y baja a 0 quita.
- [ ] La barra inferior muestra ítems + subtotal y abre el carrito con “Continuar”.
- [ ] El carrito permite cambiar cantidades, quitar, vaciar y cambiar cliente.
- [ ] Pago efectivo calcula vuelto y envía cobro por el total (no por “paga con”).
- [ ] Pago mixto valida que la suma sea el total.
- [ ] Cuenta corriente no envía cobros y advierte si supera el límite.
- [ ] Venta exitosa muestra número de venta, total, medio y vuelto.
- [ ] 409 de stock muestra warnings y “Confirmar igual” reenvía con `forzar_stock: true`.
- [ ] Reintento tras timeout usa la misma `idempotency_key` y no duplica.
- [ ] Cerrar ruta muestra el resumen y maneja el error de caja de sucursal cerrada.
- [ ] Toggle de impresora persiste; conectar/desconectar/probar funciona.
- [ ] Ticket ESC/POS se imprime en 58 mm; si falla, se encola y se puede reintentar.
- [ ] “Ver ticket” funciona sin impresora.
- [ ] Al cambiar de cliente se reprecian las líneas y se avisa si algo desaparece.

### No funcional
- [ ] 360 px sin scroll horizontal; targets ≥ 44 px.
- [ ] Sin layout roto con teclado abierto.
- [ ] Safe areas respetadas (notch y barra de gestos).
- [ ] Dark mode legible.
- [ ] Loading/skeleton en ruta, catálogo y venta.
- [ ] Sin llamadas API por cada cambio de cantidad (carrito local).
- [ ] Sin `alert`/`confirm` nativos; usar modales/toasts.
- [ ] `npm run build` sin errores; `frontend/dist` actualizado.

### Pruebas manuales mínimas
1. Iniciar ruta con $5.000.
2. Crear/elegir cliente.
3. Buscar “coca”, agregar 2 bultos y 3 unidades de otro producto.
4. Verificar subtotal en la barra inferior y en el carrito.
5. Cobrar efectivo con $10.000 y verificar vuelto.
6. Confirmar y verificar stock/venta en el backend.
7. Imprimir ticket en impresora BT; desconectar y verificar cola.
8. Repetir con transferencia y con cuenta corriente.
9. Forzar falta de stock y confirmar el 409 + “Confirmar igual”.
10. Cambiar de cliente con carrito cargado y verificar reprecio.
11. Cerrar ruta y verificar el resumen.
12. Probar en 360×800 y en 430×932, claro y oscuro.

---

## 11. Prompt para el agente frontend (copiar y pegar)

```text
Sos el agente de frontend de Apex Mayorista (Vue 3 + Vite + Tailwind + Pinia).

Tarea: implementar la pantalla móvil de AUTOVENTA descripta en
E:\PREVENTISTAS\apex-mayorista\PROMPT_AUTOVENTA_UI.md.

Contexto:
- El backend ya está listo y no se toca. No inventes endpoints ni cambies
  contratos. Los endpoints, payloads y errores están en el documento.
- La pantalla debe ser full-screen mobile-first (meta.bare) para el dueño que
  vende desde la camioneta con una impresora térmica Bluetooth 58 mm.
- Referencias de estilo y patrones: frontend/src/views/PedidoNuevoView.vue,
  frontend/src/views/HojaRutaView.vue, frontend/src/views/POSView.vue,
  frontend/src/components/layout/TicketModal.vue y los componentes de
  frontend/src/components/ui/.
- Usá el sistema de diseño existente (brand, dark mode, BaseModal, BaseButton,
  BaseInput, BaseSelect, BaseToggle, BaseBadge, BaseSkeleton, EmptyState,
  useToastStore, formatCurrency, formatDateTime).

Qué construir:
1. frontend/src/views/AutoventaView.vue: shell con header sticky (título,
   toggle de impresora, carrito con badge, menú), buscador superior sticky,
   barra de cliente sticky (siempre visible, cambiable), rail horizontal de
   categorías, barra de filtros/orden, grid de productos de 2 columnas a
   360 px, y barra inferior fija con ítems + subtotal + "Continuar".
2. Cards de producto con imagen/placeholder, precio unidad, precio bulto
   (si unidades_por_bulto > 1), stock, selector U/B y stepper de cantidad.
   Agregar/cambiar/quitar desde la misma pantalla, sin llamadas al backend.
3. Carrito full-screen con el selector de cliente arriba (cambiable), líneas
   con stepper/tacho, totales, medios de pago (efectivo con vuelto,
   transferencia, débito, crédito, QR/MP, cuenta corriente), pago mixto y
   confirmación.
4. Flujo de venta: POST /api/autoventa con idempotency_key; manejar 400, 409
   (warnings + forzar_stock), timeout (reintentar con la misma key) y éxito.
   Mandar lat/lng si se pueden capturar; si no, seguir sin coordenadas.
   Después de la venta: limpiar carrito y cliente, mantener la ruta.
5. Ruta/caja: GET /api/autoventa/ruta, iniciar con monto_inicial, cerrar con
   resumen y manejo del error de caja de sucursal cerrada.
6. Impresora: composable useBluetoothPrinter.js con Web Bluetooth + ESC/POS
   (32 caracteres, CP850, chunks de 120-180 bytes, cut), toggle persistente,
   hoja de conexión, prueba, cola en localStorage y reintento. Si falla la
   impresión, la venta no se pierde: se encola.
7. Cliente: barra sticky + sheet de búsqueda/alta. El alta inline solo para
   admin/encargado (el backend rechaza al preventista sin permiso). Al cambiar
   de cliente, recargar catálogo y repreciar el carrito; no vaciarlo.
8. Router y sidebar: agregar /autoventa (bare, mobile, roles admin/preventista)
   y el link en TheSidebar.

Reglas clave:
- Carrito 100% local: no existe endpoint de carrito. Se envía todo al confirmar.
- Los cobros deben sumar el total. En efectivo, "paga con" es solo para calcular
  el vuelto; el cobro enviado es el total.
- Cuenta corriente: sin cobros; avisar si supera el límite (el backend no
  bloquea).
- api.js ya desenvuelve data. Para el 409, leer err.data.detail.warnings.
- Catálogo y clientes: buscar/filtrar/ordenar/paginar en el servidor. No cargar
  todo ni filtrar solo lo visible. Usar api.getFull para leer total/page.
- No aplicar precios de oferta: el backend de autoventa usa precio de lista.
- Offline: las ventas se encolan con precios congelados e idempotencia; los
  clientes nuevos se encolan antes de la venta. No cerrar la ruta con pendientes.
- No agregar dependencias nuevas.
- Mobile-first real: 360 px, targets de 44 px, safe areas, dark mode,
  prefers-reduced-motion, sin alert/confirm nativos.

Entrega:
- Implementación completa y compilable.
- `cd frontend && npm run build` sin errores.
- Incluir `frontend/dist` en el commit (el repo lo versiona).
- Verificar manualmente en 360×800: iniciar ruta, elegir cliente, buscar,
  agregar por unidad y bulto, cambiar cantidades, cobrar efectivo/mixto/cta
  cte, confirmar, imprimir (o encolar), cambiar cliente con carrito y cerrar
  ruta.
- Reportar archivos creados/modificados, decisiones tomadas y cualquier
  limitación encontrada (por ejemplo, catálogo tope 200 o falta de imagen).
```

---

## 12. Notas finales / límites conocidos

- **Catálogo paginado:** no cargar todo. Buscar/filtrar/ordenar en el servidor y paginar. El endpoint devuelve `total`; usar `api.getFull` para no perderlo.
- **Clientes paginados:** búsqueda y filtro de zona en el servidor (`search`, `zona_id`, `sin_zona`, `page`). El código de cliente también se busca en el servidor.
- **Imágenes:** `imagen_url` puede venir `null`; usar placeholder. No hacer N+1.
- **Ofertas:** no hay precio de oferta en autoventa. No mostrar descuentos que el backend no cobra.
- **Alta de cliente:** el preventista sin permiso `gestionar_clientes` recibe 403. Mostrar la acción solo a admin/encargado.
- **Web Bluetooth:** solo Android Chrome/HTTPS. iOS no soporta. La conexión siempre requiere un gesto del usuario.
- **Venta offline:** implementada fase 1: cache en IndexedDB, cola en localStorage, precios congelados, clientes offline con idempotencia, ticket provisional y sync con `forzar_stock`. Limitaciones: el cache se actualiza a mano; la ruta debe seguir `EN_RUTA` al sincronizar; no hay descarte de ventas con error (se reintentan o se revisan).
- **Ticket:** interno, no fiscal. La boleta AFIP/PDF es otro flujo.
- **Sidebar configurado:** si la instalación tiene una configuración guardada, el link nuevo no aparece automáticamente; se agrega desde Ajustes. No sobrescribir la configuración existente.

---

## 13. Modo offline implementado (fase 1)

- **Preparar offline** (`store.prepararOffline`): descarga clientes, zonas, listas de precios, categorías, datos del negocio y el catálogo completo de cada lista usada por los clientes. Se guarda en IndexedDB (`frontend/src/services/offlineDb.js`) con fallback a localStorage.
- **Catálogo offline:** se cachea por lista de precios (`catalogo:<lista_id>` y `catalogo:default`); al seleccionar un cliente sin red se filtra/ordena/pagina sobre ese cache.
- **Clientes offline:** búsqueda sobre el cache + clientes encolados. El alta crea un cliente local (`local-<uuid>`, código `OFF-xxxxx`), con lista de precios, y encola la creación antes de la venta.
- **Cola de ventas** (`localStorage: apex-autoventa-cola`): payload completo con precios congelados, `reparto_id`, `idempotency_key`, `offline_sync=true`, `forzar_stock=true`, cobros y ticket provisional.
- **Ticket provisional:** número `OFF-xxxxx`, leyenda “PENDIENTE DE SINCRONIZAR”; se imprime por Bluetooth como cualquier ticket.
- **Sincronización:** al volver la red o con “Sincronizar” en la hoja de modo offline. Crea primero los clientes locales (idempotencia por `idempotency_key`) y después las ventas. Los reintentos usan la misma key (no duplican). Si el servidor rechaza una operación, queda en estado `REVISAR` con el error y se puede reintentar.
- **Stock:** las ventas offline se sincronizan con `forzar_stock=true`; si falta stock, se registran igual y se muestra un warning.
- **Cierre de ruta:** bloqueado si hay ventas offline sin sincronizar o si no hay conexión.
- **Limitaciones:** el cache se actualiza manualmente; si la ruta se cerró en otro dispositivo, la venta queda en revisión; no hay botón para descartar una venta (se reintenta o se corrige).

---

## 14. Bultos combinables (muchos-a-uno)

- **Modelo:** `grupos_bulto` (`nombre`, `unidades_por_bulto`, `activo`) y `productos.grupo_bulto_id`. Cada producto pertenece a un solo grupo; el stock sigue siendo por producto.
- **Gestión:** pantalla `/grupos-bulto` (admin/encargado): crear/editar/eliminar grupos y asignar productos en bloque con búsqueda. Endpoints `/api/grupos-bulto` y `/api/grupos-bulto/{id}/productos`.
- **Precio:** `precio_bulto_unidad = precio_bulto / unidades_por_bulto` de cada producto/lista. Los productos del grupo suman unidades; los bultos completos se prorratean entre las líneas (método proporcional) y se cobran a `precio_bulto_unidad`; el resto queda a precio unidad.
- **Regla:** bultos completos + resto a unidad.
- **Venta:** el descuento se guarda a nivel pedido/venta (`descuento`) con detalle JSON (`descuento_detalle`: grupo, unidades, bultos, monto). El ticket y la boleta muestran el descuento; el stock se descuenta por producto.
- **Catálogo:** las filas incluyen `grupo_bulto_id`, `grupo_bulto_nombre`, `grupo_bulto_unidades` y `precio_bulto_unidad`.
- **Autoventa UI:** los productos agrupados muestran “MIXTO” y no ofrecen venta por bulto individual; el carrito muestra el progreso del grupo (“X/N”, cuántos faltan) y el descuento. Al confirmar se usa el total con descuento.
- **Offline:** el cálculo se hace local con los precios cacheados; la venta encolada manda `descuento_bulto`/`descuento_detalle` y el backend los respeta con `offline_sync`.
- **Alcance:** integrado en Autoventa. POS/PedidoNuevo todavía no combinan grupos; el `bulto_service` y los campos de catálogo quedan listos para reutilizarlo.

