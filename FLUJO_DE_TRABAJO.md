# Flujo de trabajo recomendado — Apex Mayorista

Quién hace qué, en qué pantalla y cuándo pasa la posta al siguiente. Está pensado para **vender un día y entregar al siguiente**. Los horarios son una sugerencia.

Revisado contra la app el 22/12/2026. Incluye las correcciones del reparto de esa fecha, que tienen que estar instaladas en el servidor.

## El circuito

```mermaid
flowchart LR
    A["Preventista<br/>Nuevo Pedido"] --> B["Supervisor o administrativo<br/>Pipeline"]
    B --> C["Encargado de repartos<br/>Repartos"]
    C --> D["Repartidor<br/>Hoja de Ruta"]
    D --> E["Supervisor<br/>Arqueos y Caja"]
    D -. "entrega parcial" .-> C
```

| Etapa | Responsable | Pantalla | Termina cuando | El pedido queda |
|---|---|---|---|---|
| 1. Vender | Preventista | Nuevo Pedido | Confirmó el pedido con el cliente | Confirmado |
| 2. Revisar e imprimir | Supervisor o administrativo | Pipeline | Generó el PDF de pedidos | Preparado |
| 3. Armar y cargar | Encargado de repartos | Repartos | La camioneta salió | En ruta |
| 4. Entregar y cobrar | Repartidor | Hoja de Ruta | Ninguna parada queda pendiente | Entregado, Reprogramado o Rechazado |
| 5. Rendir y cerrar | Supervisor | Arqueos y Caja | Contó la plata y cerró la caja | — |

## Qué usuario darle a cada persona

| Persona | Rol en la app | Qué ve |
|---|---|---|
| Preventista | `preventista` | Sus propios pedidos, Pipeline, Autoventa |
| Quien revisa pedidos en la oficina | `administrativo` | Nuevo Pedido y Pipeline |
| Encargado de repartos | `encargado` | Pipeline, Repartos, Hoja de Ruta, Caja, Clientes |
| Repartidor (rutero) | `repartidor` | Hoja de Ruta, solo con sus repartos |
| Quien cuenta la plata | `cajero` o `encargado` | Arqueos y Caja |
| Supervisor o dueño | `admin` | Todo |

Un usuario por persona, sin compartir: así se sabe quién vendió, quién entregó y quién rindió. Si uno mismo prepara la carga y recibe la plata, conviene que otro controle la rendición.

## Preparación, una sola vez

- **Zonas:** crear las zonas de reparto.
- **Clientes:** cargar zona, día de visita, dirección, teléfono y límite de crédito. Un cliente **sin zona no aparece** al armar repartos.
- **Usuarios:** crear uno por persona con el rol de la tabla.
- **Productos:** revisar stock y unidades por bulto.

## 1. Preventista: levantar pedidos

**Pantalla:** Nuevo Pedido, en el celular. **Horario sugerido:** 8 a 16 h.

1. Elegir el cliente y mirar cuánto debe.
2. Cargar los productos por unidad o por bulto.
3. Elegir la condición: contra entrega, cuenta corriente o anticipado. Si paga antes, el encargado lo anota en *Pipeline → pedido → Registrar pago*.
4. Repasar el total con el cliente y **confirmar**. Se le puede mandar por WhatsApp.
5. Si no compró, registrar la visita con el motivo (ausente, cerrado, sin plata, precio alto).

**Si aparece un aviso** de stock o de límite de crédito, no usar "Confirmar igual" por cuenta propia. Tocar "Volver": el pedido queda en *Nuevos* y lo decide el supervisor.

**Señal:** Nuevo Pedido necesita conexión. En zonas sin señal conviene Autoventa, que guarda en el teléfono y también permite tomar solo el pedido.

**Antes de irse:** en Pipeline, filtro *Míos*, revisar que en *Nuevos* solo queden los que esperan una decisión.

### Si además vende con mercadería en la camioneta

**Pantalla:** Autoventa.

