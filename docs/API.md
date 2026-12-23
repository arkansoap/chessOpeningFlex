# API — ChessOpeningFlex

Base : `/api`. Réponses en JSON. Le détail des paramètres est dans la documentation interactive
générée par django-ninja, `/api/docs`, réservée au compte administrateur.

## Connexion

Toute l'API exige une session, sauf `/health`, `/auth/me` et `/auth/login`. Sans session, la
réponse est `401 {"detail": "Connexion requise."}`.

| Route | Rôle |
|---|---|
| `GET /auth/me` | `{"authenticated": true, "username": "..."}`. Pose le cookie `chess_csrftoken` et prolonge la session. |
| `POST /auth/login` | `{"username": "...", "password": "..."}`. `400` si les identifiants sont faux, `429` après cinq essais ratés depuis la même adresse (un quart d'heure d'attente). |
| `POST /auth/logout` | Ferme la session (`204`). |

La session voyage dans le cookie `chess_sessionid`. Toute requête d'écriture (`POST`, `PUT`,
`PATCH`, `DELETE`) doit recopier la valeur du cookie `chess_csrftoken` dans l'en-tête
`X-CSRFToken`.

## Conventions

- Les identifiants (`id`, `entry_id`) sont des entiers.
- Les dates sont au format ISO avec leur décalage horaire (`2026-11-23T18:04:11+00:00`).
- Une erreur renvoie `{"detail": "..."}` : `400` pour une demande invalide (ligne injouable,
  paramètre hors bornes, PGN illisible), `401` sans session, `503` quand Stockfish manque sur le
  serveur.
- Les deux tâches de fond (synchro, analyse) ont le même état :
  `{"status": "idle|running|done|error|stopped", "message", "done", "total", "error", "result"}`.

## Paramètres communs

Les routes qui lisent mes parties acceptent les mêmes filtres en paramètres d'URL :

| Paramètre | Valeurs | Rôle |
|---|---|---|
| `color` | `white` \| `black` | Couleur que je jouais (obligatoire). |
| `time_class` | `bullet,blitz,rapid,classical,daily` | Cadences, séparées par des virgules. |
| `since`, `until` | `AAAA-MM-JJ` | Période. |
| `min_elo`, `max_elo` | entier | Classement de l'adversaire. |
| `platform` | `chesscom` \| `lichess` \| `pgn` | Origine des parties. |

Une position se désigne par `line` (coups SAN depuis le départ, séparés par des espaces :
`e4 e5 Nf3`) ou par `fen`.

## Parties

| Route | Rôle |
|---|---|
| `GET /accounts` · `PUT /accounts` | Mes noms d'utilisateur chess.com et Lichess. En changer un relance sa synchro de zéro. |
| `POST /sync` | Lance la synchronisation en tâche de fond. Corps : `{"platforms": [...], "months": 12}` (les deux facultatifs ; `months` borne le premier import). |
| `GET /sync/status` · `POST /sync/stop` | État de la tâche ; arrêt après l'étape en cours. |
| `GET /games/summary` | Nombre de parties par origine et par couleur. |
| `GET /games` | Parties récentes (`color`, `limit`). |
| `POST /games/upload-pgn` | Import d'un PGN envoyé tel quel dans le corps (`Content-Type: text/plain`, 50 Mo au plus). `?player=` : mon nom dans le fichier. Répond `201`. |

## Arbre de mes parties

| Route | Rôle |
|---|---|
| `GET /explorer/position` | Tout ce qui est connu d'une position : coups joués avec gains / nulles / défaites, évaluations, coup de répertoire, réponses couvertes, parties récentes. |
| `GET /explorer/openings` | Mes résultats par ouverture, regroupés par famille. |
| `GET /explorer/lichess` | Coups joués sur Lichess autour de `rating`. Répond `{"available": false}` sans `LICHESS_TOKEN`. |

## Analyse

| Route | Rôle |
|---|---|
| `GET /analysis/status` | Moteur disponible ou non, positions à analyser, état de la tâche. |
| `POST /analysis/run` · `POST /analysis/stop` | Analyse en lot des positions atteintes au moins `min_games` fois. `503` sans moteur. |
| `POST /analysis/evaluate` | Évaluation d'une position (mise en cache), du point de vue des blancs. |
| `GET /leaks` | Mes fuites : `min_games` (défaut 2), `min_loss` en points d'espérance de gain (défaut 5), `limit` (défaut 300). Chaque fuite a un `status` : `open`, `fixed` (un autre coup est au répertoire, depuis `fixed_at`) ou `relapse` (corrigée puis rejouée dans une partie plus récente) ; `counts` donne le nombre par état. |

## Répertoire

| Route | Rôle |
|---|---|
| `GET /repertoire/{color}` | Résumé et liste des coups. |
| `PUT /repertoire/{color}/entry` | Choisit ou remplace mon coup dans une position : `{"line": "e4 e5", "move": "Nf3"}`. `400` si ce n'est pas à moi de jouer. Mes coups précédents de la ligne entrent aussi au répertoire là où il n'y a rien (`"fill": false` pour s'en passer) ; `filled` liste les coups ajoutés (`added`) et ceux laissés car le répertoire joue autre chose (`conflicts`). |
| `PATCH /repertoire/entry/{id}` | Modifie la note d'un coup. |
| `DELETE /repertoire/entry/{id}` | Retire un coup. |
| `GET /repertoire/coverage` | Trous et écarts, agrégés sur mes parties (filtres communs). |
| `GET /repertoire/tree` | Mon répertoire en arbre depuis le départ (filtres communs pour les nombres de parties) : mes coups, les réponses adverses après lesquelles j'ai un coup (`covered`), celles de mes parties sans coup prévu (`covered: false`). Une position atteinte par deux ordres de coups n'est développée qu'une fois (`transposition` ailleurs) ; `unreached` liste mes coups que l'arbre n'atteint pas. |
| `GET /repertoire/{color}/review` | Mes dernières parties, chacune avec l'endroit où elle quitte le répertoire. |
| `POST /repertoire/adopt` | Brouillon tiré de mes parties. `dry_run` (défaut `true`) ne fait que proposer. |
| `GET /repertoire/{color}/export.pgn` | Export en une partie avec variantes. |
| `POST /repertoire/{color}/import-pgn` | Import d'un PGN envoyé dans le corps. `?overwrite=true` remplace mes coups existants. |

## Entraînement

| Route | Rôle |
|---|---|
| `GET /training/next` | Prochaine question. `color` (`white`, `black`, `any`), `mode` (`due`, `all`), `exclude` (coup à ne pas reposer tout de suite). La question porte `opening` (nom et code ECO de la position avant mon coup, `null` sans nom), pour l'indice. |
| `POST /training/answer` | Vérifie une réponse et replanifie le coup : `{"entry_id": 12, "move": "Nf3"}` ou `{"entry_id": 12, "reveal": true}`. |
| `GET /training/stats` | Réponses par jour (jours du fuseau du serveur) et état de chaque répertoire. |

## Santé

`GET /health` répond `{"status": "ok"}`, sans session.
