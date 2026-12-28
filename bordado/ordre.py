"""Sens de broderie : dans quel ordre la machine brode les formes d'une même couleur.

- "lecture" : rangée par rangée, de haut en bas, et de gauche à droite dans chaque
  rangée (comme on lit). Les lettres d'un texte sortent dans l'ordre du mot.
- "gauche"  : colonne par colonne, de gauche à droite, de haut en bas dans chaque colonne.
- "centre"  : du centre vers l'extérieur (le tissu se tend moins : conseillé pour
  les grands motifs).
- "auto"    : toujours la forme la plus proche (le moins de fil de saut possible).
"""
from __future__ import annotations

import math

SENS = ("lecture", "gauche", "centre", "auto")   # + "texte" (interne : lettres)


def _rangees(boites, axe):
    """Regroupe les éléments en rangées (axe=1) ou colonnes (axe=0) qui se chevauchent."""
    a0, a1 = (1, 3) if axe == 1 else (0, 2)
    ordre = sorted(range(len(boites)), key=lambda i: (boites[i][a0] + boites[i][a1]) / 2)
    rangees = []
    for i in ordre:
        lo, hi = boites[i][a0], boites[i][a1]
        if rangees:
            r = rangees[-1]
            chev = min(hi, r["hi"]) - max(lo, r["lo"])
            if chev > 0.3 * min(hi - lo or 1e-9, r["hi"] - r["lo"] or 1e-9):
                r["el"].append(i)
                r["lo"], r["hi"] = min(lo, r["lo"]), max(hi, r["hi"])
                continue
        rangees.append({"lo": lo, "hi": hi, "el": [i]})
    return [r["el"] for r in rangees]


def ordonner(boites, sens="lecture", depart=None, distance=None):
    """Ordre (liste d'indices) des éléments dont on donne les boîtes (minx, miny, maxx, maxy).

    distance(i, pos) : distance de la position actuelle de l'aiguille à l'élément i
    (par défaut : à son centre).

    "texte"            : rangées strictes, de gauche à droite (ordre de lecture des lettres).
    "lecture"/"gauche"/"centre" : on avance dans le sens demandé, mais à chaque pas on
    prend la forme la plus proche parmi celles qui ne font pas revenir en arrière ;
    revenir en arrière est pénalisé. On garde ainsi un sens clair ET des sauts courts
    (moins de coupes de fil).
    "auto"             : toujours la plus proche.
    """
    n = len(boites)
    if n <= 1:
        return list(range(n))
    centres = [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in boites]
    if sens == "texte":
        sortie = []
        for r in _rangees(boites, 1):
            sortie += sorted(r, key=lambda i: centres[i][0])
        return sortie

    dist = distance or (lambda k, pos: math.dist(centres[k], pos))
    cx = (min(b[0] for b in boites) + max(b[2] for b in boites)) / 2
    cy = (min(b[1] for b in boites) + max(b[3] for b in boites)) / 2
    if sens == "lecture":
        avance = [c[1] for c in centres]                 # vers le bas
    elif sens == "gauche":
        avance = [c[0] for c in centres]                 # vers la droite
    elif sens == "centre":
        avance = [math.dist(c, (cx, cy)) for c in centres]   # vers l'extérieur
    else:
        avance = None

    pend, sortie, pos = list(range(n)), [], depart
    front = None
    while pend:
        if pos is None or front is None and avance is not None:
            i = min(pend, key=lambda k: (avance[k] if avance else centres[k][1], centres[k][0]))
            if pos is not None and avance is None:
                i = min(pend, key=lambda k: dist(k, pos))
        else:
            def cout(k):
                c = dist(k, pos)
                if avance is not None and avance[k] < front:
                    c += 3.0 * (front - avance[k])       # retour en arrière pénalisé
                return c
            i = min(pend, key=cout)
        pend.remove(i)
        sortie.append(i)
        pos = centres[i]
        if avance is not None:
            front = avance[i] if front is None else max(front, avance[i])
    return sortie


def boite_points(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))
