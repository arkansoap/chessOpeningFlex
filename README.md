# Chess & Flex

Construire son **répertoire d'ouvertures à partir de ses propres parties**, puis le réviser.

L'app récupère mes parties sur chess.com et Lichess, les fusionne en un arbre de positions, repère
les coups que je répète et qui me coûtent, et m'aide à fixer un coup par position. Elle s'utilise
sur téléphone, tablette et ordinateur, pour un seul joueur. Mise en ligne :
[docs/DEPLOY.md](docs/DEPLOY.md).

## Les écrans

Hors de l'accueil, tout ce qui touche aux ouvertures est regroupé dans le menu **Opening**, sous
les adresses `/opening/…` (les anciennes adresses y renvoient), et la tactique dans le menu
**Tactique**, sous `/tactique/…`.

| Écran | Ce qu'on y fait |
|---|---|
| **Accueil** | Renseigner ses noms d'utilisateur, synchroniser ses parties, importer un PGN, lancer l'analyse Stockfish. |
| **Mes ouvertures** | Parcourir l'arbre de ses parties, position par position : coups joués, fréquence, gains / nulles / défaites, évaluation. Bilan par ouverture. L'étoile ☆ fait d'un coup son coup de répertoire ; mes coups précédents de la ligne y entrent aussi, sans remplacer ceux déjà choisis. Remplacer un coup qui a une suite propose d'abord de déplacer cette ligne vers un autre répertoire, existant ou nouveau. |
| **Mes fuites** | La liste des coups répétés que le moteur juge nettement inférieurs, les plus coûteux d'abord, avec la correction à mettre au répertoire. Une fuite corrigée passe dans l'onglet « Corrigées » ; rejouée en partie après la correction, elle revient en tête comme « rechute ». |
| **Répertoire** | Mes répertoires (créer, renommer, supprimer avec « Gérer »), un à la fois ou tous ensemble : les trous (positions fréquentes sans coup choisi), les dernières parties avec l'endroit où elles quittent le répertoire, mes coups en arbre (ou en liste), d'où une branche se déplace ou se copie vers un autre répertoire, un brouillon tiré de ses parties, l'import / export PGN. |
| **Entraînement** | Répétition espacée : la position s'affiche, on joue son coup. Les coups ratés en partie reviennent d'eux-mêmes. En option, le nom de l'ouverture atteinte sert d'indice. |
| **Exercices** (Tactique) | Les exercices tirés de mes occasions manquées, de mon côté de l'échiquier : je joue, l'adversaire répond seul jusqu'à la fin de la solution. Un mauvais coup est annulé et l'exercice compte comme raté (réessayer ou voir la solution, rejouée coup par coup). Pour un mat, tout coup qui garde un mat forcé est accepté, vérifié par le moteur du navigateur (celui du serveur s'il ne peut pas tourner) ; un mat plus long que la solution est signalé. Révision espacée : réussi, l'exercice revient dans 3 j, 1 sem., 2 sem., 1 mois, 3 mois, 6 mois ; raté, le lendemain. Séries par thème, cadence, à revoir / nouveaux / tous. Ensuite : parcourir la ligne, jouer d'autres coups, « Analyser » avec Stockfish, et rappel de la partie d'origine. |
| **Occasions manquées** (Tactique) | Stockfish passe en revue chaque coup de mes parties, hors bullet, et liste les moments où un coup gagnant (au moins deux pions, ou un mat) m'a échappé alors que le coup adverse venait de me le donner. Chaque occasion est revue plus en profondeur : quand mon coup était le seul bon, ou menait à un mat forcé, elle devient un exercice, avec sa solution (jusqu'à mon dernier coup forcé, ou le mat) et ses thèmes (mat en 1, 2, 3, fourchette, clouage, enfilade, attaque à la découverte, pièce non défendue, promotion) ; sinon la carte dit pourquoi. Triées par ce que le coup joué a coûté, ou par date ; filtres couleur, cadence et exercice. L'analyse de toutes les parties se lance à la main (plusieurs heures, elle reprend où elle s'est arrêtée) ; les nouvelles parties sont ensuite analysées après chaque synchronisation. |

## Principes

- **Tout est indexé par position.** Les 40 premiers demi-coups de chaque partie sont enregistrés
  avec la clé de la position de départ de chaque coup. Deux parties qui arrivent à la même position
  par des ordres de coups différents se rejoignent dans l'arbre.
