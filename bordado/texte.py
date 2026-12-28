"""Lettrage avec des polices « à un trait » (Hershey).

Ces polices décrivent chaque lettre par sa ligne centrale (comme un stylo), pas
par un contour : c'est exactement ce qu'il faut pour broder à un seul fil
(point droit ou point triple) ou pour poser une colonne satin sur le trait.
Les polices Hershey ne connaissent que l'ASCII : les accents français (é è ê ë
à â î ï ô ù û ü ç œ…) sont ajoutés ici à la main au-dessus de la lettre de base.
"""
from __future__ import annotations

import math
import unicodedata
from functools import lru_cache

from HersheyFonts import HersheyFonts

from .puntadas import trait
from .satin import satin

POLICES = {  # identifiant Hershey -> nom affiché
    "futural": "Simple",
    "futuram": "Simple épaisse",
    "rowmans": "Classique",
    "rowmand": "Classique épaisse",
    "timesr": "Journal",
    "timesi": "Journal italique",
    "timesrb": "Journal gras",
    "scripts": "Écriture liée",
    "scriptc": "Écriture liée épaisse",
    "cursive": "Cursive",
    "gothiceng": "Gothique",
}

LIGATURES = {"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "’": "'", "‘": "'",
             "«": '"', "»": '"', "“": '"', "”": '"', "–": "-", "—": "-", "…": "...",
             " ": " ", " ": " "}

# Accents en unités Hershey (hauteur des capitales = 21), origine au centre de
# la lettre, au-dessus de la hauteur de la lettre ; y vers le bas.
_ACCENTS = {
    "́": [[(-1.0, -1.5), (2.0, -5.0)]],                            # aigu
    "̀": [[(-2.0, -5.0), (1.0, -1.5)]],                            # grave
    "̂": [[(-3.0, -1.5), (0.0, -4.5), (3.0, -1.5)]],               # circonflexe
    "̈": [[(-2.5, -2.0), (-2.0, -3.0), (-1.5, -2.0), (-2.5, -2.0)],  # tréma
               [(1.5, -2.0), (2.0, -3.0), (2.5, -2.0), (1.5, -2.0)]],
    "̃": [[(-3.0, -2.0), (-1.5, -3.5), (1.5, -2.0), (3.0, -3.5)]],  # tilde
    "̊": [[(0, -1.5), (1.2, -2.7), (0, -3.9), (-1.2, -2.7), (0, -1.5)]],  # rond
}
_CEDILLE = [[(0.0, 0.0), (1.5, 2.0), (0.0, 3.5), (-1.5, 3.0)]]


@lru_cache(maxsize=None)
def _police(nom):
    f = HersheyFonts()
    f.load_default_font(nom if nom in POLICES else "futural")
    g = f.all_glyphs
    ys = lambda c: [y for s in g[c].strokes for _, y in s] if c in g else [0]
    return g, min(ys("x")), min(ys("H")), g["H"].base_line


def traits_texte(texte, police="futural", hauteur_mm=10.0, interligne=1.6,
                 espacement=0.0, alignement="centre", avec_lettres=False):
    """Lignes centrales du texte en mm (y vers le bas), coin haut-gauche à 0,0.

    avec_lettres=True : renvoie aussi, pour chaque trait, le numéro de sa lettre
    (dans l'ordre de lecture), pour broder lettre après lettre.
    """
    num = -1
    glyphes, haut_x, haut_cap, ligne_base = _police(police)
    unite = hauteur_mm / (ligne_base - haut_cap)   # mm par unité Hershey
    lignes = []
    for ligne in str(texte).replace("\r", "").split("\n"):
        x, traits = 0.0, []
        for car in ligne:
            car = LIGATURES.get(car, car)
            for sous in car:
                num += 1
                d = unicodedata.normalize("NFD", sous)
                base, marques = d[0], d[1:]
                g = glyphes.get(base) or glyphes.get("?")
                if g is None:
                    continue
                cx = x + g.char_width / 2
                for st in g.strokes:
                    # i, j accentués : on retire leur point.
                    if marques and base in "ij" and max(y for _, y in st) < haut_x - 0.5:
                        continue
                    traits.append((num, [(x + px - g.left_offset, py) for px, py in st]))
                haut = haut_x if (base.islower() and base not in "bdfhklt") else haut_cap
                for m in marques:
                    if m == "̧":
                        for st in _CEDILLE:
                            traits.append((num, [(cx + a, ligne_base + b) for a, b in st]))
                    elif m in _ACCENTS:
                        for st in _ACCENTS[m]:
                            traits.append((num, [(cx + a, haut - 1 + b) for a, b in st]))
                x += g.char_width + espacement / unite
        lignes.append((x, traits))

    largeur_max = max((l for l, _ in lignes), default=0)
    pas = interligne * (ligne_base - haut_cap)
    resultat, ids = [], []
    for i, (largeur, traits) in enumerate(lignes):
        dx = {"gauche": 0, "droite": largeur_max - largeur}.get(alignement, (largeur_max - largeur) / 2)
        for n, st in traits:
            resultat.append([((px + dx) * unite, (py + i * pas) * unite) for px, py in st])
            ids.append(n)
    if not resultat:
        return ([], []) if avec_lettres else []
    minx = min(p[0] for st in resultat for p in st)
    miny = min(p[1] for st in resultat for p in st)
    resultat = [[(px - minx, py - miny) for px, py in st] for st in resultat]
    return (resultat, ids) if avec_lettres else resultat


