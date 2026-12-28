#!/usr/bin/env python3
"""L'atelier de Soizig — interface web locale pour préparer des broderies Brother.

Lancer :  python app.py      (le navigateur s'ouvre tout seul)
"""
import base64
import json
import logging
import os
import socket
import sys
import tempfile
import threading
import time
import unicodedata
import uuid
import webbrowser
from urllib.parse import quote

from flask import Flask, Response, jsonify, render_template_string, request, send_from_directory

from bordado.brother import FILS, par_numero
from bordado import essais, lettres, machine
from bordado.proceso import Opciones, finaliser, generar
from bordado.texte import POLICES, apercu_police

ICI = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("ATELIER_PORT", 8765))
port_actif = [PORT]          # port réellement utilisé (un autre si 8765 est déjà pris)
IDENTITE = "atelier-soizig"
DOSSIER = tempfile.mkdtemp(prefix="atelier_soizig_")   # application Mac : TMPDIR = dossier privé, vidé à chaque lancement
EXTENSIONS = {".png", ".jpg", ".jpeg", ".svg", ".webp", ".bmp", ".gif"}

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024
images = {}     # id -> {"chemin": ..., "nom": ...}
resultats = {}  # id -> dernier Resultat
verrou = threading.Lock()

# Données de la brodeuse (carnet d'essais, polices ajoutées) : hors du programme, pour
# survivre aux mises à jour. L'application Mac les met dans « Documents/Atelier de Soizig ».
DONNEES = os.environ.get("ATELIER_DONNEES")
RETOURS = (os.path.join(DONNEES, "essais", "retours.json") if DONNEES
           else os.path.join(ICI, "ensayos", "retours.json"))   # carnet des essais brodés
try:
    with open(os.path.join(ICI, "VERSION"), encoding="utf-8") as f:
        VERSION = f.read().strip()
except OSError:
    VERSION = "développement"
# Arrêt automatique (application Mac) : quand plus aucun onglet de l'atelier n'est ouvert.
ARRET_AUTO = os.environ.get("ATELIER_ARRET_AUTO") == "1"
DELAI_ARRET = 1800         # secondes sans signe de vie (Safari ralentit beaucoup les onglets cachés)
dernier_signe = [time.time()]
DENSITES = {"legere": 0.5, "normale": 0.42, "dense": 0.36}  # plus serré : risque de casse (manuel E-30)


@app.before_request
def gardien():
    """Seule la page de l'atelier, sur cet ordinateur, peut parler au serveur.

    - Host : uniquement 127.0.0.1 / localhost sur notre port. Bloque le « DNS rebinding »
      (un site qui ferait passer son nom pour 127.0.0.1 afin de lire nos réponses).
    - Requêtes qui modifient quelque chose (POST) : il faut l'en-tête X-Atelier, qu'une
      page d'un autre site ne peut pas ajouter sans autorisation (CORS, jamais donnée),
      et, si le navigateur l'indique, une Origin locale. Bloque les requêtes forgées.
    """
    p = port_actif[0]
    hotes = {f"127.0.0.1:{p}", f"localhost:{p}"}
    if request.host not in hotes:
        return Response("Accès refusé.", status=403)
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origine = request.headers.get("Origin")
        if request.headers.get("X-Atelier") != "1" or (
                origine is not None and origine not in {f"http://{h}" for h in hotes}):
            return Response("Accès refusé.", status=403)


@app.after_request
def entetes_securite(rep):
    rep.headers["X-Content-Type-Options"] = "nosniff"
    rep.headers["X-Frame-Options"] = "DENY"            # pas d'affichage dans le cadre d'un autre site
    rep.headers["Referrer-Policy"] = "no-referrer"
    return rep


@app.post("/api/ouvrir-polices")
def ouvrir_polices():
    """Ouvre le dossier des polices personnelles dans le Finder (ou l'explorateur)."""
    import subprocess
    os.makedirs(lettres.DOSSIER_PERSO, exist_ok=True)
    commande = "/usr/bin/open" if sys.platform == "darwin" else "xdg-open"
    try:
        subprocess.Popen([commande, lettres.DOSSIER_PERSO])
    except OSError:
        pass
    return jsonify(dossier=lettres.DOSSIER_PERSO)


