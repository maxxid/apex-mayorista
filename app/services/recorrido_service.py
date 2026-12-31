"""Recorrido aprendido por zona.

El orden de las paradas lo enseña el repartidor: cada entrega guarda la hora y,
con los últimos repartos de la zona, se arma el recorrido habitual. Nadie lo
carga a mano. A los clientes nuevos se los ubica donde menos desvían.

- El primer recorrido marca la base. Un día distinto no lo cambia: hace falta
  que la mayoría de los recorridos coincida en el orden nuevo.
- No se guarda el recorrido: se calcula de los repartos, así nunca queda
  desactualizado respecto de lo que pasó en la calle.
"""

from math import asin, cos, radians, sin, sqrt
from statistics import median
from typing import Dict, List, Optional, Tuple

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.cliente import Cliente
from app.models.pedido import Pedido
from app.models.reparto import Reparto, RepartoPedido
from app.services.config_service import get_config

RECORRIDOS_A_MIRAR = 6
# Entregas cargadas todas juntas al final del día no dicen nada del recorrido.
SEGUNDOS_MINIMOS_ENTRE_PARADAS = 60
# Reprogramar no cuenta: muchas veces se marca al volver y no en la puerta.
ESTADOS_VISITADOS = ("ENTREGADO", "PARCIAL", "RECHAZADO")

APRENDIDO, UBICADO, SIN_DATO = "APRENDIDO", "UBICADO", "SIN_DATO"
OPTIMIZADO = "OPTIMIZADO"
CERCANIA, SIN_DATOS = "CERCANIA", "SIN_DATOS"
# Arriba de esto la búsqueda exhaustiva de 2-opt se vuelve pesada y no aporta
# tanto: las zonas reales suelen tener bastante menos paradas.
MAX_PARADAS_DOS_OPT = 60
INICIO_RUTA = "__inicio__"  # nodo ficticio del depósito dentro de la matriz de distancias
Punto = Tuple[float, float]


def recorridos_hechos(
    db: Session, zona_id: int, excluir_reparto_id: Optional[int] = None
) -> List[List[int]]:
    """Últimos recorridos de la zona, del más viejo al más nuevo, como listas de clientes."""
    ids = (
        db.query(Reparto.id)
        .join(RepartoPedido, RepartoPedido.reparto_id == Reparto.id)
        .filter(
            Reparto.zona_id == zona_id,
            or_(Reparto.origen.is_(None), Reparto.origen != "AUTOVENTA"),
            RepartoPedido.entregado_en.isnot(None),
            RepartoPedido.estado_entrega.in_(ESTADOS_VISITADOS),
        )
    )
    if excluir_reparto_id is not None:
        ids = ids.filter(Reparto.id != excluir_reparto_id)
    # Se piden de más porque algunos se descartan por no ser confiables.
    ids = [r[0] for r in ids.distinct().order_by(Reparto.fecha.desc(), Reparto.id.desc())
           .limit(RECORRIDOS_A_MIRAR * 3)]

    recorridos = []
    for reparto_id in ids:
        visitas = (
            db.query(Pedido.cliente_id, RepartoPedido.entregado_en)
            .join(Pedido, Pedido.id == RepartoPedido.pedido_id)
            .filter(
                RepartoPedido.reparto_id == reparto_id,
                RepartoPedido.entregado_en.isnot(None),
                RepartoPedido.estado_entrega.in_(ESTADOS_VISITADOS),
            )
            .order_by(RepartoPedido.entregado_en, RepartoPedido.id)
            .all()
        )
        primera: Dict[int, object] = {}
        for cliente_id, hora in visitas:  # dos pedidos del mismo cliente: una parada
            primera.setdefault(cliente_id, hora)
        horas = list(primera.values())
        if len(horas) < 2:
            continue
        saltos = [(b - a).total_seconds() for a, b in zip(horas, horas[1:])]
        if median(saltos) < SEGUNDOS_MINIMOS_ENTRE_PARADAS:
            continue
        recorridos.append(list(primera))
        if len(recorridos) == RECORRIDOS_A_MIRAR:
            break
    return recorridos[::-1]


