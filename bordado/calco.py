"""Calco: convierte una imagen (PNG/JPG) o un SVG en regiones vectoriales de color.

Cada región es un (color_rgb, geometría shapely en milímetros). Las regiones de
colores distintos no se solapan, salvo un pequeño margen de compensación.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageOps
from shapely import affinity
from shapely.geometry import LineString, MultiPolygon, Polygon
from shapely.ops import unary_union


@dataclass
class Region:
    color: tuple[int, int, int]
    geom: MultiPolygon  # en mm


def _as_polygons(geom):
    if geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom]
    if isinstance(geom, MultiPolygon):
        return list(geom.geoms)
    return [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]


def _limpiar(geom, simplificar_mm, min_area_mm2, compensacion_mm):
    """Suaviza, quita restos pequeños y engorda un poco (compensación de tirón)."""
    geom = geom.buffer(0)
    geom = geom.simplify(simplificar_mm, preserve_topology=True)
    polys = [p for p in _as_polygons(geom) if p.area >= min_area_mm2]
    if not polys:
        return None
    geom = unary_union(polys)
    if compensacion_mm:
        geom = geom.buffer(compensacion_mm, join_style="mitre", mitre_limit=2)
    polys = _as_polygons(geom)
    return MultiPolygon(polys) if polys else None


# ---------------------------------------------------------------- imágenes ---

def _cargar_rgb(path):
    im = ImageOps.exif_transpose(Image.open(path))
    alpha = None
    if im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info:
        rgba = im.convert("RGBA")
        alpha = np.array(rgba)[:, :, 3]
        fondo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        im = Image.alpha_composite(fondo, rgba)
    return im.convert("RGB"), alpha


RESOLUCION = 1400  # px du côté le plus long du motif, quelle que soit la taille en cm


def _cuantizar(arr, valido, k, ks):
    """k-means en Lab + filtre de majorité. Renvoie (étiquettes, centres Lab, couleurs RVB)."""
    h, w = arr.shape[:2]
    lab = cv2.cvtColor(arr, cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
    datos = lab[valido.ravel()]
    if len(datos) == 0:
        raise ValueError("L'image ne contient rien de visible.")
    rng = np.random.default_rng(0)
    muestra = datos[rng.choice(len(datos), min(len(datos), 40000), replace=False)]
    k = max(1, min(k, len(np.unique(muestra, axis=0))))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 50, 0.5)
    cv2.setRNGSeed(0)
    _, _, centros = cv2.kmeans(muestra, k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
    # |x-c|² = |x|² - 2x·c + |c|²  (évite un tableau N×k×3 en mémoire)
    dist = -2 * lab @ centros.T + (centros ** 2).sum(1)[None, :]
    etiquetas = dist.argmin(1).reshape(h, w).astype(np.int32)
    etiquetas[~valido] = -1
    clases = [-1] + list(range(k))
    puntajes = np.stack([cv2.blur((etiquetas == c).astype(np.float32), (ks, ks)) for c in clases])
    etiquetas = np.array(clases, np.int32)[puntajes.argmax(0)]
    rgb = cv2.cvtColor(centros.reshape(1, -1, 3).clip(0, 255).astype(np.uint8),
                       cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return etiquetas, centros, rgb


def _fondo(etiquetas):
    """Étiquette qui domine le bord de l'image (le fond), ou None."""
    borde = np.concatenate([etiquetas[0], etiquetas[-1], etiquetas[:, 0], etiquetas[:, -1]])
    borde = borde[borde >= 0]
    if not len(borde):
        return None
    vals, cuenta = np.unique(borde, return_counts=True)
    return int(vals[cuenta.argmax()]) if cuenta.max() / len(borde) > 0.6 else None


