import json
import os
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, connection, transaction
from django.db.models import ProtectedError
from django.test import TestCase, override_settings

from menus.models import Menu
from territoires.models import Commune, Departement, Region

from . import chargement, noms
from .management.commands.charger_contributions import LIBELLE
from .models import (
    Contribution,
    Document,
    Idee,
    Page,
    Rattachement,
    Run,
    Thematique,
    Transcription,
)


def bourg_en_bresse():
    region = Region.objects.create(code="84", nom="Auvergne-Rhône-Alpes")
    ain = Departement.objects.create(code="01", nom="Ain", region=region)
    return Commune.objects.create(
        code="01053", type="COM", nom="Bourg-en-Bresse", departement=ain
    )


class NomsTests(TestCase):
    def test_cahier_citoyen(self):
        commune = bourg_en_bresse()
        document = noms.document("CC_01000_190304_01053_MD_15462.pdf")
        self.assertEqual(document.categorie, "CC")
        self.assertEqual(document.mode, "MD")
        self.assertEqual(document.code_postal, "01000")
        self.assertEqual(document.date_depot, date(2019, 3, 4))
        self.assertEqual(document.numero, 15462)
        self.assertEqual(document.commune, commune)

    def test_suffixe_du_code_ignore(self):
        commune = bourg_en_bresse()
        document = noms.document("CC_01000_190304_01053s_MD_15462.pdf")
        self.assertEqual(document.code_insee, "01053S")
        self.assertEqual(document.commune, commune)

    def test_courrier_sans_code_insee(self):
        document = noms.document("CO_01000_190215_D_02389.pdf")
        self.assertEqual(document.categorie, "CO")
        self.assertEqual(document.mode, "D")
        self.assertEqual(document.code_insee, "")
        self.assertIsNone(document.commune)

    def test_commune_non_renseignee(self):
        document = noms.document("CC_01000_190304_00000_MD_15462.pdf")
        self.assertIsNone(document.commune)

    def test_commune_absente_du_referentiel(self):
        document = noms.document("CC_01000_190304_01999_MD_15462.pdf")
        self.assertEqual(document.code_insee, "01999")
        self.assertIsNone(document.commune)

    def test_nom_hors_convention(self):
        document = noms.document("scan 12.pdf")
        self.assertEqual(document.fichier, "scan 12.pdf")
        self.assertEqual(document.categorie, "")


class ModelesTests(TestCase):
    def setUp(self):
        self.document = Document.objects.create(
            fichier="CC_01000_190304_01053_MD_15462.pdf", categorie="CC"
        )
        for numero in range(1, 5):
            Page.objects.create(document=self.document, numero=numero)
        self.run = Run.objects.create(
            genre="delimitation", libelle="à la main", auteur="test", actif=True
        )

    def test_pages_d_une_contribution(self):
        contribution = Contribution.objects.create(
            run=self.run, document=self.document, rang=1, page_debut=2, page_fin=3
        )
        self.assertEqual([p.numero for p in contribution.pages], [2, 3])

    def test_un_seul_run_actif_par_genre(self):
        Run.objects.create(genre="anonymisation", libelle="a", auteur="t", actif=True)
        with self.assertRaises(IntegrityError):
            Run.objects.create(
                genre="delimitation", libelle="b", auteur="t", actif=True
            )

    def test_la_fin_suit_le_debut(self):
        with self.assertRaises(IntegrityError):
            Contribution.objects.create(
                run=self.run, document=self.document, rang=1, page_debut=3, page_fin=2
            )

    def test_deux_runs_delimitent_le_meme_document(self):
        autre = Run.objects.create(genre="delimitation", libelle="règles", auteur="t")
        for run in (self.run, autre):
            Contribution.objects.create(
                run=run, document=self.document, rang=1, page_debut=1, page_fin=1
            )
        self.assertEqual(self.document.contributions.count(), 2)

    def test_deux_transcriptions_de_la_meme_page(self):
        page = self.document.pages.get(numero=1)
        for libelle in ("htr a", "htr b"):
            run = Run.objects.create(genre="transcription", libelle=libelle, auteur="t")
            Transcription.objects.create(run=run, page=page, texte="…", qualite=0.8)
        self.assertEqual(page.transcriptions.count(), 2)

    def test_une_transcription_par_run_et_par_page(self):
        run = Run.objects.create(genre="transcription", libelle="htr", auteur="t")
        page = self.document.pages.get(numero=1)
        Transcription.objects.create(run=run, page=page)
        with self.assertRaises(IntegrityError):
            Transcription.objects.create(run=run, page=page)

    def test_qualite_entre_0_et_1(self):
        run = Run.objects.create(genre="transcription", libelle="htr", auteur="t")
        with self.assertRaises(IntegrityError):
            Transcription.objects.create(
                run=run, page=self.document.pages.get(numero=1), qualite=87
            )

    def test_cahier_concatene(self):
        commune = bourg_en_bresse()
        Rattachement.objects.create(
            document=self.document, page_debut=3, code_insee="01053", commune=commune
        )
        self.assertEqual(self.document.rattachements.get().commune, commune)


class AdminTests(TestCase):
    def test_pages_de_l_admin(self):
        document = Document.objects.create(fichier="CO_01000_190215_D_02389.pdf")
        run = Run.objects.create(genre="delimitation", libelle="r", auteur="t")
        contribution = Contribution.objects.create(
            run=run, document=document, rang=1, page_debut=1, page_fin=1
        )
        theme = Thematique.objects.create(nom="Démocratie", slug="democratie", ordre=1)
        sous_theme = Thematique.objects.create(
            nom="RIC", slug="ric", parent=theme, ordre=1
        )
        idee = Idee.objects.create(
            contribution=contribution,
            type_idee=Idee.TypeIdee.SOLUTION,
            texte="Instaurer un référendum d'initiative citoyenne.",
            sous_theme=sous_theme,
        )
        self.client.force_login(User.objects.create_superuser("admin"))
        for url in [
            "/django-admin/cahiers/document/",
            f"/django-admin/cahiers/document/{document.pk}/change/",
            "/django-admin/cahiers/page/",
            "/django-admin/cahiers/run/",
            "/django-admin/cahiers/transcription/",
            "/django-admin/cahiers/contribution/",
            "/django-admin/cahiers/idee/",
            f"/django-admin/cahiers/idee/{idee.pk}/change/",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)


FICHIER = "CC_01000_190304_01053_MD_15462.pdf"


