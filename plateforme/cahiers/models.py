"""Les documents du versement de la BnF, leurs pages, et les contributions.

Le document et ses pages sont la provenance : on ne les réécrit jamais. Ce
qu'on en lit (un découpage en contributions, une transcription, un repérage
des données personnelles) est une couche, rattachée à un run, et plusieurs
couches du même genre coexistent pour être comparées.

Une contribution est délimitée sur l'image, en points PDF, comme dans l'outil
d'annotation : c'est ce qui vaut aussi pour les pages manuscrites, que rien
n'a encore lues.
"""

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Prefetch, Q

from territoires.models import Commune


class Document(models.Model):
    """Un fichier PDF du versement : cahier citoyen, courrier ou compte rendu."""

    class Categorie(models.TextChoices):
        CAHIER = "CC", "cahier citoyen"
        COURRIER = "CO", "courrier"
        REUNION = "CR", "compte rendu de réunion"
        REUNION_COURRIEL = "IL", "compte rendu de réunion par courriel"

    # Annotation de l'opérateur de numérisation, fiable au niveau du document
    # mais qui ne compte pas les pages. Tous les cahiers citoyens sont MD.
    class Mode(models.TextChoices):
        DACTYLOGRAPHIE = "D", "dactylographié"
        MANUSCRIT = "M", "manuscrit"
        MIXTE = "MD", "mixte"

    # `CC_01000_190304_01053_MD_15462.pdf` : la clé partout dans `analyse/`.
    fichier = models.CharField(max_length=100, unique=True)
    categorie = models.CharField(max_length=2, choices=Categorie)
    mode = models.CharField(max_length=2, choices=Mode, blank=True)
    code_postal = models.CharField(max_length=5, blank=True)
    date_depot = models.DateField(null=True, blank=True)
    numero = models.PositiveIntegerField(null=True, blank=True)
    # Code INSEE tel qu'écrit dans le nom du fichier, et la commune de 2019
    # qu'il désigne. Vide pour les courriers et les cahiers sans commune.
    code_insee = models.CharField(max_length=6, blank=True)
    commune = models.ForeignKey(
        Commune,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="documents",
    )
    nombre_pages = models.PositiveIntegerField(null=True, blank=True)
    # Sur Cellar en production, bucket privé : les cahiers ne sont pas anonymisés.
    pdf = models.FileField(upload_to="documents/", blank=True)

    class Meta:
        ordering = ["fichier"]

    def __str__(self):
        return self.fichier


class Page(models.Model):
    class Type(models.TextChoices):
        VIERGE = "vierge", "vierge"
        DACTYLOGRAPHIEE = "dactylographiee", "dactylographiée"
        MIXTE = "mixte", "mixte"
        MANUSCRITE = "manuscrite", "manuscrite"

    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name="pages"
    )
    numero = models.PositiveIntegerField()  # à partir de 1
    type = models.CharField(max_length=15, choices=Type, blank=True)
    # Quart de tour à appliquer pour lire la page droite.
    rotation = models.PositiveSmallIntegerField(
        choices=[(0, "0°"), (90, "90°"), (180, "180°"), (270, "270°")], default=0
    )
    # Page ajoutée à la numérisation (mire, intercalaire), qui n'est pas du cahier.
    service = models.BooleanField(default=False)
    # Page d'ouverture imprimée (couverture de l'association des maires…), qui
    # n'est pas une contribution.
    ouverture = models.BooleanField(default=False)
    # Couche texte du PDF : du bruit sur les pages manuscrites.
    texte = models.TextField(blank=True)

    class Meta:
        ordering = ["document", "numero"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "numero"], name="page_unique_par_document"
            )
        ]

    def __str__(self):
        return f"{self.document} p. {self.numero}"