@app.get("/api/identite")
def identite():
    return jsonify(app=IDENTITE, version=VERSION)


@app.get("/")
def accueil():
    return send_from_directory(os.path.join(ICI, "web"), "index.html")


@app.get("/favicon.svg")
def favicon():
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><circle cx="24" cy="24" r="22" fill="#f1dfe2"/>'
           '<path d="M12 36 L34 14" stroke="#8f3446" stroke-width="4" stroke-linecap="round"/></svg>')
    return Response(svg, mimetype="image/svg+xml")


@app.post("/api/televerser")
def televerser():
    f = request.files.get("fichier")
    if not f or not f.filename:
        return jsonify(erreur="Aucun fichier reçu."), 400
    ext = os.path.splitext(f.filename)[1].lower()
    if ext not in EXTENSIONS:
        return jsonify(erreur="Format non pris en charge. Utilisez une image PNG, JPG ou SVG."), 400
    ident = uuid.uuid4().hex
    chemin = os.path.join(DOSSIER, ident + ext)
    f.save(chemin)
    images[ident] = {"chemin": chemin, "nom": os.path.splitext(f.filename)[0]}
    return jsonify(id=ident, nom=f.filename, svg=ext == ".svg")


def _options(d, nom):
    bordure = float(d.get("bordure_mm", 1.5)) if d.get("bordure") else None
    num_bordure = d.get("bordure_fil")
    return Opciones(
        ancho_mm=float(d.get("largeur_cm", 8)) * 10,
        colores=int(d.get("couleurs", 4)),
        fondo="auto" if d.get("retirer_fond", True) else "conservar",
        densidad=float(d["densite_mm"]) if d.get("densite_mm") else DENSITES.get(d.get("densite"), 0.4),
        largo=float(d.get("longueur_point", 3.0)),
        angulo=float(d.get("angle", 45)),
        min_area=float(d.get("detail_min", 3)),
        compensacion=float(d.get("compensation", 0.15)),
        refuerzo=bool(d.get("renfort", True)),
        lineas_satin=True,
        ancho_max_linea=float(d.get("ligne_max", 4)),
        estilo_formas=d.get("style_formes", "rempli"),
        estilo_trait=d.get("style_traits", "satin"),
        borde=bordure,
        color_borde=_rgb(par_numero(num_bordure)["hex"]) if bordure and num_bordure else None,
        fils={int(k): int(v) for k, v in (d.get("fils") or {}).items()},
        omitir={int(i) for i in (d.get("omettre") or [])},
        inclure={int(i) for i in (d.get("inclure") or [])},
        cadre=d.get("cadre", "tg"),
        coupe_sauts=bool(d.get("coupe_sauts", True)),
        seuil_coupe=int(d.get("seuil_coupe", 5)),
        nombre=nom,
        texte=d.get("texte", "") or "",
        police=d.get("police", "futural"),
        hauteur_texte=float(d.get("hauteur_texte", 10)),
        style_texte=d.get("style_texte", "triple"),
        epaisseur_texte=float(d.get("epaisseur_texte", 1.5)),
        couleur_texte=int(d.get("couleur_texte", 20)),
        mode_texte=d.get("mode_texte", "trait"),
        police_ttf=d.get("police_ttf", "") or "",
        couleur_traits=int(d["fil_traits"]) if d.get("bicolore") and d.get("fil_traits") else None,
        position_texte=d.get("position_texte", "dessous"),
        alignement=d.get("alignement", "centre"),
        sens=d.get("sens", "lecture") if d.get("sens") in ("lecture", "gauche", "centre", "auto") else "lecture",
    )


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


@app.get("/api/palette")
def palette():
    from bordado.proceso import nom_machine
    return jsonify([{"num": n, "nom": nom, "hex": h, "anglais": nom_machine(n)} for n, nom, h in FILS])


@app.get("/api/polices")
def polices():
    return jsonify([{"id": k, "nom": v, "chemin": apercu_police(k)} for k, v in POLICES.items()])