- **Un répertoire est une table « position → mon coup ».** Les réponses adverses ne sont pas
  stockées : une réponse est *couverte* quand la position qu'elle amène a un coup choisi.
- **Plusieurs répertoires par couleur** (« Blancs agressif », « Anti-Sicilienne »…) : un seul coup
  par position dans un répertoire, des coups différents d'un répertoire à l'autre. Chaque partie
  est suivie avec tous les répertoires de sa couleur et appartient à ceux qui l'ont suivie le plus
  loin. Le même coup dans la même position de deux répertoires n'est révisé qu'une fois.
- **Une fuite** est un coup joué au moins deux fois dans une position, qui perd au moins 5 points
  d'espérance de gain par rapport au meilleur coup du moteur (5 = imprécision, 10 = erreur,
  15 = gaffe — l'échelle de Lichess). Le classement tient compte du nombre de parties.
- **Répétition espacée par coup** : 4 h, 1 j, 3 j, 1 sem., 2 sem., 1 mois, 3 mois, 6 mois. Une
  erreur ramène le coup au départ.

## Stack

- **Backend** : Django 5 + django-ninja (Python 3.12, `uv`), PostgreSQL 16, `python-chess`.
- **Frontend** : React 19 + TypeScript (Vite), TanStack Query, React Router, `react-chessboard`,
  `chess.js`.
- **Moteur** : Stockfish natif côté serveur pour l'analyse en lot, Stockfish WebAssembly dans le
  navigateur pour l'analyse en direct d'une position.
- **Production** : trois conteneurs Docker (Postgres, gunicorn, nginx), un seul port exposé.

```
chessOpeningFlex/
├── backend/        projet Django : config/ et une app par domaine
│   ├── accounts/     connexion à l'app
│   ├── games/        parties, synchro chess.com et Lichess, arbre des positions
│   ├── analysis/     Stockfish côté serveur, fuites
│   ├── repertoire/   répertoire, couverture, entraînement
│   ├── explorer/     vue d'une position, statistiques Lichess
│   └── jobs/         tâches de fond (synchro, analyse) et leur état
├── frontend/       interface React (src/api, src/hooks, src/pages, src/components)
├── scripts/        dev.sh, deploy.sh, db-backup.sh
└── docs/           API.md, DEPLOY.md
```

## Connexion

L'app a son écran de connexion et toute l'API exige une session. Les comptes sont ceux de Django :
il n'y a pas d'inscription, un compte se crée en ligne de commande (`manage.py createsuperuser`).
Les données ne sont pas séparées par compte : l'app est faite pour un seul joueur.

## Démarrage en développement