def orden_habitual(recorridos: List[List[int]]) -> List[int]:
    """Combina los recorridos en un solo orden, respetando a la mayoría."""
    orden: List[int] = []
    antes: Dict[Tuple[int, int], int] = {}
    for recorrido in recorridos:
        for i, cliente in enumerate(recorrido):
            for siguiente in recorrido[i + 1:]:
                antes[(cliente, siguiente)] = antes.get((cliente, siguiente), 0) + 1
            if cliente in orden:
                continue
            if i:  # aparece por primera vez: va detrás de quien lo precedió
                orden.insert(orden.index(recorrido[i - 1]) + 1, cliente)
            else:
                conocido = next((c for c in recorrido if c in orden), None)
                orden.insert(orden.index(conocido) if conocido is not None else len(orden), cliente)

    # Mueve cada cliente al lugar que menos contradice lo visto. Con empate se
    # queda donde está, así manda el recorrido más viejo hasta que haya mayoría.
    for _ in range(5):
        movio = False
        for cliente in list(orden):
            actual = orden.index(cliente)
            resto = orden[:actual] + orden[actual + 1:]
            costo = sum(antes.get((otro, cliente), 0) for otro in resto)
            costos = [costo]
            for otro in resto:
                costo += antes.get((cliente, otro), 0) - antes.get((otro, cliente), 0)
                costos.append(costo)
            if min(costos) < costos[actual]:
                mejor = min(costos)
                destino = min((i for i, c in enumerate(costos) if c == mejor),
                              key=lambda i: abs(i - actual))
                resto.insert(destino, cliente)
                orden = resto
                movio = True
        if not movio:
            break
    return orden


def _punto(lat, lng) -> Optional[Punto]:
    if lat is None or lng is None or (abs(lat) < 0.01 and abs(lng) < 0.01):
        return None
    return float(lat), float(lng)


def deposito(db: Session) -> Optional[Punto]:
    """Coordenadas del depósito configuradas en Ajustes, si están cargadas."""
    lat = get_config(db, "deposito_lat")
    lng = get_config(db, "deposito_lng")
    if not lat or not lng:
        return None
    try:
        return _punto(float(lat), float(lng))
    except (TypeError, ValueError):
        return None


def ubicaciones(db: Session, cliente_ids) -> Dict[int, Punto]:
    """Ubicación de cada cliente: la de su ficha o, si falta, la última conocida.

    Sirven la de una entrega anterior y la del pedido tomado en el local; la de
    un pedido telefónico no, porque es la de quien atendió.
    """
    ids = list(set(cliente_ids))
    if not ids:
        return {}
    puntos: Dict[int, Punto] = {}

    def anotar(filas):
        for cliente_id, lat, lng in filas:
            punto = _punto(lat, lng)
            if punto and cliente_id not in puntos:
                puntos[cliente_id] = punto

    anotar(db.query(Cliente.id, Cliente.lat, Cliente.lng).filter(Cliente.id.in_(ids)))
    if len(puntos) < len(ids):
        anotar(
            db.query(Pedido.cliente_id, RepartoPedido.lat_entrega, RepartoPedido.lng_entrega)
            .join(Pedido, Pedido.id == RepartoPedido.pedido_id)
            .filter(
                Pedido.cliente_id.in_(ids),
                RepartoPedido.lat_entrega.isnot(None),
                RepartoPedido.estado_entrega.in_(ESTADOS_VISITADOS),
            )
            .order_by(RepartoPedido.id.desc())
        )
    if len(puntos) < len(ids):
        anotar(
            db.query(Pedido.cliente_id, Pedido.lat_captura, Pedido.lng_captura)
            .filter(
                Pedido.cliente_id.in_(ids),
                Pedido.lat_captura.isnot(None),
                or_(Pedido.origen.is_(None), Pedido.origen != "TELEFONO"),
            )
            .order_by(Pedido.id.desc())
        )
    return puntos


def distancia_km(a: Punto, b: Punto) -> float:
    lat1, lng1, lat2, lng2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * 6371 * asin(min(1.0, sqrt(h)))


