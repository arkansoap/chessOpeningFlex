# API — Chess & Flex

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
| `GET /explorer/position` | Tout ce qui est connu d'une position : coups joués avec gains / nulles / défaites, évaluations, coup de répertoire, réponses couvertes, parties récentes. `?repertoire=` choisit le répertoire lu (le répertoire par défaut sinon) ; `other_repertoires` donne mon coup dans les autres répertoires de la couleur. Après un coup à moi, `last_move` dit s'il est au répertoire, quel coup il remplacerait, combien de mes coups partent de là (`repertoire_branch`, le coup remplacé compris) et ce que jouent les autres répertoires avant ce coup (`elsewhere`). |
| `GET /explorer/openings` | Mes résultats par ouverture, regroupés par famille. |
| `GET /explorer/lichess` | Coups joués sur Lichess autour de `rating`. Répond `{"available": false}` sans `LICHESS_TOKEN`. |

## Analyse

| Route | Rôle |
|---|---|
| `GET /analysis/status` | Moteur disponible ou non, positions à analyser, état de la tâche. |
| `POST /analysis/run` · `POST /analysis/stop` | Analyse en lot des positions atteintes au moins `min_games` fois. `503` sans moteur. |
| `POST /analysis/evaluate` | Évaluation d'une position (mise en cache), du point de vue des blancs. |
| `GET /leaks` | Mes fuites : `min_games` (défaut 2), `min_loss` en points d'espérance de gain (défaut 5), `limit` (défaut 300). Chaque fuite a un `status` : `open`, `fixed` (mes répertoires qui ont un coup ici en jouent un autre, depuis `fixed_at`, dans `fixed_in`) ou `relapse` (corrigée puis rejouée dans une partie plus récente) ; une fuite reste `open` tant qu'un répertoire joue encore le mauvais coup (`still_in`). `target_repertoire_id` : le premier répertoire dont les lignes mènent à la position, où mettre la correction. `counts` donne le nombre par état. |

## Répertoire

