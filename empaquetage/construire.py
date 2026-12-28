#!/usr/bin/env python3
"""Fabrique les paquets de L'atelier de Soizig (Mac + Linux pour les essais).

    .venv/bin/python empaquetage/construire.py

Produit dans empaquetage/dist/ :
  - « L'atelier de Soizig.app » et son zip : l'application Mac (double-clic) ;
  - atelier-soizig-linux/ : le même paquet pour Linux (pour tester ici).

Rien n'est « latest » : Python est pris dans versions_python.json (adresse + SHA-256)
et chaque bibliothèque dans requirements.lock (version exacte + SHA-256). Les fichiers
téléchargés sont gardés dans empaquetage/cache/ : tant que ce dossier existe, on peut
refaire les paquets sans Internet, et à l'identique.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import urllib.request
import zipfile
from io import BytesIO

EMP = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(EMP)
CACHE = os.path.join(EMP, "cache")
DIST = os.path.join(EMP, "dist")
NOM_APP = "L'atelier de Soizig.app"
PROGRAMME = ["app.py", "VERSION", "bordado", "web"]
PLATEFORMES_PIP = {
    "mac-arm64": [f"macosx_{v}_{a}" for v in ("10_9", "10_13", "10_15", "11_0", "12_0") for a in ("arm64", "universal2")],
    "mac-x86_64": [f"macosx_{v}_{a}" for v in ("10_9", "10_13", "10_15", "11_0", "12_0") for a in ("x86_64", "universal2")],
    "linux-x86_64": ["manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64", "linux_x86_64"],
}


def sha256(chemin):
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def python_autonome(plat, info):
    dossier = os.path.join(CACHE, "python", plat)
    os.makedirs(dossier, exist_ok=True)
    chemin = os.path.join(dossier, info["fichier"])
    if not os.path.exists(chemin):
        print(f"  téléchargement de {info['fichier']}")
        urllib.request.urlretrieve(info["url"], chemin + ".part")
        os.replace(chemin + ".part", chemin)
    if sha256(chemin) != info["sha256"]:
        sys.exit(f"Empreinte incorrecte pour {chemin} : fichier corrompu ou modifié.")
    return chemin


def empreintes_autorisees():
    texte = open(os.path.join(EMP, "requirements.lock"), encoding="utf-8").read()
    return set(re.findall(r"--hash=sha256:([0-9a-f]{64})", texte))


def roues(plat):
    dossier = os.path.join(CACHE, "wheels", plat)
    if not os.path.isdir(dossier) or not os.listdir(dossier):
        print(f"  téléchargement des bibliothèques pour {plat}")
        cmd = [sys.executable, "-m", "pip", "download", "-q", "--require-hashes", "--only-binary=:all:",
               "-r", os.path.join(EMP, "requirements.lock"), "-d", dossier,
               "--python-version", "3.12", "--implementation", "cp",
               "--abi", "cp312", "--abi", "abi3", "--abi", "none"]
        for p in PLATEFORMES_PIP[plat]:
            cmd += ["--platform", p]
        subprocess.check_call(cmd)
    ok = empreintes_autorisees()
    fichiers = sorted(os.listdir(dossier))
    for f in fichiers:
        if sha256(os.path.join(dossier, f)) not in ok:
            sys.exit(f"{f} ne correspond à aucune empreinte de requirements.lock.")
    return dossier, fichiers


def copier_programme(dest):
    os.makedirs(dest, exist_ok=True)
    for nom in PROGRAMME:
        src = os.path.join(RACINE, nom)
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(dest, nom),
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(src, dest)
    shutil.copy2(os.path.join(EMP, "requirements.lock"), dest)


def icone_png(taille):
    """Icône style macOS : carré arrondi framboise, tambour à broder en bois avec sa vis,
    toile crème brodée d'un cœur au point de croix et d'un « S », aiguille et fil.
    Dessinée à 4× puis réduite, pour des bords lisses."""
    import math
    from PIL import Image, ImageDraw, ImageFilter
    N = 4096
    k = N / 1024
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda *v: [x * k for x in v]
    # fond : carré arrondi (gabarit des icônes Mac : 824 px dans 1024, coins ~185)
    # dégradé vertical framboise (clair en haut, foncé en bas)
    for y in range(100, 925, 4):
        t = (y - 100) / 824
        c = (int(182 - 50 * t), int(64 - 28 * t), int(94 - 30 * t), 255)
        d.rectangle(P(100, y, 924, y + 4), fill=c)
    d.rounded_rectangle(P(100, 100, 924, 924), radius=185 * k, outline=(120, 30, 55, 255), width=int(6 * k))
    # ombre du tambour
    ombre = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(ombre).ellipse(P(212, 250, 832, 870), fill=(60, 10, 25, 150))
    im.alpha_composite(ombre.filter(ImageFilter.GaussianBlur(28 * k)))
    d = ImageDraw.Draw(im)
    # vis de serrage du tambour (en haut)
    d.rounded_rectangle(P(462, 150, 562, 250), radius=18 * k, fill=(196, 150, 96, 255), outline=(120, 82, 45, 255), width=int(8 * k))
    d.rounded_rectangle(P(487, 120, 537, 170), radius=10 * k, fill=(170, 170, 178, 255), outline=(95, 95, 105, 255), width=int(6 * k))
    # anneau de bois + toile
    d.ellipse(P(200, 220, 824, 844), fill=(214, 168, 112, 255), outline=(130, 88, 48, 255), width=int(10 * k))
    d.ellipse(P(236, 256, 788, 808), fill=(196, 150, 96, 255))
    d.ellipse(P(252, 272, 772, 792), fill=(250, 244, 232, 255), outline=(170, 126, 80, 255), width=int(6 * k))
    # trame de la toile, seulement à l'intérieur du tambour
    trame = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    dt = ImageDraw.Draw(trame)
    for x in range(272, 772, 26):
        dt.line(P(x, 270, x, 794), fill=(232, 220, 200, 255), width=int(2 * k))
    for y in range(292, 792, 26):
        dt.line(P(250, y, 774, y), fill=(232, 220, 200, 255), width=int(2 * k))
    toile = Image.new("L", (N, N), 0)
    ImageDraw.Draw(toile).ellipse(P(260, 280, 764, 784), fill=255)
    im.paste(trame, (0, 0), Image.composite(trame.getchannel("A"), Image.new("L", (N, N), 0), toile))
    d = ImageDraw.Draw(im)
    # cœur au point de croix
    rouge = (200, 40, 70, 255)
    cases = []
    for gy in range(-7, 7):
        for gx in range(-8, 9):
            x, y = gx / 6.5, -gy / 6.5
            if (x * x + y * y - 1) ** 3 - x * x * y ** 3 <= 0:
                cases.append((gx, gy))
    pas, cx, cy = 22, 512, 520
    for gx, gy in cases:
        x0, y0 = cx + gx * pas - pas / 2 + 3, cy + gy * pas - pas / 2 + 3
        x1, y1 = x0 + pas - 6, y0 + pas - 6
        d.line(P(x0, y0, x1, y1), fill=rouge, width=int(7 * k))
        d.line(P(x0, y1, x1, y0), fill=rouge, width=int(7 * k))
    # initiale S brodée au point satin, en crème, au milieu du cœur
    from PIL import ImageFont
    try:
        police = ImageFont.truetype("DejaVuSerif-Bold.ttf", int(190 * k))
    except OSError:
        police = ImageFont.load_default()
    d.text((cx * k, (cy - 6) * k), "S", font=police, fill=(255, 246, 232, 255), anchor="mm",
           stroke_width=int(10 * k), stroke_fill=(150, 30, 55, 255))
    # fil : du cœur jusqu'au chas de l'aiguille, en pointillés
    pts = [(cx + 150 + 160 * t, cy + 150 - 70 * t - 140 * math.sin(t * math.pi) ) for t in [i / 40 for i in range(41)]]
    for i in range(0, 40, 2):
        d.line(P(*pts[i], *pts[i + 1]), fill=(200, 40, 70, 255), width=int(10 * k))
    # aiguille (en bas à droite, hors du centre)
    d.line(P(610, 830, 860, 580), fill=(70, 70, 80, 255), width=int(26 * k))
    d.line(P(616, 818, 852, 582), fill=(215, 215, 225, 255), width=int(10 * k))
    d.ellipse(P(838, 548, 892, 602), outline=(70, 70, 80, 255), width=int(12 * k))
    # on ne garde le dessin qu'à l'intérieur du carré arrondi
    masque = Image.new("L", (N, N), 0)
    ImageDraw.Draw(masque).rounded_rectangle(P(100, 100, 924, 924), radius=185 * k, fill=255)
    fond = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    fond.paste(im, (0, 0), masque)
    return fond.resize((taille, taille), Image.LANCZOS)


def icns(chemin):
    """Fichier .icns (format Apple) fait à la main : des PNG à plusieurs tailles."""
    morceaux = b""
    for code, taille in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024)):
        buf = BytesIO()
        icone_png(taille).save(buf, "PNG")
        data = buf.getvalue()
        morceaux += code + (len(data) + 8).to_bytes(4, "big") + data
    with open(chemin, "wb") as f:
        f.write(b"icns" + (len(morceaux) + 8).to_bytes(4, "big") + morceaux)


def info_plist(version):
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>L'atelier de Soizig</string>
  <key>CFBundleDisplayName</key><string>L'atelier de Soizig</string>
  <key>CFBundleIdentifier</key><string>fr.soizig.atelier</string>
  <key>CFBundleExecutable</key><string>atelier</string>
  <key>CFBundleIconFile</key><string>icone</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>{version}</string>
  <key>CFBundleVersion</key><string>{version}</string>
  <key>CFBundleDevelopmentRegion</key><string>fr</string>
  <key>LSMinimumSystemVersion</key><string>12.0</string>
  <key>LSUIElement</key><true/>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
"""


