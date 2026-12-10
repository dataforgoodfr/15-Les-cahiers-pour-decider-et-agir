"""Logique réutilisable de chargement des référentiels de l'app `cahiers`.

Ce module est indépendant de l'interface CLI des commandes Django afin d'être
facilement testable et appelable depuis d'autres scripts ou commandes
d'orchestration.
"""

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.db import transaction

from cahiers.models import Contribution, Idee, Run, Thematique

FICHIER_THEMATIQUES_MOCK = (
    settings.BASE_DIR / "cahiers" / "data" / "thematiques_mock.csv"
)
FICHIER_IDEES_MOCK = (
    settings.BASE_DIR / "cahiers" / "data" / "idees_mock.json"
)

COLONNES_THEMATIQUES = ("theme", "sous_theme", "slug", "ordre", "description")
CLES_IDEE = (
    "document",
    "rang",
    "clef",
    "texte",
    "sous_theme",
    "type_idee",
    "pret_a_lemploi",
)
MOTIF_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ErreurChargement(ValueError):
    """Erreur de validation ou de structure lors d'un chargement de données."""


@dataclass(frozen=True)
class ResultatChargementThematiques:
    """Bilan d'une opération de chargement des thématiques."""

    crees: int
    mises_a_jour: int
    descriptions_preservees: int
    absentes_du_fichier: int

    @property
    def total_fichier(self) -> int:
        return self.crees + self.mises_a_jour


def _valider_lignes_thematiques(fichier: Path) -> tuple[list[dict], list[dict]]:
    """Lit et valide le CSV des thématiques avant toute écriture en base.

    Retourne le couple ``(lignes_themes, lignes_sous_themes)`` normalisé.
    """
    if not fichier.is_file():
        raise ErreurChargement(f"Fichier introuvable : {fichier}")

    with fichier.open(newline="", encoding="utf-8") as handle:
        lecteur = csv.DictReader(handle)
        if lecteur.fieldnames is None or tuple(lecteur.fieldnames) != COLONNES_THEMATIQUES:
            raise ErreurChargement(
                "Colonnes CSV invalides. Attendues : "
                f"{', '.join(COLONNES_THEMATIQUES)} ; "
                f"reçues : {lecteur.fieldnames}."
            )
        lignes = list(lecteur)

    if not lignes:
        raise ErreurChargement(f"Le fichier {fichier} ne contient aucune thématique.")

    slugs_vus: set[str] = set()
    ordres_vus: set[tuple[str | None, int]] = set()
    themes_par_nom: dict[str, str] = {}
    lignes_themes: list[dict] = []
    lignes_sous_themes: list[dict] = []

    for numero_ligne, brute in enumerate(lignes, start=2):
        theme = (brute["theme"] or "").strip()
        sous_theme = (brute["sous_theme"] or "").strip()
        slug = (brute["slug"] or "").strip()
        ordre_brut = (brute["ordre"] or "").strip()
        description = (brute["description"] or "").strip()

        if not theme:
            raise ErreurChargement(f"Ligne {numero_ligne} : colonne 'theme' vide.")
        if not slug or not MOTIF_SLUG.fullmatch(slug):
            raise ErreurChargement(
                f"Ligne {numero_ligne} : slug invalide {slug!r} "
                "(attendu : minuscules ASCII, chiffres et tirets)."
            )
        if slug in slugs_vus:
            raise ErreurChargement(f"Ligne {numero_ligne} : slug en doublon {slug!r}.")
        slugs_vus.add(slug)

        try:
            ordre = int(ordre_brut)
        except ValueError as exc:
            raise ErreurChargement(
                f"Ligne {numero_ligne} : ordre non entier {ordre_brut!r}."
            ) from exc
        if ordre < 1:
            raise ErreurChargement(
                f"Ligne {numero_ligne} : l'ordre doit être supérieur ou égal à 1 ({ordre})."
            )

        cle_ordre = (None if not sous_theme else theme, ordre)
        if cle_ordre in ordres_vus:
            raise ErreurChargement(
                f"Ligne {numero_ligne} : ordre {ordre} en doublon au sein du même niveau."
            )
        ordres_vus.add(cle_ordre)

        entree = {
            "ligne": numero_ligne,
            "theme": theme,
            "sous_theme": sous_theme,
            "slug": slug,
            "ordre": ordre,
            "description": description,
        }
        if not sous_theme:
            if theme in themes_par_nom:
                raise ErreurChargement(
                    f"Ligne {numero_ligne} : thème racine en doublon {theme!r}."
                )
            themes_par_nom[theme] = slug
            lignes_themes.append(entree)
        else:
            lignes_sous_themes.append(entree)

    for entree in lignes_sous_themes:
        if entree["theme"] not in themes_par_nom:
            raise ErreurChargement(
                f"Ligne {entree['ligne']} : thème parent {entree['theme']!r} "
                "absent des thèmes principaux du fichier."
            )

    return lignes_themes, lignes_sous_themes