class Rattachement(models.Model):
    """À partir d'une page, le document est le cahier d'une autre commune.

    Le nom du fichier donne une commune, que les pages de garde contredisent
    parfois : un cahier concaténé à la suite (issue #42), un code faux dès la
    première page, ou une commune absente du nom (`00000`).
    """

    document = models.ForeignKey(
        Document, on_delete=models.CASCADE, related_name="rattachements"
    )
    page_debut = models.PositiveIntegerField()
    # Code INSEE lu sur la page de garde, et la commune de 2019 qu'il désigne.
    code_insee = models.CharField(max_length=6)
    commune = models.ForeignKey(
        Commune,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="rattachements",
    )

    class Meta:
        ordering = ["document", "page_debut"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "page_debut"], name="rattachement_unique_par_page"
            )
        ]

    def __str__(self):
        return f"{self.document} à partir de la p. {self.page_debut}"


class Run(models.Model):
    """Une couche posée sur le corpus : qui l'a produite, comment, quand.

    Un seul run actif par genre : c'est celui que la plateforme sert. Les
    autres restent en base, lisibles et comparables.
    """

    class Genre(models.TextChoices):
        DELIMITATION = "delimitation", "délimitation des contributions"
        TRANSCRIPTION = "transcription", "transcription"
        ANONYMISATION = "anonymisation", "anonymisation"

    genre = models.CharField(max_length=20, choices=Genre)
    libelle = models.CharField(max_length=200)
    auteur = models.CharField(max_length=100)
    # Modèle et paramètres tels qu'appliqués, s'il y en a : une délimitation
    # faite à la main n'en a pas.
    modele = models.CharField(max_length=200, blank=True)
    parametres = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True)
    cree = models.DateTimeField(auto_now_add=True)
    actif = models.BooleanField(default=False)

    class Meta:
        ordering = ["-cree"]
        constraints = [
            models.UniqueConstraint(
                fields=["genre"], condition=Q(actif=True), name="un_run_actif_par_genre"
            )
        ]

    def __str__(self):
        return self.libelle


class Transcription(models.Model):
    """Le texte qu'un run de transcription lit sur une page.

    Une ligne par page et par run : un nouveau modèle de HTR ajoute des lignes
    sans changer le format. La couche texte native reste dans `Page.texte`.
    """

    run = models.ForeignKey(
        Run, on_delete=models.PROTECT, related_name="transcriptions"
    )
    page = models.ForeignKey(
        Page, on_delete=models.CASCADE, related_name="transcriptions"
    )
    texte = models.TextField(blank=True)
    # Confiance du modèle entre 0 et 1, s'il en donne une.
    qualite = models.FloatField(null=True, blank=True)
    # Sorties lourdes (ALTO, images des lignes), hors base : un chemin relatif
    # au dossier du run.
    fichier = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["page", "run"]
        constraints = [
            models.UniqueConstraint(
                fields=["run", "page"], name="transcription_unique_par_run"
            ),
            models.CheckConstraint(
                condition=Q(qualite__gte=0, qualite__lte=1) | Q(qualite__isnull=True),
                name="qualite_entre_0_et_1",
            ),
        ]

    def __str__(self):
        return f"{self.page} ({self.run})"


class ContributionQuerySet(models.QuerySet):
    def montrables(self):
        """Ce que le public peut voir : les contributions publiables du run de
        délimitation actif qui ont un extrait relu."""
        return self.filter(publiable=True, run__actif=True).exclude(extrait="")


