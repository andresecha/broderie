#!/usr/bin/env python3
"""Lance L'atelier de Soizig.

Pour l'ordinateur de développement : python3 lancer.py (Python 3.12 conseillé).
Pour le Mac de la brodeuse, utiliser plutôt l'application fabriquée par
empaquetage/construire.py (Python et bibliothèques inclus, rien à télécharger).
La première fois, il prépare tout seul ce dont il a besoin (quelques minutes,
connexion Internet nécessaire). Ensuite, l'atelier s'ouvre dans le navigateur.
"""
import os
import subprocess
import sys
import venv

ICI = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.join(ICI, ".venv")
PY = os.path.join(ENV, "Scripts" if os.name == "nt" else "bin",
                  "python.exe" if os.name == "nt" else "python")
EXIGENCES = os.path.join(ICI, "requirements.txt")
TEMOIN = os.path.join(ENV, ".installe")


def preparer():
    if not os.path.exists(PY):
        print("Première utilisation : préparation de l'atelier…")
        venv.EnvBuilder(with_pip=True).create(ENV)
    verrou = os.path.join(ICI, "empaquetage", "requirements.lock")
    if (not os.path.exists(TEMOIN)
            or os.path.getmtime(TEMOIN) < max(os.path.getmtime(EXIGENCES), os.path.getmtime(verrou))):
        print("Installation des outils nécessaires (cela peut prendre quelques minutes)…")
        # Versions exactes et vérifiées (empreintes SHA-256) : jamais de « dernière version ».
        subprocess.check_call([PY, "-m", "pip", "install", "-q", "--require-hashes",
                               "--only-binary=:all:", "-r", EXIGENCES])
        open(TEMOIN, "w").close()


if __name__ == "__main__":
    try:
        preparer()
    except Exception as e:
        print(f"\nImpossible de préparer l'atelier : {e}")
        print("Vérifiez la connexion Internet puis relancez.")
        input("Appuyez sur Entrée pour fermer…")
        sys.exit(1)
    sys.exit(subprocess.call([PY, os.path.join(ICI, "app.py"), *sys.argv[1:]], cwd=ICI))