1. Con Wi-Fi, antes de salir, descargar el catálogo desde *Modo offline*.
2. Iniciar la ruta del día y cargar el cambio inicial.
3. En cada venta, separar lo que se entrega ahora de lo que queda pedido.
4. Al volver, sincronizar y cerrar la ruta **junto a quien recibe la plata**. No deja cerrar sin conexión o con ventas sin sincronizar. Si quedó una ruta de otro día, la pantalla lo avisa: hay que cerrarla antes de empezar la nueva.

Lo que queda solo pedido entra al Pipeline como Confirmado y sigue el camino normal.

## 2. Oficina: revisar e imprimir

**Pantalla:** Pipeline. **Horario sugerido:** 16 a 18 h, con un horario de corte fijo.

1. Resolver la columna *Nuevos*: confirmar, corregir o descartar. "Confirmar solo stock disponible" ayuda cuando son muchos.
2. En *Confirmados*, generar **PDF pedidos + resumen**. El resumen dice qué juntar en el depósito. Salen dos por hoja A4: imprimir al 100 % y cortar por la línea del medio.
3. Verificar que el PDF se descargó: al generarlo, los pedidos pasan solos a *Preparado*. Si falló o se perdió un papel, usar **Volver a imprimir** desde la columna *Preparado* o desde el detalle del pedido.

**No saltear el PDF.** Un pedido Preparado aparece en Repartos cualquier día. Uno Confirmado se arma solo si la fecha del reparto cae en el día de visita del cliente, así que al entregar al día siguiente habría que agregarlo a mano. Si el pedido tiene fecha de entrega, manda esa fecha.

Los pedidos que entran después del corte van al reparto siguiente.

## 3. Encargado de repartos: armar y cargar

**Pantalla:** Repartos. **Horario sugerido:** armar a las 18 h, cargar a las 7 h.

1. Elegir la **fecha en que sale** el reparto, la zona y el repartidor.
2. Tocar *Armar automático*. Las paradas salen en el orden que el repartidor hizo en los repartos anteriores de la zona. Revisar los clientes marcados como nuevos y acomodarlos con las flechas si hace falta. La primera vez en una zona todavía no hay recorrido aprendido: se ordena a mano.
3. Revisar *Pedidos pendientes*: muestra lo que no entró solo y por qué (otra fecha, otro día de visita, cliente sin zona).
4. Pasar a **EN_PREPARACION**. Avisa si falta stock.
5. Imprimir el *Consolidado de carga* y los *Remitos*, que salen en el orden de las paradas. Juntar la mercadería. La columna *Falta* tiene que quedar en cero, o hay que quitar o ajustar pedidos.
6. Contar la carga con el repartidor y pasar a **CARGADO**. Para cambiar pedidos después de esto hay que volver a preparación.
7. Al salir, pasar a **EN_RUTA**. Eso habilita las entregas y abre la caja del reparto.

Si quedaron repartos *sin terminar de otros días*, cambiarles la fecha o descartarlos.

**Ahí termina su parte.** El reparto se cierra solo cuando se rinde la plata en Arqueos y Caja. Si salió sin repartidor asignado, todavía se puede elegir ahí mismo.

## 4. Repartidor: entregar y cobrar

**Pantalla:** Hoja de Ruta, en el celular. Necesita señal para confirmar cada entrega.

En cada parada:

1. *Ir* abre el mapa.
2. *Entregar* abre los productos del pedido.
3. Si falta algo, bajar la cantidad de ese producto. El monto a cobrar se recalcula solo, con las promociones incluidas.
4. Elegir el medio: efectivo, transferencia o cheque.
5. Pedir la firma, sacar foto si hace falta y confirmar **en el momento**, no al final del día.

El sistema aprende el recorrido de la zona del orden en que se confirman las entregas. Si se cargan todas juntas al volver, ese día no enseña nada.