class Contribution(models.Model):
    """Ce qu'a écrit une personne, délimité dans un document.

    Elle commence à un point d'une page et finit à un point d'une autre, en
    points PDF dans le repère de la page non tournée, comme les notes de
    l'outil d'annotation. La hauteur seule ne suffit pas : sur une page
    tournée, la hauteur de lecture est une abscisse du PDF ; sur une double
    page, l'abscisse dit de quelle page il s'agit. Une position vide veut dire
    le haut de la page pour le début, le bas pour la fin.

    Une contribution non publiable (contenu haineux ou illicite, ou sans
    contenu : « à écarter » dans l'outil d'annotation) reste délimitée, pour
    mesurer le découpage, mais n'est jamais montrée.
    """

    run = models.ForeignKey(Run, on_delete=models.PROTECT, related_name="contributions")
    document = models.ForeignKey(
        Document, on_delete=models.PROTECT, related_name="contributions"
    )
    rang = models.PositiveIntegerField()  # dans le document, à partir de 1
    page_debut = models.PositiveIntegerField()
    x_debut = models.FloatField(null=True, blank=True)
    y_debut = models.FloatField(null=True, blank=True)
    page_fin = models.PositiveIntegerField()
    x_fin = models.FloatField(null=True, blank=True)
    y_fin = models.FloatField(null=True, blank=True)
    # Ce qui a délimité la contribution : une note de l'outil d'annotation,
    # une règle de découpage…
    origine = models.CharField(max_length=50, blank=True)
    # Le texte, quand une transcription l'a lu. Vide pour le manuscrit non lu.
    texte = models.TextField(blank=True)
    publiable = models.BooleanField(default=True)
    # Le PDF de la contribution seule, caviardé et relu (`panels.selection` dans
    # analyse/) : le seul fichier qu'on peut montrer au public. Vide tant
    # qu'il n'a pas été relu.
    extrait = models.FileField(upload_to="extraits/", blank=True)

    objects = ContributionQuerySet.as_manager()

    class Meta:
        ordering = ["document", "rang"]
        constraints = [
            models.UniqueConstraint(
                fields=["run", "document", "rang"], name="rang_unique_par_run"
            ),
            models.CheckConstraint(
                condition=Q(page_fin__gte=F("page_debut")),
                name="fin_apres_debut",
            ),
        ]

    def __str__(self):
        return f"{self.document} n° {self.rang}"

    @property
    def pages(self):
        return self.document.pages.filter(
            numero__gte=self.page_debut, numero__lte=self.page_fin
        )


class ThematiqueQuerySet(models.QuerySet):
    """Requêtes métier courantes sur la taxonomie à deux niveaux."""

    def themes(self):
        """Les thèmes principaux (sans parent), dans leur ordre d'affichage."""
        return self.filter(parent__isnull=True).order_by("ordre", "nom")

    def sous_thematiques(self):
        """Les sous-thèmes, triés par ordre du thème parent puis ordre propre."""
        return (
            self.filter(parent__isnull=False)
            .select_related("parent")
            .order_by("parent__ordre", "ordre", "nom")
        )

    def avec_sous_thematiques(self):
        """Les thèmes principaux avec leurs sous-thèmes préchargés dans l'ordre."""
        return self.themes().prefetch_related(
            Prefetch(
                "sous_thematiques",
                queryset=Thematique.objects.order_by("ordre", "nom"),
            )
        )


