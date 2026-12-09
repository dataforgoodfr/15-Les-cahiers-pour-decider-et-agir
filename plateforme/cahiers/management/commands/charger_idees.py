"""Charge des idées découpées depuis un fichier JSON.

En `LOCAL` et `STAGING`, charge par défaut le jeu d'essai
`cahiers/data/idees_mock.json` (issu des extraits Chabin). En `PROD`, l'option
`--fichier` est obligatoire afin d'éviter de charger par erreur le fichier mock.
"""

from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from cahiers.chargement import (
    FICHIER_IDEES_MOCK,
    ErreurChargement,
    charger_idees,
)


class Command(BaseCommand):
    help = "Charge les idées découpées depuis un fichier JSON."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fichier",
            type=Path,
            default=None,
            help=(
                "Chemin du fichier JSON des idées "
                "(obligatoire en PROD ; défaut en LOCAL/STAGING : "
                "cahiers/data/idees_mock.json)."
            ),
        )
        parser.add_argument(
            "--ecraser-existantes",
            action="store_true",
            help=(
                "Écrase les idées déjà présentes en base pour une même "
                "(contribution, clef) par les valeurs du JSON (par défaut, "
                "les idées existantes sont préservées)."
            ),
        )

    def handle(
        self,
        *args,
        fichier: Path | None,
        ecraser_existantes: bool,
        **options,
    ):
        if fichier is None:
            if settings.ENV == "PROD":
                raise CommandError(
                    "En environnement PROD, l'option --fichier est obligatoire "
                    "(le fichier mock n'est pas chargé par défaut)."
                )
            fichier = FICHIER_IDEES_MOCK

        try:
            resultat = charger_idees(
                fichier,
                ecraser_existantes=ecraser_existantes,
            )
        except (ErreurChargement, ValidationError, IntegrityError) as exc:
            raise CommandError(str(exc)) from exc

        details = [
            f"{resultat.crees} créées",
            f"{resultat.mises_a_jour} mises à jour",
            f"{resultat.ignorees} existantes préservées",
        ]
        self.stdout.write(
            f"Idées chargées depuis {fichier.name} : {', '.join(details)}."
        )
