"""Planche d'essais : un fichier de test à broder pour régler l'atelier sur du vrai tissu.

On brode la planche sur le tissu, on regarde chaque case et on note la
meilleure. Ces choix deviennent les réglages de l'atelier pour ce tissu
(densité, compensation, épaisseur de satin, taille minimale du texte…).
Conçue pour le très grand cadre 16 × 26 cm de la NV870 SE.
"""
from __future__ import annotations

import math

from shapely.geometry import Point, box

from .brother import hex_rgb, par_numero
from .exportar import _ordenar_tramos
from .puntadas import puntadas_poligono, trait
from .satin import satin, satin_borde
from .texte import broder_texte, traits_texte

VERSION = 1

# Ce que teste chaque case : code -> (série, valeur, explication)
CASES = {
    "A1": ("densite", 0.36, "Remplissage dense (rangs à 0,36 mm)"),
    "A2": ("densite", 0.42, "Remplissage normal (0,42 mm)"),
    "A3": ("densite", 0.50, "Remplissage léger (0,50 mm)"),
    "B1": ("compensation", 0.0, "Sans compensation : le remplissage atteint-il le contour ?"),
    "B2": ("compensation", 0.15, "Compensation 0,15 mm"),
    "B3": ("compensation", 0.30, "Compensation 0,30 mm"),
    "C1": ("satin", 1.0, "Colonne satin de 1 mm"),
    "C2": ("satin", 2.0, "Colonne satin de 2 mm"),
    "C3": ("satin", 3.0, "Colonne satin de 3 mm"),
    "C4": ("satin", 4.0, "Colonne satin de 4 mm"),
    "D1": ("trait", "droit", "Trait au point droit (un passage)"),
    "D2": ("trait", "triple", "Trait au point triple"),
    "D3": ("trait", "satin", "Trait en satin fin (1,2 mm)"),
    "E1": ("texte", 5, "Texte de 5 mm au point triple"),
    "E2": ("texte", 8, "Texte de 8 mm au point triple"),
    "E3": ("texte", 12, "Texte de 12 mm au point triple"),
    "E4": ("texte_satin", 10, "Texte de 10 mm en satin"),
    "F1": ("bordure", 1.5, "Rond rempli avec bordure satin 1,5 mm"),
    "F2": ("bordure", 0, "Rond rempli sans bordure"),
}


def _etiquette(code, x, y, h=4.0):
    tr = broder_texte(traits_texte(code, "futural", h), "droit", hauteur_mm=h)
    return [[(px + x, py + y) for px, py in t] for t in tr]


def _texte(txt, x, y, h, style):
    tr = broder_texte(traits_texte(txt, "futural" if style != "satin" else "futural", h), style,
                      epaisseur_mm=max(0.9, h * 0.12), hauteur_mm=h)
    return [[(px + x, py + y) for px, py in t] for t in tr]


def planche(fil_principal=20, fil_repere=5):
    """Blocs (couleur, tramos) de la planche + liste des cases pour la fiche."""
    c1 = hex_rgb(par_numero(fil_principal)["hex"])
    c2 = hex_rgb(par_numero(fil_repere)["hex"])
    principal, repere = [], []
    cote = 20.0

    # A — densité
    for i, code in enumerate(("A1", "A2", "A3")):
        x = i * 28
        carre = box(x, 0, x + cote, cote).buffer(0.15, join_style="mitre")
        principal += puntadas_poligono(carre, 45, CASES[code][1], 3.0, refuerzo=True)
        principal += _etiquette(code, x + 6, cote + 3)

    # B — compensation : le contour de référence (2e fil) marque la taille exacte voulue
    for i, code in enumerate(("B1", "B2", "B3")):
        x, y = i * 28, 34
        nominal = box(x, y, x + cote, y + cote)
        comp = CASES[code][1]
        forme = nominal.buffer(comp, join_style="mitre") if comp else nominal
        principal += puntadas_poligono(forme, 45, 0.42, 3.0, refuerzo=True)
        principal += _etiquette(code, x + 6, y + cote + 3)
        repere.append(trait(list(nominal.exterior.coords), "droit", 2.0, cerrado=True))

    # C — largeurs de satin
    for i, code in enumerate(("C1", "C2", "C3", "C4")):
        x, y = 4 + i * 18, 68
        principal.append(satin([(x, y), (x, y + 25)], CASES[code][1], 0.4))
        principal += _etiquette(code, x - 3, y + 28)

    # D — traits ondulés
    for i, code in enumerate(("D1", "D2", "D3")):
        y = 112 + i * 12
        onde = [(t, y + 2.5 * math.sin(t / 8)) for t in [k * 0.5 for k in range(161)]]
        style = CASES[code][1]
        principal.append(satin(onde, 1.2, 0.4) if style == "satin" else trait(onde, style, 2.0))
        principal += _etiquette(code, 86, y - 2)

    # E — tailles de texte
    y = 150
    for code in ("E1", "E2", "E3", "E4"):
        serie, h, _ = CASES[code]
        principal += _texte("Soizig", 0, y, h, "satin" if serie == "texte_satin" else "triple")
        principal += _etiquette(code, 86, y + h / 2 - 2)
        y += h + 7

    # F — bordure satin
    for i, code in enumerate(("F1", "F2")):
        cx, cy, r = 11 + i * 32, 232, 11
        rond = Point(cx, cy).buffer(r, 64)
        b = CASES[code][1]
        principal += puntadas_poligono(rond.buffer(-b * 0.5) if b else rond, 45, 0.42, 3.0)
        if b:
            principal += satin_borde(rond, b, 0.38)
        principal += _etiquette(code, cx - 3, cy + r + 2)

    blocs = [(c1, _ordenar_tramos([t for t in principal if len(t) >= 2])),
             (c2, _ordenar_tramos([t for t in repere if len(t) >= 2]))]
    cases = [{"code": k, "serie": v[0], "valeur": v[1], "explication": v[2]} for k, v in CASES.items()]
    return blocs, cases


