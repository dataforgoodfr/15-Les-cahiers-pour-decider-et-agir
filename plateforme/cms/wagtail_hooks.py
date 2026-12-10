"""Intégration Wagtail des modèles métier de la plateforme.

Les modèles métier de `cahiers` (`Thematique`, `Idee`, `Contribution`) restent
découplés de Wagtail : leur exposition dans le backoffice éditorial est
centralisée ici.
"""

from django.db.models import F
from django.urls import path, reverse
from wagtail import hooks
from wagtail.admin.menu import MenuItem
from wagtail.admin.panels import FieldPanel, ObjectList
from wagtail.admin.ui.tables import BooleanColumn, Column
from wagtail.admin.widgets.button import Button
from wagtail.snippets.models import register_snippet
from wagtail.snippets.views.snippets import SnippetViewSet

from cahiers.models import Idee, Thematique

from .filters import IdeeFilterSet, ThematiqueFilterSet
from .forms import IdeeWagtailForm
from .views import (
    decouper_contribution,
    lien_reinitialisation,
    liste_contributions,
    peut_generer_lien,
    supprimer_idee_contribution,
)


class ThematiqueViewSet(SnippetViewSet):
    """Expose `Thematique` dans le backoffice Wagtail pour les éditeurs.

    La structure de la taxonomie (`nom`, `parent`, `slug`, `ordre`) est figée
    et administrée côté Django Admin ou via la commande `charger_thematiques`.
    Dans Wagtail, ces champs sont affichés en lecture seule pour le contexte,
    et seule `description` est éditable (y compris côté serveur : les panneaux
    `read_only=True` sont exclus du formulaire généré par Wagtail).

    Les groupes `Editors` et `Moderators` reçoivent « voir » et « modifier »,
    sans « ajouter » ni « supprimer », par la migration
    `cms/migrations/0004_droits_thematiques.py`.
    """

    model = Thematique
    icon = "tag"
    menu_label = "Thématiques"
    menu_name = "thematiques"
    add_to_admin_menu = True
    list_display = ["nom", "parent", "ordre", "slug"]
    filterset_class = ThematiqueFilterSet
    search_fields = ["nom", "slug", "description"]

    panels = [
        FieldPanel("nom", read_only=True),
        FieldPanel("parent", read_only=True),
        FieldPanel("slug", read_only=True),
        FieldPanel("ordre", read_only=True),
        FieldPanel("description"),
    ]

    def get_queryset(self, request):
        """Trie les thèmes principaux puis leurs sous-thèmes dans leur ordre."""
        return (
            Thematique.objects.select_related("parent")
            .order_by(F("parent__ordre").asc(nulls_first=True), "ordre", "nom")
        )


register_snippet(ThematiqueViewSet)


class IdeeViewSet(SnippetViewSet):
    """Expose `Idee` dans le backoffice Wagtail pour les éditeurs (#233).

    Les groupes `Editors` et `Moderators` reçoivent les permissions de gestion
    complète (`view`, `add`, `change`, `delete`) par la migration
    `cms/migrations/0005_droits_idees.py`.
    """

    model = Idee
    icon = "openquote"
    menu_label = "Idées"
    menu_name = "idees"
    add_to_admin_menu = True
    list_per_page = 25
    list_display = [
        "__str__",
        "contribution",
        "sous_theme",
        Column("get_type_idee_display", label="Type d'idée"),
        BooleanColumn("pret_a_lemploi", label="Prêt à l'emploi"),
        Column("longueur", label="Longueur (car.)"),
    ]
    filterset_class = IdeeFilterSet
    search_fields = ["texte", "contribution__document__fichier", "sous_theme__nom"]

    edit_handler = ObjectList(
        [
            FieldPanel("contribution"),
            FieldPanel("texte"),
            FieldPanel("sous_theme"),
            FieldPanel("type_idee"),
            FieldPanel("pret_a_lemploi"),
        ],
        base_form_class=IdeeWagtailForm,
    )

    def get_queryset(self, request):
        """Précharge les relations nécessaires au tableau et aux filtres."""
        return Idee.objects.avec_relations()


register_snippet(IdeeViewSet)


@hooks.register("register_snippet_listing_buttons")
def bouton_decouper_contribution(snippet, user, next_url=None):
    """Ajoute un lien direct vers l'atelier de découpage sur chaque ligne `Idee`."""
    if not isinstance(snippet, Idee):
        return []
    if not user.has_perms(["cahiers.view_idee", "cahiers.change_idee"]):
        return []
    url = (
        f"{reverse('cms_contribution_decouper', args=[snippet.contribution_id])}"
        f"?idee={snippet.pk}"
    )
    return [
        Button(
            "Découper la contribution",
            url,
            icon_name="cut",
            priority=10,
        )
    ]


class ContributionsMenuItem(MenuItem):
    """Entrée de menu Wagtail vers l'atelier de découpage des contributions (#291)."""

    def is_shown(self, request):
        return request.user.has_perms(["cahiers.view_idee", "cahiers.add_idee"])


@hooks.register("register_admin_menu_item")
def menu_decouper_contributions():
    """Enregistre l'entrée « Contributions » dans le menu latéral de `/admin/`."""
    return ContributionsMenuItem(
        "Contributions",
        reverse("cms_contributions_liste"),
        name="contributions",
        icon_name="clipboard-list",
        order=450,
    )


@hooks.register("register_admin_urls")
def urls_lien_reinitialisation():
    """Ajoute à l'admin Wagtail les routes propres à la plateforme."""
    return [
        path(
            "utilisateurs/<int:pk>/lien-reinitialisation/",
            lien_reinitialisation,
            name="cms_lien_reinitialisation",
        ),
        path(
            "contributions/",
            liste_contributions,
            name="cms_contributions_liste",
        ),
        path(
            "contributions/<int:pk>/decouper/",
            decouper_contribution,
            name="cms_contribution_decouper",
        ),
        path(
            "contributions/<int:pk>/idees/<int:idee_pk>/supprimer/",
            supprimer_idee_contribution,
            name="cms_contribution_supprimer_idee",
        ),
    ]


@hooks.register("register_user_listing_buttons")
def bouton_lien_reinitialisation(user, request_user):
    """Ajoute « Lien de réinitialisation » au menu de chaque compte.

    Sans serveur SMTP, c'est ainsi qu'une personne choisit son mot de passe :
    l'administrateur Wagtail génère le lien et le lui transmet.
    """
    if not peut_generer_lien(request_user, user):
        return []
    return [
        Button(
            "Lien de réinitialisation",
            reverse("cms_lien_reinitialisation", args=[user.pk]),
            icon_name="key",
        )
    ]