class Thematique(models.Model):
    """Un thème principal ou un sous-thème de la taxonomie de la plateforme.

    La taxonomie est un arbre strict à deux niveaux porté par une table unique :
    - `parent = None` désigne un thème principal ;
    - `parent = <thème>` désigne un sous-thème.

    Ce choix évite toute incohérence entre thème et sous-thème sur les objets
    rattachés (futures `Idee`, `Contribution`, pages Wagtail) tout en permettant
    de classer exceptionnellement un contenu au niveau d'un thème seul.

    Le `slug` est un identifiant métier court, unique et stable (filtres,
    imports idempotents), indépendant des URLs des pages Wagtail qui s'y
    rattacheront par clé relationnelle. L'`ordre` est relatif au parent (de 1
    à N pour les thèmes principaux, et de 1 à M au sein de chaque thème).
    """

    nom = models.CharField(
        max_length=200,
        verbose_name="nom",
        help_text="Intitulé public du thème ou du sous-thème.",
    )
    slug = models.SlugField(
        max_length=100,
        unique=True,
        verbose_name="slug",
        help_text=(
            "Identifiant court et stable (minuscules sans accent, tirets), "
            "utilisé dans les filtres et les imports."
        ),
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="sous_thematiques",
        verbose_name="thème parent",
        help_text=(
            "Laisser vide pour un thème principal ; choisir un thème principal "
            "pour un sous-thème (2 niveaux maximum)."
        ),
    )
    ordre = models.PositiveIntegerField(
        verbose_name="ordre",
        help_text="Ordre d'affichage au sein du même niveau (à partir de 1).",
    )
    description = models.TextField(
        blank=True,
        verbose_name="description",
        help_text="Présentation publique de la thématique, affichée sur le site.",
    )

    objects = ThematiqueQuerySet.as_manager()

    class Meta:
        verbose_name = "thématique"
        verbose_name_plural = "thématiques"
        ordering = ["ordre", "nom"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ordre__gte=1),
                name="thematique_ordre_positif",
            ),
            models.CheckConstraint(
                condition=~Q(parent=F("id")),
                name="thematique_pas_son_propre_parent",
            ),
            # `nulls_distinct=False` impose aussi l'unicité de `ordre` parmi
            # les thèmes principaux (où `parent IS NULL`). `DEFERRED` permet
            # d'échanger deux ordres au sein d'une même transaction.
            models.UniqueConstraint(
                fields=["parent", "ordre"],
                nulls_distinct=False,
                deferrable=models.Deferrable.DEFERRED,
                name="thematique_ordre_unique_par_parent",
            ),
        ]

    def __str__(self):
        if self.parent_id is not None:
            return f"{self.parent.nom} — {self.nom}"
        return self.nom

    @property
    def est_theme(self) -> bool:
        """Indique si la thématique est un thème principal (niveau 1)."""
        return self.parent_id is None

    @property
    def est_sous_theme(self) -> bool:
        """Indique si la thématique est un sous-thème (niveau 2)."""
        return self.parent_id is not None

    @property
    def theme_racine(self) -> Thematique:
        """Retourne le thème principal correspondant (soi-même pour un niveau 1)."""
        return self.parent if self.parent_id is not None else self

    def clean(self):
        super().clean()
        if self.parent_id is None:
            if self.pk is not None and self.idees.exists():
                raise ValidationError(
                    {
                        "parent": (
                            "Un sous-thème auquel des idées sont rattachées ne "
                            "peut pas devenir un thème principal."
                        )
                    }
                )
            return
        if self.pk is not None and self.parent_id == self.pk:
            raise ValidationError(
                {"parent": "Une thématique ne peut pas être son propre parent."}
            )
        if self.parent.parent_id is not None:
            raise ValidationError(
                {
                    "parent": (
                        "La taxonomie est limitée à 2 niveaux : "
                        "un sous-thème ne peut pas être thème parent."
                    )
                }
            )
        if self.pk is not None and self.sous_thematiques.exists():
            raise ValidationError(
                {
                    "parent": (
                        "Un thème qui possède déjà des sous-thèmes ne peut pas "
                        "devenir lui-même un sous-thème."
                    )
                }
            )


class IdeeQuerySet(models.QuerySet):
    """Requêtes métier courantes sur les idées découpées."""

    def solutions(self):
        """Les idées qualifiées comme solutions."""
        return self.filter(type_idee=Idee.TypeIdee.SOLUTION)

    def temoignages(self):
        """Les idées qualifiées comme témoignages."""
        return self.filter(type_idee=Idee.TypeIdee.TEMOIGNAGE)

    def sans_type(self):
        """Les idées dont le type n'a pas encore été renseigné."""
        return self.filter(type_idee="")

    def pretes_a_lemploi(self):
        """Les idées validées éditorialement pour la plateforme et le vote."""
        return self.filter(pret_a_lemploi=True)

    def du_theme(self, theme: Thematique):
        """Les idées rattachées à l'un des sous-thèmes du thème principal donné."""
        return self.filter(sous_theme__parent=theme)

    def avec_relations(self):
        """Précharge la contribution, son document et la thématique complète."""
        return self.select_related(
            "contribution__document",
            "sous_theme__parent",
        )


