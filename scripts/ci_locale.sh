#!/usr/bin/env bash
# La seule liste des contrôles de ce dépôt : ce que la CI joue dans son job
# `validation`, en deux steps (la validation, puis les gardes : sections
# `validation` et `garde`). En local, `tout` joue `garde` puis `validation` : l'ordre
# change, la liste non. La CI APPELLE ce script au lieu de
# recopier ses commandes ; CLAUDE.md et README.md disent « lancer
# scripts/ci_locale.sh » au lieu de les énumérer. Ajouter un contrôle, c'est
# l'ajouter ICI, une seule fois.
#
# Le job `evals` (payant, joué sur le runner GitHub seulement) n'est pas dans ce
# script : voir docs/tester-un-skill.md, « Où tourne quoi ».
#
# Usage : scripts/ci_locale.sh [garde|validation|tout]      (défaut : tout)
#
# Variables :
#   BASE_REF             base de la PR pour les contrôles qui en dépendent (garde
#                        de version, leçon a son cas, veille, cliquet de
#                        limites.json). Défaut : origin/main.
#   CI_LOCALE_SANS_BASE  non vide : sauter ces contrôles (poussée sur main, où il
#                        n'y a pas de PR à comparer).
#   CI_LOCALE_VEILLE_AUJOURDHUI  date de référence AAAA-MM-JJ de la garde de veille
#                        (défaut : la date du jour), relayée à check_veille.py --aujourdhui.
#   PYTHON_PLUGINS      l'interpréteur des tests sous plugins/<p>/tests/. Ordre :
#                        1. .venv-plugins/bin/python, s'il existe (dossier ignoré
#                        par git) ; 2. PYTHON_PLUGINS, si l'environnement la pose ;
#                        3. python3. Le venv se crée depuis la racine du dépôt :
#                          python3 -m venv .venv-plugins && .venv-plugins/bin/pip install -r plugins/*/tests/requirements.txt
#                        Sans lui, les tests qui importent PyMuPDF ou zxing-cpp
#                        (dépendances de plugins/<p>/tests/requirements.txt)
#                        échouent sur un python3 qui ne les a pas. La CI pose
#                        PYTHON_PLUGINS=python et n'a pas de venv.
#   CLAUDE_BIN           la CLI Claude Code pour `claude plugin validate`
#                        (défaut : claude). Ce script ne l'installe pas : la CI
#                        le fait dans son job `validation`, en local elle est
#                        déjà là.
#
# Codes de sortie : 0 tout est vert, 1 au moins un contrôle rouge (tous sont
# joués, pour tout voir d'un coup), 2 usage ou base illisible, 3 outil absent.
set -uo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

section="${1:-tout}"
BASE_REF="${BASE_REF:-origin/main}"
CLAUDE_BIN="${CLAUDE_BIN:-claude}"
if [ -x .venv-plugins/bin/python ]; then
  PYTHON_PLUGINS=".venv-plugins/bin/python"
else
  if [ -z "${PYTHON_PLUGINS:-}" ]; then
    echo "Pas de .venv-plugins : les tests des plugins tournent avec python3 (PyMuPDF peut manquer). Pour créer le venv : python3 -m venv .venv-plugins && .venv-plugins/bin/pip install -r plugins/*/tests/requirements.txt" >&2
  fi
  PYTHON_PLUGINS="${PYTHON_PLUGINS:-python3}"
fi
SANS_BASE="${CI_LOCALE_SANS_BASE:-}"

case "$section" in
  garde|validation|tout) ;;
  *) echo "usage : scripts/ci_locale.sh [garde|validation|tout]" >&2; exit 2 ;;
esac

faire_garde=0;      [ "$section" = validation ] || faire_garde=1
faire_validation=0; [ "$section" = garde ]      || faire_validation=1

# --- Pré-vol : un outil ou une base manquants se disent avant tout contrôle ----

if ! command -v python3 >/dev/null 2>&1; then
  echo "python3 est introuvable : les contrôles du dépôt sont en Python (bibliothèque standard)." >&2
  exit 3
fi

if [ "$faire_garde" = 1 ] && [ -z "$SANS_BASE" ]; then
  if ! git rev-parse --verify --quiet "${BASE_REF}^{commit}" >/dev/null; then
    echo "La base « $BASE_REF » est introuvable dans ce clone : les contrôles qui comparent la PR à sa base n'ont rien à lire." >&2
    echo "Faire « git fetch origin main », ou passer une autre base (BASE_REF=<réf>)." >&2
    exit 2
  fi
fi

if [ "$faire_validation" = 1 ] && ! command -v "$CLAUDE_BIN" >/dev/null 2>&1; then
  echo "La CLI « $CLAUDE_BIN » est introuvable : « claude plugin validate » ne peut pas tourner." >&2
  echo "Ce script ne l'installe pas (jamais en global à ta place). Pour l'avoir : npm install -g @anthropic-ai/claude-code" >&2
  echo "(la CI l'installe dans son job « validation »)." >&2
  exit 3
