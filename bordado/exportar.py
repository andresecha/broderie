"""Armado del patrón (pyembroidery), escritura .pes/.dst y previsualizaciones."""
from __future__ import annotations

import math

import pyembroidery as pe
from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from .puntadas import poligonos, puntadas_poligono, trait
from .satin import ancho_maximo, satin_borde, satin_lineas


def _ordenar_poligonos(polys, inicio, sens="auto"):
    polys = list(polys)
    if sens != "auto" and len(polys) > 1:
        from .ordre import ordonner
        return [polys[i] for i in ordonner([p.bounds for p in polys], sens, inicio,
                                           lambda k, pos: polys[k].exterior.distance(Point(pos)))]
    pend = list(polys)
    out = []
    pos = inicio
    while pend:
        if pos is None:
            i = 0
        else:
            i = min(range(len(pend)), key=lambda k: pend[k].exterior.distance(Point(pos)))
        p = pend.pop(i)
        out.append(p)
        pos = p.centroid.coords[0]
    return out


def _ordenar_tramos(tramos, inicio=None, sens="auto"):
    pend = [t for t in tramos if len(t) >= 2]
    if sens != "auto" and len(pend) > 1:
        # ordre imposé par le sens ; chaque trait est pris par son bout le plus proche
        from .ordre import boite_points, ordonner
        out, pos = [], inicio
        for i in ordonner([boite_points(t) for t in pend], sens, inicio,
                          lambda k, pos: min(math.dist(pos, pend[k][0]), math.dist(pos, pend[k][-1]))):
            t = pend[i]
            if pos is not None and math.dist(pos, t[-1]) < math.dist(pos, t[0]):
                t = t[::-1]
            out.append(t)
            pos = t[-1]
        return out
    out, pos = [], inicio
    while pend:
        if pos is None:
            i, inv = 0, False
        else:
            i, inv = min(((k, v) for k in range(len(pend)) for v in (False, True)),
                         key=lambda c: math.dist(pos, pend[c[0]][-1 if c[1] else 0]))
        t = pend.pop(i)
        t = t[::-1] if inv else t
        out.append(t)
        pos = t[-1]
    return out


def planificar(regiones, angulo=45.0, separacion=0.4, largo=3.0, refuerzo=True,
               contorno=False, lineas_satin=True, ancho_max_linea=4.0,
               borde=None, color_borde=None, estilo_formas="rempli", estilo_trait="satin",
               color_traits=None, sens="auto"):
    """Devuelve bloques [(rgb, [tramo, ...])]; entre tramos va corte + salto.

    lineas_satin: las formas más finas que `ancho_max_linea` (mm) se bordan en
    satín siguiendo su eje central. borde: ancho (mm) del borde satín para las
    formas rellenas, del mismo color o de `color_borde` (al final, encima).
    estilo_formas: "rempli" (relleno) o "contour" (solo el contorno, a un hilo).
    estilo_trait: "satin", "triple" o "droit" para las líneas finas y contornos.
    color_traits: si se da, todas las líneas finas (y contornos) van en ese hilo,
    en un bloque aparte al final: bicromía rellenos / trazos.
    """
    bloques, bordes_aparte, traits_aparte = [], [], []
    pos = None
    todo = unary_union([r.geom for r in regiones]) if (borde or estilo_formas == "contour") else None
    for i, reg in enumerate(regiones):
        ang = angulo if i % 2 == 0 else angulo + 90  # alternar textura entre colores
        tramos, tramos_borde = [], []
        for poly in _ordenar_poligonos(poligonos(reg.geom), pos, sens):
            am = ancho_maximo(poly) if lineas_satin else 99
            # Une forme compacte (point, tréma, rond) n'est pas un trait même si elle est petite.
            # (périmètre d'un rond ≈ 3,1 × son diamètre ; d'un trait ≈ 2 × sa longueur)
            allongee = poly.length > 4.5 * am
            nuevos = []
            if lineas_satin and am <= ancho_max_linea and allongee:
                nuevos = _ordenar_tramos(satin_lineas(poly, separacion * 0.85, estilo_trait), pos)
            if nuevos:
                if color_traits is not None:
                    traits_aparte += nuevos
                    continue
            elif estilo_formas == "contour" and poly.area > 3:
                hilo = "droit" if estilo_trait == "droit" else "triple"
                otras = todo.difference(poly)
                anillos = [poly.exterior] + [h for h in poly.interiors if
                           Polygon(h).intersection(otras).area < 0.5 * Polygon(h).area]
                nuevos = _ordenar_tramos([trait(a.simplify(0.1).coords, hilo, 2.0, cerrado=True)
                                          for a in anillos], pos)
                if color_traits is not None:
                    traits_aparte += nuevos
                    continue
            else:
                # Avec bordure : le remplissage s'arrête sous le satin, pour ne pas
                # empiler trois couches (risque de casser l'aiguille, manuel E-30).
                relleno = poly
                if borde:
                    reducido = poly.buffer(-borde * 0.5)
                    if isinstance(reducido, Polygon) and reducido.area > 1:
                        relleno = reducido
                nuevos = puntadas_poligono(relleno, ang, separacion, largo, refuerzo, contorno, pos)
                if borde:
                    tramos_borde += satin_borde(poly, borde, separacion * 0.9,
                                                cubierto=todo.difference(poly))
            tramos += nuevos
            if tramos:
                pos = tramos[-1][-1]
        if color_borde is None:
            tramos += _ordenar_tramos(tramos_borde, pos, sens)
        else:
            bordes_aparte += tramos_borde
        tramos = [t for t in tramos if len(t) >= 2]
        if tramos:
            bloques.append((tuple(reg.color), tramos))
            pos = tramos[-1][-1]
    if traits_aparte:
        bloques.append((tuple(color_traits), _ordenar_tramos(traits_aparte, pos, sens)))
        pos = bloques[-1][1][-1][-1]
    if bordes_aparte:
        bloques.append((tuple(color_borde), _ordenar_tramos(bordes_aparte, pos, sens)))
    return bloques


