#!/usr/bin/env bash
# plateforme/scripts/pre_run.sh — hook CC_PRE_RUN_HOOK (Clever Cloud),
# réutilisable en LOCAL.
# Étapes communes puis propres à l'environnement (DJANGO_ENV).
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

# 1. DJANGO_ENV : variable d'environnement prioritaire, sinon plateforme/.env
#    (présent en local uniquement). On n'utilise pas `source .env` (fragile avec
#    les caractères spéciaux) : python-dotenv est déjà une dépendance.
if [[ -z "${DJANGO_ENV:-}" && -f .env ]]; then
    DJANGO_ENV="$(uv run python -c 'import os; from dotenv import load_dotenv; load_dotenv(); print(os.environ.get("DJANGO_ENV", ""))')"
fi
DJANGO_ENV="$(printf '%s' "${DJANGO_ENV:-}" | tr '[:lower:]' '[:upper:]')"

# 2. Garde-fou : mêmes valeurs que ENVIRONNEMENTS_VALIDES (config/settings.py).
case "$DJANGO_ENV" in
  LOCAL|STAGING|PROD) ;;
  *) echo "pre_run.sh : DJANGO_ENV absent ou invalide ('${DJANGO_ENV:-}')" >&2; exit 1 ;;
esac

# 3. Commun à tous les environnements.
uv run python manage.py migrate --noinput
uv run python manage.py charger_communes       # no-op si déjà présent en base
uv run python manage.py initialiser_admin      # no-op si DJANGO_SUPERUSER_USERNAME absent

# 4. Spécifique à l'environnement.
case "$DJANGO_ENV" in
  LOCAL|STAGING)
    uv run python manage.py charger_chabin_extraits
    uv run python manage.py charger_thematiques   # jeu d'essai mock (LOCAL/STAGING)
    uv run python manage.py charger_idees         # jeu d'essai mock (LOCAL/STAGING)
    ;;
  PROD)
    # Aucun jeu d'essai/mock en PROD. charger_thematiques --fichier <validé>
    # reste lancé explicitement, hors hook.
    ;;
esac
