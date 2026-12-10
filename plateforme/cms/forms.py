"""Formulaires Wagtail et d'atelier de découpage pour les idées (#233, #291)."""

from itertools import groupby

from django import forms
from wagtail.admin.forms import WagtailAdminModelForm

from cahiers.models import Idee, Thematique


def choix_sous_themes_groupes() -> list:
    """Construit la liste des sous-thèmes regroupés par thème parent (`optgroup`)."""
    sous_themes = list(Thematique.objects.sous_thematiques())
    choix = [("", "— Choisir un sous-thème —")]
    for theme_nom, groupe in groupby(sous_themes, key=lambda st: st.parent.nom):
        choix.append((theme_nom, [(st.pk, st.nom) for st in groupe]))
    return choix


def _configurer_champs_idee(form: forms.ModelForm) -> None:
    """Harmonise les widgets et choix communs aux formulaires `Idee`."""
    if "sous_theme" in form.fields:
        champ_theme = form.fields["sous_theme"]
        champ_theme.queryset = Thematique.objects.sous_thematiques()
        champ_theme.choices = choix_sous_themes_groupes()
    if "type_idee" in form.fields:
        form.fields["type_idee"].choices = [
            ("", "— Non renseigné —"),
            *Idee.TypeIdee.choices,
        ]


class IdeeWagtailForm(WagtailAdminModelForm):
    """Formulaire du Snippet Wagtail `IdeeViewSet` (#233)."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _configurer_champs_idee(self)


class IdeeDecoupageForm(forms.ModelForm):
    """Formulaire de création / édition d'une idée dans l'atelier de découpage (#291).

    La `contribution` parente est imposée côté serveur par la vue et n'est pas
    exposée en champ éditable du formulaire.
    """

    class Meta:
        model = Idee
        fields = ["texte", "sous_theme", "type_idee", "pret_a_lemploi"]
        widgets = {
            "texte": forms.Textarea(
                attrs={
                    "rows": 6,
                    "placeholder": (
                        "Sélectionnez un passage dans la contribution à gauche "
                        "ou saisissez le texte de l'idée…"
                    ),
                }
            ),
        }

    def __init__(self, *args, contribution=None, **kwargs):
        super().__init__(*args, **kwargs)
        if contribution is not None:
            self.instance.contribution = contribution
        _configurer_champs_idee(self)