def nettoyer_points(bloques, mini=0.5):
    """Supprime les points plus courts que `mini` mm (la machine avance mal dessus)."""
    sortie = []
    for rgb, tramos in bloques:
        nouveaux = []
        for t in tramos:
            if len(t) < 2:
                continue
            garde = [t[0]]
            for p in t[1:-1]:
                if math.dist(p, garde[-1]) >= mini:
                    garde.append(p)
            if math.dist(t[-1], garde[-1]) < mini and len(garde) > 1:
                garde[-1] = t[-1]
            else:
                garde.append(t[-1])
            if len(garde) >= 2 and (len(garde) > 2 or math.dist(garde[0], garde[1]) >= mini):
                nouveaux.append(garde)
        if nouveaux:
            sortie.append((rgb, nouveaux))
    return sortie


def _remate(tramo, d=0.7):
    """Puntadas de amarre al inicio y al final para que el hilo no se suelte."""
    def ida_vuelta(p, q):
        L = math.dist(p, q)
        if L < 1e-6:
            return [p]
        t = min(d, L) / L
        m = (p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t)
        return [p, m, p, m, p]
    ini = ida_vuelta(tramo[0], tramo[1])
    fin = ida_vuelta(tramo[-1], tramo[-2])[::-1]
    return ini + tramo[1:-1] + fin


def construir_patron(bloques, nombre="SOIZIG"):
    todos = [p for _, tr in bloques for t in tr for p in t]
    cx = (min(p[0] for p in todos) + max(p[0] for p in todos)) / 2
    cy = (min(p[1] for p in todos) + max(p[1] for p in todos)) / 2
    u = lambda p: (round((p[0] - cx) * 10), round((p[1] - cy) * 10))  # 0.1 mm

    pat = pe.EmbPattern()
    # Le format PEC n'affiche que 8 caractères ASCII sur l'écran de la machine.
    import unicodedata
    propre = unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
    propre = "".join(c for c in propre if c.isalnum() or c in " -_")[:8] or "SOIZIG"
    pat.metadata("name", propre)
    for bi, (rgb, tramos) in enumerate(bloques):
        hilo = pe.EmbThread()
        hilo.set_color(*rgb)
        pat.add_thread(hilo)
        if bi > 0:
            pat.add_command(pe.COLOR_CHANGE)
        for tramo in tramos:
            tramo = _remate(tramo)
            x, y = u(tramo[0])
            pat.add_stitch_absolute(pe.JUMP, x, y)
            for p in tramo:
                x, y = u(p)
                pat.add_stitch_absolute(pe.STITCH, x, y)
            pat.add_command(pe.TRIM)
    pat.add_command(pe.END)
    return pat


def pes_octets(pat):
    """Fichier .PES tel que la NV870 SE le lit correctement.

    Vérifié sur la machine (25/12/2026) : elle calcule la taille du motif à partir de
    l'origine (0, 0) prise comme coin haut-gauche. Un motif centré sur (0, 0) était lu
    à moitié (40,4 mm au lieu de 80,6) : seul un quart était brodé. On décale donc le
    motif pour que son coin haut-gauche soit en (0, 0), et on écrit un PES version 1,
    comme les fichiers commerciaux qui fonctionnent sur cette machine.
    """
    import io
    copie = pat.copy()
    x0, y0, _, _ = copie.bounds()
    copie.translate(-x0, -y0)
    buf = io.BytesIO()
    pe.write_pes(copie, buf, {"pes version": 1})
    return buf.getvalue()


def escribir(pat, ruta):
    if ruta.lower().endswith(".pes"):
        with open(ruta, "wb") as f:
            f.write(pes_octets(pat))
    else:
        pe.write(pat, ruta)