def sorties_d_analyse(dossier: Path):
    """Des sorties d'analyse/ pour un cahier de 4 pages, concaténé en p. 3."""
    fichiers = {
        "typage/departements/BnF_GDN_01_PDF.csv": (
            "fichier,page,type_page,encre,qualite,mots,page_de_service\n"
            f"{FICHIER},1,dactylographiée,0.01,0.7,7,1\n"
            f"{FICHIER},2,manuscrite,0.05,0.1,3,0\n"
            f"{FICHIER},3,manuscrite,0.05,0.1,3,0\n"
            f"{FICHIER},4,vierge,0,0,0,1\n"
        ),
        "orientation/pages_tournees.csv": (
            f"fichier,pages,tournees,pages_tournees\n{FICHIER},4,2,p2 p3\n"
        ),
        "ouvertures/ouvertures.csv": f"fichier,page\n{FICHIER},2\n",
        "concatenes/concatenes.csv": (
            "fichier,pages,pages_de_garde,categorie,autres_communes,"
            "pages_autres_communes,gardes_illisibles,desordre\n"
            f"{FICHIER},4,2,concatene,p3:01024,2,,\n"
        ),
    }
    for chemin, contenu in fichiers.items():
        (dossier / chemin).parent.mkdir(parents=True, exist_ok=True)
        (dossier / chemin).write_text(contenu, encoding="utf-8")
    notes = [
        {"type": "note", "fichier": FICHIER, "page": 2, "etiquette": "nom"},
        {
            "type": "qualification",
            "fichier": FICHIER,
            "page": 3,
            "champ": "rotation",
            "valeur": 270,
        },
        {
            "type": "qualification",
            "fichier": FICHIER,
            "page": 2,
            "champ": "type",
            "valeur": "mixte",
        },
    ]
    (dossier / "annotation").mkdir()
    (dossier / "annotation" / "notes.jsonl").write_text(
        "".join(json.dumps(n) + "\n" for n in notes), encoding="utf-8"
    )


class ChargerCorpusTests(TestCase):
    def charger(self):
        with tempfile.TemporaryDirectory() as dossier:
            sorties_d_analyse(Path(dossier))
            call_command("charger_corpus", "--analyse", dossier, stdout=StringIO())

    def test_documents_et_pages(self):
        commune = bourg_en_bresse()
        self.charger()
        document = Document.objects.get(fichier=FICHIER)
        self.assertEqual(document.commune, commune)
        self.assertEqual(document.nombre_pages, 4)
        pages = {p.numero: p for p in document.pages.all()}
        self.assertTrue(pages[1].service)
        self.assertEqual(pages[1].type, "dactylographiee")
        self.assertTrue(pages[2].ouverture)

    def test_la_main_l_emporte_sur_la_mesure(self):
        self.charger()
        pages = {p.numero: p for p in Document.objects.get().pages.all()}
        self.assertEqual(pages[2].type, "mixte")
        self.assertEqual(pages[2].rotation, 90)
        self.assertEqual(pages[3].rotation, 270)

    def test_rattachement_hors_referentiel(self):
        self.charger()
        rattachement = Rattachement.objects.get()
        self.assertEqual(
            (rattachement.page_debut, rattachement.code_insee), (3, "01024")
        )
        self.assertIsNone(rattachement.commune)

    def test_relancer_garde_les_runs(self):
        self.charger()
        document = Document.objects.get()
        Page.objects.filter(document=document, numero=2).update(texte="couche")
        run = Run.objects.create(genre="delimitation", libelle="r", auteur="t")
        Contribution.objects.create(
            run=run, document=document, rang=1, page_debut=2, page_fin=3
        )
        self.charger()
        self.assertEqual(Page.objects.count(), 4)
        self.assertEqual(Rattachement.objects.count(), 1)
        self.assertEqual(document.pages.get(numero=2).texte, "couche")
        self.assertEqual(document.contributions.count(), 1)


DELIMITATION = (
    "fichier,rang,page_debut,x_debut,y_debut,page_fin,x_fin,y_fin,fin,publiable\n"
    f"{FICHIER},1,1,40.0,100.0,2,300.0,500.0,notée,1\n"
    f"{FICHIER},2,2,40.0,520.0,3,,,fin du cahier,0\n"
    "CC_99999_190304_99999_MD_00001.pdf,1,1,40.0,100.0,1,,,fin du cahier,1\n"
)


class ChargerContributionsTests(TestCase):
    def setUp(self):
        self.document = Document.objects.create(fichier=FICHIER, categorie="CC")

    def charger(self):
        with tempfile.TemporaryDirectory() as dossier:
            (Path(dossier) / "delimitation").mkdir()
            (Path(dossier) / "delimitation" / "contributions.csv").write_text(
                DELIMITATION, encoding="utf-8"
            )
            sortie = StringIO()
            call_command("charger_contributions", "--analyse", dossier, stdout=sortie)
        return sortie.getvalue()

    def test_contributions_du_run_a_la_main(self):
        sortie = self.charger()
        premiere, seconde = self.document.contributions.all()
        self.assertEqual(
            (premiere.page_debut, premiere.x_debut, premiere.y_debut), (1, 40.0, 100.0)
        )
        self.assertEqual((premiere.page_fin, premiere.x_fin), (2, 300.0))
        self.assertTrue(premiere.publiable)
        self.assertIsNone(seconde.y_fin)
        self.assertFalse(seconde.publiable)
        self.assertTrue(premiere.run.actif)
        self.assertIn("ignorées : CC_99999", sortie)

    def test_relancer_remplace_le_run_sans_toucher_aux_autres(self):
        autre = Run.objects.create(genre="delimitation", libelle="règles", auteur="t")
        Contribution.objects.create(
            run=autre, document=self.document, rang=1, page_debut=1, page_fin=1
        )
        self.charger()
        self.charger()
        self.assertEqual(Run.objects.count(), 2)
        self.assertEqual(self.document.contributions.count(), 3)


EXTRACTION = [
    {
        "city": {"insee": "17008", "commune": "Andilly"},
        "contributions": [
            {"title": f"{k}. …", "text": f"texte {k}"} for k in range(1, 6)
        ],
    }
]
ALIGNEMENT = (
    "insee,rang,genre,fichier,page,ligne,y0,ressemblance\n"
    "17008,1,manuscrit,,,,,\n"
    f"17008,2,dactylographié,{FICHIER},2,0,87.6,0.97\n"
    f"17008,3,mail,{FICHIER},3,4,300.0,0.9\n"
    f"17008,4,dactylographié,{FICHIER},1,2,50.0,0.8\n"
    "17008,5,dactylographié,CC_99999_190304_99999_MD_00001.pdf,1,0,40.0,0.9\n"
)