class Idee(models.Model):
    """Une idée (solution, témoignage…) extraite d'une contribution.

    Chaque idée est rattachée à sa contribution parente et à un sous-thème de
    niveau 2 de la taxonomie `Thematique`. Le `type_idee` peut être laissé vide
    lors de la création initiale, mais doit être renseigné pour passer l'idée
    à `pret_a_lemploi=True`.
    """

    class TypeIdee(models.TextChoices):
        SOLUTION = "solution", "Solution"
        TEMOIGNAGE = "temoignage", "Témoignage"

    contribution = models.ForeignKey(
        Contribution,
        on_delete=models.PROTECT,
        related_name="idees",
        verbose_name="contribution",
        help_text="Contribution anonymisée dont cette idée est extraite.",
    )
    clef = models.PositiveIntegerField(
        null=True,
        blank=True,
        default=None,
        verbose_name="clef",
        help_text=(
            "Numéro optionnel (>= 1) unique au sein d'une même contribution, "
            "utilisé pour les chargements idempotents."
        ),
    )
    type_idee = models.CharField(
        max_length=50,
        choices=TypeIdee,
        blank=True,
        default="",
        verbose_name="type d'idée",
        help_text=(
            "Nature de l'extrait (solution, témoignage…). "
            "Peut être laissé vide lors de la création initiale, mais est "
            "requis pour marquer l'idée prête à l'emploi."
        ),
    )
    texte = models.TextField(
        verbose_name="texte",
        help_text="Texte de l'idée extraite de la contribution.",
    )
    sous_theme = models.ForeignKey(
        Thematique,
        on_delete=models.PROTECT,
        limit_choices_to={"parent__isnull": False},
        related_name="idees",
        verbose_name="sous-thème",
        help_text=(
            "Sous-thème de niveau 2 de la taxonomie que cette idée illustre."
        ),
    )
    pret_a_lemploi = models.BooleanField(
        default=False,
        verbose_name="prêt à l'emploi",
        help_text=(
            "Indique si l'idée est validée pour être présentée sur la "
            "plateforme et proposée au vote."
        ),
    )
    cree_le = models.DateTimeField(
        auto_now_add=True,
        verbose_name="créée le",
        help_text="Date et heure de création de l'idée.",
    )
    modifie_le = models.DateTimeField(
        auto_now=True,
        verbose_name="modifiée le",
        help_text="Date et heure de dernière modification de l'idée.",
    )

    objects = IdeeQuerySet.as_manager()

    class Meta:
        verbose_name = "idée"
        verbose_name_plural = "idées"
        ordering = ["contribution", "clef", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["contribution", "clef"],
                condition=Q(clef__isnull=False),
                name="idee_clef_unique_par_contribution",
            ),
            models.CheckConstraint(
                condition=Q(clef__isnull=True) | Q(clef__gte=1),
                name="idee_clef_positive",
            ),
            models.CheckConstraint(
                condition=Q(type_idee__in=["", "solution", "temoignage"]),
                name="idee_type_valide",
            ),
            models.CheckConstraint(
                condition=Q(pret_a_lemploi=False) | ~Q(type_idee=""),
                name="idee_prete_exige_type",
            ),
            models.CheckConstraint(
                condition=~Q(texte=""),
                name="idee_texte_non_vide",
            ),
        ]

    def __str__(self):
        apercu = self.texte.strip().splitlines()[0] if self.texte.strip() else ""
        if len(apercu) > 60:
            apercu = f"{apercu[:59]}…"
        return f"Idée #{self.pk or 'nouvelle'} — {apercu}"

    @property
    def longueur(self) -> int:
        """Longueur calculée du texte de l'idée (en caractères utiles)."""
        return len(self.texte.strip())

    @property
    def theme(self) -> Thematique:
        """Thème principal parent du sous-thème de l'idée."""
        return self.sous_theme.theme_racine

    @property
    def est_solution(self) -> bool:
        """Indique si l'idée est qualifiée comme solution."""
        return self.type_idee == self.TypeIdee.SOLUTION

    @property
    def est_temoignage(self) -> bool:
        """Indique si l'idée est qualifiée comme témoignage."""
        return self.type_idee == self.TypeIdee.TEMOIGNAGE

    def clean(self):
        super().clean()
        erreurs = {}
        if self.clef is not None and self.clef < 1:
            erreurs["clef"] = "La clef doit être un entier supérieur ou égal à 1."
        if not self.texte or not self.texte.strip():
            erreurs["texte"] = "Le texte de l'idée ne peut pas être vide."
        if self.sous_theme_id is not None and not self.sous_theme.est_sous_theme:
            erreurs["sous_theme"] = (
                "Une idée doit être rattachée à un sous-thème, "
                "et non à un thème principal."
            )
        if self.pret_a_lemploi and not self.type_idee:
            erreurs["pret_a_lemploi"] = (
                "Une idée ne peut pas être marquée prête à l'emploi "
                "tant que son type d'idée n'est pas renseigné."
            )
        if erreurs:
            raise ValidationError(erreurs)
