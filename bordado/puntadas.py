"""Generación de puntadas a partir de polígonos (todo en milímetros).

- tatami_fill: relleno por líneas paralelas con puntadas escalonadas.
- run_along:   puntada recta (pespunte) a lo largo de una línea.
- desplazamiento: recorrido escondido entre tramos (por dentro o por el borde).
"""
from __future__ import annotations

import math

import numpy as np
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Point, Polygon
from shapely.ops import substring


def _lineas(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, LineString):
        return [geom]
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, LineString)]


def run_along(coords, largo=2.5, cerrado=False, esquina_grados=40):
    """Pespunte: divide la línea en puntadas de ~`largo` respetando esquinas."""
    pts = [tuple(map(float, p)) for p in coords]
    if cerrado and pts[0] != pts[-1]:
        pts.append(pts[0])
    if len(pts) < 2:
        return pts
    # Cortar en esquinas pronunciadas para no redondearlas.
    tramos, actual = [], [pts[0]]
    for i in range(1, len(pts) - 1):
        actual.append(pts[i])
        v1 = np.subtract(pts[i], pts[i - 1])
        v2 = np.subtract(pts[i + 1], pts[i])
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 > 1e-9 and n2 > 1e-9:
            ang = math.degrees(math.acos(np.clip(np.dot(v1, v2) / (n1 * n2), -1, 1)))
            if ang > esquina_grados:
                tramos.append(actual)
                actual = [pts[i]]
    actual.append(pts[-1])
    tramos.append(actual)

    salida = [pts[0]]
    for t in tramos:
        linea = LineString(t)
        L = linea.length
        if L < 1e-6:
            continue
        n = max(1, math.ceil(L / largo))
        for i in range(1, n + 1):
            salida.append(linea.interpolate(i * L / n).coords[0])
    return _quitar_cortas(salida, 0.3)


def _quitar_cortas(pts, minimo):
    if not pts:
        return pts
    out = [pts[0]]
    for p in pts[1:]:
        if math.dist(p, out[-1]) >= minimo:
            out.append(p)
    if len(pts) > 1 and out[-1] != pts[-1]:
        out[-1] = pts[-1]  # conservar el punto final exacto
    return out


def desplazamiento(poly, a, b, largo=3.0, max_borde_mm=60.0):
    """Camino de puntadas de a hacia b sin salir de la forma, o None (= saltar)."""
    if math.dist(a, b) < 0.3:
        return [b]
    recta = LineString([a, b])
    if math.dist(a, b) <= 2.0 and poly.buffer(0.25).contains(recta):
        return run_along([a, b], largo)[1:]
    # Preferir el borde: queda tapado por el relleno vecino y no cruza lo ya bordado.
    pa, pb = Point(a), Point(b)
    for anillo in [poly.exterior, *poly.interiors]:
        if anillo.distance(pa) > 0.6 or anillo.distance(pb) > 0.6:
            continue
        L = anillo.length
        d0, d1 = anillo.project(pa), anillo.project(pb)
        adelante = (d1 - d0) % L
        if min(adelante, L - adelante) > max_borde_mm:
            continue
        if adelante <= L - adelante:
            cam = _sub_anillo(anillo, d0, d1)
        else:
            cam = _sub_anillo(anillo, d1, d0)[::-1]
        return run_along([a, *cam, b], largo)[1:]
    if poly.buffer(0.25).contains(recta):
        return run_along([a, b], largo)[1:]
    return None


def _sub_anillo(anillo, d0, d1):
    L = anillo.length
    if d0 <= d1:
        return list(substring(anillo, d0, d1).coords)
    return list(substring(anillo, d0, L).coords) + list(substring(anillo, 0, d1).coords)


def _rotar_pts(pts, grados):
    t = math.radians(grados)
    c, s = math.cos(t), math.sin(t)
    return [(x * c - y * s, x * s + y * c) for x, y in pts]