class ChargerChabinTests(TestCase):
    def setUp(self):
        self.document = Document.objects.create(fichier=FICHIER, categorie="CC")

    def charger(self):
        with tempfile.TemporaryDirectory() as dossier:
            (Path(dossier) / "chabin").mkdir()
            (Path(dossier) / "chabin" / "alignement.csv").write_text(
                ALIGNEMENT, encoding="utf-8"
            )
            extraction = Path(dossier) / "extraction.json"
            extraction.write_text(json.dumps(EXTRACTION), encoding="utf-8")
            sortie = StringIO()
            call_command(
                "charger_chabin",
                "--analyse",
                dossier,
                "--extraction",
                extraction,
                stdout=sortie,
            )
        return sortie.getvalue()

    def test_contributions_retrouvees_dans_l_ocr(self):
        sortie = self.charger()
        deux, trois, quatre = self.document.contributions.all()
        self.assertEqual([c.rang for c in (deux, trois, quatre)], [2, 3, 4])
        self.assertEqual(deux.texte, "texte 2")
        self.assertEqual((deux.page_debut, deux.y_debut), (2, 87.6))
        # la suivante est plus loin dans le scan : elle en marque la fin
        self.assertEqual((deux.page_fin, deux.y_fin), (3, 300.0))
        # la suivante la précède dans le scan : fin au bas de la page
        self.assertEqual((trois.page_fin, trois.y_fin), (3, None))
        self.assertEqual(quatre.origine, "édition Chabin (dactylographié)")
        self.assertFalse(deux.run.actif)
        self.assertIn("1 sans position", sortie)
        self.assertIn("ignorées : CC_99999", sortie)

    def test_relancer_remplace_le_run(self):
        self.charger()
        self.charger()
        self.assertEqual(Run.objects.count(), 1)
        self.assertEqual(self.document.contributions.count(), 3)


PDF = b"%PDF-1.4 extrait caviarde"


class PagesPubliquesTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.reglage = override_settings(MEDIA_ROOT=self.media.name)
        self.reglage.enable()
        document = Document.objects.create(fichier=FICHIER, categorie="CC")
        run = Run.objects.create(
            genre="delimitation", libelle="à la main", auteur="t", actif=True
        )

        def contribution(rang, publiable=True, extrait=True):
            c = Contribution.objects.create(
                run=run,
                document=document,
                rang=rang,
                page_debut=1,
                page_fin=1,
                publiable=publiable,
            )
            if extrait:
                c.extrait.save(f"{c.pk}.pdf", ContentFile(PDF))
            return c

        self.montrable = contribution(1)
        self.ecartee = contribution(2, publiable=False)
        self.sans_extrait = contribution(3, extrait=False)

    def tearDown(self):
        self.reglage.disable()
        self.media.cleanup()


class ChargerExtraitsTests(TestCase):
    def setUp(self):
        self.media = tempfile.TemporaryDirectory()
        self.reglage = override_settings(MEDIA_ROOT=self.media.name)
        self.reglage.enable()
        document = Document.objects.create(fichier=FICHIER, categorie="CC")
        run = Run.objects.create(
            genre="delimitation",
            libelle=LIBELLE,
            auteur="t",
            actif=True,
        )
        self.contributions = [
            Contribution.objects.create(
                run=run,
                document=document,
                rang=rang,
                page_debut=rang,
                page_fin=rang,
                publiable=rang != 3,
            )
            for rang in (1, 2, 3)
        ]

    def tearDown(self):
        self.reglage.disable()
        self.media.cleanup()

    def charger(self, lignes):
        with tempfile.TemporaryDirectory() as dossier:
            selection = Path(dossier) / "selection"
            (selection / "pdf").mkdir(parents=True)
            entete = "fichier,statut,rang,page_debut,page_fin,pdf\n"
            (selection / "selection.csv").write_text(
                entete + "".join(f"{FICHIER},{x}\n" for x in lignes), encoding="utf-8"
            )
            (selection / "pdf" / "a.pdf").write_bytes(PDF)
            sortie = StringIO()
            call_command("charger_extraits", "--analyse", dossier, stdout=sortie)
        return sortie.getvalue()

    def test_rattache_et_refuse(self):
        sortie = self.charger(
            [
                "exporté,1,1,1,pdf/a.pdf",
                "exporté,2,5,5,pdf/a.pdf",  # pages différentes
                "exporté,3,3,3,pdf/a.pdf",  # non publiable
            ]
        )
        un, deux, trois = (
            Contribution.objects.get(pk=c.pk) for c in self.contributions
        )
        self.assertEqual(un.extrait.read(), PDF)
        self.assertEqual(un.extrait.name, f"extraits/{un.pk}.pdf")
        self.assertFalse(deux.extrait)
        self.assertFalse(trois.extrait)
        self.assertIn("1 extraits rattachés, 0 retirés, 2 refusés", sortie)

    def test_relancer_retire_ce_qui_n_est_plus_exporte(self):
        self.charger(["exporté,1,1,1,pdf/a.pdf"])
        sortie = self.charger(["exporté,2,2,2,pdf/a.pdf"])
        self.assertIn("1 extraits rattachés, 1 retirés", sortie)
        self.assertFalse(Contribution.objects.get(pk=self.contributions[0].pk).extrait)


EXTRAITS_CHABIN = [
    {
        "chabin_pdf_files": ["Cahier-de-doleances-de-Corme-Ecluse-transcription.pdf"],
        "nb_contrib": 2,
        "contributions": [
            {
                "title": "1. Manuscrit, 19 lignes, 152 mots",
                "text": "Première doléance",
            },
            {
                "title": "7. Manuscrit, 6 lignes, 31 mots (homme)",
                "text": "Septième doléance",
            },
        ],
        "found_nb_contrib": 2,
        "city": {
            "insee": "17119",
            "commune": "Corme-Écluse",
            "habitants": 1121,
        },
        "pdf_files": ["BnF_GDN_17_PDF/CC/CC_17600_190225_17119_MD_00811.pdf"],
    }
]


class ChargerChabinExtraitsTests(TestCase):
    """Vérifie le chargement et l'idempotence de la commande charger_chabin_extraits."""

    def charger(self, donnees=EXTRAITS_CHABIN):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "cahiers_chabin_extraits.json"
            fichier.write_text(json.dumps(donnees), encoding="utf-8")
            sortie = StringIO()
            call_command("charger_chabin_extraits", "--fichier", fichier, stdout=sortie)
        return sortie.getvalue()

    def test_chargement_run_documents_et_contributions(self):
        sortie = self.charger()
        run = Run.objects.get()
        self.assertEqual(run.genre, Run.Genre.DELIMITATION)
        self.assertEqual(
            run.libelle,
            "Extraits choisis des transcriptions de Marie-Anne Chabin",
        )
        self.assertEqual(run.auteur, "Marie-Anne Chabin")

        document = Document.objects.get()
        self.assertEqual(document.fichier, "CC_17600_190225_17119_MD_00811.pdf")
        self.assertEqual(document.categorie, Document.Categorie.CAHIER)
        self.assertEqual(document.code_insee, "17119")
        self.assertEqual(document.code_postal, "17600")

        premiere, septieme = document.contributions.all()
        self.assertEqual(premiere.run, run)
        self.assertEqual(premiere.rang, 1)
        self.assertEqual(premiere.texte, "Première doléance")
        self.assertEqual((premiere.page_debut, premiere.page_fin), (0, 0))

        self.assertEqual(septieme.rang, 7)
        self.assertEqual(septieme.texte, "Septième doléance")
        self.assertEqual((septieme.page_debut, septieme.page_fin), (0, 0))
        self.assertIn("2 contributions chargées dans 1 documents", sortie)

    def test_idempotence_lors_d_une_reexecution(self):
        self.charger()
        self.charger()
        self.assertEqual(Run.objects.count(), 1)
        self.assertEqual(Document.objects.count(), 1)
        self.assertEqual(Contribution.objects.count(), 2)


