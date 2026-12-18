# Système de vote des idées (`votes`)

Ce document répond à l'issue [#260](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/260)
et consigne l'étude des options, les arbitrages fonctionnels actés avec les PO
([#213](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/213))
ainsi que l'architecture technique retenue dans Django pour préparer la
décomposition en tâches de développement
([#287](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/287)).

---

## 1. Enjeu et compromis : fluidité vs sincérité

Mettre en place un vote grand public sur une plateforme civique sans création de
compte oblige à arbitrer entre deux exigences opposées :

- **Faible friction (participation maximale) :** un visiteur doit pouvoir voter
  en un clic, enchaîner plusieurs duels en quelques secondes, sans compte ni
  Captcha visuel pénible à chaque vote.
- **Sincérité et sécurité (crédibilité des résultats) :** empêcher les scripts
  et bots de gonfler artificiellement un sous-thème ou une idée, et éviter que
  la mécanique de tirage ou de comptage ne biaise les classements.

Ce compromis dépend de la **nature de la consultation** : notre plateforme
organise une **priorisation citoyenne ouverte** (faire émerger les tendances et
sous-thèmes prioritaires sur un large volume de participants), et non un scrutin
décisionnel certifié de type « 1 personne vérifiée = 1 bulletin ». La stratégie
retenue privilégie donc une **friction minimale** associée à des **garde-fous
invisibles**, à une **détection statistique a posteriori** et à la
**transparence méthodologique** (page dédiée
[#279](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/279)).

### Panorama de trois expériences de référence

| Plateforme | Mécanique de vote | Friction & sécurité | Enseignement retenu pour notre plateforme |
| :--- | :--- | :--- | :--- |
| **[All Our Ideas](https://www.allourideas.org/)**[^1] | **Vote par paires** + option neutre (*« I can't decide »*). Propositions courtes. | Friction quasi nulle (zéro compte). Tirage par algorithme ***catch-up*** (priorité aux paires/idées les moins vues) et classement par **modèle statistique de duels** (famille Bradley-Terry). | Référence directe pour [#214](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/214) et [#216](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/216) : conserver une sortie neutre (*« Aucune des deux »*), équilibrer l'exposition et ne pas classer au simple compteur brut. |
| **[Make.org](https://make.org/)**[^2] | Votes rapides en séquences aléatoires (12 propositions) plafonnées à **140 caractères** (*Pour / Contre / Neutre* + qualificatifs). | Zéro compte obligatoire pour voter. Algorithme de roulement équitable (exposition minimale des nouvelles propositions) et dispositifs anti-trolling / anti-manipulation. | Confirme l'intérêt d'un **plafond de longueur** des textes soumis au vote, d'une exposition équitable et d'une transparence claire sur la méthode. |
| **[Decidim](https://decidim.org/)**[^3] | Votes formels plafonnés sur des propositions. | **Forte sécurité / forte friction** : compte obligatoire et vérification d'identité (recensement, SMS, justificatif). | Contre-exemple utile : niveau nécessaire pour un scrutin formel, mais disproportionné pour notre consultation ouverte de priorisation. |

---

## 2. Arbitrages fonctionnels actés (#213)

Les échanges avec les PO sur [#213](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/213)
(reportés dans [#214](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/214),
[#216](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/216)
et [#217](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/217))
fixent le cadre suivant :

- **Deux points d'entrée :** un widget de duel rapide sur la page d'accueil
  (sans filtres) et une page dédiée `/voter/` (enchaînement des duels, filtre de
  type d'idée, accès au classement global et arrivée depuis une carte d'idée
  [#31](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/31)).
- **Option « Aucune des deux propositions » :** conservée comme un choix
  **« passer / neutre »** (aucun point attribué, paire marquée vue, passage au
  duel suivant).
- **Tirage dynamique et équilibré :** toutes les idées éligibles tournent
  automatiquement (y compris sur la page d'accueil), avec rattrapage progressif
  pour les idées récentes ou peu exposées.
- **Vote strictement inter-sous-thèmes :** un duel oppose toujours deux idées
  appartenant à **deux sous-thèmes distincts** (même `type_idee` : *Solution vs
  Solution* ou *Témoignage vs Témoignage*). En conséquence, il n'y a **pas de
  filtre par sous-thème** sur `/voter/` ; l'entrée sur un sujet précis passe par
  les pages thématiques et le bouton de renvoi d'une idée ([#31](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/31)).
- **Longueur des idées :** pas de champ `cat_longueur` ni de filtre de longueur
  pour les votants. Un **plafond configurable** (`VOTE_IDEE_LONGUEUR_MAX = 250`
  caractères par défaut, *seuil exact à confirmer lors des tests*) filtre
  les idées éligibles au vote afin d'éviter la fatigue cognitive et l'abandon sur
  des textes trop longs.
- **Classement global ([#216](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/216)) :**
  maille **thèmes et sous-thèmes uniquement** en V1 (pas de classement public à
  la maille fine des idées ni de séparation par type dans le TOP N global). Les
  duels restent néanmoins stockés au niveau `Idee` pour couvrir le compteur de
  soutiens ([#31](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/31))
  et préserver l'évolutivité.
- **Bilan personnel ([#215](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/215)) :**
  classé *nice-to-have* / **hors MVP (V2)** ; le modèle `SessionVote` est posé
  dès la V1 pour permettre son activation ultérieure sans refonte.
- **Sécurité ([#217](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/217)) :**
  consultation à faible friction sans compte ni Captcha visuel à chaque clic ;
  garde-fous invisibles, blocage temporaire ou défi renforcé automatique en cas
  de rafale, journalisation dans Django Admin et invalidation réversible par lot
  (pas d'astreinte ni d'alerte temps réel en V1).

---

## 3. Architecture applicative et dépendances Django

La plateforme repose sur **Django 6.1**, **Wagtail 8.1** et **PostgreSQL** sur
Clever Cloud (sans Redis aujourd'hui). La taxonomie officielle compte **6 thèmes
principaux et 64 sous-thèmes** (`thematiques_v1.csv`, voir
[`docs/thematiques.md`](thematiques.md)), et le modèle `Idee` est déjà en place
dans `plateforme/cahiers/models.py` (PR #294 / issue #233).

### Séparation des applications

Le composant de vote est isolé dans une application Django dédiée **`votes`**,
strictement découplée de Wagtail :

```text
territoires  ←  cahiers  ←  votes
                   ↑          ↑
                   └──── cms ─┘
```

- **`cahiers`** ne connaît ni `votes`, ni `cms`/Wagtail.
- **`votes`** dépend uniquement de `cahiers` (`Idee`, `Thematique`) et n'importe
  jamais Wagtail.
- **`cms`** (couche éditoriale Wagtail) s'appuie sur `votes` de manière légère :
  rendu du widget de duel dans `HomePage`, lien vers `/voter/?idee=<id>` sur les
  cartes d'idées ([#31](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/31)),
  et page éditoriale « Processus de vote » ([#279](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/279)).

### Interface avec `cahiers.Idee` (déjà existant)

Le modèle `cahiers.Idee` expose déjà tous les champs nécessaires :
- `contribution` (`ForeignKey(Contribution)`),
- `type_idee` (`"solution"` | `"temoignage"`, garanti non vide si `pret_a_lemploi=True` via la contrainte `idee_prete_exige_type`),
- `sous_theme` (`ForeignKey(Thematique)`, garanti de niveau 2),
- `texte` (`TextField`, non vide) et propriété `longueur`,
- `pret_a_lemploi` (`BooleanField`, QuerySet `Idee.objects.pretes_a_lemploi()`).

Une méthode **`IdeeQuerySet.votables()`** (dans `cahiers/models.py`, ou filtre
centralisé côté `votes`) sélectionne les idées remplissant simultanément :
1. `pret_a_lemploi=True` (ce qui garantit déjà `type_idee != ""` et `sous_theme` de niveau 2) ;
2. `contribution__publiable=True` et `contribution__run__actif=True` *(ou périmètre des contributions publiables retenu en staging/prod)* ;
3. `Length(Trim("texte")) <= settings.VOTE_IDEE_LONGUEUR_MAX` (paramètre configurable dans `config/settings.py`, défaut `250`).

### Structure interne de `plateforme/votes/`

```text
plateforme/votes/
├── models.py          # SessionVote, Duel, CompteurFrequence, IncidentVote
├── tirage.py          # Algorithme catch-up, règles d'appariement, jeton signé
├── classement.py      # TOP N thèmes/sous-thèmes (cache) et soutiens par idée (#31)
├── securite.py        # IP client Clever Cloud, HMAC rotatif, rate-limit SQL, Altcha, honeypot/délai
├── anomalies.py       # Détection statistique d'attaques (pics, régularité, biais, #31)
├── forms.py           # Validation stricte du POST de vote
├── views.py           # /voter/, fragment htmx widget, /voter/resultats/, /voter/altcha-challenge/
├── urls.py            # Namespace "votes"
├── admin.py           # Django Admin (/django-admin/) : IncidentVote, quarantaine par lot SessionVote
├── management/commands/
│   ├── purger_traces_votes.py       # Purge RGPD (ip_hash et compteurs > 24h)
│   └── verifier_anomalies_votes.py  # Audit statistique (manuel V1 -> cron V2)
├── templates/votes/
│   ├── page_vote.html               # Page dédiée /voter/
│   ├── partials/duel_widget.html    # Fragment htmx partagé (HomePage et /voter/)
│   └── resultats.html               # Classement global (#216)
└── tests.py
```

---

## 4. Modèle de données (`votes/models.py`)

Plutôt que d'incrémenter un simple compteur entier (qui détruit le contexte du
duel et interdit toute correction de biais ou invalidation a posteriori), chaque
vote est enregistré comme un **duel complet** — **uniquement lors du `POST`**
(aucune écriture en base au `GET`).

### `SessionVote`
Identifie un navigateur votant anonyme (UUID stocké dans la session Django,
cookie `HttpOnly` / `SameSite=Lax`, `Secure` hors `LOCAL`).
- `id` (`UUIDField`, clé primaire) ;
- `cree_le`, `derniere_activite` (`DateTimeField`) ;
- `altcha_verifie_le` (`DateTimeField`, nullable) — horodatage du dernier défi PoW validé ;
- `valide` (`BooleanField`, `default=True`, indexé) — drapeau de **quarantaine réversible** ;
- `motif_invalidation` (`CharField`, blank).

### `Duel`
Une ligne par duel effectivement soumis :
- `jeton_uuid` (`UUIDField`, `unique=True`) — empêche tout rejeu du même duel ;
- `session_vote` (`ForeignKey(SessionVote, on_delete=PROTECT, related_name="duels")`) ;
- `idee_gauche`, `idee_droite` (`ForeignKey("cahiers.Idee", on_delete=PROTECT)`) ;
- `sous_theme_gauche`, `sous_theme_droite` (`ForeignKey("cahiers.Thematique", on_delete=PROTECT)`) — **dénormalisés et figés au moment du vote** afin de préserver l'historique si une idée change de sous-thème ultérieurement et d'accélérer les requêtes SQL de `#216` ;
- `choix` (`CharField` : `"gauche"` | `"droite"` | `"aucune"`) ;
- `idee_origine` (`ForeignKey("cahiers.Idee", null=True, blank=True, on_delete=SET_NULL)`) — renseigné uniquement lorsque le duel provient du CTA `#31` ;
- `surface` (`CharField` : `"accueil"` | `"page_vote"` | `"carte_idee"`) ;
- `emis_le` (`DateTimeField`) — horodatage extrait du jeton signé ;
- `vote_le` (`DateTimeField`, `auto_now_add=True`) ;
- `duree_ms` (`PositiveIntegerField`) — écart `vote_le - emis_le` (signal anti-bot) ;
- `ip_hash` (`CharField(max_length=64)`, blank) — HMAC-SHA256 avec sel rotatif quotidien, **jamais d'IP en clair**, purgé à J+1 ;
- `valide` (`BooleanField`, `default=True`).

**Contraintes et index PostgreSQL :**
- `CheckConstraint(condition=~Q(idee_gauche=F("idee_droite")))` ;
- `CheckConstraint(condition=~Q(sous_theme_gauche=F("sous_theme_droite")))` *(garantit par construction l'interdiction des duels intra-sous-thèmes)* ;
- Index composites : `(session_vote, vote_le)`, `(ip_hash, vote_le)`, et index partiels `WHERE valide = true` sur `sous_theme_gauche` et `sous_theme_droite`.

### `CompteurFrequence`
Table dédiée au rate-limiting atomique sur PostgreSQL (voir section 7) :
- `cle` (`CharField(max_length=128)`) — ex. `sess:<uuid>:m`, `ip:<hash>:m`, `altcha_used:<hash>` ;
- `fenetre` (`DateTimeField`) — tronquée à la minute ou à l'heure ;
- `nb` (`PositiveIntegerField`, `default=1`) ;
- `UniqueConstraint(fields=["cle", "fenetre"])`, incrémentée atomiquement via `INSERT ... ON CONFLICT (cle, fenetre) DO UPDATE SET nb = nb + 1 RETURNING nb`.

### `IncidentVote`
Journalisation exploitable dans `/django-admin/` :
- `cree_le` (`DateTimeField`, `auto_now_add=True`) ;
- `type_incident` (`"rate_limit"` | `"altcha_echec"` | `"pic_volume"` | `"biais_position"` | `"afflux_idee_31"`) ;
- `gravite` (`"info"` | `"warning"` | `"critique"`) ;
- `details` (`JSONField`, sans donnée personnelle) ;
- `traite` (`BooleanField`, `default=False`).

---

## 5. Algorithme de tirage des paires (`votes/tirage.py`)

### Stratégie *catch-up* (inspirée d'All Our Ideas)

Un tirage purement aléatoire uniforme pénalise durablement les nouvelles idées
ajoutées au fil de la saison. L'algorithme retenu favorise donc les idées ayant
participé au **moins de duels valides** jusqu'ici :

1. **Filtrage du vivier :** `Idee.objects.votables()`, éventuellement filtré par
   `type_idee` (`solution` ou `temoignage`) si l'utilisateur a choisi un type
   sur `/voter/`. Si aucun type n'est imposé, on tire d'abord un `type_idee`
   parmi ceux qui disposent d'au moins deux sous-thèmes éligibles.
2. **Sélection *catch-up* :** on annotera ou précalculera le nombre d'apparitions
   de chaque idée ; on tire la première idée `A` avec une probabilité
   inversement proportionnelle à son nombre d'expositions (ou aléatoirement dans
   la tranche des idées les moins exposées), puis la seconde idée `B` selon la
   même pondération parmi les idées de **même `type_idee`** et de
   **`sous_theme_id != A.sous_theme_id`**.
3. **Déduplication par session :** exclusion des paires non ordonnées `{A, B}`
   déjà votées ou passées (`aucune`) dans la `SessionVote` courante.
4. **Randomisation gauche / droite :** l'ordre `(idee_gauche, idee_droite)` est
   systématiquement tiré au sort (50/50), y compris pour les duels issus de
   `#31`, afin d'éliminer le biais de position.

### Cas particuliers et gestion du `GET` (rechargements de page)

- **Entrée depuis une carte d'idée (`#31`, `/voter/?idee=<id>`) :** vérifie que
  l'idée ciblée est votable, tire un adversaire de même `type_idee` dans un
  **autre sous-thème**, randomise gauche/droite et renseigne `idee_origine`. Un
  garde-fou de session empêche un utilisateur de relancer indéfiniment un duel
  sur la même idée (au-delà d'un petit quota configurable, ex. 3 duels sur la
  même idée par session, on affiche un message informatif et on enchaîne sur un
  duel classique).
- **Zéro écriture en base au `GET` (page d'accueil incluse) :** pour éviter que
  les visites passives et robots d'indexation ne remplissent PostgreSQL, le
  serveur émet un **jeton signé HMAC à durée de vie courte**
  (`django.core.signing.TimestampSigner`, TTL ex. 30 min) embarquant
  `{jeton_uuid, idee_g, idee_d, idee_origine, surface, emis_le}`. La ligne
  `Duel` n'est insérée qu'au `POST`, où la contrainte `UNIQUE(jeton_uuid)`
  garantit l'usage unique.
- **Pool insuffisant ou épuisé :** si le vivier actif contient moins de deux
  sous-thèmes distincts ou que la session a épuisé toutes les paires disponibles,
  l'interface affiche un message clair et un lien vers les résultats (`#216`).

---

## 6. Calcul des classements (`votes/classement.py`, #216)

### Pourquoi ne pas classer au simple compteur brut

Même avec un tirage *catch-up*, toutes les idées et tous les sous-thèmes ne
reçoivent pas exactement le même nombre d'expositions (liens directs `#31`,
partages externes, ajouts progressifs d'idées). Un classement au **nombre brut
de victoires** favoriserait les sous-thèmes les plus exposés plutôt que les plus
soutenus ; à l'inverse, un pourcentage brut `victoires / duels` placerait en
tête un sous-thème ayant gagné `1 / 1` (100 %).

### Formule retenue en V1 (calculable directement en SQL PostgreSQL)

En V1, seuls les duels valides (`Duel.valide=True`, `session_vote.valide=True`)
avec un choix effectif (`choix IN ('gauche', 'droite')`, excluant `aucune`)
entrent dans le calcul :

- Pour chaque sous-thème `s` (et par agrégation pour chaque thème principal) :
  - `V(s)` = nombre de duels gagnés par une idée du sous-thème `s` ;
  - `D(s)` = nombre total de duels décidés où le sous-thème `s` était présent (à gauche ou à droite).
- **Score lissé (Laplace / prior neutre 50 %) :**
  $$\text{score}(s) = \frac{V(s) + \alpha}{D(s) + 2\alpha}$$
  avec un paramètre $\alpha$ configurable (ex. $\alpha = 5$) et un **seuil
  minimal d'apparitions** `VOTE_CLASSEMENT_SEUIL_MIN` (ex. 20 duels) avant
  d'entrer dans le TOP N public.
- **Performance :** les résultats des 6 thèmes et 64 sous-thèmes sont mis en
  cache via `django.core.cache` (`DatabaseCache` sur PostgreSQL en V1, TTL
  configurable ex. 5 minutes).
- **Compteur par idée (`#31`) :** le nombre de victoires d'une idée donnée se
  déduit directement de la table `Duel` (`valide=True`) pour l'affichage sur les
  cartes d'idées si souhaité.
- **Évolution V2 :** la table `Duel` conservant toutes les paires complètes, le
  passage à un modèle statistique **Bradley-Terry** (style *All Our Ideas*,
  calculable via le package `choix` ou un algorithme itératif MM en ~25 lignes
  de Python pur) ne nécessitera aucune modification de schéma.

---

## 7. Sécurité, anti-fraude et conformité RGPD (#217)

Les cahiers citoyens portent sur des **opinions politiques** (données sensibles
au sens de l'article 9 du RGPD, voir [`docs/donnees.md`](donnees.md)). Le
système de protection doit donc être **auto-hébergé, sans traceur tiers hors UE
et sans stockage d'adresse IP en clair**.

### Défense en profondeur (4 couches complémentaires)

| Couche | Menace couverte | Mise en œuvre Django |
| :--- | :--- | :--- |
| **1. Intégrité du duel** | Forge de paires arbitraires, rejeu de requêtes `POST`, CSRF. | `CsrfViewMiddleware`, jeton signé `TimestampSigner` (TTL 30 min), contrainte `UNIQUE(jeton_uuid)` en base, champ *honeypot* caché et délai minimal humain (`duree_ms >= 400 ms`). |
| **2. Rate-limiting multicouche** | Rafales rapides depuis une même session ou une même machine. | Table `CompteurFrequence` (incrément SQL atomique `ON CONFLICT DO UPDATE`) avec double seuil : strict par `session_vote` (ex. `30/min`, `200/h`) et plus tolérant par `ip_hash` (pour ne pas pénaliser les Wi-Fi partagés / CG-NAT). **Réponse graduée :** palier 1 → nouveau défi Altcha renforcé ; palier 2 → HTTP `429` + entrée `IncidentVote`. |
| **3. Anti-bot invisible auto-hébergé ([Altcha](https://altcha.org/))** | Contournement des cookies par création massive de sessions automatisées. | Preuve de travail (*Proof-of-Work* SHA-256) 100 % auto-hébergée via la librairie Python `altcha` + Web Component JS `<altcha-widget>` servi dans nos fichiers statiques (zéro appel tiers, zéro cookie tiers, conforme RGPD). Déclenché **une fois à l'ouverture de la session de vote** (~100–300 ms en *Web Worker*, imperceptible), puis uniquement en escalade si un seuil de fréquence est franchi. **Google reCAPTCHA est écarté.** |
| **4. Analyse statistique & quarantaine** | Bots lents ou distribués sur plusieurs IP/sessions. | Commande `verifier_anomalies_votes` repérant les pics horaires hors norme, la régularité mécanique des `duree_ms`, les biais de position extrêmes (`choix="gauche"` > 95 % sur une session) et les afflux suspects sur un lien `#31`. Neutralisation **réversible** par lot dans `/django-admin/` (`SessionVote.valide = False`), sans jamais effacer les données brutes. |

> [!NOTE]
> **Alerting et absence de serveur mail :** comme documenté dans
> [`docs/administration.md`](administration.md), aucun serveur SMTP n'est
> configuré aujourd'hui (`console.EmailBackend`). En V1, la surveillance passe
> par les logs structurés et la table `IncidentVote` dans `/django-admin/`. Les
> alertes automatiques en V2 privilégieront un webhook Mattermost (ou email si
> un relais SMTP est ajouté).

### Extraction IP derrière Clever Cloud et RGPD

- L'application tourne derrière le reverse proxy Clever Cloud
  (`SECURE_PROXY_SSL_HEADER` dans `plateforme/config/settings.py`). L'IP client
  doit être extraite de façon sûre depuis `X-Forwarded-For` en faisant confiance
  uniquement au nombre de proxys amont attendus (paramètre configurable), afin
  d'empêcher le spoofing d'en-tête.
- **Aucune IP en clair n'est jamais stockée en base ni dans les logs métier :**
  on calcule `ip_hash = HMAC-SHA256(cle_du_jour, ip)` où `cle_du_jour` dérive de
  `SECRET_KEY` et de la date UTC. Le hash permet de détecter une rafale sur la
  journée, puis devient non corrélable le lendemain ; la commande
  `purger_traces_votes` efface en outre les `ip_hash` et les lignes
  `CompteurFrequence` de plus de 24 heures.

### Choix d'infrastructure D1 (100 % PostgreSQL) : limites assumées et trajectoire Redis

Le choix retenu pour la V1 est de rester **100 % PostgreSQL** (sans ajouter
d'add-on Redis sur Clever Cloud ni de second conteneur Docker en local). Ce
choix privilégie la simplicité d'exploitation pour une équipe bénévole, avec des
**limites explicites et assumées** :

1. **Incompatibilité de `django-ratelimit` avec `DatabaseCache` :** le package
   standard `django-ratelimit` s'appuie sur `cache.incr()` atomique, or
   `DatabaseCache` sérialise ses valeurs en `pickle` (base64) et ne supporte pas
   l'incrément SQL atomique sans *race condition* entre workers Gunicorn. C'est
   pourquoi la V1 utilise la table dédiée `CompteurFrequence` (~25 lignes) avec
   `INSERT ... ON CONFLICT DO UPDATE` atomique natif PostgreSQL.
2. **Résilience sous gros flood applicatif :** lors d'une attaque volumétrique
   soutenue, les contrôles de rate-limiting et de défis Altcha sollicitent
   PostgreSQL au lieu d'être absorbés en RAM en amont. C'est largement suffisant
   pour le trafic associatif attendu, mais moins résilient qu'une couche Redis
   sous attaque DDoS applicative.
3. **Purge périodique obligatoire :** contrairement au TTL natif de Redis, les
   entrées expirées de `CompteurFrequence` (et les `ip_hash` > 24 h) doivent
   être purgées par la commande `purger_traces_votes` (tâche planifiée Clever
   Cloud).
4. **Trajectoire de migration V2 :** toute la logique de limitation étant isolée
   dans `votes/securite.py` et le cache TOP N utilisant l'API standard
   `django.core.cache`, activer un add-on **Redis** sur Clever Cloud (pour
   `RedisCache` et `django-ratelimit`) en V2 se fait sans modifier les modèles
   ni les vues.

---

## 8. Front-end et intégration Wagtail

- **Interactivité légère (`django-htmx` + repli HTML natif) :** l'enchaînement
  des duels repose sur un fragment HTML (`votes/partials/duel_widget.html`)
  remplacé via `htmx` à chaque soumission, sans SPA ni framework JS lourd. Un
  `<form method="post">` classique assure un fonctionnement complet même sans
  JavaScript (accessibilité et robustesse).
- **Dépendances Python ajoutées pour la V1 :** uniquement **`altcha`** (librairie
  pure stdlib) et **`django-htmx`** (compatible Django 6.1 et Python 3.14), plus
  les fichiers statiques `htmx.min.js` et `altcha.min.js` servis par WhiteNoise
  (zéro CDN tiers).
- **Intégration dans `cms` :**
  - `HomePage` intègre le widget initial côté serveur (zéro écriture DB, zéro
    latence d'affichage), puis bascule en htmx après le premier clic (avec lien
    vers `/voter/` et `/voter/resultats/`).
  - Les cartes d'idées (`#31`) renvoient simplement vers
    `{% url 'votes:voter' %}?idee={{ idee.pk }}`.
  - La page éditoriale **« Processus de vote »** ([#279](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/279))
    vulgarise ces règles (tirage équilibré, calcul du classement, anonymat et
    RGPD) pour le grand public.

---

## 9. Découpage MVP (V1) vs V2 et pistes pour #287

Ce découpage prépare directement la décomposition en tâches techniques de
l'issue [#287](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/287)
tout en conservant les User Stories PO (`#214`, `#216`, `#217`, `#31`) comme
contrats de recette en `STAGING` :

| Lot | Périmètre technique | Testable en `STAGING` | Issues reliées | Statut cible |
| :--- | :--- | :--- | :--- | :--- |
| **Lot 0 — Cadrage** | Spécification et architecture (`docs/vote.md`). | Rien sur le site *(livrable documentaire et découpage d'issues)*. | `#260`, `#287` | **V1** *(prérequis déjà livrés : `#233` / `#289`–`#291` et `#306`)* |
| **Lot 1a — Modèles `votes`** | App `votes`, `IdeeQuerySet.votables()` (`VOTE_IDEE_LONGUEUR_MAX`), modèles (`SessionVote`, `Duel`, `CompteurFrequence`), admin basique, tests. | Aucun écran public ; migrations appliquées et 3 modèles visibles dans `/django-admin/`. | `#315` *(sous `#314`)* | **V1 (bloquant Lots 1b/1c & 2c)** |
| **Lot 1b — Tirage des paires** | `tirage.py` (*catch-up*, inter-sous-thèmes, déduplication session, `idee_imposee`, `TimestampSigner`), tests unitaires. | Aucun écran public *(logique prouvée par tests unitaires ; parallélisable avec Lot 1c)*. | `#316` *(sous `#314`)* | **V1 (bloquant Lots 2a & 2d)** |
| **Lot 1c — Socle sécurité SQL** | `securite.py` (IP Clever Cloud, `ip_hash` HMAC rotatif, rate-limit SQL atomique, honeypot/délai), commande `purger_traces_votes`, tests unitaires. | Aucun écran public *(logique prouvée par tests unitaires ; parallélisable avec Lot 1b)*. | `#317` *(sous `#314`)* | **V1 (bloquant Lots 2a, 2b & 2d)** |
| **Lot 2a — Interface de vote** | `django-htmx`, page `/voter/` (filtre `type_idee`, option « Aucune des deux », fallback HTML) + intégration du widget sur `cms.HomePage`. | **1re démo PO :** voter et enchaîner les duels sur `/` et `/voter/` (htmx + sans JS), filtrer par type, vérifier les `Duel` et le rate-limit dans `/django-admin/` *(sans `/voter/resultats/`, sans `?idee=`, sans Altcha)*. | `#318` *(sous `#214`, lien `#241`)* | **V1 (MVP)** |
| **Lot 2b — Anti-bot & Admin V1** | Intégration `altcha` (endpoint + widget statique + escalade), modèle `IncidentVote`, `anomalies.py`, commande `verifier_anomalies_votes`, Django Admin (`IncidentVote` + quarantaine `valide=False`). | Protection Altcha silencieuse sur la session + escalade sur rafale ; audit `verifier_anomalies_votes`, suivi `IncidentVote` et quarantaine réversible par lot dans `/django-admin/`. | `#319` *(sous `#217`)* | **V1 (MVP)** |
| **Lot 2c — Classement global** | Service `classement.py` (score lissé thèmes/sous-thèmes + `DatabaseCache`) et vue `/voter/resultats/`. | Page `/voter/resultats/` accessible depuis `/` et `/voter/` : TOP N des thèmes/sous-thèmes mis à jour (hors sessions invalidées en 2b). | `#320` *(sous `#216`)* | **V1 (MVP)** |
| **Lot 2d — Renvoi depuis une idée** | CTA cartes d'idées → `/voter/?idee=<id>`, anti-boucle session, compteur de soutiens par idée. | Clic sur une carte d'idée → duel sur `/voter/?idee=<id>` face à un autre sous-thème, compteur de soutiens mis à jour, anti-boucle session actif. | `#321` *(sous `#31`, lien `#207`/`#276`)* | **V1 (MVP)** |
| **Lot 3 — Transparence** | Page éditoriale Wagtail « Processus de vote ». | Page éditable dans `/admin/` et consultable depuis le parcours de vote et les résultats. | `#279` | **V1 (MVP)** |
| **Lot 4 — Évolutions V2** | Bilan personnel session (`#215`) + passerelle « Passer à l'action » (`#218`), **encart de filtres de ciblage** (1 à 3 thèmes, type, longueur calculée, via composant UI `#311`) + traçabilité du filtre sur `Duel`, scoring Bradley-Terry, cron anomalies + alertes Mattermost, bascule Redis + `django-ratelimit` si charge élevée. | Bilan personnel de session + lien vers `#218`, filtrage réversible des duels sur 1 à 3 thèmes ; enrichissements ops/statistiques selon besoin en production. | `#215`, `#218`, `#311` (`#303`) | **V2 / hors saison** |

*Dès que le **Lot 1a (`#315`)** est fusionné, **1b (`#316`)**, **1c (`#317`)** et **2c (`#320`)** peuvent avancer en parallèle. Une fois le chapeau socle **Lot 1 (`#314`)** terminé, les lots **2a à 2d** peuvent être déployés en `STAGING` de façon incrémentale (par exemple **2a + 2c** en priorité pour offrir rapidement aux PO la boucle complète « voter → consulter le classement »).*

### Précision V2 : encart de filtres de ciblage après le bilan personnel

Le user flow de la **vision produit** prévoit, à la suite du bilan personnel (`#215`, parcours *« Je continue à voter et affine mes priorités »*), un **encart de filtres explicite et réversible** :

- **Comportement UX (sans effet de « bulle ») :** le citoyen peut choisir de cibler **1 à 3 thèmes préférés**, le type d'idée, et *éventuellement une tranche de longueur (calculée dynamiquement sur `Length("texte")`)*. L'encart reste modifiable ou réinitialisable en un clic pour revenir immédiatement à un tirage sur l'ensemble des thèmes.
- **Harmonisation UI transverse (`#303`) :** cet encart s'appuiera sur le composant réutilisable de bandeau de filtres du chantier UI transverse [#311](https://github.com/dataforgoodfr/15-Les-cahiers-pour-decider-et-agir/issues/311), partagé avec les pages d'exploration du site.
- **Compatibilité avec le modèle de vote et vigilance statistique :** filtrer sur 1 à 3 thèmes principaux reste entièrement compatible avec la contrainte `sous_theme_gauche != sous_theme_droite` (64 sous-thèmes répartis sur 6 thèmes). En revanche, lorsqu'un seul thème principal est sélectionné, les duels comparent des sous-thèmes *au sein* de ce thème mais n'expriment aucune préférence *entre thèmes principaux* : la V2 ajoutera donc un champ de traçabilité du filtre thématique actif sur `Duel` (migration simple, tous les duels V1 étant non filtrés thématiquement) afin d'exclure ces duels du classement inter-thèmes.

[^1]: **All Our Ideas** (*Wiki Surveys*, Université de Princeton) : [allourideas.org](https://www.allourideas.org/) et article scientifique fondateur de M. J. Salganik & K. E. C. Levy, *« Wiki Surveys: Open and Quantifiable Social Data Collection »*, PLOS ONE, 2015 ([journals.plos.org](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0123483)).
[^2]: **Make.org** (consultations citoyennes en France) : présentation de la méthodologie sur [about.make.org/fr](https://about.make.org/fr) et dépôts open source sur [gitlab.com/makeorg](https://gitlab.com/makeorg). Make.org ne publie pas le détail technique de ses règles internes anti-bot ou de limitation de fréquence afin d'éviter leur contournement.
[^3]: **Decidim** (plateforme open source de démocratie participative utilisée par les collectivités et budgets participatifs) : [decidim.org](https://decidim.org/).
