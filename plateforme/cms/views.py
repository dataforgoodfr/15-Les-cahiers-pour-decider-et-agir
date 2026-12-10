"""Vues d'administration Wagtail propres à la plateforme."""

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django.views.decorators.http import require_POST
from wagtail.admin import messages

from cahiers.models import Contribution, Document, Idee

from .forms import IdeeDecoupageForm


def peut_generer_lien(demandeur, cible):
    """Dit si `demandeur` peut générer le lien de réinitialisation de `cible`.

    Seul un superutilisateur le peut, et jamais pour son propre compte (on
    change son mot de passe depuis « Mon compte »).

    - Un développeur (`is_staff`) vise tout autre compte.
    - Un administrateur Wagtail (superutilisateur sans `is_staff`) ne vise que
      les éditeurs et modérateurs. Un compte `is_staff` lui donnerait l'admin
      Django ; un autre administrateur Wagtail, la main sur un pair. Les
      administrateurs Wagtail relèvent donc des développeurs.
    """
    if not demandeur.is_superuser or demandeur.pk == cible.pk:
        return False
    if demandeur.is_staff:
        return True
    return not (cible.is_staff or cible.is_superuser)


def lien_reinitialisation(request, pk):
    """Affiche un lien de réinitialisation à transmettre à la main.

    Le lien mène à la page de réinitialisation de Wagtail, sans passer par
    un courriel. `uidb64` ne fait qu'identifier le compte ; la sécurité tient
    au jeton, un HMAC-SHA256 signé avec `SECRET_KEY`. Il expire après
    `PASSWORD_RESET_TIMEOUT` et ne sert qu'une fois : il dépend du mot de
    passe et de la dernière connexion. Un refus lève `PermissionDenied`, que
    Wagtail convertit en redirection vers l'accueil de l'admin.
    """
    if not request.user.is_superuser:
        raise PermissionDenied
    cible = get_object_or_404(get_user_model(), pk=pk)
    if not peut_generer_lien(request.user, cible):
        raise PermissionDenied

    chemin = reverse(
        "wagtailadmin_password_reset_confirm",
        args=[
            urlsafe_base64_encode(force_bytes(cible.pk)),
            default_token_generator.make_token(cible),
        ],
    )
    return TemplateResponse(
        request,
        "cms/lien_reinitialisation.html",
        {
            "page_title": "Lien de réinitialisation",
            "header_icon": "key",
            "cible": cible,
            "lien": request.build_absolute_uri(chemin),
            "validite_jours": settings.PASSWORD_RESET_TIMEOUT // 86_400,
        },
    )


def _exiger_permissions_idee(user, permissions: tuple[str, ...]) -> None:
    """Lève `PermissionDenied` si l'utilisateur n'a pas les permissions requises."""
    if not user.has_perms(permissions):
        raise PermissionDenied


def _contributions_decoupables():
    """Contributions disposant d'un texte, dans l'ordre naturel document / rang."""
    return (
        Contribution.objects.exclude(texte="")
        .select_related("document__commune", "run")
        .order_by("document__fichier", "rang", "pk")
    )


def liste_contributions(request):
    """Liste des contributions à découper en idées dans `/admin/` (#291)."""
    _exiger_permissions_idee(
        request.user, ("cahiers.view_idee", "cahiers.add_idee")
    )

    etat = request.GET.get("etat", "toutes")
    if etat not in ("toutes", "a_decouper", "decoupees"):
        etat = "toutes"
    recherche = request.GET.get("q", "").strip()
    document_id = request.GET.get("document", "").strip()

    base_qs = _contributions_decoupables().annotate(
        nb_idees=Count("idees", distinct=True),
        nb_idees_pretes=Count(
            "idees", filter=Q(idees__pret_a_lemploi=True), distinct=True
        ),
    )

    total_contributions = base_qs.count()
    total_decoupees = base_qs.filter(nb_idees__gt=0).count()
    total_a_decouper = total_contributions - total_decoupees

    qs = base_qs
    if etat == "a_decouper":
        qs = qs.filter(nb_idees=0)
    elif etat == "decoupees":
        qs = qs.filter(nb_idees__gt=0)

    if document_id.isdigit():
        qs = qs.filter(document_id=int(document_id))
    else:
        document_id = ""

    if recherche:
        qs = qs.filter(
            Q(texte__icontains=recherche)
            | Q(document__fichier__icontains=recherche)
            | Q(document__commune__nom__icontains=recherche)
        )

    paginator = Paginator(qs, 20)
    page_obj = paginator.get_page(request.GET.get("page"))

    documents = (
        Document.objects.filter(contributions__in=_contributions_decoupables())
        .select_related("commune")
        .distinct()
        .order_by("commune__nom", "fichier")
    )

    return TemplateResponse(
        request,
        "cms/contributions_liste.html",
        {
            "page_title": "Contributions",
            "header_icon": "clipboard-list",
            "page_obj": page_obj,
            "etat": etat,
            "recherche": recherche,
            "document_id": document_id,
            "documents": documents,
            "total_contributions": total_contributions,
            "total_decoupees": total_decoupees,
            "total_a_decouper": total_a_decouper,
        },
    )


