"""Tests de la gestion des idées (#233) et de l'atelier de découpage (#291) dans Wagtail."""

from django.contrib.auth.models import Group, Permission, User
from django.test import TestCase
from django.urls import reverse

from cahiers.models import Contribution, Document, Idee, Run, Thematique


class BaseIdeesWagtailTestCase(TestCase):
    """Jeu de données minimal commun aux tests Wagtail des idées."""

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
        self.contribution_1 = Contribution.objects.create(
            run=self.run,
            document=self.document,
            rang=1,
            page_debut=1,
            page_fin=1,
            texte=(
                "Pour un référendum d'initiative citoyenne.\n"
                "Rétablissement de l'ISF.\n"
                "Prendre en compte le vote blanc."
            ),
        )
        self.contribution_2 = Contribution.objects.create(
            run=self.run,
            document=self.document,
            rang=2,
            page_debut=2,
            page_fin=2,
            texte="Augmenter les petites retraites et supprimer la CSG.",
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
        self.idee_1 = Idee.objects.create(
            contribution=self.contribution_1,
            clef=1,
            type_idee=Idee.TypeIdee.SOLUTION,
            texte="Pour un référendum d'initiative citoyenne.",
            sous_theme=self.ric,
            pret_a_lemploi=True,
        )

    def connecter_groupe(self, nom_groupe: str) -> User:
        """Crée et connecte un utilisateur membre du groupe Wagtail demandé."""
        utilisateur, _ = User.objects.get_or_create(username=f"user-{nom_groupe}")
        utilisateur.groups.set([Group.objects.get(name=nom_groupe)])
        self.client.force_login(utilisateur)
        return utilisateur


class DroitsIdeesTests(BaseIdeesWagtailTestCase):
    """Vérifie que seul un éditeur/modérateur (ou admin) accède à `/admin/` et aux idées."""

    def test_groupes_editoriaux_ont_les_quatre_permissions_idee(self):
        for nom in ("Editors", "Moderators"):
            with self.subTest(groupe=nom):
                codenames = set(
                    Group.objects.get(name=nom)
                    .permissions.filter(content_type__model="idee")
                    .values_list("codename", flat=True)
                )
                self.assertEqual(
                    codenames,
                    {"view_idee", "add_idee", "change_idee", "delete_idee"},
                )

    def test_visiteur_anonyme_ne_peut_acceder_a_aucune_vue(self):
        urls = [
            reverse("wagtailadmin_home"),
            reverse("wagtailsnippets_cahiers_idee:list"),
            reverse("cms_contributions_liste"),
            reverse("cms_contribution_decouper", args=[self.contribution_1.pk]),
        ]
        for url in urls:
            with self.subTest(url=url):
                reponse = self.client.get(url)
                self.assertRedirects(
                    reponse,
                    f"{reverse('wagtailadmin_login')}?next={url}",
                    fetch_redirect_response=False,
                )

    def test_utilisateur_lambda_sans_groupe_ne_voit_pas_admin(self):
        visiteur = User.objects.create_user(username="visiteur")
        self.client.force_login(visiteur)
        for url in (
            reverse("wagtailadmin_home"),
            reverse("wagtailsnippets_cahiers_idee:list"),
            reverse("cms_contributions_liste"),
            reverse("cms_contribution_decouper", args=[self.contribution_1.pk]),
        ):
            with self.subTest(url=url):
                reponse = self.client.get(url)
                self.assertEqual(reponse.status_code, 302)
                self.assertTrue(reponse.url.startswith(reverse("wagtailadmin_login")))

    def test_utilisateur_admin_sans_permission_idee_est_refuse(self):
        """Même avec `access_admin`, l'absence de droits `Idee` bloque les vues."""
        restreint = User.objects.create_user(username="sans-droits-idees")
        perm_admin = Permission.objects.get(
            content_type__app_label="wagtailadmin", codename="access_admin"
        )
        restreint.user_permissions.add(perm_admin)
        self.client.force_login(restreint)

        # Le menu latéral ne présente pas le lien « Découper ».
        accueil = self.client.get(reverse("wagtailadmin_home"))
        self.assertEqual(accueil.status_code, 200)
        self.assertNotContains(accueil, reverse("cms_contributions_liste"))

        # Accès direct aux vues de découpage refusé (redirection vers l'accueil admin).
        for url in (
            reverse("cms_contributions_liste"),
            reverse("cms_contribution_decouper", args=[self.contribution_1.pk]),
        ):
            with self.subTest(url=url):
                self.assertRedirects(
                    self.client.get(url), reverse("wagtailadmin_home")
                )


class SnippetIdeesTests(BaseIdeesWagtailTestCase):
    """Vérifie le Snippet Wagtail `IdeeViewSet` (#233)."""

    def test_editeur_et_moderateur_consultent_et_filtrent_les_idees(self):
        url_liste = reverse("wagtailsnippets_cahiers_idee:list")
        for groupe in ("Editors", "Moderators"):
            with self.subTest(groupe=groupe):
                self.connecter_groupe(groupe)
                reponse = self.client.get(url_liste)
                self.assertEqual(reponse.status_code, 200)
                self.assertContains(
                    reponse, "Pour un référendum d&#x27;initiative citoyenne."
                )
                # Lien direct vers l'atelier de découpage de la contribution parente.
                self.assertContains(
                    reponse,
                    f"{reverse('cms_contribution_decouper', args=[self.contribution_1.pk])}?idee={self.idee_1.pk}",
                )
                # Filtrage et recherche fonctionnels.
                self.assertEqual(
                    self.client.get(
                        url_liste, {"type_idee": "solution", "pret_a_lemploi": "true"}
                    ).status_code,
                    200,
                )

    def test_editeur_modifie_une_idee_et_validation_coherence_type_pret(self):
        self.connecter_groupe("Editors")
        url_edit = reverse(
            "wagtailsnippets_cahiers_idee:edit", args=[self.idee_1.pk]
        )

        # Tentative invalide : `pret_a_lemploi=True` sans `type_idee`.
        reponse_ko = self.client.post(
            url_edit,
            {
                "contribution": self.contribution_1.pk,
                "texte": "Texte modifié",
                "sous_theme": self.isf.pk,
                "type_idee": "",
                "pret_a_lemploi": "on",
            },
        )
        self.assertEqual(reponse_ko.status_code, 200)
        self.idee_1.refresh_from_db()
        self.assertEqual(self.idee_1.sous_theme, self.ric)

        # Modification valide.
        reponse_ok = self.client.post(
            url_edit,
            {
                "contribution": self.contribution_1.pk,
                "texte": "Rétablissement de l'ISF.",
                "sous_theme": self.isf.pk,
                "type_idee": Idee.TypeIdee.TEMOIGNAGE,
                "pret_a_lemploi": "on",
            },
        )
        self.assertRedirects(
            reponse_ok, reverse("wagtailsnippets_cahiers_idee:list")
        )
        self.idee_1.refresh_from_db()
        self.assertEqual(self.idee_1.sous_theme, self.isf)
        self.assertEqual(self.idee_1.type_idee, Idee.TypeIdee.TEMOIGNAGE)
        self.assertTrue(self.idee_1.pret_a_lemploi)

    def test_filtres_theme_sous_theme_et_non_qualifiee(self):
        """Vérifie les filtres `IdeeFilterSet` (Thème, Sous-thème dépendant, Non qualifiée)."""
        idee_isf = Idee.objects.create(
            contribution=self.contribution_2,
            type_idee="",
            texte="Extrait non encore qualifié sur l'ISF.",
            sous_theme=self.isf,
            pret_a_lemploi=False,
        )
        self.connecter_groupe("Editors")
        url_liste = reverse("wagtailsnippets_cahiers_idee:list")

        # Sans filtre : « Thème » = thèmes principaux, « Sous-thème » = sous-thèmes
        # annotés avec `data-theme-id` et accompagnés du script `filtre_idees.js`.
        rep = self.client.get(url_liste)
        champs = rep.context["filters"].form.fields
        self.assertEqual(champs["theme"].label, "Thème")
        self.assertEqual(
            list(champs["theme"].queryset), [self.democratie, self.fiscalite]
        )
        self.assertEqual(champs["sous_theme"].label, "Sous-thème")
        self.assertEqual(list(champs["sous_theme"].queryset), [self.ric, self.isf])
        self.assertContains(rep, f'data-theme-id="{self.democratie.pk}"')
        self.assertContains(rep, f'data-theme-id="{self.fiscalite.pk}"')
        self.assertContains(rep, "cms/js/filtre_idees.js")

        # Avec ?theme=democratie : seuls les résultats de Démocratie sont retournés.
        rep_demo = self.client.get(url_liste, {"theme": self.democratie.pk})
        self.assertEqual(list(rep_demo.context["object_list"]), [self.idee_1])

        # Avec ?type_idee=non_qualifiee : uniquement les idées sans type.
        rep_non_qual = self.client.get(url_liste, {"type_idee": "non_qualifiee"})
        self.assertEqual(list(rep_non_qual.context["object_list"]), [idee_isf])


class AtelierDecoupageTests(BaseIdeesWagtailTestCase):
    """Vérifie la liste des contributions et l'atelier de découpage (#291)."""

    def test_liste_contributions_filtres_et_compteurs(self):
        self.connecter_groupe("Editors")
        url = reverse("cms_contributions_liste")

        reponse = self.client.get(url)
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(reponse.context["total_contributions"], 2)
        self.assertEqual(reponse.context["total_decoupees"], 1)
        self.assertEqual(reponse.context["total_a_decouper"], 1)

        # Filtre « À découper » : uniquement contribution_2.
        a_decouper = self.client.get(url, {"etat": "a_decouper"})
        self.assertEqual(
            [c.pk for c in a_decouper.context["page_obj"]],
            [self.contribution_2.pk],
        )

        # Filtre « Déjà découpées » : uniquement contribution_1.
        decoupees = self.client.get(url, {"etat": "decoupees"})
        self.assertEqual(
            [c.pk for c in decoupees.context["page_obj"]],
            [self.contribution_1.pk],
        )

        # Recherche plein texte.
        recherche = self.client.get(url, {"q": "retraites"})
        self.assertEqual(
            [c.pk for c in recherche.context["page_obj"]],
            [self.contribution_2.pk],
        )

    def test_creation_idees_et_boutons_enregistrement(self):
        self.connecter_groupe("Editors")
        url = reverse("cms_contribution_decouper", args=[self.contribution_2.pk])

        # Affichage initial avec sous-thèmes regroupés en <optgroup>.
        reponse_get = self.client.get(url)
        self.assertEqual(reponse_get.status_code, 200)
        self.assertContains(reponse_get, '<optgroup label="Démocratie">')
        self.assertContains(reponse_get, '<optgroup label="Fiscalité">')

        # 1. Création en brouillon sans `type_idee`, bouton « Enregistrer et nouvelle idée ».
        reponse_1 = self.client.post(
            url,
            {
                "texte": "Augmenter les petites retraites",
                "sous_theme": self.isf.pk,
                "type_idee": "",
                "action": "enregistrer_et_nouvelle",
            },
        )
        self.assertRedirects(reponse_1, url)
        idee_creee = self.contribution_2.idees.get()
        self.assertIsNone(idee_creee.clef)
        self.assertEqual(idee_creee.type_idee, "")
        self.assertFalse(idee_creee.pret_a_lemploi)

        # 2. Création qualifiée prête à l'emploi, bouton « Enregistrer ».
        reponse_2 = self.client.post(
            url,
            {
                "texte": "supprimer la CSG.",
                "sous_theme": self.isf.pk,
                "type_idee": Idee.TypeIdee.SOLUTION,
                "pret_a_lemploi": "on",
                "action": "enregistrer",
            },
        )
        nouvelle = self.contribution_2.idees.order_by("id").last()
        self.assertRedirects(reponse_2, f"{url}?idee={nouvelle.pk}")
        self.assertTrue(nouvelle.pret_a_lemploi)

    def test_validation_creation_refusee_si_contraintes_violees(self):
        self.connecter_groupe("Editors")
        url = reverse("cms_contribution_decouper", args=[self.contribution_2.pk])

        cas_invalides = [
            # Texte vide
            {"texte": "   ", "sous_theme": self.ric.pk, "type_idee": ""},
            # pret_a_lemploi=True sans type_idee
            {
                "texte": "Texte valide",
                "sous_theme": self.ric.pk,
                "type_idee": "",
                "pret_a_lemploi": "on",
            },
            # Thème principal (niveau 1) soumis au lieu d'un sous-thème
            {
                "texte": "Texte valide",
                "sous_theme": self.democratie.pk,
                "type_idee": Idee.TypeIdee.SOLUTION,
            },
        ]
        for payload in cas_invalides:
            with self.subTest(payload=payload):
                reponse = self.client.post(url, payload)
                self.assertEqual(reponse.status_code, 200)
                self.assertEqual(self.contribution_2.idees.count(), 0)

    def test_navigation_edition_et_suppression_des_idees_d_une_contribution(self):
        self.connecter_groupe("Moderators")
        idee_2 = Idee.objects.create(
            contribution=self.contribution_1,
            clef=2,
            type_idee=Idee.TypeIdee.SOLUTION,
            texte="Rétablissement de l'ISF.",
            sous_theme=self.isf,
            pret_a_lemploi=False,
        )
        idee_autre = Idee.objects.create(
            contribution=self.contribution_2,
            texte="Autre contribution.",
            sous_theme=self.ric,
        )
        url = reverse("cms_contribution_decouper", args=[self.contribution_1.pk])

        # Navigation sur la 1re idée : suivante = idee_2, précédente = None.
        rep_1 = self.client.get(f"{url}?idee={self.idee_1.pk}")
        self.assertEqual(rep_1.status_code, 200)
        self.assertIsNone(rep_1.context["idee_precedente"])
        self.assertEqual(rep_1.context["idee_suivante"], idee_2)
        self.assertEqual(rep_1.context["index_idee_active"], 1)

        # Navigation sur la 2e idée : précédente = idee_1, suivante = None.
        rep_2 = self.client.get(f"{url}?idee={idee_2.pk}")
        self.assertEqual(rep_2.status_code, 200)
        self.assertEqual(rep_2.context["idee_precedente"], self.idee_1)
        self.assertIsNone(rep_2.context["idee_suivante"])
        self.assertEqual(rep_2.context["index_idee_active"], 2)

        # Une idée d'une autre contribution renvoie 404.
        self.assertEqual(
            self.client.get(f"{url}?idee={idee_autre.pk}").status_code, 404
        )
        self.assertEqual(self.client.get(f"{url}?idee=abc").status_code, 404)

        # Édition de idee_2.
        rep_edit = self.client.post(
            f"{url}?idee={idee_2.pk}",
            {
                "texte": "Rétablissement de l'ISF (édité).",
                "sous_theme": self.isf.pk,
                "type_idee": Idee.TypeIdee.SOLUTION,
                "pret_a_lemploi": "on",
                "action": "enregistrer",
            },
        )
        self.assertRedirects(rep_edit, f"{url}?idee={idee_2.pk}")
        idee_2.refresh_from_db()
        self.assertEqual(idee_2.texte, "Rétablissement de l'ISF (édité).")
        self.assertTrue(idee_2.pret_a_lemploi)

        # Suppression : GET refusé (405), idée d'une autre contribution -> 404, POST OK.
        url_suppr = reverse(
            "cms_contribution_supprimer_idee",
            args=[self.contribution_1.pk, idee_2.pk],
        )
        self.assertEqual(self.client.get(url_suppr).status_code, 405)
        url_suppr_autre = reverse(
            "cms_contribution_supprimer_idee",
            args=[self.contribution_1.pk, idee_autre.pk],
        )
        self.assertEqual(self.client.post(url_suppr_autre).status_code, 404)
        self.assertTrue(Idee.objects.filter(pk=idee_autre.pk).exists())

        rep_suppr = self.client.post(url_suppr)
        self.assertRedirects(rep_suppr, url)
        self.assertFalse(Idee.objects.filter(pk=idee_2.pk).exists())
