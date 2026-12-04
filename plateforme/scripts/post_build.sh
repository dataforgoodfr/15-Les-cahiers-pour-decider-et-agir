#!/usr/bin/env bash
# plateforme/scripts/post_build.sh — hook CC_POST_BUILD_HOOK (Clever Cloud).
# Rassemble les fichiers statiques servis par WhiteNoise.
# Indépendant du répertoire d'appel : se place dans plateforme/.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

uv run python manage.py collectstatic --noinput