def tatami_fill(poly: Polygon, angulo=45.0, separacion=0.4, largo=3.0, escalon=3):
    """Relleno tatami. Devuelve tramos (listas de puntos) en orden de bordado."""
    rot = affinity.rotate(poly, -angulo, origin=(0, 0))
    minx, miny, maxx, maxy = rot.bounds
    filas = []  # (indice_global, y, [[x0, x1], ...])
    j = math.ceil(miny / separacion)
    while j * separacion < maxy:
        y = j * separacion
        corte = rot.intersection(LineString([(minx - 1, y), (maxx + 1, y)]))
        segs = []
        for g in _lineas(corte):
            xs = [c[0] for c in g.coords]
            if max(xs) - min(xs) > 0.25:
                segs.append([min(xs), max(xs)])
        filas.append((j, y, sorted(segs)))
        j += 1

    # Agrupar segmentos de filas consecutivas que se tocan en "bloques" continuos.
    usado = [[False] * len(f[2]) for f in filas]
    bloques = []
    for r in range(len(filas)):
        for k in range(len(filas[r][2])):
            if usado[r][k]:
                continue
            usado[r][k] = True
            bloque = [(r, k)]
            cx0, cx1 = filas[r][2][k]
            rr = r + 1
            while rr < len(filas):
                sig = next((kk for kk, (a, b) in enumerate(filas[rr][2])
                            if not usado[rr][kk] and a < cx1 and b > cx0), None)
                if sig is None:
                    break
                usado[rr][sig] = True
                bloque.append((rr, sig))
                cx0, cx1 = filas[rr][2][sig]
                rr += 1
            bloques.append(bloque)

    # Puntadas de cada bloque (ida y vuelta, escalonadas para no formar surcos).
    tramos = []
    for bloque in bloques:
        pts = []
        for i, (r, k) in enumerate(bloque):
            jg, y, segs = filas[r]
            x0, x1 = segs[k]
            desfase = (jg % escalon) * largo / escalon
            xs = [x0]
            g = math.ceil((x0 - desfase) / largo) * largo + desfase
            while g < x1:
                if g - x0 > 0.5 and x1 - g > 0.5:
                    xs.append(g)
                g += largo
            xs.append(x1)
            if i % 2:
                xs.reverse()
            fila = [(x, y) for x in xs]
            if pts and math.dist(pts[-1], fila[0]) > largo:
                pts += run_along([pts[-1], fila[0]], largo)[1:-1]
            pts += fila
        tramos.append(_rotar_pts(pts, angulo))
    return tramos


def ordenar_y_unir(poly, tramos, inicio=None, largo_desp=3.0):
    """Ordena tramos por cercanía y los une por dentro; devuelve tramos finales."""
    pendientes = [t for t in tramos if len(t) >= 2]
    resultado = []
    actual = inicio
    while pendientes:
        if actual is None:
            idx, invertir = 0, False
        else:
            mejor = None
            for i, t in enumerate(pendientes):
                for inv, p in ((False, t[0]), (True, t[-1])):
                    d = math.dist(actual, p)
                    if mejor is None or d < mejor[0]:
                        mejor = (d, i, inv)
            _, idx, invertir = mejor
        t = pendientes.pop(idx)
        if invertir:
            t = t[::-1]
        camino = desplazamiento(poly, resultado[-1][-1], t[0], largo_desp) if resultado else None
        if camino is not None:
            resultado[-1] += camino + t[1:]
        else:
            resultado.append(list(t))
        actual = resultado[-1][-1]
    return resultado


def puntadas_poligono(poly, angulo=45.0, separacion=0.4, largo=3.0,
                      refuerzo=True, contorno=False, inicio=None):
    """Todas las puntadas de un polígono: refuerzo + relleno (+ contorno)."""
    ancho = 2 * poly.area / max(poly.length, 1e-9)
    if ancho < 0.6:
        # Demasiado fino para rellenar: pespunte doble por el borde.
        anillo = list(poly.exterior.coords)
        return [run_along(anillo + anillo[1:], 2.0, cerrado=True)]

    secuencia = []
    if refuerzo:
        interior = poly.buffer(-0.5)
        for p in ([interior] if isinstance(interior, Polygon) else
                  list(getattr(interior, "geoms", []))):
            if p.is_empty or p.area < 4:
                continue
            secuencia += ordenar_y_unir(poly, tatami_fill(p, angulo + 90, 2.0, 3.5), inicio)
    arriba = tatami_fill(poly, angulo, separacion, largo)
    ultimo = secuencia[-1][-1] if secuencia else inicio
    secuencia_arriba = ordenar_y_unir(poly, arriba, ultimo)
    if secuencia:
        camino = desplazamiento(poly, secuencia[-1][-1], secuencia_arriba[0][0])
        if camino is not None and secuencia_arriba:
            secuencia[-1] += camino + secuencia_arriba[0][1:]
            secuencia_arriba = secuencia_arriba[1:]
    secuencia += secuencia_arriba
    if contorno:
        anillo = list(poly.exterior.coords)
        secuencia.append(run_along(anillo, 2.0, cerrado=True))
    return secuencia


def poligonos(geom):
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return []


def trait(coords, estilo="triple", largo=2.0, cerrado=False):
    """Broderie d'un seul fil le long d'une ligne.

    droit : point droit (un passage) — fin et léger, idéal pour l'écriture.
    triple : point triple (avant-arrière-avant sur chaque point) — trait bien
             visible, comme un feutre ; c'est le « redwork » des brodeuses.
    """
    base = run_along(coords, largo, cerrado=cerrado)
    if estilo != "triple" or len(base) < 2:
        return base
    out = [base[0]]
    for i in range(len(base) - 1):
        out += [base[i + 1], base[i], base[i + 1]]
    return out