class ThematiqueModelTests(TestCase):
    """Vérifie les contraintes, validations et helpers de `Thematique`."""

    def setUp(self):
        self.democratie = Thematique.objects.create(
            nom="Démocratie", slug="democratie", ordre=1
        )
        self.fiscalite = Thematique.objects.create(
            nom="Fiscalité", slug="fiscalite", ordre=2
        )
        self.ric = Thematique.objects.create(
            nom="RIC",
            slug="ric",
            parent=self.democratie,
            ordre=1,
            description="Référendum d'initiative citoyenne.",
        )

    def test_proprietes_et_affichage(self):
        self.assertTrue(self.democratie.est_theme)
        self.assertFalse(self.democratie.est_sous_theme)
        self.assertEqual(self.democratie.theme_racine, self.democratie)
        self.assertEqual(str(self.democratie), "Démocratie")

        self.assertFalse(self.ric.est_theme)
        self.assertTrue(self.ric.est_sous_theme)
        self.assertEqual(self.ric.theme_racine, self.democratie)
        self.assertEqual(str(self.ric), "Démocratie — RIC")

    def test_slug_unique(self):
        with self.assertRaises(IntegrityError):
            Thematique.objects.create(nom="Autre", slug="ric", ordre=3)

    def test_ordre_doit_etre_positif(self):
        with self.assertRaises(IntegrityError):
            Thematique.objects.create(nom="Zéro", slug="zero", ordre=0)

    def test_pas_son_propre_parent(self):
        self.fiscalite.parent = self.fiscalite
        with self.assertRaises(ValidationError):
            self.fiscalite.clean()
        with self.assertRaises(IntegrityError):
            Thematique.objects.filter(pk=self.fiscalite.pk).update(
                parent=self.fiscalite
            )

    def _verifier_contraintes_differees(self):
        """Force PostgreSQL à vérifier les contraintes DEFERRED comme au COMMIT."""
        with connection.cursor() as cursor:
            cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")

    def test_ordre_unique_entre_themes_racines(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Thematique.objects.create(
                nom="Doublon racine", slug="doublon-racine", ordre=1
            )
            self._verifier_contraintes_differees()

    def test_ordre_unique_par_parent_mais_partageable_entre_parents(self):
        # Ordre 1 autorisé sous un autre thème parent.
        isf = Thematique.objects.create(
            nom="ISF", slug="isf", parent=self.fiscalite, ordre=1
        )
        self.assertEqual(isf.ordre, 1)
        self._verifier_contraintes_differees()

        # Ordre 1 interdit une seconde fois sous le même parent.
        with self.assertRaises(IntegrityError), transaction.atomic():
            Thematique.objects.create(
                nom="Autre sous-thème",
                slug="autre-sous-theme",
                parent=self.democratie,
                ordre=1,
            )
            self._verifier_contraintes_differees()

    def test_echange_ordre_dans_une_transaction_grace_a_deferred(self):
        with transaction.atomic():
            self.democratie.ordre = 2
            self.democratie.save()
            self.fiscalite.ordre = 1
            self.fiscalite.save()
            self._verifier_contraintes_differees()

        self.democratie.refresh_from_db()
        self.fiscalite.refresh_from_db()
        self.assertEqual((self.democratie.ordre, self.fiscalite.ordre), (2, 1))

    def test_clean_interdit_troisieme_niveau(self):
        niveau_3 = Thematique(
            nom="Sous-sous-thème", slug="sous-sous-theme", parent=self.ric, ordre=1
        )
        with self.assertRaises(ValidationError) as ctx:
            niveau_3.clean()
        self.assertIn("parent", ctx.exception.message_dict)

    def test_clean_interdit_parent_sur_theme_ayant_des_enfants(self):
        self.democratie.parent = self.fiscalite
        with self.assertRaises(ValidationError) as ctx:
            self.democratie.clean()
        self.assertIn("parent", ctx.exception.message_dict)

    def test_queryset_helpers(self):
        Thematique.objects.create(
            nom="Votes blancs",
            slug="votes-blancs",
            parent=self.democratie,
            ordre=2,
        )
        Thematique.objects.create(
            nom="ISF", slug="isf", parent=self.fiscalite, ordre=1
        )

        self.assertEqual(
            list(Thematique.objects.themes().values_list("slug", flat=True)),
            ["democratie", "fiscalite"],
        )
        self.assertEqual(
            list(Thematique.objects.sous_thematiques().values_list("slug", flat=True)),
            ["ric", "votes-blancs", "isf"],
        )

        with self.assertNumQueries(2):
            themes = list(Thematique.objects.avec_sous_thematiques())
            enfants_democratie = [st.slug for st in themes[0].sous_thematiques.all()]
        self.assertEqual(enfants_democratie, ["ric", "votes-blancs"])


class IdeeTests(TestCase):
    """Vérifie le modèle `Idee`, ses contraintes SQL/métier et `IdeeQuerySet`."""

    def setUp(self):
        self.document = Document.objects.create(
            fichier="CC_17800_190225_17056_MD_00679.pdf", categorie="CC"
        )
        self.run = Run.objects.create(
            genre=Run.Genre.DELIMITATION,
            libelle="Extraits Chabin",
            auteur="Marie-Anne Chabin",
            actif=True,
        )
        self.contribution = Contribution.objects.create(
            run=self.run,
            document=self.document,
            rang=1,
            page_debut=1,
            page_fin=1,
            texte="Pour un RIC. Rétablissement de l'ISF.",
        )
        self.democratie = Thematique.objects.create(
            nom="Démocratie", slug="democratie", ordre=1
        )
        self.fiscalite = Thematique.objects.create(
            nom="Fiscalité", slug="fiscalite", ordre=2
        )
        self.ric = Thematique.objects.create(
            nom="RIC", slug="ric", parent=self.democratie, ordre=1
        )
        self.isf = Thematique.objects.create(
            nom="ISF", slug="isf", parent=self.fiscalite, ordre=1
        )

    def test_creation_valide_valeurs_par_defaut_et_proprietes(self):
        """Une idée peut être créée sans type initial, avec pret_a_lemploi=False."""
        idee = Idee(
            contribution=self.contribution,
            texte="  Pour un référendum d'initiative citoyenne.  ",
            sous_theme=self.ric,
        )
        idee.full_clean()
        idee.save()

        self.assertEqual(idee.type_idee, "")
        self.assertFalse(idee.pret_a_lemploi)
        self.assertFalse(idee.est_solution)
        self.assertFalse(idee.est_temoignage)
        self.assertEqual(
            idee.longueur, len("Pour un référendum d'initiative citoyenne.")
        )
        self.assertEqual(idee.theme, self.democratie)
        self.assertIsNotNone(idee.cree_le)
        self.assertIsNotNone(idee.modifie_le)
        self.assertIn("Pour un référendum", str(idee))

        # Qualification en solution puis témoignage.
        idee.type_idee = Idee.TypeIdee.SOLUTION
        idee.pret_a_lemploi = True
        idee.full_clean()
        idee.save()
        self.assertTrue(idee.est_solution)
        self.assertFalse(idee.est_temoignage)

        temoignage = Idee.objects.create(
            contribution=self.contribution,
            type_idee=Idee.TypeIdee.TEMOIGNAGE,
            texte="Ma pension de retraite ne me permet plus de boucler le mois.",
            sous_theme=self.isf,
            pret_a_lemploi=True,
        )
        self.assertTrue(temoignage.est_temoignage)
        self.assertFalse(temoignage.est_solution)

    def test_help_texts_renseignes(self):
        """Tous les champs métier de `Idee` disposent d'un `help_text`."""
        champs_metier = [
            "contribution",
            "clef",
            "type_idee",
            "texte",
            "sous_theme",
            "pret_a_lemploi",
            "cree_le",
            "modifie_le",
        ]
        for nom in champs_metier:
            with self.subTest(champ=nom):
                champ = Idee._meta.get_field(nom)
                self.assertTrue(champ.help_text.strip())

    def test_contribution_obligatoire_et_protegee(self):
        """Une idée exige une contribution et empêche sa suppression."""
        idee_orpheline = Idee(
            texte="Une idée sans contribution.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ValidationError) as ctx:
            idee_orpheline.full_clean()
        self.assertIn("contribution", ctx.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                texte="Une idée sans contribution.",
                sous_theme=self.ric,
            )

        Idee.objects.create(
            contribution=self.contribution,
            texte="Pour un RIC.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ProtectedError):
            self.contribution.delete()

    def test_type_idee_valide_uniquement(self):
        """Les valeurs hors `TypeIdee` sont rejetées en validation et en base."""
        idee = Idee(
            contribution=self.contribution,
            type_idee="invalide",
            texte="Texte quelconque.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ValidationError) as ctx:
            idee.full_clean()
        self.assertIn("type_idee", ctx.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                type_idee="invalide",
                texte="Texte quelconque.",
                sous_theme=self.ric,
            )

    def test_pret_a_lemploi_exige_type_idee_et_est_obligatoire(self):
        """On ne peut activer `pret_a_lemploi` que si `type_idee` est renseigné."""
        idee = Idee(
            contribution=self.contribution,
            type_idee="",
            texte="Texte sans type.",
            sous_theme=self.ric,
            pret_a_lemploi=True,
        )
        with self.assertRaises(ValidationError) as ctx:
            idee.full_clean()
        self.assertIn("pret_a_lemploi", ctx.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                type_idee="",
                texte="Texte sans type.",
                sous_theme=self.ric,
                pret_a_lemploi=True,
            )

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                type_idee=Idee.TypeIdee.SOLUTION,
                texte="Texte avec booléen nul.",
                sous_theme=self.ric,
                pret_a_lemploi=None,
            )

    def test_texte_obligatoire_et_non_vide(self):
        """Un texte vide ou composé uniquement d'espaces est rejeté."""
        for texte in ("", "   \n\t  "):
            with self.subTest(texte=repr(texte)):
                idee = Idee(
                    contribution=self.contribution,
                    texte=texte,
                    sous_theme=self.ric,
                )
                with self.assertRaises(ValidationError) as ctx:
                    idee.full_clean()
                self.assertIn("texte", ctx.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                texte="",
                sous_theme=self.ric,
            )

    def test_sous_theme_obligatoire_niveau_2_et_protege(self):
        """`sous_theme` est obligatoire, de niveau 2 strict et protégé."""
        idee_sans_theme = Idee(
            contribution=self.contribution,
            texte="Idée sans sous-thème.",
        )
        with self.assertRaises(ValidationError) as ctx:
            idee_sans_theme.full_clean()
        self.assertIn("sous_theme", ctx.exception.message_dict)

        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                texte="Idée sans sous-thème.",
            )

        # Un thème principal (niveau 1) doit être refusé.
        idee_theme_racine = Idee(
            contribution=self.contribution,
            texte="Idée sur un thème principal.",
            sous_theme=self.democratie,
        )
        with self.assertRaises(ValidationError) as ctx:
            idee_theme_racine.full_clean()
        self.assertIn("sous_theme", ctx.exception.message_dict)

        # Un sous-thème référencé ne peut être supprimé ni promu en thème racine.
        Idee.objects.create(
            contribution=self.contribution,
            texte="Pour un RIC.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ProtectedError):
            self.ric.delete()

        self.ric.parent = None
        with self.assertRaises(ValidationError) as ctx:
            self.ric.clean()
        self.assertIn("parent", ctx.exception.message_dict)

    def test_queryset_helpers(self):
        """Vérifie les méthodes métier et le préchargement de `IdeeQuerySet`."""
        sol_prete = Idee.objects.create(
            contribution=self.contribution,
            type_idee=Idee.TypeIdee.SOLUTION,
            texte="Instaurer le RIC.",
            sous_theme=self.ric,
            pret_a_lemploi=True,
        )
        sol_brouillon = Idee.objects.create(
            contribution=self.contribution,
            type_idee=Idee.TypeIdee.SOLUTION,
            texte="Rétablir l'ISF.",
            sous_theme=self.isf,
            pret_a_lemploi=False,
        )
        temoignage = Idee.objects.create(
            contribution=self.contribution,
            type_idee=Idee.TypeIdee.TEMOIGNAGE,
            texte="Je peine à payer mes factures.",
            sous_theme=self.isf,
            pret_a_lemploi=True,
        )
        sans_type = Idee.objects.create(
            contribution=self.contribution,
            texte="Extrait pas encore qualifié.",
            sous_theme=self.ric,
        )

        self.assertEqual(
            list(Idee.objects.solutions()), [sol_prete, sol_brouillon]
        )
        self.assertEqual(list(Idee.objects.temoignages()), [temoignage])
        self.assertEqual(list(Idee.objects.sans_type()), [sans_type])
        self.assertEqual(
            list(Idee.objects.pretes_a_lemploi()), [sol_prete, temoignage]
        )
        self.assertEqual(
            list(Idee.objects.solutions().pretes_a_lemploi()), [sol_prete]
        )
        self.assertEqual(
            list(Idee.objects.du_theme(self.democratie)), [sol_prete, sans_type]
        )
        self.assertEqual(
            list(Idee.objects.du_theme(self.fiscalite)),
            [sol_brouillon, temoignage],
        )

        with self.assertNumQueries(1):
            lignes = [
                (i.contribution.document.fichier, i.sous_theme.parent.slug)
                for i in Idee.objects.avec_relations()
            ]
        self.assertEqual(len(lignes), 4)

    def test_clef_optionnelle_positive_et_unique_par_contribution(self):
        """`clef` est optionnelle, >= 1, et unique au sein d'une contribution."""
        # Plusieurs idées manuelles sans clef (None) coexistent sur la même contribution.
        Idee.objects.create(
            contribution=self.contribution,
            texte="Première idée manuelle.",
            sous_theme=self.ric,
        )
        Idee.objects.create(
            contribution=self.contribution,
            texte="Deuxième idée manuelle.",
            sous_theme=self.isf,
        )

        # Une même clef (1) peut exister sur deux contributions différentes.
        autre_contribution = Contribution.objects.create(
            run=self.run,
            document=self.document,
            rang=2,
            page_debut=1,
            page_fin=1,
            texte="Autre contribution.",
        )
        Idee.objects.create(
            contribution=self.contribution,
            clef=1,
            texte="Idée 1 de la contribution 1.",
            sous_theme=self.ric,
        )
        Idee.objects.create(
            contribution=autre_contribution,
            clef=1,
            texte="Idée 1 de la contribution 2.",
            sous_theme=self.isf,
        )

        # Doublon (contribution, clef) interdit en validation et en base.
        doublon = Idee(
            contribution=self.contribution,
            clef=1,
            texte="Doublon de clef 1.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ValidationError):
            doublon.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                clef=1,
                texte="Doublon de clef 1.",
                sous_theme=self.ric,
            )

        # Valeur 0 interdite en validation et en base.
        clef_zero = Idee(
            contribution=self.contribution,
            clef=0,
            texte="Clef nulle.",
            sous_theme=self.ric,
        )
        with self.assertRaises(ValidationError) as ctx:
            clef_zero.full_clean()
        self.assertIn("clef", ctx.exception.message_dict)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Idee.objects.create(
                contribution=self.contribution,
                clef=0,
                texte="Clef nulle.",
                sous_theme=self.ric,
            )


class ChargerIdeesTests(TestCase):
    """Vérifie le jeu maquette d'idées, son chargeur et les garde-fous de `charger_idees`."""

    def _ecrire_json(self, dossier: str, contenu: dict | str, nom: str = "idees.json") -> Path:
        fichier = Path(dossier) / nom
        texte = contenu if isinstance(contenu, str) else json.dumps(contenu)
        fichier.write_text(texte, encoding="utf-8")
        return fichier

    def test_chargement_mock_complet_fidelite_et_idempotence(self):
        with override_settings(ENV="LOCAL"):
            call_command("charger_chabin_extraits", stdout=StringIO())
            call_command("charger_thematiques", stdout=StringIO())

        for env in ("LOCAL", "STAGING"):
            with self.subTest(env=env), override_settings(ENV=env):
                Idee.objects.all().delete()
                sortie = StringIO()
                call_command("charger_idees", stdout=sortie)

                total = Idee.objects.count()
                self.assertGreaterEqual(total, 90)
                self.assertLessEqual(total, 100)
                self.assertIn(f"{total} créées, 0 mises à jour", sortie.getvalue())

                # Couverture des 6 thèmes et diversité des statuts/types.
                themes_couverts = set(
                    Idee.objects.values_list("sous_theme__parent__slug", flat=True)
                )
                self.assertEqual(len(themes_couverts), 6)
                self.assertTrue(Idee.objects.solutions().exists())
                self.assertTrue(Idee.objects.temoignages().exists())
                self.assertTrue(Idee.objects.sans_type().exists())
                self.assertTrue(Idee.objects.pretes_a_lemploi().exists())
                self.assertTrue(Idee.objects.filter(pret_a_lemploi=False).exists())

                # Chaque idée est un extrait réel de sa contribution parente.
                for idee in Idee.objects.select_related("contribution"):
                    self.assertIn(
                        chargement.normaliser_texte_extrait(idee.texte),
                        chargement.normaliser_texte_extrait(idee.contribution.texte),
                        f"Extrait absent de la contribution {idee.contribution} : {idee.texte!r}",
                    )

                # Relance strictement idempotente.
                sortie_2 = StringIO()
                call_command("charger_idees", stdout=sortie_2)
                self.assertEqual(Idee.objects.count(), total)
                self.assertIn(
                    f"0 créées, 0 mises à jour, {total} existantes préservées",
                    sortie_2.getvalue(),
                )

    @override_settings(ENV="STAGING")
    def test_preservation_et_ecrasement_existantes(self):
        call_command("charger_chabin_extraits", stdout=StringIO())
        call_command("charger_thematiques", stdout=StringIO())
        call_command("charger_idees", stdout=StringIO())
        total_initial = Idee.objects.count()

        # Un éditeur modifie une idée importée (y compris son texte) et crée une idée manuelle.
        idee_importee = Idee.objects.filter(clef__isnull=False).first()
        texte_original = idee_importee.texte
        idee_importee.texte = "Texte retouché par un éditeur dans Wagtail."
        idee_importee.pret_a_lemploi = False
        idee_importee.save()

        idee_manuelle = Idee.objects.create(
            contribution=idee_importee.contribution,
            texte="Idée créée manuellement dans l'UI.",
            sous_theme=idee_importee.sous_theme,
        )

        # Rechargement par défaut : préserve la retouche éditoriale sans doublon ni perte.
        sortie = StringIO()
        call_command("charger_idees", stdout=sortie)
        self.assertEqual(Idee.objects.count(), total_initial + 1)
        idee_importee.refresh_from_db()
        self.assertEqual(
            idee_importee.texte, "Texte retouché par un éditeur dans Wagtail."
        )
        self.assertFalse(idee_importee.pret_a_lemploi)
        self.assertTrue(Idee.objects.filter(pk=idee_manuelle.pk).exists())

        # Rechargement avec --ecraser-existantes : réinitialise l'idée importée, garde la manuelle.
        sortie_ecraser = StringIO()
        call_command("charger_idees", "--ecraser-existantes", stdout=sortie_ecraser)
        self.assertEqual(Idee.objects.count(), total_initial + 1)
        idee_importee.refresh_from_db()
        self.assertEqual(idee_importee.texte, texte_original)
        self.assertTrue(Idee.objects.filter(pk=idee_manuelle.pk).exists())
        self.assertIn(f"0 créées, {total_initial} mises à jour", sortie_ecraser.getvalue())

    @override_settings(ENV="PROD")
    def test_garde_fou_prod_exige_fichier_explicite(self):
        with self.assertRaises(CommandError):
            call_command("charger_idees", stdout=StringIO())

        # Avec --fichier explicite, le chargement est autorisé en PROD.
        document = Document.objects.create(
            fichier="CC_01000_190304_01053_MD_15462.pdf", categorie="CC"
        )
        run = Run.objects.create(
            genre=Run.Genre.DELIMITATION, libelle="Run prod", auteur="équipe"
        )
        Contribution.objects.create(
            run=run, document=document, rang=1, page_debut=1, page_fin=1, texte="Un texte."
        )
        theme = Thematique.objects.create(nom="Démocratie", slug="democratie", ordre=1)
        Thematique.objects.create(nom="RIC", slug="ric", parent=theme, ordre=1)

        payload = {
            "run_libelle": "Run prod",
            "idees": [
                {
                    "document": document.fichier,
                    "rang": 1,
                    "clef": 1,
                    "texte": "Un texte.",
                    "sous_theme": "ric",
                    "type_idee": "solution",
                    "pret_a_lemploi": True,
                }
            ],
        }
        with tempfile.TemporaryDirectory() as dossier:
            fichier = self._ecrire_json(dossier, payload)
            call_command("charger_idees", "--fichier", fichier, stdout=StringIO())
        self.assertEqual(Idee.objects.count(), 1)

    def test_erreurs_validation_json_et_atomicite(self):
        document = Document.objects.create(
            fichier="CC_01000_190304_01053_MD_15462.pdf", categorie="CC"
        )
        run = Run.objects.create(
            genre=Run.Genre.DELIMITATION, libelle="Run test", auteur="test"
        )
        Contribution.objects.create(
            run=run, document=document, rang=1, page_debut=1, page_fin=1, texte="Texte."
        )
        theme = Thematique.objects.create(nom="Démocratie", slug="democratie", ordre=1)
        Thematique.objects.create(nom="RIC", slug="ric", parent=theme, ordre=1)

        entree_valide = {
            "document": document.fichier,
            "rang": 1,
            "clef": 1,
            "texte": "Texte.",
            "sous_theme": "ric",
            "type_idee": "solution",
            "pret_a_lemploi": True,
        }

        cas_invalides = [
            "{json invalide",
            json.dumps(["pas", "un", "objet"]),
            {"run_libelle": "", "idees": [entree_valide]},
            {"run_libelle": "Run test", "idees": []},
            {"run_libelle": "Run inconnu", "idees": [entree_valide]},
            {"run_libelle": "Run test", "idees": [{**entree_valide, "clef": 0}]},
            {"run_libelle": "Run test", "idees": [{**entree_valide, "clef": True}]},
            {"run_libelle": "Run test", "idees": [{**entree_valide, "rang": 0}]},
            {"run_libelle": "Run test", "idees": [{**entree_valide, "texte": "   "}]},
            {"run_libelle": "Run test", "idees": [{**entree_valide, "type_idee": "autre"}]},
            {
                "run_libelle": "Run test",
                "idees": [{**entree_valide, "type_idee": "", "pret_a_lemploi": True}],
            },
            # Doublon (document, rang, clef)
            {"run_libelle": "Run test", "idees": [entree_valide, entree_valide]},
            # Contribution introuvable (atomicité : même après une entrée valide)
            {
                "run_libelle": "Run test",
                "idees": [entree_valide, {**entree_valide, "clef": 2, "rang": 99}],
            },
            # Sous-thème inconnu
            {"run_libelle": "Run test", "idees": [{**entree_valide, "sous_theme": "inconnu"}]},
            # Thème principal (niveau 1) fourni au lieu d'un sous-thème
            {
                "run_libelle": "Run test",
                "idees": [{**entree_valide, "sous_theme": "democratie"}],
            },
        ]

        with tempfile.TemporaryDirectory() as dossier:
            with self.assertRaises(chargement.ErreurChargement):
                chargement.charger_idees(Path(dossier) / "absent.json")

            for idx, contenu in enumerate(cas_invalides):
                with self.subTest(cas=idx):
                    fichier = self._ecrire_json(dossier, contenu, f"invalide_{idx}.json")
                    with self.assertRaises(chargement.ErreurChargement):
                        chargement.charger_idees(fichier)
                    self.assertEqual(Idee.objects.count(), 0)


class ChargerThematiquesTests(TestCase):
    """Vérifie le chargement CSV, l'idempotence et les options de `charger_thematiques`."""

    def _ecrire_csv(self, dossier: str, contenu: str, nom: str = "thematiques.csv") -> Path:
        fichier = Path(dossier) / nom
        fichier.write_text(contenu, encoding="utf-8")
        return fichier

    def test_chargement_v1_complet_et_idempotence(self):
        for env in ("LOCAL", "STAGING", "PROD"):
            with self.subTest(env=env), override_settings(ENV=env):
                Thematique.objects.sous_thematiques().delete()
                Thematique.objects.themes().delete()
                sortie = StringIO()
                call_command("charger_thematiques", stdout=sortie)

                self.assertEqual(Thematique.objects.themes().count(), 6)
                self.assertEqual(Thematique.objects.sous_thematiques().count(), 64)
                self.assertEqual(Thematique.objects.count(), 70)
                self.assertIn("70 créées, 0 mises à jour", sortie.getvalue())

                # Vérification de liens parent/enfant concrets de la v1.
                ric = Thematique.objects.get(slug="ric")
                self.assertEqual(ric.parent.slug, "democratie")
                self.assertEqual(
                    Thematique.objects.get(slug="relation-usager-administrations").parent.slug,
                    "administration-services-publics",
                )
                self.assertEqual(
                    Thematique.objects.get(slug="repartition-richesses").parent.slug,
                    "economie-pouvoir-dachat",
                )

                # Relance idempotente.
                sortie_2 = StringIO()
                call_command("charger_thematiques", stdout=sortie_2)
                self.assertEqual(Thematique.objects.count(), 70)
                self.assertIn("0 créées, 70 mises à jour", sortie_2.getvalue())

    @override_settings(ENV="STAGING")
    def test_preservation_et_ecrasement_descriptions(self):
        call_command("charger_thematiques", stdout=StringIO())

        # Un éditeur modifie une description dans Wagtail et en vide une autre.
        ric = Thematique.objects.get(slug="ric")
        ric.description = "Description enrichie dans Wagtail."
        ric.save()
        isf = Thematique.objects.get(slug="isf")
        isf.description = ""
        isf.save()

        # Rechargement par défaut : préserve la description non vide, remplit celle qui est vide.
        sortie = StringIO()
        call_command("charger_thematiques", stdout=sortie)
        ric.refresh_from_db()
        isf.refresh_from_db()
        self.assertEqual(ric.description, "Description enrichie dans Wagtail.")
        self.assertTrue(isf.description)
        self.assertIn("1 descriptions existantes préservées", sortie.getvalue())

        # Rechargement avec --ecraser-descriptions : remplace par le CSV.
        call_command("charger_thematiques", "--ecraser-descriptions", stdout=StringIO())
        ric.refresh_from_db()
        self.assertNotEqual(ric.description, "Description enrichie dans Wagtail.")

    def test_echange_ordre_et_conservation_absentes_du_csv(self):
        csv_v1 = (
            "theme,sous_theme,slug,ordre,description\n"
            "Alpha,,alpha,1,\n"
            "Beta,,beta,2,\n"
            "Gamma,,gamma,3,\n"
        )
        csv_v2 = (
            "theme,sous_theme,slug,ordre,description\n"
            "Beta,,beta,1,\n"
            "Alpha,,alpha,2,\n"
        )
        with tempfile.TemporaryDirectory() as dossier:
            f1 = self._ecrire_csv(dossier, csv_v1, "v1.csv")
            f2 = self._ecrire_csv(dossier, csv_v2, "v2.csv")
            chargement.charger_thematiques(f1)
            resultat = chargement.charger_thematiques(f2)

        self.assertEqual(resultat.absentes_du_fichier, 1)
        self.assertTrue(Thematique.objects.filter(slug="gamma").exists())
        self.assertEqual(Thematique.objects.get(slug="beta").ordre, 1)
        self.assertEqual(Thematique.objects.get(slug="alpha").ordre, 2)

    def test_option_fichier_explicite(self):
        csv_personnalise = (
            "theme,sous_theme,slug,ordre,description\n"
            "Démocratie,,democratie,1,\n"
        )
        with tempfile.TemporaryDirectory() as dossier:
            fichier = self._ecrire_csv(dossier, csv_personnalise)
            call_command("charger_thematiques", "--fichier", fichier, stdout=StringIO())
        self.assertEqual(Thematique.objects.count(), 1)

    def test_erreurs_validation_csv(self):
        cas_invalides = [
            "mauvaise_colonne,slug\nx,y\n",
            "theme,sous_theme,slug,ordre,description\nDémocratie,,BAD SLUG,1,\n",
            "theme,sous_theme,slug,ordre,description\nA,,dup,1,\nB,,dup,2,\n",
            "theme,sous_theme,slug,ordre,description\nInconnu,Sous,sous,1,\n",
            "theme,sous_theme,slug,ordre,description\nA,,a,0,\n",
            "theme,sous_theme,slug,ordre,description\nA,,a,1,\nB,,b,1,\n",
        ]
        with tempfile.TemporaryDirectory() as dossier:
            for idx, contenu in enumerate(cas_invalides):
                fichier = self._ecrire_csv(dossier, contenu, f"invalide_{idx}.csv")
                with self.assertRaises(chargement.ErreurChargement):
                    chargement.charger_thematiques(fichier)


class ApercuThematiquesTests(TestCase):
    """Vérifie l'aperçu provisoire `/thematiques/` (LOCAL/STAGING uniquement)."""

    @override_settings(ENV="LOCAL")
    def test_apercu_affiche_themes_et_sous_themes(self):

        for slug,title in (
            ("main", "Menu Principal"),
            ("submenu_top", "Menu Secondaire 1"),
            ("submenu_bottom", "Menu Secondaire 2"),
        ):
            Menu.objects.create(slug=slug, title=title)

        theme = Thematique.objects.create(
            nom="Démocratie", slug="democratie", ordre=1, description="Présentation."
        )
        Thematique.objects.create(
            nom="RIC",
            slug="ric",
            parent=theme,
            ordre=1,
            description="Référendum d'initiative citoyenne.",
        )

        reponse = self.client.get("/thematiques/")
        self.assertEqual(reponse.status_code, 200)
        self.assertContains(reponse, "Démocratie")
        self.assertContains(reponse, "RIC")
        self.assertContains(reponse, "democratie")
        self.assertContains(reponse, "Référendum d&#x27;initiative citoyenne.")

        with override_settings(ENV="STAGING"):
            self.assertEqual(self.client.get("/thematiques/").status_code, 200)

    @override_settings(ENV="PROD")
    def test_apercu_indisponible_en_prod(self):
        reponse = self.client.get("/thematiques/")
        self.assertEqual(reponse.status_code, 404)
class InitialiserAdminTests(TestCase):
    def test_cree_superutilisateur_si_absent(self):
        with patch.dict(
            os.environ,
            {
                "DJANGO_SUPERUSER_USERNAME": "admin",
                "DJANGO_SUPERUSER_EMAIL": "admin@example.org",
                "DJANGO_SUPERUSER_PASSWORD": "secret-123",
            },
            clear=True,
        ):
            call_command("initialiser_admin")
        utilisateur = User.objects.get(username="admin")
        self.assertTrue(utilisateur.is_superuser)
        self.assertTrue(utilisateur.is_staff)
        self.assertEqual(utilisateur.email, "admin@example.org")
        self.assertTrue(utilisateur.check_password("secret-123"))

    def test_idempotent_et_ne_reecrit_pas_le_mot_de_passe(self):
        User.objects.create_superuser("admin", password="ancien")
        with patch.dict(
            os.environ,
            {
                "DJANGO_SUPERUSER_USERNAME": "admin",
                "DJANGO_SUPERUSER_PASSWORD": "nouveau",
            },
            clear=True,
        ):
            call_command("initialiser_admin")
        self.assertEqual(User.objects.count(), 1)
        self.assertTrue(User.objects.get(username="admin").check_password("ancien"))

    def test_force_reinitialise_le_mot_de_passe(self):
        User.objects.create_superuser("admin", password="ancien")
        with patch.dict(
            os.environ,
            {
                "DJANGO_SUPERUSER_USERNAME": "admin",
                "DJANGO_SUPERUSER_PASSWORD": "nouveau",
                "DJANGO_FORCE_SUPERUSER_PASSWORD": "1",
            },
            clear=True,
        ):
            call_command("initialiser_admin")
        self.assertTrue(User.objects.get(username="admin").check_password("nouveau"))

    def test_mot_de_passe_requis_a_la_creation(self):
        with patch.dict(
            os.environ, {"DJANGO_SUPERUSER_USERNAME": "admin"}, clear=True
        ), self.assertRaises(CommandError):
            call_command("initialiser_admin")
        self.assertEqual(User.objects.count(), 0)

    def test_utilisateurs_standards_depuis_json(self):
        with patch.dict(
            os.environ,
            {
                "DJANGO_SUPERUSER_USERNAME": "admin",
                "DJANGO_SUPERUSER_PASSWORD": "secret-123",
                "DJANGO_USERS": json.dumps(
                    [
                        {
                            "username": "resp",
                            "email": "resp@example.org",
                            "staff": True,
                            "password": "secret-resp",
                        }
                    ]
                ),
            },
            clear=True,
        ):
            call_command("initialiser_admin")
        resp = User.objects.get(username="resp")
        self.assertTrue(resp.is_staff)
        self.assertFalse(resp.is_superuser)
        self.assertTrue(resp.check_password("secret-resp"))

    def test_sans_variable_ne_fait_rien(self):
        with patch.dict(os.environ, {}, clear=True):
            call_command("initialiser_admin")
        self.assertEqual(User.objects.count(), 0)