@lru_cache(maxsize=16)
def _calco_px(path, mtime, n_colores, fondo):
    """Calque indépendant de la taille finale : polygones en pixels de travail.

    1) repérage rapide du motif sur une petite image pour le recadrer ;
    2) calque à résolution fixe sur le motif recadré. Ainsi, changer la taille
       en cm ne fait que mettre à l'échelle : rien n'apparaît ni ne disparaît.
    """
    im, alpha = _cargar_rgb(path)
    full = np.array(im)
    H, W = full.shape[:2]
    val_full = alpha > 128 if alpha is not None else np.ones((H, W), bool)

    # 1) Repérage du motif (sans le fond) à basse résolution.
    f0 = min(1.0, 500 / max(H, W))
    peq = cv2.resize(full, (max(1, round(W * f0)), max(1, round(H * f0))), interpolation=cv2.INTER_AREA)
    vpeq = cv2.resize(val_full.astype(np.uint8), peq.shape[1::-1], interpolation=cv2.INTER_NEAREST) > 0
    peq = cv2.bilateralFilter(peq, 7, 45, 5)
    et0, centros0, _ = _cuantizar(peq, vpeq, n_colores, 3)
    lab_fondo = None
    contenido = et0 >= 0
    if fondo == "auto" and alpha is None:
        b = _fondo(et0)
        if b is not None:
            lab_fondo = centros0[b]
            contenido &= et0 != b
    ys, xs = np.nonzero(contenido)
    if len(xs):
        x0, x1 = xs.min() / f0, (xs.max() + 1) / f0
        y0, y1 = ys.min() / f0, (ys.max() + 1) / f0
        m = 0.03 * max(x1 - x0, y1 - y0) + 2
        x0, y0 = max(0, int(x0 - m)), max(0, int(y0 - m))
        x1, y1 = min(W, int(x1 + m)), min(H, int(y1 + m))
        full, val_full = full[y0:y1, x0:x1], val_full[y0:y1, x0:x1]

    # 2) Calque à résolution fixe.
    h, w = full.shape[:2]
    f = RESOLUCION / max(h, w)
    nw, nh = max(1, round(w * f)), max(1, round(h * f))
    interp = cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC
    arr = cv2.resize(full, (nw, nh), interpolation=interp)
    valido = cv2.resize(val_full.astype(np.uint8), (nw, nh), interpolation=cv2.INTER_NEAREST) > 0
    for _ in range(2):
        arr = cv2.bilateralFilter(arr, 9, 45, 7)
    ks = max(3, int(round(RESOLUCION / 250)) | 1)
    etiquetas, centros, rgb = _cuantizar(arr, valido, n_colores, ks)

    excluir = {-1}
    if lab_fondo is not None:
        d = ((centros - lab_fondo) ** 2).sum(1)
        if d.min() < 25 ** 2:
            excluir.add(int(d.argmin()))
        elif (b := _fondo(etiquetas)) is not None:
            excluir.add(b)

    salida = []
    for c in range(len(centros)):
        if c in excluir:
            continue
        mascara = (etiquetas == c).astype(np.uint8)
        contornos, jer = cv2.findContours(mascara, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)
        if jer is None:
            continue
        jer = jer[0]
        pts = lambda cnt: cnt.reshape(-1, 2).astype(float) + 0.5
        polys = []
        for i, cnt in enumerate(contornos):
            if jer[i][3] != -1 or len(cnt) < 3:
                continue
            agujeros = [pts(contornos[j]) for j in range(len(contornos))
                        if jer[j][3] == i and len(contornos[j]) >= 3]
            polys.append(Polygon(pts(cnt), agujeros).buffer(0))
        geom = unary_union(polys)
        if not geom.is_empty:
            salida.append((tuple(int(v) for v in rgb[c]), geom))
    return salida


def calcar_imagen(path, ancho_mm=90.0, n_colores=4, fondo="auto",
                  min_area_mm2=3.0, compensacion_mm=0.15):
    """Réduit l'image à n_colores et vectorise chaque couleur en polygones (mm)."""
    import os
    piezas = _calco_px(os.path.abspath(path), os.path.getmtime(path), n_colores, fondo)
    if not piezas:
        return []
    minx, miny, maxx, maxy = unary_union([g for _, g in piezas]).bounds
    f = ancho_mm / max(maxx - minx, 1e-9)
    regiones = []
    for color, g in piezas:
        g = affinity.scale(affinity.translate(g, -minx, -miny), f, f, origin=(0, 0))
        geom = _limpiar(g, 0.08, min_area_mm2, compensacion_mm)
        if geom is not None:
            regiones.append(Region(color, geom))
    # Claros d'abord, foncés à la fin (détails et contours par-dessus).
    regiones.sort(key=lambda r: -(0.299 * r.color[0] + 0.587 * r.color[1] + 0.114 * r.color[2]))
    return regiones


# --------------------------------------------------------------------- SVG ---

def _proche(a, b, seuil=8.0):
    """Deux couleurs indiscernables à l'œil (distance Lab) -> un seul fil."""
    from .brother import _lab
    return float(((_lab(a) - _lab(b)) ** 2).sum()) ** 0.5 < seuil