def _insertar_cerca(orden: List[int], cliente_id: int, puntos: Dict[int, Punto]) -> bool:
    """Mete al cliente entre las dos paradas donde menos desvía."""
    nuevo = puntos.get(cliente_id)
    ubicados = [c for c in orden if c in puntos]
    if nuevo is None or not ubicados:
        return False
    opciones = [(distancia_km(nuevo, puntos[ubicados[0]]), orden.index(ubicados[0]))]
    for a, b in zip(ubicados, ubicados[1:]):
        desvio = (distancia_km(puntos[a], nuevo) + distancia_km(nuevo, puntos[b])
                  - distancia_km(puntos[a], puntos[b]))
        opciones.append((desvio, orden.index(a) + 1))
    opciones.append((distancia_km(puntos[ubicados[-1]], nuevo), orden.index(ubicados[-1]) + 1))
    orden.insert(min(opciones)[1], cliente_id)
    return True


def _combinar_aprendido(db: Session, actuales: List[int], recorridos: List[List[int]]) -> Tuple[List[int], Dict[int, str]]:
    """Mezcla el orden habitual de la zona con los clientes nuevos."""
    habitual = orden_habitual(recorridos)
    presentes = set(actuales)
    origen = {c: APRENDIDO for c in habitual if c in presentes}
    nuevos = [c for c in actuales if c not in origen]
    # Se ubican contra el recorrido completo de la zona, no solo contra quienes
    # tienen pedido hoy: hay más referencias para decidir el lugar.
    orden = list(habitual)
    if nuevos:
        puntos = ubicaciones(db, orden + nuevos)
        al_final = []
        for cliente_id in nuevos:
            if _insertar_cerca(orden, cliente_id, puntos):
                origen[cliente_id] = UBICADO
            else:
                origen[cliente_id] = SIN_DATO
                al_final.append(cliente_id)
        orden += al_final
    return [c for c in orden if c in presentes], origen


# ── Mejor recorrido para una zona sin historia (o para mejorarlo) ───────────
# Sin coordenadas de depósito, se busca el camino abierto más corto entre las
# paradas: vecino más cercano desde cada inicio posible y después 2-opt. Es una
# heurística, no la ruta exacta de calles, pero evita cruzar la ciudad ida y
# vuelta cuando la zona todavía no tiene recorrido aprendido.

def _matriz_distancias(ids: List[int], puntos: Dict[int, Punto]) -> List[List[float]]:
    return [[distancia_km(puntos[a], puntos[b]) for b in ids] for a in ids]


def _vecino_mas_cercano(inicio: int, dist: List[List[float]]) -> List[int]:
    n = len(dist)
    usados = [False] * n
    orden = [inicio]
    usados[inicio] = True
    actual = inicio
    for _ in range(n - 1):
        mejor, mejor_d = -1, float("inf")
        fila = dist[actual]
        for j in range(n):
            if not usados[j] and fila[j] < mejor_d:
                mejor, mejor_d = j, fila[j]
        orden.append(mejor)
        usados[mejor] = True
        actual = mejor
    return orden


def _costo_orden(orden: List[int], dist: List[List[float]]) -> float:
    return sum(dist[a][b] for a, b in zip(orden, orden[1:]))


def _dos_opt(orden: List[int], dist: List[List[float]]) -> List[int]:
    """Invierte tramos mientras el camino abierto se acorte."""
    n = len(orden)
    if n < 4:
        return orden
    mejora = True
    vueltas = 0
    while mejora and vueltas < 100:
        mejora = False
        vueltas += 1
        for i in range(1, n - 1):
            for j in range(i + 1, n):
                a, b = orden[i - 1], orden[i]
                c = orden[j]
                d = orden[j + 1] if j + 1 < n else None
                antes = dist[a][b] + (dist[c][d] if d is not None else 0.0)
                despues = dist[a][c] + (dist[b][d] if d is not None else 0.0)
                if despues + 1e-9 < antes:
                    orden[i:j + 1] = reversed(orden[i:j + 1])
                    mejora = True
    return orden


