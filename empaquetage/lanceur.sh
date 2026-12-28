#!/bin/bash
# L'atelier de Soizig : lanceur (Mac : dans l'application, Linux : pour les essais).
#
# Le Mac n'a besoin d'AUCUN Python, ni d'Xcode, ni d'Internet : le lanceur n'utilise que
# des commandes présentes sur tout macOS (bash, tar, uname, mkdir, mv, rm, cat, date,
# env, wc, osascript). Surtout jamais /usr/bin/python3 : sur un Mac sans outils de
# développement, il ouvrirait la fenêtre « installer les outils de ligne de commande ».
#
# Tout ce qu'il faut est DANS le paquet : Python, les bibliothèques en versions exactes
# (vérifiées par leur empreinte SHA-256) et le programme. Rien n'est téléchargé, rien
# ne dépend d'une version « la plus récente ». À la première ouverture (et après chaque
# nouvelle version), Python est décompressé dans un dossier privé, puis l'atelier
# s'ouvre dans le navigateur.
set -u

ICI="$(cd "$(dirname "$0")" && pwd)"
if [ -d "$ICI/../Resources/atelier" ]; then RES="$(cd "$ICI/../Resources" && pwd)"; else RES="$ICI"; fi
VERSION="$(cat "$RES/atelier/VERSION")"

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  PLAT=mac-arm64 ;;
  Darwin-x86_64) PLAT=mac-x86_64 ;;
  Linux-x86_64)  PLAT=linux-x86_64 ;;
  *) PLAT=inconnue ;;
esac

if [ "$(uname -s)" = Darwin ]; then
  PRIVE="${ATELIER_PRIVE:-$HOME/Library/Application Support/Atelier de Soizig}"
  # Pas dans « Documents » : macOS demanderait une autorisation (fenêtre inquiétante,
  # et l'atelier bloqué si on refuse). Application Support ne demande rien.
  DONNEES="${ATELIER_DONNEES:-$PRIVE}"
else
  PRIVE="${ATELIER_PRIVE:-${XDG_DATA_HOME:-$HOME/.local/share}/atelier-soizig}"
  DONNEES="${ATELIER_DONNEES:-$PRIVE}"
fi
mkdir -p "$PRIVE" "$DONNEES/polices" "$DONNEES/essais"
# Fichiers temporaires (images envoyées, calculs) : dans le dossier privé, jamais dans le
# /tmp de l'ordinateur. C'est l'atelier qui fait le ménage en démarrant (pas le lanceur :
# un 2e double-clic effacerait les fichiers de l'atelier déjà ouvert).
TEMPO="$PRIVE/temporaire"
mkdir -p "$TEMPO"
JOURNAL="$PRIVE/journal.txt"
# le journal ne grossit pas indéfiniment
[ -f "$JOURNAL" ] && [ "$(wc -c <"$JOURNAL")" -gt 1000000 ] && mv -f "$JOURNAL" "$JOURNAL.ancien"

message() {   # $1 = texte ; $2 = "erreur" pour une fenêtre qui attend un clic
  if [ "$(uname -s)" = Darwin ]; then
    if [ "${2:-}" = erreur ]; then
      osascript -e "display dialog \"$1\" with title \"L'atelier de Soizig\" buttons {\"OK\"} default button 1 with icon caution" >/dev/null 2>&1
    else
      osascript -e "display notification \"$1\" with title \"L'atelier de Soizig\"" >/dev/null 2>&1
    fi
  else
    command -v notify-send >/dev/null 2>&1 && XDG_CACHE_HOME="$TEMPO/cache" notify-send "L'atelier de Soizig" "$1"
  fi
  echo "$1"
}

if [ "$PLAT" = inconnue ] || [ ! -d "$RES/wheels/$PLAT" ]; then
  message "Cet ordinateur ($(uname -s) $(uname -m)) n'est pas pris en charge par ce paquet." erreur
  exit 1
fi

RUNTIME="$PRIVE/python-$VERSION-$PLAT"

# Python et pip tournent dans un environnement VIDE : aucun réglage de l'ordinateur
# (variables PYTHON*, PIP*, pip.conf, dossier ~/.local…) ne peut les faire écrire
# ou installer ailleurs que dans le dossier privé de l'atelier.
propre() {
  env -i HOME="$HOME" PATH="/usr/bin:/bin:/usr/sbin:/sbin" TMPDIR="$TEMPO" \
      XDG_CACHE_HOME="$TEMPO/cache" PIP_CONFIG_FILE=/dev/null PIP_NO_CACHE_DIR=1 \
      PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INPUT=1 PYTHONNOUSERSITE=1 \
      ${DISPLAY:+DISPLAY="$DISPLAY"} ${WAYLAND_DISPLAY:+WAYLAND_DISPLAY="$WAYLAND_DISPLAY"} \
      ${XDG_RUNTIME_DIR:+XDG_RUNTIME_DIR="$XDG_RUNTIME_DIR"} \
      ${DBUS_SESSION_BUS_ADDRESS:+DBUS_SESSION_BUS_ADDRESS="$DBUS_SESSION_BUS_ADDRESS"} \
      ${ATELIER_PORT:+ATELIER_PORT="$ATELIER_PORT"} \
      ATELIER_DONNEES="$DONNEES" ATELIER_ARRET_AUTO="${ATELIER_ARRET_AUTO:-1}" "$@"
}
PY="$RUNTIME/python/bin/python3"

installer() {
  message "Première ouverture de cette version : préparation de l'atelier (environ une minute)…"
  rm -rf "$RUNTIME.tmp" && mkdir -p "$RUNTIME.tmp" || return 1
  tar -xzf "$RES"/python/"$PLAT"/cpython-*.tar.gz -C "$RUNTIME.tmp" || return 1
  propre "$RUNTIME.tmp/python/bin/python3" -I -X utf8 -m pip install --no-index --no-cache-dir \
      --disable-pip-version-check --require-hashes --only-binary=:all: --no-warn-script-location \
      --find-links "$RES/wheels/$PLAT" -r "$RES/atelier/requirements.lock" || return 1
  # Les anciennes versions ne servent plus.
  for vieux in "$PRIVE"/python-*; do
    [ "$vieux" != "$RUNTIME.tmp" ] && rm -rf "$vieux"
  done
  mv "$RUNTIME.tmp" "$RUNTIME" && touch "$RUNTIME/.pret"
}

{
  echo "=== $(date) · version $VERSION · $PLAT"
  if [ ! -f "$RUNTIME/.pret" ]; then
    if ! installer; then
      message "La préparation de l'atelier a échoué. Détails dans : $JOURNAL" erreur
      exit 1
    fi
  fi
  cd "$RES/atelier" || exit 1
  # ${1+"$@"} : le bash 3.2 du Mac refuse "$@" vide avec « set -u ».
  # -X utf8 : lancé depuis le Finder il n'y a pas de LANG ; on force l'UTF-8 (accents).
  propre "$PY" -E -s -B -X utf8 app.py ${1+"$@"}
  exit $?
} >>"$JOURNAL" 2>&1