Prérequis : Docker, [uv](https://docs.astral.sh/uv/), Node 22.

```bash
scripts/dev.sh
```

Le script démarre Postgres (Docker, port 5446), applique les migrations, crée le compte local
`dev` / `dev` si la base n'en a aucun, installe Stockfish et les dépendances au premier lancement,
puis lance Django (8030) et Vite (5175).

- Interface : http://localhost:5175
- Documentation interactive de l'API : http://localhost:8030/api/docs (compte administrateur)
- Admin Django : http://localhost:8030/admin/

Vite relaie `/api` vers Django : le navigateur ne voit qu'une origine. Si le backend écoute
ailleurs : `API_TARGET=http://localhost:8031 npm run dev`.

### Trois largeurs d'écran

L'interface a trois mises en page : téléphone (moins de 700 px), tablette (à partir de 700 px,
l'échiquier à côté de son panneau) et ordinateur (à partir de 1100 px, navigation sur le côté). Sur téléphone et tablette, la barre
du bas montre les parties de l'app (Accueil, Opening) et les pages de la partie ouverte sont des
onglets en haut de l'écran ; sur ordinateur, la barre latérale liste toutes les pages, groupées par
partie.
Tout écran ajouté ou modifié se vérifie à 390, 820 et 1280 px de large.

## Moteur

- **Analyse en lot (serveur).** `backend/scripts/fetch_stockfish.py` installe la version officielle
  de Stockfish dans `backend/.tools/` (fait par `scripts/dev.sh` et par l'image Docker). À défaut,
  le binaire `stockfish` du `PATH` est utilisé, ou celui désigné par `STOCKFISH_PATH`. Sans moteur,
  l'app fonctionne mais « Mes fuites » reste vide.
- **Recherche des tactiques manquées (serveur).** Chaque position de mes parties hors bullet, à
  profondeur 12, par un moteur à part sur un seul cœur. Les évaluations sont gardées partie par
  partie : après un changement de seuils (`backend/tactics/detect.py`),
  `python manage.py rebuild_missed` refait la liste sans relancer le moteur.
- **Exercices tactiques (serveur).** Chaque occasion manquée est rejouée à profondeur 16 avec les
  deux meilleurs coups à chaque étape (`backend/tactics/puzzle.py`) : l'exercice continue tant que
  mon coup est le seul bon (environ un pion et demi d'écart) et s'arrête après mon dernier coup
  forcé, au plus 8 coups. Un mat forcé est toujours un exercice, même s'il y a plusieurs façons
  de mater : la solution est la ligne la plus courte du moteur. Les thèmes sont lus sur la solution et la suite
  du moteur (`backend/tactics/themes.py`).
- **Analyse en direct (navigateur).** Onglet « Moteur » de Mes ouvertures. La version
  multi-thread demande une page isolée (en-têtes `Cross-Origin-Opener-Policy` et
  `Cross-Origin-Embedder-Policy`, posés par Vite en développement et par nginx en production) ;
  sinon la version mono-thread prend le relais.

## Statistiques Lichess

L'onglet « Lichess » de Mes ouvertures montre ce que jouent les joueurs de mon niveau. L'explorateur
d'ouvertures de Lichess exige une requête authentifiée : créer un jeton personnel sur
https://lichess.org/account/oauth/token (aucune permission à cocher) et le placer dans
`LICHESS_TOKEN` (fichier `.env`). Sans jeton, l'onglet l'indique et le reste de l'app n'est pas affecté.

## Variables d'environnement

Elles se placent dans `.env` à la racine (modèle : `.env.example`), lu par Django et par
`docker compose`.

| Variable | Défaut | Rôle |
|---|---|---|
| `DATABASE_URL` | base de développement, port 5446 | Base PostgreSQL. Fixée par `docker-compose.prod.yml` en production. |
| `POSTGRES_PASSWORD` | `chess` | Mot de passe de la base (généré par `scripts/deploy.sh` en production). |
| `DJANGO_SECRET_KEY` | clé de développement | Clé de signature des sessions. |
| `DJANGO_DEBUG` | `1` | `0` en production. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Noms de domaine servis. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | aucun | Origine publique, par exemple `https://echecs.exemple.org`. |
| `WEB_PORT` | `8021` | Port de la machine où écoute nginx en production. |
| `STOCKFISH_PATH` | recherche automatique | Binaire Stockfish pour l'analyse en lot. |
| `ANALYSIS_DEPTH` | `16` | Profondeur de l'analyse en lot. |
| `ANALYSIS_THREADS` | `4` (`1` en production) | Threads du moteur. |
| `ANALYSIS_HASH_MB` | `128` | Mémoire de la table de hachage du moteur. |
| `TACTICS_DEPTH` | `12` | Profondeur de la recherche des tactiques manquées. |
| `TACTICS_THREADS` | `1` | Threads du moteur de cette recherche. |
| `TACTICS_HASH_MB` | `64` | Sa table de hachage. |
| `TACTICS_VERIFY_DEPTH` | `16` | Profondeur de la vérification qui fait d'une occasion manquée un exercice. |
| `TACTICS_AUTO_SCAN_MAX` | `50` | Après une synchronisation, les parties en attente sont analysées d'elles-mêmes s'il n'y en a pas plus que ça (`0` : jamais). |
| `MAX_INDEXED_PLIES` | `40` | Demi-coups indexés par partie dans l'arbre. |
| `MAX_ANALYSED_PLIES` | `30` | Profondeur maximale des positions analysées. |
| `LICHESS_TOKEN` | aucun | Jeton pour les statistiques Lichess (et un import Lichess plus rapide). |

## Tests

```bash
cd backend && uv run pytest && uv run ruff check .     # la base de développement doit tourner
cd frontend && npm run lint && npm run build           # lint, typage et build
```

## Migrations

Le schéma est géré par les migrations de Django. Après une modification des modèles :

```bash
cd backend
uv run python manage.py makemigrations
uv run python manage.py migrate
```

En production elles passent pendant `scripts/deploy.sh`, avant le redémarrage.

## Licence

Ce projet est distribué sous licence [MIT](LICENSE). Stockfish (GPL-3.0) et les noms d'ouvertures
(CC0) restent soumis à leurs propres conditions : voir [THIRD-PARTY.md](THIRD-PARTY.md).
