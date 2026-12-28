"""Flux complet image/texte -> broderie, partagé par la ligne de commande et la web."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

from .brother import hex_rgb, par_numero, plus_proche
from .calco import calcar
import os
import tempfile

from . import lettres, machine
from .exportar import (construir_patron, estadisticas, fusionner_sauts, nettoyer_points, planificar,
                       previsualizar, previsualizar_calco, sauts)
from .texte import broder_texte, police_pour_style, traits_texte

AROS_BROTHER = [(c["l"], c["h"]) for c in machine.CADRES]


@dataclass
class Opciones:
    ancho_mm: float = 90.0
    colores: int = 4
    fondo: str = "auto"            # "auto" o "conservar"
    densidad: float = 0.4          # mm entre líneas
    largo: float = 3.0             # mm por puntada de relleno
    angulo: float = 45.0
    min_area: float = 3.0          # mm²
    compensacion: float = 0.15     # mm añadidos a cada forma (tirón del hilo)
    refuerzo: bool = True
    lineas_satin: bool = True      # tratar las formas finas como líneas
    ancho_max_linea: float = 4.0   # mm; más fino que esto -> línea
    estilo_formas: str = "rempli"  # "rempli" o "contour"
    estilo_trait: str = "satin"    # "satin", "triple" o "droit"
    borde: float | None = None     # mm de borde satín; None = sin borde
    color_borde: tuple | None = None
    couleur_traits: int | None = None
    sens: str = "lecture"          # ordre de broderie : lecture, gauche, centre, auto (voir ordre.py)
    fils: dict = field(default_factory=dict)    # índice -> número de hilo Brother
    omitir: set = field(default_factory=set)    # índices que no se bordan
    inclure: set = field(default_factory=set)   # SVG : couleurs de fond que l'on veut quand même broder
    cadre: str = "tg"              # id del bastidor de la NV870 SE (machine.CADRES)
    coupe_sauts: bool = True       # la máquina tiene « COUPE DE POINT SAUTÉ »
    seuil_coupe: int = 5           # mm: la máquina no corta los saltos ≤ este valor
    nombre: str = "SOIZIG"
    # Texto
    texte: str = ""
    mode_texte: str = "trait"      # "trait" (Hershey, un trait) o "plein" (fuente TTF proyectada en SVG)
    police_ttf: str = ""           # id de lettres.polices()
    police: str = "futural"
    hauteur_texte: float = 10.0
    style_texte: str = "triple"    # "droit", "triple" o "satin"
    epaisseur_texte: float = 1.5
    couleur_texte: int = 20        # número Brother (20 = negro)
    position_texte: str = "dessous"  # "dessous" o "dessus" de la imagen
    alignement: str = "centre"


def hex_a_rgb(h):
    return hex_rgb(h)


def rgb_a_hex(c):
    return "#%02x%02x%02x" % tuple(int(v) for v in c[:3])


@dataclass
class Resultado:
    fils: list              # [{indice, detecte, brother, omis}]
    regiones: list
    bloques: list
    patron: object
    stats: dict
    aro: tuple | None
    sequence: list = field(default_factory=list)   # fils dans l'ordre de broderie
    svg_texte: str = ""                              # texte projeté en SVG (lettres pleines)

    def pes(self):
        from .exportar import pes_octets
        return pes_octets(self.patron)

    @property
    def detectados(self):
        return [f["detecte"] for f in self.fils]

    def png_calco(self):
        buf = io.BytesIO()
        if self.regiones:
            previsualizar_calco(self.regiones, buf)
        else:
            previsualizar(self.bloques, buf)
        return buf.getvalue()

    def png_puntadas(self):
        buf = io.BytesIO()
        previsualizar(self.bloques, buf, aro=self.aro)
        return buf.getvalue()


def _bornes(bloques):
    pts = [p for _, tr in bloques for t in tr for p in t]
    return (min(p[0] for p in pts), min(p[1] for p in pts),
            max(p[0] for p in pts), max(p[1] for p in pts))


def generar(ruta, op: Opciones) -> Resultado:
    regiones, fils, bloques = [], [], []
    if ruta:
        svg = str(ruta).lower().endswith(".svg")
        # SVG : on garde toutes les couleurs, le blanc (fond) est seulement décoché par
        # défaut ; la brodeuse peut cocher ou décocher chaque couleur dans la liste.
        regiones = calcar(ruta, ancho_mm=op.ancho_mm, n_colores=op.colores,
                          fondo="conservar" if svg else op.fondo,
                          min_area_mm2=op.min_area, compensacion_mm=op.compensacion)
        elegidas = []
        for i, r in enumerate(regiones):
            detecte = rgb_a_hex(r.color)
            fil = par_numero(op.fils[i]) if i in op.fils else plus_proche(r.color)
            fond = svg and op.fondo == "auto" and min(r.color) >= 235
            omis = i in op.omitir or (fond and i not in op.inclure)
            fils.append({"indice": i, "detecte": detecte, "brother": fil, "omis": omis, "fond": fond})
            if omis:
                continue
            r.color = hex_rgb(fil["hex"])   # le fil réel de la machine
            elegidas.append(r)
        regiones = elegidas
        borde_rgb = hex_rgb(plus_proche(op.color_borde)["hex"]) if op.color_borde else None
        if regiones:
            bloques = planificar(regiones, op.angulo, op.densidad, op.largo, op.refuerzo,
                                 lineas_satin=op.lineas_satin, ancho_max_linea=op.ancho_max_linea,
                                 borde=op.borde, color_borde=borde_rgb,
                                 estilo_formas=op.estilo_formas, estilo_trait=op.estilo_trait,
                                 color_traits=(hex_rgb(par_numero(op.couleur_traits)["hex"])
                                               if op.couleur_traits else None),
                                 sens=op.sens)

    svg_texte = ""
    if op.texte.strip():
        couleur = hex_rgb(par_numero(op.couleur_texte)["hex"])
        tramos = []
        # Le texte se brode toujours lettre après lettre, dans l'ordre de lecture.
        sens_texte = "texte"
        chemin = lettres.chemin_police(op.police_ttf) if op.mode_texte == "plein" else None
        if chemin:
            # Lettres pleines : texte projeté en contours SVG, puis brodé comme une image.
            svg_texte, _, _ = lettres.texte_en_svg(op.texte, chemin, op.hauteur_texte,
                                                   alignement=op.alignement)
            with tempfile.NamedTemporaryFile("w", suffix=".svg", delete=False) as f:
                f.write(svg_texte)
            try:
                regs = calcar(f.name, ancho_mm=None, min_area_mm2=0.3,
                              compensacion_mm=op.compensacion, fondo="conservar")
            finally:
                os.unlink(f.name)
            for r in regs:
                r.color = couleur
            un_fil = op.style_texte in ("droit", "triple")
            bl = planificar(regs, op.angulo, op.densidad, op.largo, op.refuerzo,
                            lineas_satin=True, ancho_max_linea=op.ancho_max_linea,
                            estilo_formas="contour" if un_fil else "rempli",
                            estilo_trait=op.style_texte if un_fil else "satin", sens=sens_texte)
            tramos = [t for _, tr in bl for t in tr]
        else:
            traits, nums = traits_texte(op.texte, police_pour_style(op.police, op.style_texte),
                                        op.hauteur_texte, alignement=op.alignement, avec_lettres=True)
            tramos = broder_texte(traits, op.style_texte, op.epaisseur_texte, op.densidad, op.hauteur_texte,
                                  lettres=nums, sens=sens_texte)
        if tramos:
            x0t = min(p[0] for t in tramos for p in t)
            y0t = min(p[1] for t in tramos for p in t)
            tramos = [[(x - x0t, y - y0t) for x, y in t] for t in tramos]
            tw = max(p[0] for t in tramos for p in t)
            th = max(p[1] for t in tramos for p in t)
            if bloques:
                x0, y0, x1, y1 = _bornes(bloques)
                ecart = max(3.0, op.hauteur_texte * 0.5)
                dx = (x0 + x1) / 2 - tw / 2
                dy = y1 + ecart if op.position_texte != "dessus" else y0 - ecart - th
                tramos = [[(x + dx, y + dy) for x, y in t] for t in tramos]
            if op.position_texte == "dessus":
                bloques.insert(0, (couleur, tramos))
            else:
                bloques.append((couleur, tramos))

    if not bloques:
        if ruta and not regiones and fils:
            raise ValueError("Il ne reste rien à broder : cochez au moins un fil.")
        if ruta:
            raise ValueError("Aucun point généré : les formes sont peut-être trop petites. "
                             "Agrandissez la broderie ou diminuez « Ignorer les petites taches ».")
        raise ValueError("Choisissez une image ou écrivez un texte.")

    return finaliser(bloques, op, fils, regiones, svg_texte)


def finaliser(bloques, op: Opciones, fils=(), regiones=(), svg_texte="") -> Resultado:
    """Fusion des fils, cadre (rotation), limites de la machine, statistiques, fichier."""
    bloques = fusionner_couleurs(bloques)
    bloques = fusionner_sauts(bloques, machine.SAUT_FUSION_MM)
    bloques = nettoyer_points(bloques, machine.POINT_MIN_MM)

    # Cadre : si le motif ne tient que tourné d'un quart de tour, on le tourne
    # dans le fichier (le haut du motif vers la gauche du cadre).
    c = machine.cadre(op.cadre)
    st = estadisticas(bloques)
    w, h = st["ancho_mm"], st["alto_mm"]
    tourne = False
    if not (w <= c["l"] and h <= c["h"]) and (h <= c["l"] and w <= c["h"]):
        bloques = [(rgb, [[(y, -x) for x, y in t] for t in tr]) for rgb, tr in bloques]
        tourne = True
        st = estadisticas(bloques)
        w, h = st["ancho_mm"], st["alto_mm"]

    zl, zh = machine.ZONE_MAX
    if not ((w <= zl and h <= zh) or (h <= zl and w <= zh)):
        raise ValueError(f"Le motif mesure {w / 10:.1f} × {h / 10:.1f} cm : c'est plus grand que la zone "
                         f"maximale de la machine ({zl // 10} × {zh // 10} cm). Réduisez la taille.")
    if st["puntadas"] > machine.POINTS_MAX:
        raise ValueError("Trop de points pour la machine (400 000 au maximum). Réduisez la taille ou le remplissage.")
    if st["colores"] - 1 > machine.CHANGEMENTS_MAX:
        raise ValueError("Trop de changements de fil pour la machine (125 au maximum).")

    # Sauts : coupés par la machine s'ils dépassent le seuil réglé, sinon à couper à la main.
    longueurs = sauts(bloques)
    if op.coupe_sauts and op.cadre != "p":
        coupes = sum(1 for d in longueurs if d > op.seuil_coupe)
    else:
        coupes = 0
    st["sauts"] = len(longueurs)
    st["coupes_auto"] = coupes
    st["a_couper"] = len(longueurs) - coupes
    st["changements"] = st["colores"] - 1
    st["minutos"] = round(st["puntadas"] / machine.VITESSE_REELLE
                          + machine.MINUTES_PAR_FIL * st["changements"]
                          + machine.SECONDES_PAR_COUPE * (coupes + st["colores"]) / 60)
    st["cadre"] = c
    st["tourne"] = tourne
    st["rentre"] = w <= c["l"] and h <= c["h"]
    st["cadre_conseille"] = next((k["nom"] + f" {k['l'] // 10} × {k['h'] // 10} cm"
                                  for k in sorted(machine.CADRES, key=lambda k: k["l"] * k["h"])
                                  if k["id"] != "p" and ((w <= k["l"] and h <= k["h"]) or (h <= k["l"] and w <= k["h"]))),
                                 None)
    st = {k: (v.item() if hasattr(v, "item") else v) for k, v in st.items()}  # types JSON

    sequence = []
    for rgb, tr in bloques:
        f = plus_proche(rgb)
        sequence.append({**f, "nom_machine": nom_machine(f["num"]),
                         "points": sum(len(t) for t in tr), "sauts": len(tr) - 1})
    nom = op.nombre or "SOIZIG"
    return Resultado(list(fils), list(regiones), bloques, construir_patron(bloques, nom), st,
                     (c["l"], c["h"]), sequence, svg_texte)


def _boite(tramos):
    pts = [p for t in tramos for p in t]
    return (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))


def _chevauche(a, b, marge=1.0):
    return not (a[2] + marge < b[0] or b[2] + marge < a[0] or a[3] + marge < b[1] or b[3] + marge < a[1])


def fusionner_couleurs(bloques):
    """Regroupe les blocs du même fil quand l'ordre ne change rien au rendu.

    Une machine à une aiguille s'arrête à chaque couleur : deux blocs du même
    fil séparés par d'autres couleurs coûtent un changement de fil inutile. On
    les réunit si le second ne touche aucun bloc brodé entre les deux.
    """
    blocs = [(tuple(c), list(tr)) for c, tr in bloques if tr]
    i = 0
    while i < len(blocs):
        j = i + 1
        while j < len(blocs):
            if blocs[j][0] == blocs[i][0]:
                bj = _boite(blocs[j][1])
                if all(not _chevauche(bj, _boite(blocs[k][1])) for k in range(i + 1, j)):
                    blocs[i][1].extend(blocs[j][1])
                    del blocs[j]
                    continue
            j += 1
        i += 1
    return blocs


def nom_machine(num):
    """Nom anglais de la palette PEC (celui que pyembroidery écrit dans le fichier)."""
    from pyembroidery.EmbThreadPec import get_thread_set
    t = get_thread_set()[int(num)]
    return t.description if t else ""