def _optimizar_por_cercania(
    actuales: List[int], puntos: Dict[int, Punto], inicio: Optional[Punto] = None,
) -> Tuple[List[int], Dict[int, str]]:
    ubicados = [c for c in actuales if c in puntos]
    sin_dato = [c for c in actuales if c not in puntos]
    origen = {c: OPTIMIZADO for c in ubicados}
    origen.update({c: SIN_DATO for c in sin_dato})
    if not ubicados:
        return sin_dato, origen

    if inicio is not None:
        # El depósito es la primera parada fija; el recorrido sigue abierto y
        # termina en el último cliente (no vuelve).
        ids = [INICIO_RUTA] + ubicados
        puntos_red = {**puntos, INICIO_RUTA: inicio}
        dist = _matriz_distancias(ids, puntos_red)
        ruta = _vecino_mas_cercano(0, dist)
        if len(ids) <= MAX_PARADAS_DOS_OPT + 1:
            ruta = _dos_opt(ruta, dist)
        return [ubicados[i - 1] for i in ruta[1:]] + sin_dato, origen

    if len(ubicados) <= 2:
        return ubicados + sin_dato, origen

    dist = _matriz_distancias(ubicados, puntos)
    mejor, mejor_costo = None, float("inf")
    for arranque in range(len(ubicados)):
        ruta = _vecino_mas_cercano(arranque, dist)
        costo = _costo_orden(ruta, dist)
        if costo < mejor_costo - 1e-9:
            mejor, mejor_costo = ruta, costo
    if len(ubicados) <= MAX_PARADAS_DOS_OPT:
        mejor = _dos_opt(mejor, dist)
    return [ubicados[i] for i in mejor] + sin_dato, origen


def _distancia_entre_paradas(
    clientes: List[int], puntos: Dict[int, Punto], inicio: Optional[Punto] = None,
) -> float:
    ubicados = [c for c in clientes if c in puntos]
    if not ubicados:
        return 0.0
    total = distancia_km(inicio, puntos[ubicados[0]]) if inicio is not None else 0.0
    total += sum(distancia_km(puntos[a], puntos[b]) for a, b in zip(ubicados, ubicados[1:]))
    return round(total, 1)


def planificar(
    db: Session,
    cliente_ids: List[int],
    zona_id: Optional[int] = None,
    excluir_reparto_id: Optional[int] = None,
    inicio: Optional[Punto] = None,
) -> dict:
    """Mejor orden conocido para estos clientes.

    - Con recorrido aprendido en la zona: manda lo aprendido y los clientes
      nuevos se insertan donde menos desvían (igual que siempre).
    - Sin historia: se ordena por cercanía con coordenadas (vecino más cercano
      + 2-opt). Si hay depósito configurado, sale de ahí; termina en el último
      cliente. Los clientes sin ubicación van al final.
    - ``metodo`` dice cuál se usó: APRENDIDO, CERCANIA o SIN_DATOS.
    """
    actuales: List[int] = []
    for cliente_id in cliente_ids:
        if cliente_id is not None and cliente_id not in actuales:
            actuales.append(cliente_id)
    if not actuales:
        return {
            "clientes": [], "origen": {}, "recorridos": 0, "metodo": SIN_DATOS,
            "distancia_km": 0.0, "con_ubicacion": 0, "sin_ubicacion": 0,
            "ubicados": [], "con_deposito": False,
        }

    punto_inicio = inicio if inicio is not None else deposito(db)
    recorridos = recorridos_hechos(db, zona_id, excluir_reparto_id=excluir_reparto_id) if zona_id else []
    puntos = ubicaciones(db, actuales)
    if recorridos:
        clientes, origen = _combinar_aprendido(db, actuales, recorridos)
        metodo = APRENDIDO
    else:
        clientes, origen = _optimizar_por_cercania(actuales, puntos, punto_inicio)
        metodo = CERCANIA if any(c in puntos for c in actuales) else SIN_DATOS
    return {
        "clientes": clientes,
        "origen": origen,
        "recorridos": len(recorridos),
        "metodo": metodo,
        "distancia_km": _distancia_entre_paradas(clientes, puntos, punto_inicio),
        "con_ubicacion": sum(1 for c in actuales if c in puntos),
        "sin_ubicacion": sum(1 for c in actuales if c not in puntos),
        "ubicados": [c for c in actuales if c in puntos],
        "con_deposito": punto_inicio is not None,
    }


