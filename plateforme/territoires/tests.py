import gzip
import json
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase

from . import sources
from .models import Commune


def cog(typecom, com, dep="", comparent="", libelle=""):
    return {
        "typecom": typecom,
        "com": com,
        "dep": dep,
        "comparent": comparent,
        "libelle": libelle or com,
    }


def mouvement(av, ap, date, typecom_ap="COM"):
    return {"COM_AV": av, "COM_AP": ap, "DATE_EFF": date, "TYPECOM_AP": typecom_ap}


class Communes2019Tests(SimpleTestCase):
    def test_la_commune_de_plein_exercice_l_emporte(self):
        communes = sources.communes_2019(
            [cog("COMD", "01015", comparent="01015"), cog("COM", "01015", "01")]
        )
        self.assertEqual(communes["01015"].type, "COM")
        self.assertEqual(communes["01015"].commune_parente, "")

    def test_une_rattachee_prend_le_departement_de_sa_parente(self):
        communes = sources.communes_2019(
            [cog("COM", "01033", "01"), cog("COMD", "01205", comparent="01033")]
        )
        self.assertEqual(communes["01205"].departement, "01")
        self.assertEqual(communes["01205"].commune_parente, "01033")

    def test_collectivites_d_outre_mer(self):
        communes = sources.collectivites_outre_mer(
            [{"CODCOL": "975", "CODCOM": "502", "COM": "Saint-Pierre", "PMUN": "5406"}]
        )
        self.assertEqual(communes["97502"].departement, "975")
        self.assertEqual(communes["97502"].population, 5406)


class PassageTests(SimpleTestCase):
    def suivre(self, communes, mouvements, courant=("01138",)):
        communes = {c.code: c for c in communes}
        courant = [{"TYPECOM": "COM", "COM": c, "LIBELLE": c} for c in courant]
        sources.passage(communes, courant, mouvements)
        return communes

    def test_commune_fusionnee_depuis_2019(self):
        beon = sources.Commune("01039", "COM", "Béon", "01")
        self.suivre([beon], [mouvement("01039", "01138", "2023-01-01")])
        self.assertEqual(beon.code_courant, "01138")

    def test_chaine_de_mouvements(self):
        commune = sources.Commune("01001", "COM", "A", "01")
        self.suivre(
            [commune],
            [
                mouvement("01001", "01002", "2020-01-01"),
                mouvement("01002", "01138", "2024-01-01"),
            ],
        )
        self.assertEqual(commune.code_courant, "01138")

    def test_mouvement_anterieur_au_pivot_ignore(self):
        commune = sources.Commune("01001", "COM", "A", "01")
        self.suivre([commune], [mouvement("01001", "01138", "2018-01-01")])
        self.assertEqual(commune.code_courant, "")

    def test_une_deleguee_suit_sa_parente(self):
        deleguee = sources.Commune("01205", "COMD", "Lancrans", "01", "01033")
        self.suivre([deleguee], [], courant=["01033"])
        self.assertEqual(deleguee.code_courant, "01033")