def fusionner_sauts(bloques, seuil=3.0):
    """Relie par des points droits les tramos séparés de moins de `seuil` mm.

    Sur une machine à une aiguille, chaque saut laisse un fil à couper (ou une
    coupe automatique si la machine sait le faire et si le saut est assez long).
    Un saut très court se coud simplement : c'est plus propre et plus rapide.
    """
    sortie = []
    for rgb, tramos in bloques:
        nouveaux = []
        for t in tramos:
            if nouveaux and math.dist(nouveaux[-1][-1], t[0]) < seuil:
                nouveaux[-1] = nouveaux[-1] + list(t)
            else:
                nouveaux.append(list(t))
        sortie.append((rgb, nouveaux))
    return sortie


def sauts(bloques):
    """Longueurs (mm) des sauts à l'intérieur de chaque couleur."""
    return [math.dist(a[-1], b[0]) for _, tr in bloques for a, b in zip(tr, tr[1:])]


def estadisticas(bloques):
    pts = [p for _, tr in bloques for t in tr for p in t]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return {
        "puntadas": sum(len(_remate(t)) for _, tr in bloques for t in tr),
        "colores": len(bloques),
        "cortes": sum(len(tr) for _, tr in bloques),
        "ancho_mm": max(xs) - min(xs),
        "alto_mm": max(ys) - min(ys),
    }


def previsualizar(bloques, ruta, aro=None, lado_px=900, ss=2):
    """Simulation des points ; `aro` (l, h) en mm dessine le cadre de broderie."""
    pts = [p for _, tr in bloques for t in tr for p in t]
    minx, miny = min(p[0] for p in pts), min(p[1] for p in pts)
    maxx, maxy = max(p[0] for p in pts), max(p[1] for p in pts)
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    if aro:
        minx, maxx = min(minx, cx - aro[0] / 2), max(maxx, cx + aro[0] / 2)
        miny, maxy = min(miny, cy - aro[1] / 2), max(maxy, cy + aro[1] / 2)
    m = 4
    px_por_mm = min(10.0, lado_px / (max(maxx - minx, maxy - miny) + 2 * m))
    f = px_por_mm * ss
    W, H = int((maxx - minx + 2 * m) * f), int((maxy - miny + 2 * m) * f)
    img = Image.new("RGB", (W, H), (246, 244, 238))
    dr = ImageDraw.Draw(img)
    a = lambda p: ((p[0] - minx + m) * f, (p[1] - miny + m) * f)
    if aro:
        x0, y0 = a((cx - aro[0] / 2, cy - aro[1] / 2))
        x1, y1 = a((cx + aro[0] / 2, cy + aro[1] / 2))
        dr.rounded_rectangle((x0, y0, x1, y1), radius=6 * f, outline=(200, 190, 178), width=max(2, int(0.6 * f)))
        dr.line((W / 2 - 3 * f, (y0 + y1) / 2, W / 2 + 3 * f, (y0 + y1) / 2), fill=(215, 205, 195), width=2)
        dr.line((W / 2, (y0 + y1) / 2 - 3 * f, W / 2, (y0 + y1) / 2 + 3 * f), fill=(215, 205, 195), width=2)
    grosor = max(1, int(0.35 * f))
    for rgb, tramos in bloques:
        sombra = tuple(int(c * 0.6) for c in rgb)
        for t in tramos:
            dr.line([a(p) for p in t], fill=sombra, width=grosor + 2)
        for t in tramos:
            dr.line([a(p) for p in t], fill=tuple(rgb), width=grosor)
    img.resize((W // ss, H // ss), Image.LANCZOS).save(ruta, format="PNG")


def previsualizar_calco(regiones, ruta, lado_px=900):
    geoms = [r.geom for r in regiones]
    minx = min(g.bounds[0] for g in geoms); miny = min(g.bounds[1] for g in geoms)
    maxx = max(g.bounds[2] for g in geoms); maxy = max(g.bounds[3] for g in geoms)
    m = 5
    px_por_mm = min(10.0, lado_px / (max(maxx - minx, maxy - miny) + 2 * m))
    W, H = int((maxx - minx + 2 * m) * px_por_mm), int((maxy - miny + 2 * m) * px_por_mm)
    img = Image.new("RGB", (W, H), (255, 255, 255))
    a = lambda c: [((x - minx + m) * px_por_mm, (y - miny + m) * px_por_mm) for x, y in c]
    for r in regiones:
        for p in poligonos(r.geom):
            mascara = Image.new("L", (W, H), 0)
            dm = ImageDraw.Draw(mascara)
            dm.polygon(a(p.exterior.coords), fill=255)
            for h in p.interiors:
                dm.polygon(a(h.coords), fill=0)
            img.paste(tuple(r.color), (0, 0), mascara)
    dr = ImageDraw.Draw(img)
    for r in regiones:
        for p in poligonos(r.geom):
            for anillo in [p.exterior, *p.interiors]:
                dr.line(a(anillo.coords), fill=(60, 60, 60), width=1)
    img.save(ruta, format="PNG")