def broder_texte(traits, style="triple", epaisseur_mm=1.5, densidad=0.4, hauteur_mm=10.0,
                 lettres=None, sens="lecture"):
    """Points de broderie pour les traits du texte.

    lettres : numéro de lettre de chaque trait (voir traits_texte). On brode alors
    lettre après lettre (dans le sens demandé) et, dans chaque lettre, au plus court.
    """
    largo = min(2.5, max(1.0, hauteur_mm / 5))
    if lettres is None:
        lettres = [0] * len(traits)
    morceaux = []
    for lettre, st in zip(lettres, traits):
        if len(st) < 2:
            continue
        if style == "satin":
            # Une colonne par segment entre deux angles vifs : pas de pointes.
            longueur = sum(math.dist(a, b) for a, b in zip(st, st[1:]))
            if longueur < max(1.2, 1.5 * epaisseur_mm):   # points, apostrophes
                t = trait(st, "triple", 0.6)
                if len(t) >= 2:
                    morceaux.append((lettre, t))
                continue
            for piece in _couper_angles(st, 50):
                t = satin(piece, epaisseur_mm, densidad * 0.9, base=epaisseur_mm > 1.5)
                if len(t) >= 2:
                    morceaux.append((lettre, t))
            continue
        t = trait(st, style, largo)
        if len(t) >= 2:
            morceaux.append((lettre, t))

    # Lettres dans le sens demandé (par défaut l'ordre de lecture).
    from .ordre import boite_points, ordonner
    nums = sorted({n for n, _ in morceaux})
    if sens in ("lecture", "texte") or len(nums) <= 1:
        ordre_lettres = nums
    else:
        boites = [boite_points([p for n, t in morceaux if n == k for p in t]) for k in nums]
        ordre_lettres = [nums[i] for i in ordonner(boites, sens)]

    tramos, pos = [], None
    for k in ordre_lettres:
        pend = [t for n, t in morceaux if n == k]
        # dans la lettre : on commence par le trait le plus à gauche, puis au plus proche
        while pend:
            if pos is None:
                i, inv = min(((j, v) for j in range(len(pend)) for v in (False, True)),
                             key=lambda c: pend[c[0]][-1 if c[1] else 0][0])
            else:
                i, inv = min(((j, v) for j in range(len(pend)) for v in (False, True)),
                             key=lambda c: math.dist(pos, pend[c[0]][-1 if c[1] else 0]))
            t = pend.pop(i)
            t = t[::-1] if inv else t
            # on enchaîne sans couper si les traits se touchent
            if tramos and math.dist(tramos[-1][-1], t[0]) < 0.4:
                tramos[-1] += t[1:]
            else:
                tramos.append(list(t))
            pos = tramos[-1][-1]
    return tramos


SIMPLE = {"futuram": "futural", "rowmand": "rowmans", "scriptc": "scripts", "timesrb": "timesr"}


def police_pour_style(police, style):
    """Les polices « épaisses » doublent le trait : en satin on prend la simple."""
    return SIMPLE.get(police, police) if style == "satin" else police


def _couper_angles(st, seuil_deg):
    morceaux, actuel = [], [st[0]]
    for i in range(1, len(st) - 1):
        actuel.append(st[i])
        a = math.atan2(st[i][1] - st[i - 1][1], st[i][0] - st[i - 1][0])
        b = math.atan2(st[i + 1][1] - st[i][1], st[i + 1][0] - st[i][0])
        d = abs((b - a + math.pi) % (2 * math.pi) - math.pi)
        if math.degrees(d) > seuil_deg:
            morceaux.append(actuel)
            actuel = [st[i]]
    actuel.append(st[-1])
    morceaux.append(actuel)
    return [m for m in morceaux if len(m) >= 2]


def apercu_police(nom, texte="Soizig"):
    """Chemin SVG (attribut d) pour montrer la police dans l'interface."""
    traits = traits_texte(texte, nom, 10)
    return " ".join("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in st) for st in traits)
