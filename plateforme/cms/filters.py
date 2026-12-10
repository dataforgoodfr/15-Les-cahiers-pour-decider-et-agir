"""Filtres Wagtail (`WagtailFilterSet`) pour les snippets Thématiques et Idées."""

import django_filters
from django import forms
from django.db.models import Q
from wagtail.admin.filters import BooleanRadioSelect, WagtailFilterSet

from cahiers.models import Idee, Thematique

TYPE_NON_QUALIFIEE = "non_qualifiee"


class ThematiqueFilterSet(WagtailFilterSet):
    """Filtres de l'onglet Wagtail « Thématiques ».

    Restreint la liste des choix aux seuls thèmes principaux (niveau 1) sous
    l'intitulé « Thème », et renvoie le thème choisi ainsi que ses sous-thèmes.
    """

    theme = django_filters.ModelChoiceFilter(
        label="Thème",
        queryset=Thematique.objects.themes(),
        method="filtrer_theme",
        empty_label="Tous les thèmes",
    )

    class Meta:
        model = Thematique
        fields = ["theme"]

    def filtrer_theme(self, queryset, name, value):
        """Affiche le thème principal sélectionné ainsi que ses sous-thèmes."""
        return queryset.filter(Q(pk=value.pk) | Q(parent=value))


class SousThemeParThemeSelect(forms.Select):
    """Sélecteur de sous-thèmes annoté par `data-theme-id` pour filtrage dynamique.

    Permet à `cms/js/filtre_idees.js` de restreindre instantanément les
    sous-thèmes affichés lorsque l'utilisateur change le filtre « Thème » dans
    le panneau de filtres AJAX de Wagtail.
    """

    class Media:
        js = ["cms/js/filtre_idees.js"]

    def create_option(
        self, name, value, label, selected, index, subindex=None, attrs=None
    ):
        option = super().create_option(
            name, value, label, selected, index, subindex=subindex, attrs=attrs
        )
        if hasattr(value, "instance") and getattr(
            value.instance, "parent_id", None
        ):
            option["attrs"]["data-theme-id"] = str(value.instance.parent_id)
        return option


class IdeeFilterSet(WagtailFilterSet):
    """Filtres de l'onglet Wagtail « Idées » (#233).

    - « Thème » : uniquement les thèmes principaux (niveau 1).
    - « Sous-thème » : uniquement les sous-thèmes (niveau 2), filtrés
      dynamiquement selon le thème sélectionné via `filtre_idees.js`.
    - « Type d'idée » : inclut l'option « Non qualifiée » (`type_idee == ""`).
    - « Prêt à l'emploi » : filtre booléen Oui / Non.
    """

    theme = django_filters.ModelChoiceFilter(
        field_name="sous_theme__parent",
        queryset=Thematique.objects.themes(),
        label="Thème",
        empty_label="Tous les thèmes",
    )
    sous_theme = django_filters.ModelChoiceFilter(
        queryset=Thematique.objects.sous_thematiques(),
        label="Sous-thème",
        empty_label="Tous les sous-thèmes",
        widget=SousThemeParThemeSelect,
    )
    type_idee = django_filters.ChoiceFilter(
        label="Type d'idée",
        choices=[
            *Idee.TypeIdee.choices,
            (TYPE_NON_QUALIFIEE, "Non qualifiée"),
        ],
        method="filtrer_type_idee",
        empty_label="Tous",
        widget=forms.RadioSelect,
    )
    pret_a_lemploi = django_filters.BooleanFilter(
        label="Prêt à l'emploi",
        widget=BooleanRadioSelect,
    )

    class Meta:
        model = Idee
        fields = ["theme", "sous_theme", "type_idee", "pret_a_lemploi"]

    def filtrer_type_idee(self, queryset, name, value):
        """Filtre par type d'idée, y compris les idées non encore qualifiées."""
        if value == TYPE_NON_QUALIFIEE:
            return queryset.filter(type_idee="")
        return queryset.filter(type_idee=value)