| Qué pasó | Qué hacer |
|---|---|
| Recibió todo y pagó | *Confirmar entrega* |
| Recibió una parte | Ajustar cantidades, *Confirmar entrega*. El resto queda reprogramado |
| Es cuenta corriente | *Confirmar entrega*. Suma a su saldo. Si paga algo en el momento, anotarlo en *Cobrado* |
| Paga con dos medios | *Paga con dos medios* y repartir el monto |
| No quiso el pedido | *Rechazado* |
| Estaba cerrado o ausente | *Reprogramar*. No se vende ni se cobra nada y el pedido queda para otro reparto |
| Ya había pagado o dejó una seña | La app lo descuenta y muestra solo lo que falta cobrar. Si dice que no hay pago registrado, cobrar o consultar a la oficina |
| No pagó, o pagó menos | Consultar al supervisor si se deja la mercadería. Si autoriza, poner lo que pagó de verdad (o 0): la diferencia queda como deuda en su cuenta |

**Al volver:** ninguna parada pendiente. Entregar la mercadería que volvió, el efectivo, los cheques y los comprobantes. **No tocar "Cerrar reparto y rendir"**: conviene que lo haga quien cuenta la plata.

## 5. Supervisor: cierre del día

**Horario sugerido:** 18 a 19 h.

**Arqueos y Caja**

1. Con la caja central abierta, ir a *Cajas en la calle*.
2. Por cada persona, contar el efectivo y compararlo con lo que indica la app, sumando el cambio inicial si tenía. Revisar también transferencias y cheques.
3. Si coincide, tocar **Rendir**. Si no, aclararlo antes: al rendir, la app registra lo que **debería** haber, no lo que se contó.
4. Cuando no quede ninguna sin rendir, hacer el arqueo y cerrar la caja. La app no deja cerrarla antes.

**Mercadería que volvió:** contarla contra los rechazos y parciales. Lo no entregado nunca se descontó del stock, así que **no hay que volver a sumarlo**. Lo roto o vencido sí se ajusta.

**Dashboard, cinco minutos**

- Vendido y cobrado del día, y avisos.
- Rutas: que no quede ninguna abierta.
- Preventistas: pedidos de cada uno y motivos de no compra.
- Reposición: qué comprar.

**Pipeline:** mirar *Atrasados* y que no queden pedidos en *Nuevos*.

**Una vez por semana:** Pedidos Colgados, saldos en Clientes y Ctas. Ctes, y Reportes.

## Qué pasa con lo que no se entregó

- **Reprogramado** (cliente ausente o entrega parcial): lo pendiente vuelve a *Pedidos pendientes* de Repartos cuando la fecha del reparto coincide con el **día de visita** del cliente. No sale en el PDF de pedidos.
- **Rechazado:** termina ahí. Si el cliente lo quiere después, se carga un pedido nuevo.
- **Pedido en un reparto activo:** no se puede anular desde Pipeline. Primero hay que quitarlo en Repartos.

## Reglas que sostienen el circuito

1. Lo que no está en la app no se entrega.
2. Cada etapa se cierra antes de pasar a la siguiente.
3. Sin PDF no hay carga, y sin conteo no hay salida.
4. La entrega se confirma en la puerta del cliente.
5. La plata la cuenta alguien distinto del que la cobró.
6. No queda ninguna caja en la calle de un día para otro.

## A tener en cuenta

- Dejar mercadería sin cobrar suma deuda aunque el cliente supere su límite de crédito: la app no lo impide. Por eso lo decide el supervisor.
- Un pedido anticipado sin el pago registrado aparece para cobrar en la puerta.
- Al rendir no se puede cargar una diferencia entre lo contado y lo esperado.

## A definir con la distribuidora

- ¿Se entrega al día siguiente o en días fijos por zona?
- ¿Cuál es el horario de corte?
- ¿Quién autoriza pasar el límite de crédito?
- ¿Se deja mercadería a quien no paga en el momento?
- ¿Quién recibe la plata, y quién lo reemplaza?