def mejorar(db: Session, reparto: Reparto) -> dict:
    """Aplica el mejor orden al reparto (aprendido o por cercanía)."""
    paradas = sorted(reparto.pedidos, key=lambda rp: (rp.orden or 0, rp.id))
    actuales = list(dict.fromkeys(rp.pedido.cliente_id for rp in paradas if rp.pedido))
    plan = planificar(db, actuales, zona_id=reparto.zona_id, excluir_reparto_id=reparto.id)
    lugar = {c: i for i, c in enumerate(plan["clientes"])}
    ordenadas = sorted(
        paradas,
        key=lambda rp: (
            lugar.get(rp.pedido.cliente_id if rp.pedido else None, len(lugar)),
            rp.orden or 0, rp.id,
        ),
    )
    if [rp.id for rp in ordenadas] != [rp.id for rp in paradas]:
        for i, rp in enumerate(ordenadas, start=1):
            rp.orden = i
        db.commit()
        db.refresh(reparto)
    return plan


def mejorar_pendientes(db: Session, reparto: Reparto, inicio: Optional[Punto] = None) -> Tuple[dict, bool]:
    """Reordena las paradas pendientes del reparto sin mover las ya visitadas."""
    paradas = sorted(reparto.pedidos, key=lambda rp: (rp.orden or 0, rp.id))
    pendientes = [rp for rp in paradas if (rp.estado_entrega or "PENDIENTE") == "PENDIENTE"]
    actuales = list(dict.fromkeys(rp.pedido.cliente_id for rp in pendientes if rp.pedido))
    plan = planificar(db, actuales, zona_id=reparto.zona_id, excluir_reparto_id=reparto.id, inicio=inicio)
    lugar = {c: i for i, c in enumerate(plan["clientes"])}
    ordenadas = sorted(
        pendientes,
        key=lambda rp: (
            lugar.get(rp.pedido.cliente_id if rp.pedido else None, len(lugar)),
            rp.orden or 0, rp.id,
        ),
    )
    cambio = [rp.id for rp in ordenadas] != [rp.id for rp in pendientes]
    if cambio:
        slots = [i for i, rp in enumerate(paradas) if (rp.estado_entrega or "PENDIENTE") == "PENDIENTE"]
        for slot, rp in zip(slots, ordenadas):
            paradas[slot] = rp
        for i, rp in enumerate(paradas, start=1):
            rp.orden = i
        db.commit()
        db.refresh(reparto)
    return plan, cambio


def sugerir(db: Session, reparto: Reparto) -> Optional[dict]:
    """Orden sugerido para el reparto. ``None`` si no tiene zona.

    ``recorridos`` es de cuántos repartos se aprendió: con 0 no hay nada que
    sugerir y se respeta el orden que ya tiene (el armado por cercanía se hace
    aparte con ``mejorar``).
    """
    if not reparto.zona_id:
        return None
    paradas = sorted(reparto.pedidos, key=lambda rp: (rp.orden or 0, rp.id))
    actuales = list(dict.fromkeys(rp.pedido.cliente_id for rp in paradas if rp.pedido))
    recorridos = recorridos_hechos(db, reparto.zona_id, excluir_reparto_id=reparto.id)
    if not recorridos:
        return {"recorridos": 0, "clientes": actuales, "origen": {}}
    clientes, origen = _combinar_aprendido(db, actuales, recorridos)
    return {"recorridos": len(recorridos), "clientes": clientes, "origen": origen}


def ordenar(db: Session, reparto: Reparto) -> Optional[dict]:
    """Aplica el orden sugerido a las paradas del reparto."""
    sugerido = sugerir(db, reparto)
    if not sugerido or not sugerido["recorridos"]:
        return sugerido
    lugar = {c: i for i, c in enumerate(sugerido["clientes"])}
    paradas = sorted(
        reparto.pedidos,
        key=lambda rp: (lugar.get(rp.pedido.cliente_id if rp.pedido else None, len(lugar)),
                        rp.orden or 0, rp.id),
    )
    for i, rp in enumerate(paradas, start=1):
        rp.orden = i
    db.commit()
    db.refresh(reparto)
    return sugerido


def sigue_lo_sugerido(db: Session, reparto: Reparto) -> bool:
    """False si alguien acomodó las paradas a mano: ese orden no se toca solo."""
    if reparto.estado not in ("PLANIFICADO", "EN_PREPARACION"):
        return False
    sugerido = sugerir(db, reparto)
    if not sugerido:
        return False
    paradas = sorted(reparto.pedidos, key=lambda rp: (rp.orden or 0, rp.id))
    actuales = list(dict.fromkeys(rp.pedido.cliente_id for rp in paradas if rp.pedido))
    return actuales == sugerido["clientes"]