fi

# --- Exécution : tous les contrôles sont joués, les échecs sont listés ---------

echecs=()

etape() {
  local titre=$1; shift
  if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::group::$titre"; else echo; echo "== $titre"; fi
  "$@"
  local code=$?
  if [ -n "${GITHUB_ACTIONS:-}" ]; then echo "::endgroup::"; fi
  if [ "$code" -ne 0 ]; then
    echo "-- ROUGE ($code) : $titre"
    echecs+=("$titre")
  fi
}

garde_de_version() {
  local fichiers code
  fichiers=$(mktemp) || return 1
  # `--no-renames` : une ligne renommée sort en trois champs, que le garde
  # ignore. Forcer la paire suppression/ajout garantit qu'un fichier de plugin
  # déplacé compte comme un fichier touché.
  if ! git diff --no-renames --name-status "${BASE_REF}...HEAD" > "$fichiers"; then
    rm -f "$fichiers"; return 1
  fi
  if [ ! -s "$fichiers" ] && [ -z "${GITHUB_ACTIONS:-}" ]; then
    echo "Aucun fichier changé par rapport à $BASE_REF : rien à contrôler (en CI, une PR vide est refusée)."
    rm -f "$fichiers"; return 0
  fi
  python3 scripts/plugin_version_guard.py --changed-files "$fichiers" --base-ref "$BASE_REF"
  code=$?
  rm -f "$fichiers"
  return $code
}

if [ "$faire_garde" = 1 ]; then
  etape "Cohérence de la marketplace" python3 scripts/check_marketplace.py
  etape "Données personnelles du dépôt public" python3 scripts/check_donnees_personnelles.py
  if [ -z "$SANS_BASE" ]; then
    etape "Garde de version des plugins" garde_de_version
    etape "Une leçon a son cas" python3 scripts/check_lecon_a_son_cas.py --base "$BASE_REF"
    etape "Sortie des scripts de _partage, ancienne contre nouvelle version" python3 scripts/comparer_versions.py --base "$BASE_REF"
    etape "Veille avant la mise à jour d'un skill" python3 scripts/check_veille.py --base "$BASE_REF" ${CI_LOCALE_VEILLE_AUJOURDHUI:+--aujourdhui "$CI_LOCALE_VEILLE_AUJOURDHUI"}
    etape "Règles de forme des skills et registre des garde-fous" python3 scripts/check_skills.py --base "$BASE_REF"
    etape "Taille des CLAUDE.md, à cliquet" python3 plugins/plans-notion/skills/_partage/scripts/taille-claude-md.py --racine . --base "$BASE_REF"
  else
    echo
    echo "(sans base : garde de version, leçon a son cas, sortie des scripts, veille et cliquet sautés)"
    etape "Règles de forme des skills et registre des garde-fous" python3 scripts/check_skills.py --sans-base
    etape "Taille des CLAUDE.md (sans base : avertit seulement)" python3 plugins/plans-notion/skills/_partage/scripts/taille-claude-md.py --racine .
  fi
fi

if [ "$faire_validation" = 1 ]; then
  valider_plugins() {
    "$CLAUDE_BIN" plugin validate . || return 1
    local d rc=0
    for d in plugins/*/; do
      "$CLAUDE_BIN" plugin validate "$d" || rc=1
    done
    return $rc
  }
  etape "Validation des plugins par la CLI" valider_plugins
  # Un runner GitHub n'a ni identité git ni config globale : les tests jouent dans
  # le même état, sinon un test qui commit passe ici (identité du poste) et rougit en CI.
  sans_identite_git() {
    env -u GIT_AUTHOR_NAME -u GIT_AUTHOR_EMAIL -u GIT_COMMITTER_NAME -u GIT_COMMITTER_EMAIL -u EMAIL \
      GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 \
      GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=user.useConfigOnly GIT_CONFIG_VALUE_0=true "$@"
  }
  etape "Tests des scripts de garde" sans_identite_git python3 -m unittest discover -s scripts -p 'test_*.py'
  etape "Tests du harnais de rejeu et du juge (campagne cascade)" sans_identite_git python3 -m unittest evals.cascade.test_rejouer evals.cascade.test_juger
  tester_plugins() {
    local d rc=0
    for d in plugins/*/tests; do
      [ -d "$d" ] || continue
      echo "-- $d"
      sans_identite_git "$PYTHON_PLUGINS" -m unittest discover -s "$d" -p 'test_*.py' || rc=1
    done
    return $rc
  }
  etape "Tests des plugins" tester_plugins
  etape "Renvois entre fichiers" python3 scripts/check_references.py
fi

echo
echo "Le job « evals » (payant) n'est pas joué ici : il tourne sur le runner GitHub."
if [ "${#echecs[@]}" -gt 0 ]; then
  echo "ROUGE — ${#echecs[@]} contrôle(s) en échec :"
  printf '  - %s\n' "${echecs[@]}"
  exit 1
fi
echo "VERT — tous les contrôles de « $section » passent."
