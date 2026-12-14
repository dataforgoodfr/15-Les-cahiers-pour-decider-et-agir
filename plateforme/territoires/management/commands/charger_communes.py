"""Charge le découpage administratif de 2019 (régions, départements, communes).

Par défaut, lit l'archive consolidée et compressée embarquée dans le dépôt
(`territoires/data/territoires_2019.json.gz`, sous Licence Ouverte 2.0 :
« Source : Insee », « Source : IGN »).

Si des communes existent déjà en base, la commande ne fait rien (utiliser
`--forcer` pour recharger et mettre à jour). L'option `--sources-publiques`
permet de lire directement les référentiels publics (INSEE et geo.api.gouv.fr,
mis en cache dans `SOURCES_DIR`) et `--exporter` de régénérer l'archive
compressée sans modifier la base.
"""

from collections import Counter
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from territoires import sources
from territoires.models import Commune, Departement, Region

CHAMPS = [
    "type",
    "nom",
    "departement",
    "commune_parente",
    "population",
    "latitude",
    "longitude",
    "code_courant",
    "nom_courant",
]


class Command(BaseCommand):
    help = "Charge régions, départements et communes au 1er janvier 2019."

    def add_arguments(self, parser):
        parser.add_argument(
            "--fichier",
            type=Path,
            default=None,
            help=(
                "Chemin de l'archive consolidée (.json.gz ou .json). "
                "Défaut : territoires/data/territoires_2019.json.gz."
            ),
        )
        parser.add_argument(
            "--forcer",
            action="store_true",
            help="Recharge et met à jour même si des communes existent déjà en base.",
        )
        parser.add_argument(
            "--sources-publiques",
            action="store_true",
            help=(
                "Télécharge/lit les référentiels publics (INSEE et geo.api.gouv.fr, "
                "mis en cache dans SOURCES_DIR) au lieu de l'archive embarquée."
            ),
        )
        parser.add_argument(
            "--exporter",
            action="store_true",
            help=(
                "Régénère l'archive consolidée (--fichier ou archive par défaut) "
                "depuis les référentiels publics, sans modifier la base de données."
            ),
        )

    def handle(
        self,
        *args,
        fichier: Path | None,
        forcer: bool,
        sources_publiques: bool,
        exporter: bool,
        **options,
    ):
        if exporter:
            cible = fichier or sources.ARCHIVE_DEFAUT
            regions, departements, communes = sources.lire(settings.SOURCES_DIR)
            sources.ecrire_archive(cible, regions, departements, communes)
            self.stdout.write(
                f"Archive écrite dans {cible} : "
                f"{len(regions)} régions, {len(departements)} départements, "
                f"{len(communes)} communes."
            )
            return

        if fichier is not None and sources_publiques:
            raise CommandError(
                "Les options --fichier et --sources-publiques sont incompatibles "
                "(utiliser --exporter pour régénérer un fichier depuis les "
                "référentiels publics)."
            )

        if not forcer and Commune.objects.exists():
            total = Commune.objects.count()
            self.stdout.write(
                f"Référentiel déjà présent en base ({total} communes) — "
                "rien à faire (utiliser --forcer pour recharger)."
            )
            return

        if sources_publiques:
            regions, departements, communes = sources.lire(settings.SOURCES_DIR)
        else:
            source = fichier or sources.ARCHIVE_DEFAUT
            if not source.is_file():
                raise CommandError(f"Fichier introuvable : {source}")
            regions, departements, communes = sources.lire_archive(source)

        def instance(c, parente=True):
            return Commune(
                code=c.code,
                type=c.type,
                nom=c.nom,
                departement_id=c.departement,
                commune_parente_id=(c.commune_parente or None) if parente else None,
                population=c.population,
                latitude=c.latitude,
                longitude=c.longitude,
                code_courant=c.code_courant,
                nom_courant=c.nom_courant,
            )

        with transaction.atomic():
            for code, nom in regions.items():
                Region.objects.update_or_create(code=code, defaults={"nom": nom})
            for code, (nom, region) in departements.items():
                Departement.objects.update_or_create(
                    code=code, defaults={"nom": nom, "region_id": region or None}
                )

            # En deux temps, pour qu'une commune parente existe avant ses rattachées.
            for parente in (False, True):
                Commune.objects.bulk_create(
                    [instance(c, parente) for c in communes.values()],
                    batch_size=2000,
                    update_conflicts=True,
                    unique_fields=["code"],
                    update_fields=CHAMPS,
                )

        types = Counter(c.type for c in communes.values())
        fusionnees = sum(
            1 for c in communes.values() if c.type == "COM" and c.code_courant != c.code
        )
        self.stdout.write(
            f"{len(regions)} régions, {len(departements)} départements, "
            f"{len(communes)} communes ({', '.join(f'{t} {n}' for t, n in types.most_common())}), "
            f"dont {fusionnees} communes fusionnées depuis."
        )
