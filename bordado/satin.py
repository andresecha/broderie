"""Puntada satín: columnas en zigzag apretado.

- satin(): columna satín a lo largo de una línea central con ancho variable.
- satin_lineas(): convierte una forma alargada (línea de un dibujo) en satín,
  calculando su eje central (esqueleto) y su grosor en cada punto.
- satin_borde(): columna satín alrededor del contorno de una forma rellena.
"""
from __future__ import annotations

import math

import cv2
import numpy as np
from shapely.geometry import Polygon
from skimage.morphology import skeletonize

from .puntadas import run_along, trait

PX = 10  # píxeles por mm al rasterizar formas


# ------------------------------------------------------------ columna satín ---

def satin(coords, anchos, densidad=0.4, cerrado=False, base=True, ancho_min=None):
    """Zigzag satín sobre la línea `coords` con ancho (mm) por punto."""
    pts = np.asarray(coords, float)
    w = np.broadcast_to(np.asarray(anchos, float), (len(pts),)).copy()
    if cerrado and np.linalg.norm(pts[0] - pts[-1]) > 1e-9:
        pts = np.vstack([pts, pts[:1]])
        w = np.append(w, w[0])
    if len(pts) < 2:
        return []
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    if L < 0.4:
        return []
    n = max(3, int(L / densidad) + 1)
    if cerrado and n % 2 == 0:
        n += 1  # que el zigzag cierre sin salto
    ss = np.linspace(0, L, n)
    cx, cy = np.interp(ss, s, pts[:, 0]), np.interp(ss, s, pts[:, 1])
    if ancho_min is None:
        from .machine import SATIN_MIN_MM as ancho_min
    ww = np.clip(np.interp(ss, s, w), ancho_min, 7.0)

    # Tangente suavizada (~1 mm) para que las puntadas no se crucen en curvas.
    k = max(1, int(round(0.8 / (L / (n - 1)))))
    idx = np.arange(n)
    if cerrado:
        m = n - 1
        a, b = (idx + k) % m, (idx - k) % m
    else:
        a, b = np.minimum(idx + k, n - 1), np.maximum(idx - k, 0)
    tx, ty = cx[a] - cx[b], cy[a] - cy[b]
    nrm = np.hypot(tx, ty)
    nrm[nrm == 0] = 1
    nx, ny = -ty / nrm, tx / nrm
    lado = np.where(idx % 2 == 0, 0.5, -0.5)
    zig = list(zip(cx + nx * ww * lado, cy + ny * ww * lado))

    if base and ww.mean() > 1.2:
        # Base de pespunte por el centro: ida por el centro, vuelta en satín.
        centro = run_along(list(zip(cx, cy)), 2.0)
        return centro + zig[::-1]
    return zig


def _chaikin(coords, iteraciones=2, cerrado=True):
    pts = np.asarray(coords, float)
    for _ in range(iteraciones):
        if cerrado:
            p, q = pts, np.roll(pts, -1, axis=0)
        else:
            p, q = pts[:-1], pts[1:]
        nuevos = np.empty((len(p) * 2, 2))
        nuevos[0::2] = 0.75 * p + 0.25 * q
        nuevos[1::2] = 0.25 * p + 0.75 * q
        if not cerrado:
            nuevos = np.vstack([pts[:1], nuevos, pts[-1:]])
        pts = nuevos
    return pts


# ----------------------------------------------------------- borde satín ---

def satin_borde(poly: Polygon, ancho=1.5, densidad=0.4, cubierto=None):
    """Columna satín sobre el contorno (y agujeros), metida un poco hacia adentro.

    Los agujeros ocupados por otras formas (`cubierto`) no llevan borde: esas
    formas ya ponen el suyo y saldría doble.
    """
    dentro = poly.buffer(-ancho * 0.3)
    partes = [dentro] if isinstance(dentro, Polygon) else list(getattr(dentro, "geoms", []))
    tramos = []
    for p in partes:
        if p.is_empty or p.area < ancho * ancho:
            continue
        huecos = [h for h in p.interiors
                   if cubierto is None or
                   Polygon(h).intersection(cubierto).area < 0.5 * Polygon(h).area]
        for anillo in [p.exterior, *huecos]:
            c = list(anillo.simplify(0.1).segmentize(0.8).coords)[:-1]
            if len(c) < 3:
                continue
            suave = _chaikin(c, 2, cerrado=True)
            t = satin(suave, ancho, densidad, cerrado=True)
            if len(t) >= 2:
                tramos.append(t)
    return tramos


# ------------------------------------------------- líneas (eje central) ---

def _rasterizar(poly, margen=3):
    minx, miny, maxx, maxy = poly.bounds
    ox, oy = minx - margen / PX, miny - margen / PX
    W = int(math.ceil((maxx - minx) * PX)) + 2 * margen + 1
    H = int(math.ceil((maxy - miny) * PX)) + 2 * margen + 1
    mascara = np.zeros((H, W), np.uint8)
    f = lambda c: np.round((np.asarray(c)[:, :2] - (ox, oy)) * PX).astype(np.int32)
    cv2.fillPoly(mascara, [f(poly.exterior.coords)], 1)
    for h in poly.interiors:
        cv2.fillPoly(mascara, [f(h.coords)], 0)
    return mascara, ox, oy


def ancho_maximo(poly):
    """Grosor máximo de la forma en mm (diámetro del mayor círculo inscrito)."""
    mascara, _, _ = _rasterizar(poly)
    dt = cv2.distanceTransform(mascara, cv2.DIST_L2, 5)
    return 2 * float(dt.max()) / PX


_OFFS = [(-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1)]


