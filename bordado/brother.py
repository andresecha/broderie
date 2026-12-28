"""Palette des 64 fils Brother utilisée par le format PEC (partie lue par la machine).

Dans un fichier .pes, la machine n'affiche pas une couleur RVB libre : chaque
changement de fil pointe vers un numéro de cette palette. On choisit donc nous-
mêmes le fil Brother le plus proche (en Lab, plus fidèle à l'œil) pour que
l'aperçu montre exactement ce que l'écran de la machine annoncera.
"""
from __future__ import annotations

import numpy as np

# (numéro, nom français, couleur) — même ordre que pyembroidery.EmbThreadPec
FILS = [
    (1, "Bleu de Prusse", "#0e1f7c"), (2, "Bleu", "#0a55a3"), (3, "Vert sarcelle", "#008777"),
    (4, "Bleuet", "#4b6baf"), (5, "Rouge", "#ed171f"), (6, "Brun roux", "#d15c00"),
    (7, "Magenta", "#913697"), (8, "Lilas clair", "#e49acb"), (9, "Lilas", "#915fac"),
    (10, "Vert menthe", "#9ed67d"), (11, "Or foncé", "#e8a900"), (12, "Orange", "#feba35"),
    (13, "Jaune", "#ffff00"), (14, "Vert anis", "#70bc1f"), (15, "Laiton", "#ba9800"),
    (16, "Argent", "#a8a8a8"), (17, "Brun roussâtre", "#7d6f00"), (18, "Crème", "#ffffb3"),
    (19, "Étain", "#4f5556"), (20, "Noir", "#000000"), (21, "Outremer", "#0b3d91"),
    (22, "Pourpre royal", "#770176"), (23, "Gris foncé", "#293133"), (24, "Brun foncé", "#2a1301"),
    (25, "Rose soutenu", "#f64a8a"), (26, "Brun clair", "#b27624"), (27, "Rose saumon", "#fcbbc5"),
    (28, "Vermillon", "#fe370f"), (29, "Blanc", "#f0f0f0"), (30, "Violet", "#6a1c8a"),
    (31, "Vert d'eau", "#a8ddc4"), (32, "Bleu ciel", "#2584bb"), (33, "Potiron", "#feb343"),
    (34, "Jaune crème", "#fff36b"), (35, "Kaki", "#d0a660"), (36, "Brun argile", "#d15400"),
    (37, "Vert feuille", "#66ba49"), (38, "Bleu paon", "#134a46"), (39, "Gris", "#878787"),
    (40, "Gris chaud", "#d8ccc6"), (41, "Olive foncé", "#435607"), (42, "Rose chair", "#fdd9de"),
    (43, "Rose", "#f993bc"), (44, "Vert profond", "#003822"), (45, "Lavande", "#b2afd4"),
    (46, "Glycine", "#686ab0"), (47, "Beige", "#efe3b9"), (48, "Carmin", "#f73866"),
    (49, "Rouge ambré", "#b54b64"), (50, "Vert olive", "#132b1a"), (51, "Fuchsia foncé", "#c70156"),
    (52, "Mandarine", "#fe9e32"), (53, "Bleu clair", "#a8deeb"), (54, "Vert émeraude", "#00673e"),
    (55, "Pourpre", "#4e2990"), (56, "Vert mousse", "#2f7e20"), (57, "Rose chair clair", "#ffcccc"),
    (58, "Or moisson", "#ffd911"), (59, "Bleu électrique", "#095ba6"), (60, "Jaune citron", "#f0f970"),
    (61, "Vert frais", "#e3f35b"), (62, "Orange vif", "#ff9900"), (63, "Jaune crème clair", "#fff08d"),
    # 64 « Appliqué » est un repère de placement, pas un vrai fil : exclu.
]


def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _lab(rgb):
    c = np.asarray(rgb, float) / 255.0
    c = np.where(c > 0.04045, ((c + 0.055) / 1.055) ** 2.4, c / 12.92)
    m = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = (c @ m.T) / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]),
                     200 * (f[..., 1] - f[..., 2])], -1)


_LAB = _lab([hex_rgb(h) for _, _, h in FILS])


def plus_proche(rgb):
    """Fil Brother le plus proche d'une couleur RVB -> dict(num, nom, hex)."""
    d = ((_LAB - _lab(rgb)) ** 2).sum(-1)
    num, nom, h = FILS[int(d.argmin())]
    return {"num": num, "nom": nom, "hex": h}


def par_numero(num):
    for n, nom, h in FILS:
        if n == int(num):
            return {"num": n, "nom": nom, "hex": h}
    raise KeyError(num)
