"""Profil de la machine réelle : Brother Innov-is NV870 SE (code produit 888-G80/G82).

Sources : manuel d'utilisation 888-G80/G82 (version 02, 2015) et notice
« Fonction de coupure de fil (COUPE DE POINT SAUTÉ) » (version 01, 2017).
Pages du manuel entre parenthèses.

Machine à UNE aiguille : chaque couleur = la machine s'arrête, on change le fil
à la main. Le programme doit donc limiter les couleurs et les sauts.
"""

NOM = "Brother Innov-is NV870 SE"

# Cadres (B-5, B-30, E-29). Dimensions de la zone brodable en mm, dans le sens
# de la machine : largeur (gauche-droite) × hauteur (avant-arrière).
CADRES = [
    {"id": "tg", "nom": "Très grand", "l": 160, "h": 260, "fourni": True, "ref": "MXD6-GF40",
     "usage": "Motifs larges, textes longs, motifs combinés. Celui de la maison (>MXD6-GF40<, "
              "vendu seul sous la référence SA441 / EF81)."},
    {"id": "g", "nom": "Grand", "l": 130, "h": 180, "fourni": False,
     "usage": "Motifs entre 10 × 10 et 13 × 18 cm."},
    {"id": "q", "nom": "Carré (quilt)", "l": 150, "h": 150, "fourni": False,
     "usage": "Motifs carrés, quilting."},
    {"id": "b", "nom": "Bordure", "l": 100, "h": 180, "fourni": False,
     "usage": "Bordures et motifs allongés."},
    {"id": "m", "nom": "Moyen", "l": 100, "h": 100, "fourni": False,
     "usage": "Motifs de moins de 10 × 10 cm."},
    {"id": "p", "nom": "Petit", "l": 60, "h": 20, "fourni": False,
     "usage": "Étiquettes, prénoms. Incompatible avec la coupe des points sautés."},
]

# Le manuel ne fixe ni largeur minimale de satin ni longueur minimale de point.
# Le défaut constaté le 25/12/2026 (motif lu à moitié, fil qui s'emmêle) venait de
# l'origine du fichier (voir exportar.pes_octets), pas des points : on ne garde que
# des limites techniques. En dessous de 0,6 mm les deux piqûres du satin se
# confondent ; un point de moins de 0,3 mm pique deux fois au même trou.
SATIN_MIN_MM = 0.6
POINT_MIN_MM = 0.3

ZONE_MAX = (160, 260)          # aucun motif plus grand, même tourné (E-31)
POINTS_MAX = 400_000           # environ (E-31)
CHANGEMENTS_MAX = 125          # changements de couleur, environ (E-31)
VITESSE = (70, 850)            # points par minute (A-12)
VITESSE_REELLE = 650           # moyenne prudente pour estimer la durée
MINUTES_PAR_FIL = 1.5          # changer le fil à la main, le renfiler
SECONDES_PAR_COUPE = 6
SEUILS_COUPE = list(range(5, 55, 5))  # réglage « COUPE DE POINT SAUTÉ » (notice 2017)
SAUT_FUSION_MM = 3.0           # sauts plus courts : on coud tout droit (pas de saut)

# Noms de fichiers que la machine sait afficher (E-31).
CARACTERES_FICHIER = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")


def cadre(ident):
    for c in CADRES:
        if c["id"] == ident:
            return c
    return CADRES[0]


def nom_fichier(nom, defaut="broderie"):
    """Nom de fichier accepté par la machine : lettres sans accents, chiffres, - et _."""
    import unicodedata
    s = unicodedata.normalize("NFKD", nom).encode("ascii", "ignore").decode()
    s = "".join(c if c in CARACTERES_FICHIER else "_" for c in s.replace(" ", "_"))
    s = "_".join(p for p in s.split("_") if p)[:24]
    return s or defaut