class ArchiveTests(SimpleTestCase):
    regions = {"84": "Auvergne-Rhône-Alpes"}
    departements = {"01": ("Ain", "84"), "975": ("Saint-Pierre-et-Miquelon", "")}
    communes = {
        "01033": sources.Commune(
            "01033",
            "COM",
            "Valserhône",
            "01",
            population=16423,
            latitude=46.108,
            longitude=5.826,
            code_courant="01033",
            nom_courant="Valserhône",
        ),
        "01205": sources.Commune("01205", "COMD", "Lancrans", "01", "01033"),
    }

    def test_ecriture_et_lecture_gzip_deterministe(self):
        with tempfile.TemporaryDirectory() as dossier:
            f1 = Path(dossier) / "a.json.gz"
            f2 = Path(dossier) / "b.json.gz"
            sources.ecrire_archive(f1, self.regions, self.departements, self.communes)
            sources.ecrire_archive(f2, self.regions, self.departements, self.communes)

            brut = f1.read_bytes()
            self.assertEqual(brut, f2.read_bytes())

            meta = json.loads(gzip.decompress(brut))["sources"]
            self.assertIn("Source : Insee", meta["attribution"])
            self.assertIn("Source : IGN", meta["attribution"])

            self.assertEqual(
                sources.lire_archive(f1),
                (self.regions, self.departements, self.communes),
            )

    def test_ecriture_et_lecture_json_non_compresse(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "territoires.json"
            sources.ecrire_archive(
                fichier, self.regions, self.departements, self.communes
            )
            self.assertEqual(
                sources.lire_archive(fichier),
                (self.regions, self.departements, self.communes),
            )

    def test_archive_embarquee_valide(self):
        self.assertTrue(sources.ARCHIVE_DEFAUT.is_file())
        regions, departements, communes = sources.lire_archive(sources.ARCHIVE_DEFAUT)
        self.assertEqual(len(regions), 18)
        self.assertIn("01", departements)
        self.assertEqual(departements["975"], ("Saint-Pierre-et-Miquelon", ""))
        self.assertGreater(len(communes), 35000)
        self.assertEqual(communes["01205"].commune_parente, "01033")
        self.assertEqual(communes["01039"].code_courant, "01138")


class ChargementTests(TestCase):
    regions = {"84": "Auvergne-Rhône-Alpes"}
    departements = {"01": ("Ain", "84"), "975": ("Saint-Pierre-et-Miquelon", "")}

    def ecrire_jeu(self, dossier: str, communes: list[sources.Commune]) -> Path:
        fichier = Path(dossier) / "territoires.json.gz"
        sources.ecrire_archive(
            fichier,
            self.regions,
            self.departements,
            {c.code: c for c in communes},
        )
        return fichier

    def test_charge_puis_ignore_sans_forcer_et_met_a_jour_avec_forcer(self):
        lancrans = sources.Commune("01205", "COMD", "Lancrans", "01", "01033")
        valserhone = sources.Commune(
            "01033", "COM", "Valserhône", "01", population=16000
        )
        saint_pierre = sources.Commune("97502", "COM", "Saint-Pierre", "975")

        with tempfile.TemporaryDirectory() as dossier:
            fichier = self.ecrire_jeu(dossier, [lancrans, valserhone, saint_pierre])
            call_command("charger_communes", fichier=fichier, stdout=StringIO())

            self.assertEqual(
                Commune.objects.get(code="01205").commune_parente.nom, "Valserhône"
            )
            self.assertIsNone(Commune.objects.get(code="97502").departement.region)
            self.assertEqual(Commune.objects.get(code="01033").population, 16000)

            # Sans --forcer : court-circuit immédiat sans relire l'archive.
            valserhone.population = 16423
            self.ecrire_jeu(dossier, [lancrans, valserhone, saint_pierre])
            sortie = StringIO()
            with patch.object(sources, "lire_archive") as lire_archive:
                call_command("charger_communes", fichier=fichier, stdout=sortie)
            lire_archive.assert_not_called()
            self.assertIn("--forcer", sortie.getvalue())
            self.assertEqual(Commune.objects.get(code="01033").population, 16000)

            # Avec --forcer : recharge et met à jour.
            call_command(
                "charger_communes", fichier=fichier, forcer=True, stdout=StringIO()
            )
            self.assertEqual(Commune.objects.get(code="01033").population, 16423)
            self.assertEqual(Commune.objects.count(), 3)

    def test_sources_publiques_charge_via_sources_lire(self):
        valserhone = sources.Commune("01033", "COM", "Valserhône", "01")
        lire = (self.regions, self.departements, {"01033": valserhone})
        with patch.object(sources, "lire", return_value=lire) as mock_lire:
            call_command(
                "charger_communes", sources_publiques=True, stdout=StringIO()
            )
        mock_lire.assert_called_once()
        self.assertEqual(Commune.objects.count(), 1)

    def test_exporter_ecrit_archive_sans_modifier_la_base(self):
        valserhone = sources.Commune("01033", "COM", "Valserhône", "01")
        lire = (self.regions, self.departements, {"01033": valserhone})
        with tempfile.TemporaryDirectory() as dossier:
            cible = Path(dossier) / "export.json.gz"
            with patch.object(sources, "lire", return_value=lire):
                call_command(
                    "charger_communes",
                    exporter=True,
                    fichier=cible,
                    stdout=StringIO(),
                )
            self.assertTrue(cible.is_file())
            self.assertEqual(sources.lire_archive(cible), lire)
            self.assertEqual(Commune.objects.count(), 0)

    def test_fichier_introuvable_leve_command_error(self):
        with self.assertRaises(CommandError):
            call_command(
                "charger_communes",
                fichier=Path("/chemin/inexistant/territoires.json.gz"),
                stdout=StringIO(),
            )

    def test_fichier_et_sources_publiques_incompatibles(self):
        with self.assertRaises(CommandError):
            call_command(
                "charger_communes",
                fichier=Path("territoires.json.gz"),
                sources_publiques=True,
                stdout=StringIO(),
            )
