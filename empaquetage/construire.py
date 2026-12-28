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
    """L'icône : un tambour à broder avec une aiguille et son fil."""
    from PIL import Image, ImageDraw
    k = taille / 1024
    im = Image.new("RGBA", (taille, taille), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([40 * k, 40 * k, 984 * k, 984 * k], radius=220 * k, fill=(246, 236, 228, 255))
    d.ellipse([150 * k, 150 * k, 874 * k, 874 * k], fill=(241, 223, 226, 255), outline=(143, 52, 70, 255), width=int(46 * k))
    d.ellipse([205 * k, 205 * k, 819 * k, 819 * k], outline=(201, 160, 120, 255), width=int(18 * k))
    # fil pointillé
    import math
    for i in range(14):
        t0, t1 = i / 14, (i + 0.55) / 14
        pts = []
        for t in (t0 + (t1 - t0) * j / 6 for j in range(7)):
            x = 360 + 300 * t
            y = 650 - 260 * t + 90 * math.sin(t * 2 * math.pi)
            pts.append((x * k, y * k))
        d.line(pts, fill=(181, 72, 93, 255), width=int(22 * k))
    # aiguille
    d.line([(300 * k, 760 * k), (720 * k, 300 * k)], fill=(90, 70, 64, 255), width=int(34 * k))
    d.ellipse([690 * k, 262 * k, 760 * k, 330 * k], outline=(90, 70, 64, 255), width=int(16 * k))
    return im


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


def zipper(dossier, sortie):
    """Zip qui garde les droits d'exécution (le lanceur doit rester exécutable sur Mac)."""
    base = os.path.dirname(dossier)
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for racine, dirs, fichiers in os.walk(dossier):
            dirs.sort()
            for nom in sorted(dirs) + sorted(fichiers):
                chemin = os.path.join(racine, nom)
                arc = os.path.relpath(chemin, base)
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
    zipper(app, zip_mac)
    with zipfile.ZipFile(zip_mac, "a", zipfile.ZIP_DEFLATED) as z:
        z.write(os.path.join(EMP, "LISEZ-MOI-Mac.txt"), "LISEZ-MOI-Mac.txt")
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
