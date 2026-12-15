"""Charge la taxonomie de thématiques (thèmes et sous-thèmes) depuis un CSV.

Charge par défaut la taxonomie officielle `cahiers/data/thematiques_v1.csv`
dans tous les environnements (`LOCAL`, `STAGING`, `PROD`). L'option `--fichier`
permet de charger un autre fichier CSV si nécessaire.
"""

from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from cahiers.chargement import (
    FICHIER_THEMATIQUES_DEFAUT,
    ErreurChargement,
    charger_thematiques,
)


class Command(BaseCommand):
    help = "Charge les thématiques (thèmes principaux et sous-thèmes) depuis un CSV."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fichier",
            type=Path,
            default=FICHIER_THEMATIQUES_DEFAUT,
            help=(
                "Chemin du fichier CSV des thématiques "
                "(défaut : cahiers/data/thematiques_v1.csv)."
            ),
        )
        parser.add_argument(
            "--ecraser-descriptions",
            action="store_true",
            help=(
                "Écrase les descriptions déjà renseignées en base par celles "
                "du CSV (par défaut, les descriptions existantes sont préservées)."
            ),
        )

    def handle(self, *args, fichier: Path, ecraser_descriptions: bool, **options):
        try:
            resultat = charger_thematiques(
                fichier,
                ecraser_descriptions=ecraser_descriptions,
            )
        except (ErreurChargement, ValidationError, IntegrityError) as exc:
            raise CommandError(str(exc)) from exc

        details = [
            f"{resultat.crees} créées",
            f"{resultat.mises_a_jour} mises à jour",
        ]
        if resultat.descriptions_preservees:
            details.append(
                f"{resultat.descriptions_preservees} descriptions existantes préservées"
            )
        if resultat.absentes_du_fichier:
            details.append(
                f"{resultat.absentes_du_fichier} thématiques en base absentes du fichier "
                "(conservées)"
            )

        self.stdout.write(
            f"Thématiques chargées depuis {fichier.name} : {', '.join(details)}."
        )