def reglages_depuis_retour(retour):
    """Traduit les cases choisies par la brodeuse en réglages pour un tissu."""
    r = {}
    meilleur = retour.get("meilleurs", {})
    if meilleur.get("A") in CASES:
        r["densite_mm"] = CASES[meilleur["A"]][1]
    if meilleur.get("B") in CASES:
        r["compensation"] = CASES[meilleur["B"]][1]
    if meilleur.get("C") in CASES:          # satin le plus fin qui reste joli
        r["satin_min_mm"] = CASES[meilleur["C"]][1]
    if meilleur.get("D") in CASES:
        r["style_traits"] = CASES[meilleur["D"]][1]
    if meilleur.get("E") in CASES:          # plus petit texte lisible
        r["texte_min_mm"] = CASES[meilleur["E"]][1]
    if meilleur.get("F") in CASES:
        r["bordure_mm"] = CASES[meilleur["F"]][1]
    return r


# Cases gardées sur la petite planche (cadre moyen 10 × 10 cm) : E3 ne tient pas.
CASES_10 = [k for k in CASES if k != "E3"]


def planche_10x10(fil_principal=20, fil_repere=5):
    """Même planche, resserrée pour le cadre moyen 10 × 10 cm (zone ≈ 90 × 90 mm)."""
    c1 = hex_rgb(par_numero(fil_principal)["hex"])
    c2 = hex_rgb(par_numero(fil_repere)["hex"])
    principal, repere = [], []
    cote, pas, h_et = 12.0, 15.6, 3.0

    # Ligne 1 : A1 A2 A3 puis B1 B2 B3 (carrés de 12 mm)
    for i, code in enumerate(("A1", "A2", "A3", "B1", "B2", "B3")):
        x = i * pas
        serie, val, _ = CASES[code]
        nominal = box(x, 0, x + cote, cote)
        if serie == "densite":
            forme, dens = nominal.buffer(0.15, join_style="mitre"), val
        else:
            forme = nominal.buffer(val, join_style="mitre") if val else nominal
            dens = 0.42
            repere.append(trait(list(nominal.exterior.coords), "droit", 2.0, cerrado=True))
        principal += puntadas_poligono(forme, 45, dens, 3.0, refuerzo=True)
        principal += _etiquette(code, x + 3, cote + 2, h_et)

    # Ligne 2 : colonnes satin à gauche, traits ondulés à droite
    for i, code in enumerate(("C1", "C2", "C3", "C4")):
        x, y = 2 + i * 8.5, 22
        principal.append(satin([(x, y), (x, y + 18)], CASES[code][1], 0.4))
        principal += _etiquette(code, x - 2, y + 20, h_et)
    for i, code in enumerate(("D1", "D2", "D3")):
        y = 25 + i * 8
        onde = [(38 + t, y + 1.8 * math.sin(t / 6)) for t in [k * 0.5 for k in range(81)]]
        style = CASES[code][1]
        principal.append(satin(onde, 1.2, 0.4) if style == "satin" else trait(onde, style, 2.0))
        principal += _etiquette(code, 81, y - 1.5, h_et)

    # Ligne 3 : textes à gauche, ronds à droite
    y = 50
    for code in ("E1", "E2", "E4"):
        serie, h, _ = CASES[code]
        principal += _texte("Soizig", 0, y, h, "satin" if serie == "texte_satin" else "triple")
        principal += _etiquette(code, 46, y + h / 2 - 1.5, h_et)
        y += h + 4
    for i, code in enumerate(("F1", "F2")):
        cx, cy, r = 61 + i * 20, 60, 8
        rond = Point(cx, cy).buffer(r, 64)
        b = CASES[code][1]
        principal += puntadas_poligono(rond.buffer(-b * 0.5) if b else rond, 45, 0.42, 3.0)
        if b:
            principal += satin_borde(rond, b, 0.38)
        principal += _etiquette(code, cx - 2, cy + r + 2, h_et)

    blocs = [(c1, _ordenar_tramos([t for t in principal if len(t) >= 2])),
             (c2, _ordenar_tramos([t for t in repere if len(t) >= 2]))]
    cases = [{"code": k, "serie": CASES[k][0], "valeur": CASES[k][1], "explication": CASES[k][2]}
             for k in CASES_10]
    return blocs, cases
