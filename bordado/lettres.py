"""Lettres pleines : le texte est « projeté » en contours vectoriels (SVG).

On prend une police de l'ordinateur (TTF/OTF), on dessine chaque lettre comme
une forme pleine et on écrit un SVG. Ce SVG est ensuite brodé comme une image :
les jambages fins passent en satin, les parties épaisses en remplissage. Le
même SVG peut être téléchargé et réutilisé (ou retouché dans Inkscape).
"""
from __future__ import annotations

import hashlib
import os
import sys
import threading
from functools import lru_cache
from xml.sax.saxutils import escape

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont

ICI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# polices ajoutées à la main (application Mac : Documents/Atelier de Soizig/polices)
DOSSIER_PERSO = (os.path.join(os.environ["ATELIER_DONNEES"], "polices")
                 if os.environ.get("ATELIER_DONNEES") else os.path.join(ICI, "polices"))

DOSSIERS = [DOSSIER_PERSO, "/usr/share/fonts", "/usr/local/share/fonts",
            os.path.expanduser("~/.local/share/fonts"), os.path.expanduser("~/.fonts"),
            "/Library/Fonts", "/System/Library/Fonts", os.path.expanduser("~/Library/Fonts")]
if sys.platform.startswith("win"):
    DOSSIERS += [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]

FRANCAIS = "AaÉéèêëàâçîïôùûüœ"
_liste = None
_verrou = threading.Lock()


def _nom(font, ident):
    n = font["name"].getDebugName(ident)
    return n.strip() if n else ""


def polices():
    """Polices utilisables (avec les accents français), triées par famille."""
    global _liste
    with _verrou:
        if _liste is not None:
            return _liste
        vues, liste = set(), []
        for dossier in DOSSIERS:
            if not os.path.isdir(dossier):
                continue
            for racine, _, fichiers in os.walk(dossier):
                for f in fichiers:
                    if not f.lower().endswith((".ttf", ".otf")):
                        continue
                    chemin = os.path.join(racine, f)
                    try:
                        font = TTFont(chemin, lazy=True, fontNumber=0)
                        cmap = font.getBestCmap() or {}
                        if not all(ord(c) in cmap for c in FRANCAIS):
                            continue
                        famille = _nom(font, 16) or _nom(font, 1)
                        style = _nom(font, 17) or _nom(font, 2) or "Regular"
                    except Exception:
                        continue
                    cle = (famille.lower(), style.lower())
                    if not famille or cle in vues:
                        continue
                    vues.add(cle)
                    ident = hashlib.sha1(chemin.encode()).hexdigest()[:12]
                    liste.append({"id": ident, "famille": famille, "style": style, "chemin": chemin,
                                  "perso": chemin.startswith(DOSSIER_PERSO)})
        liste.sort(key=lambda p: (not p["perso"], p["famille"].lower(), p["style"] != "Regular", p["style"]))
        _liste = liste
        return liste


def charger_en_arriere_plan():
    threading.Thread(target=polices, daemon=True).start()


def chemin_police(ident):
    for p in polices():
        if p["id"] == ident:
            return p["chemin"]
    return None


@lru_cache(maxsize=32)
def _font(chemin):
    return TTFont(chemin, fontNumber=0)


def texte_en_svg(texte, chemin, hauteur_mm=12.0, interligne=1.4, alignement="centre",
                 espacement_mm=0.0, couleur="#000000"):
    """SVG (unités = mm, sans width/height) du texte en lettres pleines.

    hauteur_mm : hauteur des majuscules. Renvoie (svg, largeur_mm, hauteur_mm).
    """
    font = _font(chemin)
    gs = font.getGlyphSet()
    cmap = font.getBestCmap()
    hmtx = font["hmtx"]
    cap = getattr(font["OS/2"], "sCapHeight", 0) if "OS/2" in font else 0
    if not cap and "H" in cmap:
        from fontTools.pens.boundsPen import BoundsPen
        bp = BoundsPen(gs)
        gs[cmap[ord("H")]].draw(bp)
        cap = bp.bounds[3] if bp.bounds else 0
    cap = cap or 0.7 * font["head"].unitsPerEm
    k = hauteur_mm / cap
    desc = abs(font["hhea"].descent) * k if "hhea" in font else 0.25 * hauteur_mm
    paires = {}
    if "kern" in font:
        try:
            for t in font["kern"].kernTables:
                paires.update(t.kernTable)
        except Exception:
            pass

    lignes = []
    for i, ligne in enumerate(str(texte).replace("\r", "").split("\n")):
        base_y = hauteur_mm + i * interligne * hauteur_mm
        x, chemins, prec = 0.0, [], None
        for car in ligne:
            g = cmap.get(ord(car)) or cmap.get(ord("?"))
            if g is None:
                continue
            if prec and (prec, g) in paires:
                x += paires[(prec, g)] * k
            pen = SVGPathPen(gs)
            gs[g].draw(TransformPen(pen, (k, 0, 0, -k, x, base_y)))
            d = pen.getCommands()
            if d:
                chemins.append(d)
            x += hmtx[g][0] * k + espacement_mm
            prec = g
        lignes.append((x, chemins))

    largeur = max((l for l, _ in lignes), default=0) or 1
    hauteur = hauteur_mm + (len(lignes) - 1) * interligne * hauteur_mm + desc
    corps = []
    for l, chemins in lignes:
        dx = {"gauche": 0, "droite": largeur - l}.get(alignement, (largeur - l) / 2)
        corps.append(f'<g transform="translate({dx:.3f},0)">' +
                     "".join(f'<path d="{escape(d)}"/>' for d in chemins) + "</g>")
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largeur:.3f} {hauteur:.3f}">'
           f'<!-- L\'atelier de Soizig : texte en lettres pleines, unités en mm -->'
           f'<g fill="{couleur}" fill-rule="nonzero">{"".join(corps)}</g></svg>')
    return svg, largeur, hauteur


def apercu(ident, texte="Soizig"):
    """Petit SVG d'aperçu de la police (pour l'interface)."""
    chemin = chemin_police(ident)
    if not chemin:
        return None
    svg, _, _ = texte_en_svg(texte, chemin, 10, couleur="#2f2a26")
    return svg