@transaction.atomic
def charger_thematiques(
    fichier: Path,
    *,
    ecraser_descriptions: bool = False,
) -> ResultatChargementThematiques:
    """Charge ou met à jour la taxonomie de thématiques depuis un fichier CSV.

    Le chargement est idempotent (clé métier = ``slug``) et s'exécute en deux
    passes atomiques (thèmes principaux puis sous-thèmes). Par défaut, toute
    ``description`` déjà renseignée en base est préservée afin de ne pas
    écraser les retouches effectuées dans Wagtail ; passer
    ``ecraser_descriptions=True`` pour forcer l'écrasement depuis le CSV.

    Les éventuelles thématiques déjà présentes en base mais absentes du CSV ne
    sont pas supprimées (respect de ``on_delete=PROTECT``) et sont simplement
    comptabilisées dans le résultat.
    """
    lignes_themes, lignes_sous_themes = _valider_lignes_thematiques(fichier)

    existantes = {
        thematique.slug: thematique for thematique in Thematique.objects.all()
    }
    crees = 0
    mises_a_jour = 0
    descriptions_preservees = 0
    slugs_fichier: set[str] = set()
    themes_par_nom: dict[str, Thematique] = {}

    def _enregistrer(
        *,
        slug: str,
        nom: str,
        parent: Thematique | None,
        ordre: int,
        description_csv: str,
    ) -> Thematique:
        nonlocal crees, mises_a_jour, descriptions_preservees
        slugs_fichier.add(slug)
        existante = existantes.get(slug)
        if existante is None:
            thematique = Thematique(
                slug=slug,
                nom=nom,
                parent=parent,
                ordre=ordre,
                description=description_csv,
            )
            thematique.full_clean(validate_constraints=False)
            thematique.save()
            existantes[slug] = thematique
            crees += 1
            return thematique

        existante.nom = nom
        existante.parent = parent
        existante.ordre = ordre
        if ecraser_descriptions or not existante.description:
            existante.description = description_csv
        elif description_csv and existante.description != description_csv:
            descriptions_preservees += 1

        existante.full_clean(validate_constraints=False)
        existante.save()
        mises_a_jour += 1
        return existante

    # Passe 1 : thèmes principaux (parent=None)
    for entree in lignes_themes:
        thematique = _enregistrer(
            slug=entree["slug"],
            nom=entree["theme"],
            parent=None,
            ordre=entree["ordre"],
            description_csv=entree["description"],
        )
        themes_par_nom[entree["theme"]] = thematique

    # Passe 2 : sous-thèmes rattachés à leur thème principal
    for entree in lignes_sous_themes:
        _enregistrer(
            slug=entree["slug"],
            nom=entree["sous_theme"],
            parent=themes_par_nom[entree["theme"]],
            ordre=entree["ordre"],
            description_csv=entree["description"],
        )

    absentes = sum(1 for slug in existantes if slug not in slugs_fichier)
    return ResultatChargementThematiques(
        crees=crees,
        mises_a_jour=mises_a_jour,
        descriptions_preservees=descriptions_preservees,
        absentes_du_fichier=absentes,
    )


def normaliser_texte_extrait(texte: str) -> str:
    """Normalise espaces et retours à la ligne pour comparer un extrait."""
    return " ".join(texte.split())