def _remplissage(subrutas, regle):
    """Surface remplie d'un chemin selon la règle SVG (nonzero ou evenodd)."""
    anillos = []
    for s_ in subrutas:
        if len(s_) < 3:
            continue
        x, y = s_[:, 0], s_[:, 1]
        aire = 0.5 * float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
        p = Polygon(s_).buffer(0)
        if not p.is_empty:
            anillos.append((abs(aire), aire > 0, p))
    if not anillos:
        return Polygon()
    if regle == "evenodd":
        geom = Polygon()
        for _, _, p in sorted(anillos, key=lambda a: -a[0]):
            geom = geom.symmetric_difference(p)
        return geom
    # nonzero : les contours dans le sens du plus grand s'ajoutent, les autres creusent
    # (règle des polices TrueType/OpenType et de la plupart des icônes).
    sens = max(anillos, key=lambda a: a[0])[1]
    plein = unary_union([p for _, s_, p in anillos if s_ == sens])
    creux = [p for _, s_, p in anillos if s_ != sens]
    return plein.difference(unary_union(creux)) if creux else plein


def calcar_svg(path, ancho_mm=90.0, min_area_mm2=1.0, compensacion_mm=0.15, fondo="auto"):
    """Lee rellenos y trazos de un SVG como regiones (sin rasterizar).

    fondo="auto": les formes blanches (ou presque) ne sont pas brodées, c'est le
    tissu qui les remplace. Les couleurs quasi identiques sont regroupées.
    """
    from svgelements import SVG, Path, Shape

    svg = SVG.parse(path)
    piezas = []  # (rgb, geom en unidades svg)
    for el in svg.elements():
        if not isinstance(el, Shape):
            continue
        if el.values.get("visibility") == "hidden" or el.values.get("display") == "none":
            continue
        ruta = Path(el)
        if len(ruta) == 0:
            continue
        subrutas = []
        for sub in ruta.as_subpaths():
            sp = Path(sub)
            try:
                largo = sp.length(error=1e-3)
            except Exception:
                continue
            if not largo:
                continue
            n = int(min(4000, max(16, largo / 0.25)))
            pts = sp.npoint(np.linspace(0, 1, n))
            subrutas.append(np.asarray(pts, float))

        relleno = el.fill
        if relleno is not None and relleno.value is not None and relleno.alpha > 0:
            geom = _remplissage(subrutas, el.values.get("fill-rule", "nonzero"))
            if not geom.is_empty:
                piezas.append(((relleno.red, relleno.green, relleno.blue), geom))

        trazo, grosor = el.stroke, el.stroke_width or 0
        if trazo is not None and trazo.value is not None and trazo.alpha > 0 and grosor > 0:
            lineas = [LineString(s) for s in subrutas if len(s) >= 2]
            geom = unary_union([l.buffer(grosor / 2) for l in lineas])
            if not geom.is_empty:
                piezas.append(((trazo.red, trazo.green, trazo.blue), geom))

    if not piezas:
        raise ValueError("Le fichier SVG ne contient aucune forme visible.")

    # Lo que se pinta encima tapa lo de abajo: restamos para no bordar dos capas.
    visibles = []
    for i, (rgb, g) in enumerate(piezas):
        encima = unary_union([p[1] for p in piezas[i + 1:]]) if i + 1 < len(piezas) else None
        if encima is not None:
            g = g.difference(encima)
        if not g.is_empty:
            visibles.append((rgb, g))

    if fondo == "auto":
        visibles = [(rgb, g) for rgb, g in visibles if min(rgb) < 235]
        if not visibles:
            raise ValueError("Le fichier SVG ne contient que du blanc : décochez « Ne pas broder le fond ».")
    # Couleurs quasi identiques (ex. #000000 et #020200) : un seul fil.
    representants = []
    fusion = []
    for rgb, g in visibles:
        rep = next((r for r in representants if _proche(r, rgb)), None)
        if rep is None:
            representants.append(rgb)
            rep = rgb
        fusion.append((rep, g))
    visibles = fusion

    # Escalar a milímetros y llevar al origen.
    total = unary_union([g for _, g in visibles])
    minx, miny, maxx, maxy = total.bounds
    f = 1.0 if ancho_mm is None else ancho_mm / max(maxx - minx, 1e-9)  # None : 1 unité = 1 mm
    por_color: dict[tuple, list] = {}
    orden = []
    for rgb, g in visibles:
        g = affinity.translate(g, -minx, -miny)
        g = affinity.scale(g, f, f, origin=(0, 0))
        if rgb not in por_color:
            por_color[rgb] = []
            orden.append(rgb)
        por_color[rgb].append(g)

    regiones = []
    for rgb in orden:
        geom = _limpiar(unary_union(por_color[rgb]), 0.05, min_area_mm2, compensacion_mm)
        if geom is not None:
            regiones.append(Region(tuple(int(v) for v in rgb), geom))
    return regiones


def calcar(path, **kw):
    if str(path).lower().endswith(".svg"):
        kw = {k: v for k, v in kw.items() if k in ("ancho_mm", "min_area_mm2", "compensacion_mm", "fondo")}
        return calcar_svg(path, **kw)
    return calcar_imagen(path, **kw)