def executable(chemin):
    os.chmod(chemin, os.stat(chemin).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def zipper(dossier, sortie, prefixe=""):
    """Zip qui garde les droits d'exécution (le lanceur doit rester exécutable sur Mac)."""
    base = os.path.dirname(dossier)
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for racine, dirs, fichiers in os.walk(dossier):
            dirs.sort()
            for nom in sorted(dirs) + sorted(fichiers):
                chemin = os.path.join(racine, nom)
                arc = prefixe + os.path.relpath(chemin, base)
                mode = os.stat(chemin).st_mode
                zi = zipfile.ZipInfo(arc + ("/" if os.path.isdir(chemin) else ""), date_time=(2026, 12, 28, 0, 0, 0))
                zi.external_attr = (mode & 0xFFFF) << 16
                zi.create_system = 3   # Unix
                if os.path.isdir(chemin):
                    z.writestr(zi, b"")
                else:
                    zi.compress_type = zipfile.ZIP_DEFLATED
                    with open(chemin, "rb") as f:
                        z.writestr(zi, f.read())


def main():
    version = open(os.path.join(RACINE, "VERSION")).read().strip()
    versions = json.load(open(os.path.join(EMP, "versions_python.json")))
    print(f"L'atelier de Soizig {version} · Python {versions['python']} ({versions['python_build_standalone']})")
    shutil.rmtree(DIST, ignore_errors=True)
    os.makedirs(DIST)

    # --- Mac : une seule application pour les Mac Apple (arm64) et Intel (x86_64)
    app = os.path.join(DIST, NOM_APP)
    cont = os.path.join(app, "Contents")
    res = os.path.join(cont, "Resources")
    os.makedirs(os.path.join(cont, "MacOS"))
    with open(os.path.join(cont, "Info.plist"), "w", encoding="utf-8") as f:
        f.write(info_plist(version))
    shutil.copy2(os.path.join(EMP, "lanceur.sh"), os.path.join(cont, "MacOS", "atelier"))
    executable(os.path.join(cont, "MacOS", "atelier"))
    copier_programme(os.path.join(res, "atelier"))
    icns(os.path.join(res, "icone.icns"))
    for plat in ("mac-arm64", "mac-x86_64"):
        src = python_autonome(plat, versions["plateformes"][plat])
        os.makedirs(os.path.join(res, "python", plat))
        shutil.copy2(src, os.path.join(res, "python", plat))
        dossier, fichiers = roues(plat)
        shutil.copytree(dossier, os.path.join(res, "wheels", plat))
        print(f"  {plat} : Python + {len(fichiers)} bibliothèques")
    zip_mac = os.path.join(DIST, f"Atelier-de-Soizig-{version}-mac.zip")
    # Une fois décompressé (double-clic, ou automatiquement par Safari) : un dossier
    # « L'atelier de Soizig » avec l'application (icône du tambour) et le mode d'emploi.
    zipper(app, zip_mac, "L'atelier de Soizig/")
    with zipfile.ZipFile(zip_mac, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(EMP, "LISEZ-MOI-Mac.txt"), "L'atelier de Soizig/LISEZ-MOI-Mac.txt")
    print(f"  → {zip_mac} ({os.path.getsize(zip_mac) // 2**20} Mo)")

    # --- Linux : même contenu, pour essayer ici avant d'envoyer sur le Mac
    lin = os.path.join(DIST, "atelier-soizig-linux")
    os.makedirs(lin)
    shutil.copy2(os.path.join(EMP, "lanceur.sh"), os.path.join(lin, "lancer-atelier.sh"))
    executable(os.path.join(lin, "lancer-atelier.sh"))
    copier_programme(os.path.join(lin, "atelier"))
    src = python_autonome("linux-x86_64", versions["plateformes"]["linux-x86_64"])
    os.makedirs(os.path.join(lin, "python", "linux-x86_64"))
    shutil.copy2(src, os.path.join(lin, "python", "linux-x86_64"))
    dossier, fichiers = roues("linux-x86_64")
    shutil.copytree(dossier, os.path.join(lin, "wheels", "linux-x86_64"))
    print(f"  linux-x86_64 : Python + {len(fichiers)} bibliothèques → {lin}")
    shutil.copy2(os.path.join(EMP, "LISEZ-MOI-Mac.txt"), DIST)


if __name__ == "__main__":
    main()