@dataclass(frozen=True)
class ResultatChargementIdees:
    """Bilan d'une opération de chargement d'idées."""

    crees: int
    mises_a_jour: int
    ignorees: int

    @property
    def total_fichier(self) -> int:
        return self.crees + self.mises_a_jour + self.ignorees


def _est_entier_strict(valeur) -> bool:
    """Indique si `valeur` est un entier Python (en excluant les booléens)."""
    return isinstance(valeur, int) and not isinstance(valeur, bool)


def _valider_fichier_idees(fichier: Path) -> tuple[str, list[dict]]:
    """Lit et valide le fichier JSON des idées avant toute lecture ou écriture en base."""
    if not fichier.is_file():
        raise ErreurChargement(f"Fichier introuvable : {fichier}")

    try:
        donnees = json.loads(fichier.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ErreurChargement(f"JSON invalide dans {fichier} : {exc}") from exc

    if not isinstance(donnees, dict):
        raise ErreurChargement(
            f"Format invalide dans {fichier} : objet JSON attendu à la racine."
        )

    run_libelle = donnees.get("run_libelle")
    if not isinstance(run_libelle, str) or not run_libelle.strip():
        raise ErreurChargement(
            f"Champ 'run_libelle' absent ou vide dans {fichier}."
        )
    run_libelle = run_libelle.strip()

    brutes = donnees.get("idees")
    if not isinstance(brutes, list) or not brutes:
        raise ErreurChargement(
            f"Le fichier {fichier} ne contient aucune idée dans 'idees'."
        )

    cles_attendues = set(CLES_IDEE)
    types_valides = {"", *Idee.TypeIdee.values}
    clefs_vues: set[tuple[str, int, int]] = set()
    entrees: list[dict] = []

    for index, brute in enumerate(brutes, start=1):
        if not isinstance(brute, dict):
            raise ErreurChargement(
                f"Entrée #{index} invalide : objet JSON attendu."
            )
        if set(brute.keys()) != cles_attendues:
            raise ErreurChargement(
                f"Entrée #{index} : clés invalides. Attendues : "
                f"{', '.join(CLES_IDEE)} ; reçues : {sorted(brute.keys())}."
            )

        document = brute["document"]
        rang = brute["rang"]
        clef = brute["clef"]
        texte = brute["texte"]
        sous_theme = brute["sous_theme"]
        type_idee = brute["type_idee"]
        pret_a_lemploi = brute["pret_a_lemploi"]

        if not isinstance(document, str) or not document.strip():
            raise ErreurChargement(f"Entrée #{index} : champ 'document' vide.")
        document = document.strip()

        if not _est_entier_strict(rang) or rang < 1:
            raise ErreurChargement(
                f"Entrée #{index} : 'rang' doit être un entier >= 1 ({rang!r})."
            )
        if not _est_entier_strict(clef) or clef < 1:
            raise ErreurChargement(
                f"Entrée #{index} : 'clef' doit être un entier >= 1 ({clef!r})."
            )
        if not isinstance(texte, str) or not texte.strip():
            raise ErreurChargement(f"Entrée #{index} : champ 'texte' vide.")
        if not isinstance(sous_theme, str) or not sous_theme.strip():
            raise ErreurChargement(
                f"Entrée #{index} : champ 'sous_theme' vide."
            )
        sous_theme = sous_theme.strip()

        if not isinstance(type_idee, str) or type_idee not in types_valides:
            raise ErreurChargement(
                f"Entrée #{index} : 'type_idee' invalide {type_idee!r} "
                f"(valeurs attendues : {sorted(types_valides)})."
            )
        if not isinstance(pret_a_lemploi, bool):
            raise ErreurChargement(
                f"Entrée #{index} : 'pret_a_lemploi' doit être un booléen "
                f"({pret_a_lemploi!r})."
            )
        if pret_a_lemploi and not type_idee:
            raise ErreurChargement(
                f"Entrée #{index} : 'pret_a_lemploi' ne peut pas être vrai "
                "sans 'type_idee'."
            )

        cle_unique = (document, rang, clef)
        if cle_unique in clefs_vues:
            raise ErreurChargement(
                f"Entrée #{index} : doublon de (document, rang, clef) "
                f"{cle_unique!r}."
            )
        clefs_vues.add(cle_unique)

        entrees.append(
            {
                "index": index,
                "document": document,
                "rang": rang,
                "clef": clef,
                "texte": texte.strip(),
                "sous_theme": sous_theme,
                "type_idee": type_idee,
                "pret_a_lemploi": pret_a_lemploi,
            }
        )

    return run_libelle, entrees


@transaction.atomic
def charger_idees(
    fichier: Path,
    *,
    ecraser_existantes: bool = False,
) -> ResultatChargementIdees:
    """Charge des idées depuis un fichier JSON de manière idempotente.

    L'idempotence repose sur le couple ``(contribution, clef)``. Par défaut,
    toute idée déjà présente en base pour une même ``(contribution, clef)`` est
    préservée telle quelle afin de ne jamais écraser les retouches éditoriales
    effectuées dans Wagtail ; passer ``ecraser_existantes=True`` pour la
    réinitialiser depuis le fichier. Les idées créées manuellement sans clef
    (``clef=None``) ne sont jamais modifiées ni supprimées.
    """
    run_libelle, entrees = _valider_fichier_idees(fichier)

    try:
        run = Run.objects.get(genre=Run.Genre.DELIMITATION, libelle=run_libelle)
    except Run.DoesNotExist as exc:
        raise ErreurChargement(
            f"Run de délimitation introuvable : {run_libelle!r}. "
            "Chargez d'abord les contributions correspondantes."
        ) from exc

    fichiers_docs = {e["document"] for e in entrees}
    contributions_par_cle = {
        (c.document.fichier, c.rang): c
        for c in Contribution.objects.filter(
            run=run, document__fichier__in=fichiers_docs
        ).select_related("document")
    }

    slugs_themes = {e["sous_theme"] for e in entrees}
    thematiques_par_slug = {
        t.slug: t for t in Thematique.objects.filter(slug__in=slugs_themes)
    }

    # Validation complète des références avant toute écriture en base.
    resolues: list[tuple[dict, Contribution, Thematique]] = []
    for entree in entrees:
        contribution = contributions_par_cle.get(
            (entree["document"], entree["rang"])
        )
        if contribution is None:
            raise ErreurChargement(
                f"Entrée #{entree['index']} : contribution introuvable "
                f"({entree['document']}, rang {entree['rang']}) "
                f"dans le run {run_libelle!r}."
            )
        sous_theme = thematiques_par_slug.get(entree["sous_theme"])
        if sous_theme is None:
            raise ErreurChargement(
                f"Entrée #{entree['index']} : sous-thème introuvable "
                f"{entree['sous_theme']!r}."
            )
        if not sous_theme.est_sous_theme:
            raise ErreurChargement(
                f"Entrée #{entree['index']} : la thématique "
                f"{entree['sous_theme']!r} est un thème principal, "
                "un sous-thème de niveau 2 est requis."
            )
        resolues.append((entree, contribution, sous_theme))

    ids_contributions = {c.pk for _, c, _ in resolues}
    existantes = {
        (idee.contribution_id, idee.clef): idee
        for idee in Idee.objects.filter(
            contribution_id__in=ids_contributions,
            clef__isnull=False,
        )
    }

    crees = 0
    mises_a_jour = 0
    ignorees = 0

    for entree, contribution, sous_theme in resolues:
        cle_bdd = (contribution.pk, entree["clef"])
        existante = existantes.get(cle_bdd)
        if existante is None:
            idee = Idee(
                contribution=contribution,
                clef=entree["clef"],
                texte=entree["texte"],
                sous_theme=sous_theme,
                type_idee=entree["type_idee"],
                pret_a_lemploi=entree["pret_a_lemploi"],
            )
            idee.full_clean()
            idee.save()
            existantes[cle_bdd] = idee
            crees += 1
            continue

        if not ecraser_existantes:
            ignorees += 1
            continue

        existante.texte = entree["texte"]
        existante.sous_theme = sous_theme
        existante.type_idee = entree["type_idee"]
        existante.pret_a_lemploi = entree["pret_a_lemploi"]
        existante.full_clean()
        existante.save()
        mises_a_jour += 1

    return ResultatChargementIdees(
        crees=crees,
        mises_a_jour=mises_a_jour,
        ignorees=ignorees,
    )