| Route | Rôle |
|---|---|
| `GET /repertoires` | Mes répertoires, Blancs d'abord, chacun avec sa taille et son état de révision. `?color=` pour une couleur. Chaque couleur en a au moins un ; le premier est le répertoire par défaut. |
| `POST /repertoires` | Crée un répertoire : `{"name": "Anti-Sicilienne", "color": "white"}`. `400` si le nom existe déjà pour cette couleur. |
| `PATCH /repertoires/{id}` | Renomme : `{"name": "…"}`. |
| `DELETE /repertoires/{id}` | Supprime un répertoire et ses coups ; renvoie `deleted_moves`. `400` pour le seul répertoire d'une couleur. |
| `GET /repertoires/{id}` | Résumé et liste des coups d'un répertoire. |
| `PUT /repertoires/{id}/entry` | Choisit ou remplace mon coup dans une position : `{"line": "e4 e5", "move": "Nf3"}`. `400` si ce n'est pas à moi de jouer. Mes coups précédents de la ligne entrent aussi au répertoire là où il n'y a rien (`"fill": false` pour s'en passer) ; `filled` liste les coups ajoutés (`added`) et ceux laissés car le répertoire joue autre chose (`conflicts`). |
| `GET /repertoires/{id}/tree` | Le répertoire en arbre depuis le départ (filtres communs pour les nombres de parties) : mes coups, les réponses adverses après lesquelles j'ai un coup (`covered`), celles de mes parties sans coup prévu (`covered: false`). Une position atteinte par deux ordres de coups n'est développée qu'une fois (`transposition` ailleurs) ; `unreached` liste mes coups que l'arbre n'atteint pas. |
| `POST /repertoires/{id}/branch` | Déplace (ou copie, `"mode": "copy"`) vers `target` les coups du répertoire à partir de la position atteinte par `line`. Une position où `target` joue autre chose reste en place (`conflicts`) ; mes coups précédents de `line` sont ajoutés à `target` (`filled`). |
| `POST /repertoires/{id}/adopt` | Brouillon tiré de mes parties. `dry_run` (défaut `true`) ne fait que proposer. |
| `GET /repertoires/{id}/export.pgn` | Export en une partie avec variantes. |
| `POST /repertoires/{id}/import-pgn` | Import d'un PGN envoyé dans le corps. `?overwrite=true` remplace mes coups existants. |
| `PATCH /repertoire/entry/{id}` | Modifie la note d'un coup. |
| `DELETE /repertoire/entry/{id}` | Retire un coup. |
| `GET /repertoire/coverage` | Trous et écarts, agrégés sur mes parties (filtres communs). Chaque partie est suivie avec tous les répertoires de sa couleur et appartient à ceux qui l'ont suivie le plus loin (`repertoire_ids`) ; `?repertoire=` ne garde que les parties d'un répertoire. |
| `GET /repertoire/{color}/review` | Mes dernières parties, chacune avec l'endroit où elle quitte mes répertoires. `?repertoire=` comme ci-dessus. |

## Tactique

| Route | Rôle |
|---|---|
| `GET /tactics/status` | Moteur disponible ou non, parties concernées (toutes sauf le bullet), analysées, en attente, nombre de tactiques manquées, `to_verify` (occasions pas encore vérifiées pour devenir un exercice), `puzzles` (exercices prêts), état de la tâche. |
| `POST /tactics/scan` · `POST /tactics/scan/stop` | Vérifie d'abord les occasions en attente (exercice ou non), puis analyse mes parties, de la plus récente à la plus ancienne ; une partie analysée l'est pour de bon, la tâche reprend où elle s'est arrêtée. `503` sans moteur. |
| `GET /tactics/missed` | Les tactiques que j'ai manquées : `color`, `time_class` (`blitz`, `rapid`, `classical`, `daily`), `sort` (`cost` : ce que mon coup a coûté en points d'espérance de gain, d'abord ; `recent` : les parties récentes d'abord), `exercise` (`true` : celles devenues exercice ; `false` : les autres), `limit` (défaut 30), `offset`. Renvoie `total` et `items` ; évaluations du point de vue de ma couleur. Chaque item porte `puzzle` : `null` tant qu'il n'est pas vérifié, sinon `valid`, `reason` (pourquoi ce n'est pas un exercice), `themes`, `moves_uci` (mon coup d'abord, jusqu'à mon dernier coup) et `solution_san`. |
| `GET /tactics/puzzles/next` | L'exercice suivant : `theme` (un thème, ou `other` pour ceux qui n'en ont aucun), `time_class`, `mode` (`due` : ceux à revoir puis les nouveaux, des parties récentes aux anciennes ; `new` ; `all` : tous, les moins récemment faits d'abord), `exclude` (celui qui vient d'être fait). Renvoie `remaining`, `counts` (`due`, `new`, `total`) et `puzzle` (ou `null`) : `fen`, `my_color`, `moves_uci`, `solution_san`, `themes`, `mate` (la solution finit sur un mat), `last_move` (le coup adverse qui a donné l'occasion), `played_san` (mon coup dans la partie), niveau de révision et partie d'origine. |
| `POST /tactics/puzzles/{id}/attempt` | Une tentative : `{"success": bool, "slower": bool}` (`slower` : maté plus lentement que la solution). Réussi, l'exercice monte d'un niveau (3 j, 1 sem., 2 sem., 1 mois, 3 mois, 6 mois) ; raté, il revient le lendemain au niveau 0. Chaque tentative est gardée. |

## Entraînement

| Route | Rôle |
|---|---|
| `GET /training/next` | Prochaine question. `color` (`white`, `black`, `any`) ou `repertoire` (un seul répertoire), `mode` (`due`, `all`), `exclude` (coup à ne pas reposer tout de suite). La question porte `opening` (nom et code ECO de la position avant mon coup, `null` sans nom), pour l'indice, et le nom de son répertoire. Le même coup dans la même position de plusieurs répertoires n'est posé qu'une fois. |
| `POST /training/answer` | Vérifie une réponse et replanifie le coup avec ses jumeaux (le même coup dans mes autres répertoires) : `{"entry_id": 12, "move": "Nf3"}` ou `{"entry_id": 12, "reveal": true}`. Sauf `"strict": true`, mon coup d'un autre répertoire pour la même position est juste : il est crédité (`credited_repertoire`) et le coup demandé (`asked`) reste à réviser. |
| `GET /training/stats` | Réponses par jour (jours du fuseau du serveur) et état de chaque répertoire. |

## Santé

`GET /health` répond `{"status": "ok"}`, sans session.