@app.get("/api/polices-ordinateur")
def polices_ordinateur():
    return jsonify([{k: p[k] for k in ("id", "famille", "style", "perso")} for p in lettres.polices()])


@app.get("/api/apercu-police/<ident>")
def apercu_police_ttf(ident):
    svg = lettres.apercu(ident)
    return Response(svg or "", mimetype="image/svg+xml", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/texte-svg/<session>")
def texte_svg(session):
    """Le texte en lettres pleines, en SVG (contours, plus du texte) : réutilisable comme image."""
    if session not in resultats or not resultats[session][0].svg_texte:
        return "Choisissez d'abord « Lettres pleines » et écrivez un texte.", 404
    r, nom = resultats[session]
    return Response(r.svg_texte, mimetype="image/svg+xml",
                    headers={"Content-Disposition": f'attachment; filename="{machine.nom_fichier(nom)}_texte.svg"'})


def _lire_retours():
    try:
        with open(RETOURS, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"essais": []}


@app.post("/api/essais")
def planche_essais():
    d = request.get_json(force=True)
    cadre = d.get("cadre", "tg")
    if cadre == "p":
        return jsonify(erreur="Le petit cadre (6 × 2 cm) est trop petit pour la planche d'essais : "
                              "prenez le cadre moyen 10 × 10 cm."), 422
    if cadre == "tg":
        blocs, cases = essais.planche(int(d.get("fil", 20)), int(d.get("fil_repere", 5)))
        nom = "ESSAIS"
    else:   # planche resserrée : tient dans le cadre moyen 10 × 10 et dans les plus grands
        blocs, cases = essais.planche_10x10(int(d.get("fil", 20)), int(d.get("fil_repere", 5)))
        nom = "ESSAIS10"
    r = finaliser(blocs, Opciones(cadre=cadre, nombre=nom))
    resultats[d.get("session") or "defaut"] = (r, nom)
    return jsonify(apercu=_data_url(r.png_puntadas()), cases=cases, stats=r.stats,
                   sequence=r.sequence, fichier=nom + ".pes")


@app.get("/api/retours")
def lire_retours():
    return jsonify(_lire_retours())


@app.post("/api/retours")
def noter_retour():
    """Enregistre ce que la brodeuse a observé sur la planche brodée (par tissu)."""
    d = request.get_json(force=True)
    tissu = d.get("tissu") or "coton"
    entree = {"date": d.get("date"), "tissu": tissu, "meilleurs": d.get("meilleurs", {}),
              "notes": (d.get("notes") or "")[:2000], "version_planche": essais.VERSION}
    entree["reglages"] = essais.reglages_depuis_retour(entree)
    carnet = _lire_retours()
    carnet["essais"].append(entree)
    carnet.setdefault("tissus", {})[tissu] = entree["reglages"]
    os.makedirs(os.path.dirname(RETOURS), exist_ok=True)
    with open(RETOURS, "w", encoding="utf-8") as f:
        json.dump(carnet, f, ensure_ascii=False, indent=1)
    return jsonify(carnet)


@app.post("/api/vivant")
def vivant():
    dernier_signe[0] = time.time()
    return jsonify(ok=True, version=VERSION)


@app.post("/api/fermer")
def fermer():
    """Bouton « Fermer l'atelier » : arrête le programme proprement."""
    threading.Timer(0.5, quitter).start()
    return jsonify(ok=True)


def quitter():
    """Arrêt du programme : on efface d'abord nos fichiers temporaires."""
    import shutil
    shutil.rmtree(DOSSIER, ignore_errors=True)
    os._exit(0)


def nettoyer_temporaires():
    """Efface les dossiers temporaires laissés par d'anciennes sessions (coupure, plantage)."""
    import glob
    import shutil
    for vieux in glob.glob(os.path.join(os.path.dirname(DOSSIER), "atelier_soizig_*")):
        if os.path.abspath(vieux) != os.path.abspath(DOSSIER):
            shutil.rmtree(vieux, ignore_errors=True)


def _surveiller():
    while True:
        time.sleep(15)
        if time.time() - dernier_signe[0] > DELAI_ARRET:
            logging.warning("plus aucune page ouverte depuis %s s : arrêt", DELAI_ARRET)
            quitter()


@app.get("/api/machine")
def infos_machine():
    return jsonify(nom=machine.NOM, cadres=machine.CADRES, seuils=machine.SEUILS_COUPE)


def _data_url(png):
    return "data:image/png;base64," + base64.b64encode(png).decode()


@app.post("/api/apercu")
def apercu():
    d = request.get_json(force=True)
    session = d.get("session") or "defaut"
    img = images.get(d.get("id")) if d.get("id") else None
    if d.get("id") and not img:
        return jsonify(erreur="Image introuvable : choisissez-la à nouveau."), 404
    texte = (d.get("texte") or "").strip()
    nom = img["nom"] if img else (texte.split()[0] if texte else "SOIZIG")
    try:
        with verrou:
            r = generar(img["chemin"] if img else None, _options(d, nom))
    except ValueError as e:
        return jsonify(erreur=str(e)), 422
    except Exception as e:  # message lisible plutôt qu'une page d'erreur
        logging.exception("échec du calcul")
        return jsonify(erreur=f"Le calcul a échoué ({e}). Essayez d'autres réglages."), 500
    resultats[session] = (r, nom)
    return jsonify(
        apercu=_data_url(r.png_puntadas()),
        formes=_data_url(r.png_calco()),
        fils=r.fils,
        stats=r.stats,
        sequence=r.sequence,
        fichier=machine.nom_fichier(nom) + ".pes",
    )


@app.get("/api/telecharger/<session>")
def telecharger(session):
    if session not in resultats:
        return "Rien à télécharger pour l'instant.", 404
    r, nom = resultats[session]
    # La machine n'affiche que les noms en A-Z, 0-9, - et _ (manuel E-31).
    fichier = machine.nom_fichier(nom) + ".pes"
    return Response(r.pes(), mimetype="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{fichier}"'})


@app.get("/fiche/<session>")
def fiche(session):
    if session not in resultats:
        return "Préparez d'abord une broderie.", 404
    r, nom = resultats[session]
    return render_template_string(FICHE, r=r, s=r.stats, nom=nom, fichier=machine.nom_fichier(nom) + ".pes",
                                  machine=machine.NOM, apercu=_data_url(r.png_puntadas()),
                                  tissu=request.args.get("tissu", ""), aiguille=request.args.get("aiguille", ""),
                                  stab=request.args.get("stab", ""))


FICHE = """<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>Fiche – {{ nom }}</title>
<style>body{font:15px/1.5 'Segoe UI',system-ui,sans-serif;color:#2f2a26;max-width:820px;margin:24px auto;padding:0 20px}
h1{font-family:Georgia,serif;font-weight:normal;color:#8f3446;margin:0}h2{font-size:17px;margin:22px 0 8px;border-bottom:1px solid #e6dccf}
.grille{display:grid;grid-template-columns:1fr 1fr;gap:18px;align-items:start}img{max-width:100%;border:1px solid #e6dccf;border-radius:8px}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #e6dccf;padding:6px 4px;text-align:left}
.c{display:inline-block;width:26px;height:18px;border-radius:4px;border:1px solid #0003;vertical-align:middle}
.case{display:inline-block;width:14px;height:14px;border:1.5px solid #2f2a26;border-radius:3px;margin-right:6px;vertical-align:-2px}
li{margin:3px 0}@media print{.noprint{display:none}body{margin:0}}</style></head><body>
<p class="noprint"><button onclick="print()">🖨 Imprimer</button></p>
<h1>Fiche de broderie – {{ nom }}</h1><div>L'atelier de Soizig · {{ machine }}</div>
<div class="grille"><div><h2>Aperçu</h2><img src="{{ apercu }}"></div><div><h2>En bref</h2><ul>
<li>Fichier : <b>{{ fichier }}</b></li>
<li>Taille : <b>{{ ('%.1f'|format(s.ancho_mm/10))|replace('.', ',') }} × {{ ('%.1f'|format(s.alto_mm/10))|replace('.', ',') }} cm</b></li>
<li>Cadre : <b>{{ s.cadre.nom }} {{ s.cadre.l//10 }} × {{ s.cadre.h//10 }} cm</b>{% if s.tourne %} – motif tourné d'un quart de tour (le haut du motif vers la gauche du cadre){% endif %}</li>
<li>Points : <b>{{ '{:,}'.format(s.puntadas).replace(',', ' ') }}</b> · durée ≈ <b>{{ s.minutos }} min</b></li>
<li>Changements de fil : <b>{{ s.changements }}</b></li>
<li>Sauts coupés par la machine : {{ s.coupes_auto }} · à couper à la main : <b>{{ s.a_couper }}</b></li>
{% if tissu %}<li>Tissu : {{ tissu }}</li>{% endif %}{% if aiguille %}<li>Aiguille : {{ aiguille }}</li>{% endif %}
{% if stab %}<li>Stabilisateur : {{ stab }}</li>{% endif %}</ul></div></div>
<h2>Avant de commencer</h2><ul>
<li><span class="case"></span>Canette : fil de canette de broderie (poids 90), comme celui fourni.</li>
<li><span class="case"></span>Aiguille de broderie 75/11 (90/14 pour tissu épais) en bon état.</li>
<li><span class="case"></span>Stabilisateur sous le tissu, tissu bien tendu dans le cadre (épaisseur &lt; 3 mm).</li>
<li><span class="case"></span>Clé USB : copier <b>{{ fichier }}</b>, l'insérer dans le port USB de la machine.</li>
<li><span class="case"></span>Coupe des points sautés activée, réglée sur 5 mm (si la touche existe sur la machine).</li></ul>
<h2>Ordre des fils</h2><table><tr><th>#</th><th>Fil</th><th>Palette Brother (fichier)</th><th>Points</th><th>Fait</th></tr>
{% for f in r.sequence %}<tr><td>{{ loop.index }}</td><td><span class="c" style="background:{{ f.hex }}"></span> {{ f.nom }}</td>
<td>{{ f.nom_machine }}</td><td>{{ f.points }}</td><td><span class="case"></span></td></tr>{% endfor %}</table>
<p>À chaque arrêt : couper le fil, enfiler le fil suivant, puis appuyer sur Marche/Arrêt.
Couper les fils de saut restants à la fin de chaque couleur.</p></body></html>"""


def port_libre(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def est_atelier(port):
    """Le programme qui occupe ce port est-il bien l'atelier ?"""
    import json as _json
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/identite", timeout=2) as r:
            return _json.loads(r.read().decode()).get("app") == IDENTITE
    except Exception:
        return False


def main():
    lettres.charger_en_arriere_plan()   # la liste des polices met quelques secondes
    navigateur = "--sans-navigateur" not in sys.argv
    # 8765, ou le premier port libre après lui si un autre programme l'occupe déjà.
    for port in range(PORT, PORT + 20):
        if port_libre(port):
            break
        if est_atelier(port):
            url = f"http://127.0.0.1:{port}/"
            print(f"L'atelier est déjà ouvert : {url}")
            if navigateur:
                webbrowser.open(url)
            os.rmdir(DOSSIER)        # notre dossier temporaire, vide : inutile
            return
        logging.warning("port %s occupé par un autre programme, on essaie le suivant", port)
    else:
        print("Aucun port libre entre %d et %d." % (PORT, PORT + 19))
        sys.exit(1)
    port_actif[0] = port
    nettoyer_temporaires()
    url = f"http://127.0.0.1:{port}/"
    logging.getLogger("werkzeug").setLevel(logging.ERROR)
    print("L'atelier de Soizig est ouvert dans le navigateur.")
    print(f"Adresse : {url}")
    print("Pour fermer l'atelier, fermez cette fenêtre (ou Ctrl+C).")
    if navigateur:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    if ARRET_AUTO:
        threading.Thread(target=_surveiller, daemon=True).start()
    app.run(host="127.0.0.1", port=port, threaded=True)


if __name__ == "__main__":
    main()