def _vecinos(p, pix):
    out = []
    for dy, dx in _OFFS:
        q = (p[0] + dy, p[1] + dx)
        if q not in pix:
            continue
        # Diagonal solo si no hay camino por los lados (evita falsos cruces).
        if dy and dx and ((p[0] + dy, p[1]) in pix or (p[0], p[1] + dx) in pix):
            continue
        out.append(q)
    return out


def _trazar_esqueleto(sk):
    pix = set(zip(*np.nonzero(sk)))
    vec = {p: _vecinos(p, pix) for p in pix}
    grado = {p: len(v) for p, v in vec.items()}
    nodos = {p for p in pix if grado[p] != 2}
    visto = set()
    caminos = []

    def caminar(inicio, sig):
        cam = [inicio, sig]
        visto.add(frozenset((inicio, sig)))
        prev, cur = inicio, sig
        while cur not in nodos:
            opciones = [w for w in vec[cur] if w != prev and frozenset((cur, w)) not in visto]
            if not opciones:
                break
            w = opciones[0]
            visto.add(frozenset((cur, w)))
            cam.append(w)
            prev, cur = cur, w
            if cur == inicio:
                break
        return cam

    for n in nodos:
        for v in vec[n]:
            if frozenset((n, v)) not in visto:
                caminos.append((caminar(n, v), False))
    # Anillos sin nodos (p. ej. un círculo dibujado).
    for p in pix:
        if p in nodos or not vec[p]:
            continue
        if all(frozenset((p, w)) in visto for w in vec[p]):
            continue
        cam = caminar(p, next(w for w in vec[p] if frozenset((p, w)) not in visto))
        caminos.append((cam, cam[-1] == p or (len(cam) > 2 and cam[-1] in vec[p])))
    return caminos, grado


def _suavizar(arr, ventana=5, cerrado=False):
    if len(arr) < ventana:
        return arr
    k = np.ones(ventana) / ventana
    if cerrado:
        ext = np.concatenate([arr[-ventana:], arr, arr[:ventana]])
        return np.convolve(ext, k, mode="same")[ventana:-ventana]
    pad = ventana // 2
    ext = np.concatenate([np.full(pad, arr[0]), arr, np.full(pad, arr[-1])])
    out = np.convolve(ext, k, mode="valid")
    out[0], out[-1] = arr[0], arr[-1]
    return out


def satin_lineas(poly: Polygon, densidad=0.4, estilo="satin"):
    """Brode une forme allongée en suivant son axe central.

    estilo: "satin" (colonne satin à la largeur du trait), "triple" ou "droit"
    (un seul fil). Un trait trop fin pour du satin (< 0,9 mm) passe en triple.
    """
    mascara, ox, oy = _rasterizar(poly)
    dt = cv2.distanceTransform(mascara, cv2.DIST_L2, 5)
    sk = skeletonize(mascara.astype(bool))
    caminos, grado = _trazar_esqueleto(sk)
    if not caminos:
        return []

    piezas = []
    for cam, cerrado in caminos:
        ys = np.array([p[0] for p in cam], float)
        xs = np.array([p[1] for p in cam], float)
        anchos = np.array([2 * dt[p] / PX for p in cam]) + 0.2  # +compensación
        largo_mm = len(cam) / PX
        extremo_libre = [grado.get(cam[0], 0) == 1, grado.get(cam[-1], 0) == 1]
        hay_cruce = [grado.get(cam[0], 0) >= 3, grado.get(cam[-1], 0) >= 3]
        # Podar ramitas cortas que el esqueleto crea en las puntas gruesas.
        if (any(extremo_libre) and any(hay_cruce)
                and largo_mm < max(0.8, 1.2 * anchos.max())):
            continue
        if largo_mm < 0.3 and not all(extremo_libre):
            continue
        xs = _suavizar(xs, 7, cerrado)
        ys = _suavizar(ys, 7, cerrado)
        anchos = _suavizar(anchos, 9, cerrado)
        pts = np.column_stack([ox + xs / PX, oy + ys / PX])
        # Prolongar las puntas libres hasta el borde real del trazo.
        for i, libre in enumerate(extremo_libre):
            if not libre or len(pts) < 3:
                continue
            a, b = (pts[0], pts[min(3, len(pts) - 1)]) if i == 0 else (pts[-1], pts[max(-4, -len(pts))])
            d = a - b
            n = np.linalg.norm(d)
            if n > 1e-9:
                extra = a + d / n * anchos[0 if i == 0 else -1] * 0.4
                if i == 0:
                    pts = np.vstack([extra, pts]); anchos = np.insert(anchos, 0, anchos[0])
                else:
                    pts = np.vstack([pts, extra]); anchos = np.append(anchos, anchos[-1])
        if estilo == "satin" and np.median(anchos) >= 0.9:
            t = satin(pts, anchos, densidad, cerrado=cerrado)
        else:
            t = trait(pts, "droit" if estilo == "droit" else "triple", 2.0, cerrado=cerrado)
        if len(t) >= 2:
            piezas.append(t)

    # Encadenar piezas cercanas (comparten cruces) para evitar cortes de hilo.
    tramos = []
    pendientes = piezas
    while pendientes:
        if not tramos:
            t = pendientes.pop(0)
            tramos.append(list(t))
            continue
        fin = tramos[-1][-1]
        i, inv = min(((i, inv) for i in range(len(pendientes)) for inv in (False, True)),
                     key=lambda c: math.dist(fin, pendientes[c[0]][-1 if c[1] else 0]))
        t = pendientes.pop(i)
        if inv:
            t = t[::-1]
        if math.dist(fin, t[0]) < 1.5:
            tramos[-1] += t
        else:
            tramos.append(list(t))
    return tramos
