# Introduction

Le répertoire `plateforme` contient le code de la **plateforme** que nous
construisons avec [Décider et Agir](https://www.decider-agir.fr/).

Au 11 novembre 2026, une grande partie de ce code reprend des éléments du
Proof of Concept [cahiers doléances](https://github.com/dataforgoodfr/cahier_doleances)
réalisé durant l'été 2026 par Data for Good. **Ce code sera progressivement remanié afin
de ne conserver que les éléments nécessaires à la plateforme, en supprimant les parties
qui traitent de l'extraction des données des cahiers.**

Notre plateforme est développé en utilisant le framework [Django](https://docs.djangoproject.com/fr/6.1/).
Nous serons probablement appelé à faire aussi appel à un peu de Javascript pour le frontend.
Nous pensons pour cela à utiliser [htmx](https://htmx.org/), ce que nous analyserons plus en détail au cours du projet.

# Pour bien démarrer

## Les prérequis

- Si vous avez besoin de (mieux) connaître Django,
  ce [tuto](https://docs.djangoproject.com/fr/6.1/intro/tutorial01/) est parfait.
- Il est nécessaire que vous installiez [uv](https://docs.astral.sh/uv/),
  le gestionnaire de dépendances Python utilisé par Data for Good.
- Il vous faudra aussi installer [Docker](https://www.docker.com/get-started/).
  En particulier pour faire fonctionner simplement [Postgresql](https://www.postgresql.org/).

## Et maintenant... c'est parti !

Ouvrez un terminal dans le répertoire `plateforme`.

Lancez la base de données PostgreSQL avec Docker Compose :

```sh
docker compose up -d
```

(ou directement via `docker run -d --name pg-cahiers -e POSTGRES_PASSWORD=cahiers -e POSTGRES_DB=cahiers -p 5432:5432 postgres:18`, puis `docker start pg-cahiers` les fois suivantes).

Créez votre fichier `.env` local à partir du modèle, puis lancez l'application :

```sh
cp .env.example .env
uv sync # Installe les dépendances Python sur votre machine.
DJANGO_ENV=LOCAL bash scripts/pre_run.sh # migrate + communes 2019 + jeu d'essai (extraits Chabin, thématiques, idées).
uv run python manage.py createsuperuser # Crée un superutilisateur.
uv run python manage.py runserver
```

Le site sur http://localhost:8000/ est accessible.
La console d'administration de Django est disponible sur http://localhost:8000/admin/.

Pour lancer les tests : `uv run python manage.py test`.

Pour toute question, rendez-vous
sur [Mattermost 15: Cahiers D&A Dev](https://mattermost.services.dataforgood.fr/data-for-good/channels/15-cahiers-da-dev).

# Modèles Django

*Au 11 décembre 2026*, les modèles du POC y sont repris un à un. Cela évoluera. Pour l'instant :

- `territoires` : régions, départements et communes **au 1er janvier 2019**,
  le millésime des codes INSEE des cahiers. Communes déléguées, associées et
  arrondissements y sont rattachés à leur commune parente ; le découpage actuel
  n'est qu'une annotation (`code_courant`, `nom_courant`). Chargés
  automatiquement par `scripts/pre_run.sh` via `uv run python manage.py
  charger_communes`, depuis l'archive consolidée embarquée
  `territoires/data/territoires_2019.json.gz` (no-op si déjà en base ;
  `--forcer` pour recharger, `--sources-publiques` / `--exporter` pour lire ou
  régénérer depuis l'INSEE — COG 2019, populations municipales 2017 — et
  geo.api.gouv.fr — centres actuels). Sources sous Licence Ouverte : toute
  publication porte « Source : Insee » et « Source : IGN ». Mayotte n'a pas de
  population légale 2017.
- `cahiers` : les documents du versement (cahiers, courriers, comptes rendus),
  leurs pages, et les contributions qu'on y délimite. Document et pages sont
  la provenance, jamais réécrite ; une délimitation est une couche, rattachée
  à un run, et plusieurs coexistent. Les contributions sont délimitées sur
  l'image, en points PDF, comme dans l'outil d'annotation d'`analyse/`.
  Les cahiers citoyens et leurs pages sont chargés par
  `uv run python manage.py charger_corpus`, depuis les sorties d'`analyse/`
  (`--analyse`, par défaut `../analyse/data`) : type, rotation, pages de
  service et d'ouverture, rattachements à une autre commune. Les types et
  rotations vérifiés dans l'outil d'annotation l'emportent sur les mesures.
  Les contributions délimitées à la main (sortie de `python -m decoupage.delimitation`
  dans `analyse/`) sont chargées par `uv run python manage.py
  charger_contributions`, sous un run de délimitation « à la main » : un
  début et une fin en (page, x, y), et `publiable` à faux pour ce qui est « à
  écarter », jamais montré.
  Leur extrait, le PDF de la contribution seule caviardé et relu (sortie de
  `python -m panels.selection`), est rattaché par `uv run python manage.py
  charger_extraits` : c'est le seul fichier que le public voit. La page
  d'accueil en tire une au sort (#30), parmi les contributions publiables du
  run actif qui ont un extrait ; le PDF d'un cahier n'a aucune adresse
  publique.
  Les contributions de l'édition de Marie-Anne Chabin (Charente-Maritime)
  sont chargées par `uv run python manage.py charger_chabin`, sous un run de
  délimitation « édition Chabin », jamais activé : celles, dactylographiées
  ou courriels, dont `python -m decoupage.chabin` retrouve le début dans l'OCR du scan,
  avec leur texte anonymisé par l'édition. Les manuscrits, sans position, ne
  sont pas chargés.
  Les thématiques (taxonomie à deux niveaux : thèmes principaux et sous-thèmes,
  voir [`docs/thematiques.md`](../docs/thematiques.md)) sont chargées de façon
  idempotente par `uv run python manage.py charger_thematiques` (qui s'appuie
  sur `cahiers/chargement.py`). Par défaut, la commande charge la taxonomie
  officielle `cahiers/data/thematiques_v1.csv` dans tous les environnements
  (`--fichier` permet de charger un autre CSV). Les descriptions déjà
  renseignées en base sont préservées par défaut (utiliser
  `--ecraser-descriptions` pour les remplacer).
  Dans Wagtail (`/admin/`), les thématiques sont exposées en Snippet
  (« Thématiques ») : les éditeurs disposant des permissions `view_thematique`
  et `change_thematique` peuvent y modifier la `description` publique sans
  altérer la structure figée (`nom`, `parent`, `slug`, `ordre`). En `LOCAL` et
  `STAGING`, un aperçu provisoire est consultable sur `/thematiques/`.
  Les idées découpées (`Idee`) peuvent être chargées de façon idempotente
  (clé `(contribution, clef)`) par `uv run python manage.py charger_idees`
  (qui s'appuie sur `cahiers/chargement.py`). En `LOCAL` et `STAGING`, la
  commande charge par défaut le jeu d'essai `cahiers/data/idees_mock.json`
  (extraits issus des contributions Chabin) ; en `PROD`, `--fichier` est
  obligatoire. Par défaut, les idées déjà présentes en base sont préservées
  (utiliser `--ecraser-existantes` pour les réinitialiser depuis le JSON).

## La charte graphique

Les pages publiques suivent la charte des Cahiers (APE Studio, V.01 du
12 octobre 2026) : couleurs en variables et composants dans
`cahiers/static/cahiers/charte.css`, gabarit commun
`cahiers/templates/cahiers/base.html`. La police de la charte n'a pas encore
de licence : Sofia Sans Condensed (licence OFL, réduite au latin) la remplace,
et se change dans `charte.css` seulement. Le logo attend ses fichiers SVG ;
un logotype en texte tient sa place.

## La table des pages

Le format commun de la chaîne texte
([#16](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/16)) :
les étapes lisent ces tables, pas les PDF. PostgreSQL fait référence.

| Table           | Une ligne par                          | Contenu                                                                                                                 |
|-----------------|----------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| `Document`      | fichier du versement                   | catégorie, commune du nom de fichier, date de dépôt, nombre de pages                                                    |
| `Rattachement`  | changement de commune dans un document | page à partir de laquelle le cahier est celui d'une autre commune (#42)                                                 |
| `Page`          | page                                   | type (vierge, dactylographiée, mixte, manuscrite), rotation, page de service ou d'ouverture, couche texte native du PDF |
| `Run`           | couche produite                        | genre, auteur, modèle et paramètres ; un seul actif par genre                                                           |
| `Transcription` | page et run de transcription           | texte, qualité entre 0 et 1, chemin des sorties lourdes (ALTO, images) hors base                                        |
| `Contribution`  | contribution et run de délimitation    | de (page, x, y) à (page, x, y), en points PDF ; publiable ou non ; texte s'il a été lu                                  |
| `Thematique`    | thème principal ou sous-thème          | taxonomie à 2 niveaux stricts (`parent` nullable), `slug` stable unique, `ordre` relatif au parent, `description` publique |
| `Idee`          | idée extraite d'une contribution       | lien vers `Contribution` et sous-thème `Thematique`, `clef` optionnelle unique par contribution, texte brut, `type_idee` (`solution` / `temoignage`, optionnel au départ), `pret_a_lemploi`, `longueur` calculée |

Le fichier PDF (`CC_01000_190304_01053_MD_15462.pdf`) et le numéro de page,
à partir de 1, désignent une page partout, dans `analyse/` comme ici.

Chaque étape écrit sous un run de son genre, sans toucher aux couches des
autres runs : une transcription par HTR ajoute des `Transcription`, un
découpage automatique des `Contribution`. Le document et ses pages ne sont
jamais réécrits ; seuls les attributs mesurés par `analyse/` (type, rotation,
service, ouverture) y sont reportés.

## En local (`DJANGO_ENV=LOCAL`)

Il faut un PostgreSQL. Avec Docker Compose (ou Podman) :

```sh
docker compose up -d
```

Puis :

```sh
cp .env.example .env
uv sync
DJANGO_ENV=LOCAL bash scripts/pre_run.sh  # migrate + communes 2019 + extraits Chabin + thématiques + idées (jeu d'essai)
uv run python manage.py charger_corpus  # si les sorties d'analyse/ sont là
uv run python manage.py charger_contributions  # après python -m decoupage.delimitation
uv run python manage.py charger_extraits  # après python -m panels.selection
uv run python manage.py charger_chabin  # après python -m decoupage.chabin
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

L'administration est sur <http://localhost:8000/admin/>.

Les tests : `uv run python manage.py test`.

## Déploiement sur Clever Cloud (`STAGING` et `PROD`)

Le plan complet est dans [`docs/deploiement.md`](../docs/deploiement.md).

### Déploiement manuel — `deploy_env.sh`

`plateforme/deploy_env.sh` provisionne un environnement de bout en bout :
liaison de l'app et des add-ons, Force HTTPS, variables d'environnement,
domaine et `clever deploy`. Idempotent et relançable. Les hooks Clever Cloud
(`CC_POST_BUILD_HOOK`, `CC_PRE_RUN_HOOK`) pointent vers les scripts versionnés
`plateforme/scripts/post_build.sh` et `pre_run.sh` (qui exécute migrations,
chargement des communes 2019, initialisation de l'admin et — hors `PROD` — les
jeux d'essai). Pré-requis : `clever login`.

Depuis `plateforme/` :

```sh
export CLEVER_APP_ID="app_…"        # id de l'application Clever Cloud
export DJANGO_SECRET_KEY="$(uv run python -c 'from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())')" # secret key générée par Django ; possible de la récupérer depuis les env vars Github également
export DJANGO_SUPERUSER_PASSWORD="…"
./deploy_env.sh staging              # ou prod
```

Le `case` du script porte les valeurs propres à chaque environnement (domaine,
bucket, add-ons) ; les secrets restent des variables d'environnement, jamais
dans git.

### Déploiement continu — `.github/workflows/deploy.yaml`

Le workflow `deploy` déploie le STAGING à chaque push sur `main` qui touche
`plateforme/` (ou le workflow lui-même), et permet un déploiement manuel
(`workflow_dispatch`) vers `staging` ou `production`. Il exécute `clever link`
puis `clever deploy --same-commit-policy rebuild`, suivi d'un smoke test HTTP.

### Variables et secrets dans GitHub

À définir dans **Settings → Environments → `staging`** (et `production`) :

- **Secrets** : `CLEVER_TOKEN`, `CLEVER_SECRET` (identifiants Clever Cloud ; ils
  expirent — voir `clever profile`).
- **Variables** : `CLEVER_APP_ID`, `CLEVER_STAGING_URL` (nom d'hôte, sans
  `https://`).

Les variables Django ne sont **pas** utilisées par le workflow : elles vivent
sur Clever Cloud (posées par `deploy_env.sh`). Elles seront tout de même disponibles dans
l'environnement GitHub pour pouvoir relancer `deploy_env.sh` avec les valeurs
existantes : `DJANGO_ALLOWED_HOSTS`, `CELLAR_BUCKET` en variables, et
`DJANGO_SECRET_KEY`, `DJANGO_SUPERUSER_PASSWORD` en secrets.

`POSTGRESQL_ADDON_URI` et `CELLAR_ADDON_*` sont injectées par les add-ons Clever
Cloud, jamais stockées dans GitHub.