def decouper_contribution(request, pk):
    """Atelier de décomposition d'une contribution en idées (#291).

    Permet de sélectionner un extrait dans le texte de la contribution, de créer
    une idée avec ses attributs (`sous_theme`, `type_idee`, `pret_a_lemploi`),
    et de naviguer entre les idées déjà rattachées à la contribution pour les
    consulter, modifier ou supprimer.
    """
    _exiger_permissions_idee(request.user, ("cahiers.view_idee",))

    contribution = get_object_or_404(
        Contribution.objects.select_related("document__commune", "run"),
        pk=pk,
    )
    idees = list(
        contribution.idees.select_related("sous_theme__parent").order_by(
            "clef", "id"
        )
    )

    # Mode édition si `?idee=<id>` est passé, sinon mode création.
    idee_param = request.GET.get("idee", "").strip()
    idee_active = None
    if idee_param:
        if not idee_param.isdigit():
            get_object_or_404(Idee, pk=-1)
        idee_active = get_object_or_404(
            Idee.objects.select_related("sous_theme__parent"),
            pk=int(idee_param),
            contribution=contribution,
        )

    # Navigation entre les idées de cette contribution.
    idee_precedente = None
    idee_suivante = None
    index_idee_active = None
    if idee_active is not None:
        ids = [i.pk for i in idees]
        pos = ids.index(idee_active.pk)
        index_idee_active = pos + 1
        if pos > 0:
            idee_precedente = idees[pos - 1]
        if pos < len(idees) - 1:
            idee_suivante = idees[pos + 1]

    # Navigation vers la contribution précédente / suivante.
    ids_contribs = list(
        _contributions_decoupables().values_list("pk", flat=True)
    )
    contribution_precedente_id = None
    contribution_suivante_id = None
    if contribution.pk in ids_contribs:
        idx = ids_contribs.index(contribution.pk)
        if idx > 0:
            contribution_precedente_id = ids_contribs[idx - 1]
        if idx < len(ids_contribs) - 1:
            contribution_suivante_id = ids_contribs[idx + 1]

    url_atelier = reverse("cms_contribution_decouper", args=[contribution.pk])

    if request.method == "POST":
        if idee_active is None:
            _exiger_permissions_idee(request.user, ("cahiers.add_idee",))
        else:
            _exiger_permissions_idee(request.user, ("cahiers.change_idee",))

        form = IdeeDecoupageForm(
            request.POST,
            instance=idee_active,
            contribution=contribution,
        )
        if form.is_valid():
            idee_enregistree = form.save()
            if idee_active is None:
                messages.success(request, "Idée créée.")
            else:
                messages.success(request, "Idée mise à jour.")
            if request.POST.get("action") == "enregistrer_et_nouvelle":
                return redirect(url_atelier)
            return redirect(f"{url_atelier}?idee={idee_enregistree.pk}")
    else:
        form = IdeeDecoupageForm(
            instance=idee_active,
            contribution=contribution,
        )

    idees_pour_js = [
        {
            "id": idee.pk,
            "texte": idee.texte,
            "type_libelle": idee.get_type_idee_display() or "Non qualifiée",
            "sous_theme": str(idee.sous_theme),
            "pret_a_lemploi": idee.pret_a_lemploi,
            "active": idee_active is not None and idee.pk == idee_active.pk,
            "url": f"{url_atelier}?idee={idee.pk}",
        }
        for idee in idees
    ]

    return TemplateResponse(
        request,
        "cms/contribution_decouper.html",
        {
            "page_title": f"Découper — {contribution}",
            "header_icon": "cut",
            "contribution": contribution,
            "idees": idees,
            "idee_active": idee_active,
            "index_idee_active": index_idee_active,
            "idee_precedente": idee_precedente,
            "idee_suivante": idee_suivante,
            "contribution_precedente_id": contribution_precedente_id,
            "contribution_suivante_id": contribution_suivante_id,
            "form": form,
            "idees_pour_js": idees_pour_js,
            "peut_ajouter": request.user.has_perm("cahiers.add_idee"),
            "peut_modifier": request.user.has_perm("cahiers.change_idee"),
            "peut_supprimer": request.user.has_perm("cahiers.delete_idee"),
        },
    )


@require_POST
def supprimer_idee_contribution(request, pk, idee_pk):
    """Supprime une idée depuis l'atelier de découpage de sa contribution."""
    _exiger_permissions_idee(request.user, ("cahiers.delete_idee",))
    contribution = get_object_or_404(Contribution, pk=pk)
    idee = get_object_or_404(Idee, pk=idee_pk, contribution=contribution)
    idee.delete()
    messages.success(request, "Idée supprimée.")
    return redirect("cms_contribution_decouper", pk=contribution.pk)
