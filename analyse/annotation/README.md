# Annotation des cahiers

Outil d'annotation pour la chaîne de traitement du texte : on y pose, sur
les pages, les vérités terrain qui mesurent et corrigent les analyses
(débuts de contributions, données personnelles), et on y revoit les listes
qu'elles produisent. Ce n'est pas l'outil de consultation des cahiers du
backend (`backend/gradio_app`).

```bash
uv run python -m annotation
```

Ouvre http://127.0.0.1:8765 dans le navigateur. Le serveur n'écoute que sur
la machine : les pages, les notes et les listes ne la quittent pas.

## Ce qu'on peut faire

- **Feuilleter un cahier** : chercher par nom de fichier ou code INSEE, page
  par page, zoom, vignettes de toutes les pages avec leur type (D
  dactylographiée, M manuscrite, MD mixte, V vierge ; les pages de service
  sont pâlies).
- **Noter sur la page**, sans formulaire : un clic pose un début de
  contribution, un clic droit (ou Ctrl+clic, au pavé tactile) une fin, un glisser caviarde la zone (note de
  l'étiquette de donnée personnelle choisie, bloc de coordonnées sinon).
  La note s'enregistre aussitôt et reste choisie (halo jaune) : Suppr l'annule.
  Couleurs : vert pour un début, rose pour une fin, noir pour une zone
  caviardée à l'export (données personnelles et signature). Un clic
  sur une note l'ouvre pour changer son étiquette ou son texte. Chaque note a
  une étiquette et un texte libre ; la position est gardée en points PDF. Étiquettes de structure (début et fin de
  contribution, date, signature) et de données personnelles (nom, prénom,
  adresse, courriel, téléphone, autre donnée identifiante, bloc de
  coordonnées), à encadrer d'un
  rectangle : ce sera la référence de l'anonymisation (#7). Ne pas recopier
  la donnée dans le texte de la note. Une note ouverte se déplace en la glissant, et
  se redimensionne par les poignées de ses coins.
- **Contours des contributions** : une fois sa fin notée, chaque contribution
  est entourée de pointillés, comme `panels.selection` la découpe ; un côté proche du
  bord colle à la page. Un clic sur une arête y ajoute un sommet, qu'on glisse
  aussitôt : le contour devient un polygone, gardé au carnet pour cette page,
  et l'export grise tout ce qui en sort. Un sommet se glisse, un double-clic
  le retire ; Maj+glisser une arête la déplace tout entière, pour écarter
  d'un geste un bout de la page voisine ; Alt+clic sur une arête rend le
  rectangle. Sans polygone, l'export suit aussi les côtés du rectangle.
- **Faire défiler le cahier** : les pages se suivent les unes sous les autres ;
  la page courante (panneau de droite, statut, vignette) est celle qui occupe
  le haut de la vue, ou la dernière cliquée.
  Les pages vierges (typage ou type vérifié) sont masquées du défilement,
  sauf si la case « Pages vierges » est cochée ; leur vignette reste, et un
  clic dessus les affiche.
- **Pivoter l'affichage** d'un quart de tour (`t`), page par page, pour lire
  une page numérisée de travers. Les notes restent justes : elles sont
  gardées dans le repère du PDF. La rotation est gardée dans le carnet : elle
  donne l'ordre de lecture des notes de la page (`panels.selection`).
- **Voir les métadonnées de la page**, à droite : son typage (type, encre,
  qualité, mots, page de service) et ce que les analyses y ont détecté
  (`corpus.orientation`, `corpus.manquantes`, `corpus.concatenes`, inventaire), lus dans `data/`.
- **Qualifier la page** : ses problèmes (tournée, ordre des pages, page
  manquante, illisible, coupée, doublon, à écarter) arrivent cochés d'avance quand une
  analyse les a détectés, avec la mention « détecté » ; décocher un faux
  positif est gardé. Le type arrive rempli par le typage : le corriger au
  besoin ; une page marquée vue sans correction confirme son typage. Une page
  à problème porte ⚠ dans les vignettes, un type corrigé ✓. « À écarter »
  met de côté un contenu qu'on ne publie pas au nom de l'association
  (propos haineux ou illicites) : `panels.selection` ne l'exporte pas.
- **Écrire des remarques libres** sur la page ou sur le cahier.
- **Afficher la couche texte** (« Texte OCR ») : les cadres des lignes
  reconnues par l'OCR du versement ; survoler une ligne montre son texte.
- **Marquer une page** vue ou à revoir. Une page vue est une page dont toutes
  les notes de la tâche ont été posées : c'est elle qui compte dans les
  mesures. Le statut vaut pour la tâche de la liste ouverte (« contributions »,
  « anonymisation » ou « masquage ») : une page relue pour les données personnelles reste
  à relire pour les débuts de contribution. Hors liste, il vaut pour toutes.
  Par défaut (case « Vue au défilement »), une page dépassée en défilant vers
  le bas est marquée vue, sauf si elle a déjà un statut. La dernière page,
  qu'on ne dépasse jamais, l'est quand on quitte le cahier (autre cahier,
  onglet fermé) alors qu'elle est affichée ; sinon, un rappel s'affiche en y
  arrivant et le bouton « Vue » clignote. Dans la liste « selection », c'est elle qui dit que le
  cahier est délimité.
- **Revoir une liste** : les modules d'analyse écrivent des listes de pages,
  avec leurs repérages en pointillés orange. On les parcourt une à une ; `a`
  accepte les repérages de la page comme notes.
- **Relire à l'envers une liste à masquer** (données personnelles) : chaque
  repérage arrive caché sous un voile sombre, car dans le doute on cache. Un
  clic sur une fausse alerte la rétablit (cadre vert « rétabli »), un second
  clic la recache ; `m` montre ou cache les repérages pour lire dessous. Les
  données oubliées s'encadrent d'un glisser : le rectangle devient tout de
  suite une note de l'étiquette courante, sans formulaire. Les touches 1 à 7
  y choisissent la donnée personnelle (1 nom… 6 autre donnée identifiante,
  comme un identifiant indirect, 7 bloc de coordonnées, qui réunit nom,
  adresse, téléphone… d'un seul rectangle) ;
  sur une note ouverte, elles changent son étiquette, et Suppr l'efface.

- **Transcrire les pages d'un étalon HTR** (`docs/htr.md`) : une liste en
  mode « transcrire » montre, à droite, une grande zone de texte où écrire
  la page entière, sans repérages ni couche texte, pour une lecture
  indépendante. Elle suit l'élément de la liste, pas la page en vue : on
  fait défiler l'image sans changer de page transcrite. Le texte
  s'enregistre en tapant ; Échap sort de la zone, `v` marque la page vue et
  passe à la suivante. La liste se fait à partir des images de l'étalon, et
  les transcriptions s'y exportent à côté, sous le nom du transcripteur :

  ```bash
  uv run python -m annotation.transcriptions liste ../../dole
  uv run python -m annotation.transcriptions exporter ../../dole --transcripteur hugo
  ```

- **Juger des paires de propositions** (http://127.0.0.1:8765/paires) :
  deux propositions de l'édition Chabin côte à côte (sortie de
  `python -m classement.paires`), à juger « même proposition », « même sujet, mesure
  différente », « sans rapport » ou « pas une proposition » (touches 1 à 4 ;
  Suppr retire le jugement, `n` va à la prochaine paire à faire). Chacun
  juge seul, sous son prénom, sans voir la tranche, la similarité ni les
  jugements des autres. En mode « Adjuger », un troisième annotateur tranche
  les paires où les deux premiers ne sont pas d'accord.
  `uv run python -m classement.paires.accord` donne l'accord (kappa de Cohen) ; il lit
  plusieurs journaux si chacun a annoté sur sa machine.

- **Cocher les sous-thèmes des propositions** (http://127.0.0.1:8765/themes) :
  les propositions de contributions de l'édition Chabin (sortie de
  `python -m classement.themes.revue`), une à une. La proposition est
  surlignée dans sa contribution entière, avec ses intitulés, et sur la page
  de l'édition, à côté. On coche dans toute la grille les sous-thèmes qu'elle
  traite (le filtre, `/`, trouve un sous-thème ; Entrée y coche le premier),
  `c` la signale mal coupée, puis Entrée enregistre et passe à la suivante ;
  aucune case cochée veut dire qu'aucun n'est traité. Un clic sur une autre
  proposition de la contribution y va. Chacun annote seul, sous son prénom,
  sans voir ce qu'ont repéré les mots-clés ou un LLM.
  `uv run python -m classement.themes.accord` donne l'accord des annotateurs
  et la justesse de chaque méthode, par proposition et par contribution.

Raccourcis : ← → page, n p élément de liste, v vue puis élément suivant, r à
revoir, + − 0 zoom, t pivoter, 1 à 9 étiquette, a accepter les repérages,
m montrer ou cacher les repérages, Suppr supprimer la note ouverte, Échap
annuler, Ctrl+Entrée enregistrer la
note. Les chiffres se tapent sans Maj, même sur un clavier AZERTY (& pour 1).

## Les données

Tout reste dans `data/annotation/`, hors de git :

- `notes.jsonl` : le carnet, en ajout seul (`carnet.py`). Le texte des notes
  et les remarques peuvent citer le cahier ; les analyses n'en lisent que les
  positions, les étiquettes et les qualifications sans remarques
  (`Carnet.positions`, `Carnet.qualifications(remarques=False)`). Les
  transcriptions (`Carnet.transcriptions`) citent le cahier entier.
- `classement.paires.jsonl` : les jugements des paires (`classement.paires.py`), en ajout seul.
- `themes.jsonl` : les sous-thèmes cochés des propositions (`annotation.themes`), en ajout seul.
- `listes/*.json` : les listes à revoir (`listes.py`), qui ne contiennent que
  des positions, des étiquettes et des commentaires sur la méthode. Une liste
  « à masquer » identifie chaque repérage ; ses rétablissements vont au
  carnet (`Carnet.retablir`).

Un module écrit une liste avec `annotation.listes.ecrire` (format dans la
docstring de `listes.py`).

## En ligne

Pour les bénévoles, les paires et les sous-thèmes sont servis en ligne, sur
Clever Cloud (application `annotation`). Seuls ces deux écrans sont servis :
ils ne montrent que l'édition Chabin. La vue des cahiers, le carnet et les
listes répondent 404.

```bash
ANNOTATEURS="jeton:Prénom,jeton:Prénom" PORT=9000 \
  uv run python -m annotation --en-ligne --dossier JOURNAUX \
  --paires JOURNAUX/entrees/paires.csv --themes JOURNAUX/entrees/revue.csv \
  --chabin JOURNAUX/entrees/chabin
```

- Chaque annotateur reçoit son lien, `/paires?j=JETON` ou `/themes?j=JETON`.
  Le prénom vient du jeton, jamais de la page ; sans jeton connu, le serveur
  refuse (403). Un jeton fait au moins 16 caractères.
- `JOURNAUX` est un FS Bucket monté sur l'application : les journaux y
  survivent aux redéploiements. Une seule instance, car le verrou des
  journaux est propre au processus.
- Les réponses se récupèrent par FTP sur le FS Bucket, puis se lisent comme
  en local (`classement.paires.accord`, `classement.themes.accord`).

## En équipe

Pour l'équipe, tout l'outil est servi sur Clever Cloud (application
`annotation-equipe`), derrière l'authentification HTTP du proxy Clever
(`CC_HTTP_BASIC_AUTH`). Aucune donnée n'est servie sans identifiant.

```bash
PORT=9000 uv run python -m annotation --equipe --dossier JOURNAUX \
  --versement VERSEMENT --typage TYPAGE --donnees DONNEES
```

- `--equipe` écoute sur `0.0.0.0:PORT`, sans ouvrir de navigateur. Il sert
  tout l'outil : les cahiers, le carnet, les listes et les images.
- L'application ne fait pas d'authentification elle-même : le proxy Clever
  refuse les requêtes sans identifiant avant qu'elles n'arrivent.
- Une seule instance, comme pour `--en-ligne` : le verrou du carnet est
  propre au processus. Le carnet et les listes sont sur un FS Bucket pour
  survivre aux redéploiements.
