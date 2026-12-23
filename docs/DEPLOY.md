# Déploiement

Cible : une machine Linux avec Docker (Compose v2), `git`, `openssl`, `curl`. Tout tourne en
conteneurs : Postgres, gunicorn (Django et Stockfish), nginx (interface React et proxy `/api`).
Un seul port est exposé sur la machine (`WEB_PORT`, défaut 8021), en local uniquement ; le TLS est
à faire par un reverse proxy devant.

## Premier déploiement

```bash
git clone https://github.com/arkansoap/chessOpeningFlex.git
cd chessOpeningFlex
scripts/deploy.sh
```

Le script s'arrête une première fois après avoir créé `.env` avec des secrets générés.
Compléter :

```ini
DJANGO_ALLOWED_HOSTS=echecs.exemple.org
DJANGO_CSRF_TRUSTED_ORIGINS=https://echecs.exemple.org
WEB_PORT=8021
LICHESS_TOKEN=...           # facultatif, voir le README
```

Relancer `scripts/deploy.sh` : il demande un identifiant et un mot de passe pour `/admin/`
(`docker/htpasswd`, hors git), construit les images, migre, démarre, vérifie `/api/health`.

Puis créer le compte avec lequel se connecter à l'app (12 caractères au moins pour le mot de
passe). Tant qu'il n'existe pas, l'app reste fermée :

```bash
docker compose -f docker-compose.prod.yml exec backend python manage.py createsuperuser
```

## Reverse proxy TLS

Le proxy de la machine porte le certificat et fait suivre le domaine vers `WEB_PORT`. Il doit
transmettre le nom de domaine et le protocole, et accepter les gros fichiers PGN.

Avec nginx :

```nginx
server {
    server_name echecs.exemple.org;
    listen 443 ssl;
    # certificats : certbot --nginx -d echecs.exemple.org

    client_max_body_size 50m;

    location / {
        proxy_pass http://127.0.0.1:8021;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

Avec Caddy, qui obtient le certificat seul et pose ces en-têtes par défaut :

```
echecs.exemple.org {
    reverse_proxy localhost:8021
}
```

Il faut exactement un proxy devant le conteneur : la limite d'essais de connexion repère une
adresse par l'avant-dernière valeur de `X-Forwarded-For`.

Le proxy ne doit pas retirer les en-têtes `Cross-Origin-Opener-Policy` et
`Cross-Origin-Embedder-Policy` posés par le conteneur : sans eux le moteur du navigateur tourne en
mono-thread.

## Installer l'app sur le téléphone

Une fois l'adresse HTTPS ouverte dans le navigateur :

- **Android (Chrome)** : menu ⋮ › « Installer l'application ».
- **iPhone (Safari)** : bouton Partager › « Sur l'écran d'accueil ».

L'app installée s'ouvre en plein écran. Hors connexion elle s'affiche, mais les données viennent
toujours du serveur : sans réseau, les écrans indiquent « Serveur injoignable ».

## Mettre à jour

```bash
cd chessOpeningFlex && scripts/deploy.sh
```

`git pull --ff-only`, reconstruction des images, `migrate`, `up -d`, vérification. Quelques
secondes d'indisponibilité pendant le redémarrage ; une synchro ou une analyse en cours à ce
moment-là s'arrête et se relance depuis l'accueil (ce qui était fait est gardé).

Les migrations passent avant le redémarrage, dans un conteneur jetable de la nouvelle image : le
nouveau code ne tourne jamais sur l'ancien schéma. En contrepartie l'ancien code voit le nouveau
schéma pendant quelques secondes, ce qui est sans effet tant qu'une migration ne fait qu'ajouter.
Retirer ou renommer une colonne se fait en deux déploiements : d'abord le code qui ne s'en sert
plus, ensuite la migration.

## Sauvegardes

```bash
scripts/db-backup.sh                      # → dumps/chess_AAAAMMJJ_HHMM.sql.gz
# cron quotidien, par exemple :
# 0 3 * * * /home/user/chessOpeningFlex/scripts/db-backup.sh >> /home/user/chess_backup.log 2>&1
```

Restauration :

```bash
gunzip -c dumps/chess_X.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U chess chess
```

Les parties et les évaluations se reconstruisent par une synchro et une analyse ; le répertoire et
l'historique d'entraînement, non. L'export PGN du répertoire (Répertoire › Outils) en donne une
copie lisible ailleurs.

## Exploitation

```bash
docker compose -f docker-compose.prod.yml ps
docker compose -f docker-compose.prod.yml logs -f backend web
docker compose -f docker-compose.prod.yml restart backend
docker compose -f docker-compose.prod.yml exec backend python manage.py shell
```

L'analyse en lot utilise un seul thread du moteur (`ANALYSIS_THREADS` dans `.env` pour en donner
plus), comme la recherche des tactiques manquées (`TACTICS_THREADS`). Celle-ci se lance à la main
depuis la page Tactique la première fois : plusieurs heures pour des milliers de parties, de
préférence le soir ; un déploiement l'interrompt, il suffit de la relancer pour qu'elle reprenne.
Chaque occasion trouvée y est aussi vérifiée pour en faire un exercice (une à trois secondes
chacune).

## Sécurité

- Écran de connexion dans l'app ; toute l'API exige une session, sauf `/api/health`,
  `/api/auth/me` et `/api/auth/login`. Les fichiers de l'interface sont publics et ne contiennent
  aucune donnée.
- Session de 180 jours, prolongée à chaque ouverture de l'app. Cookie `HttpOnly`, `Secure`, `Lax`.
- Cinq essais ratés depuis une adresse : un quart d'heure d'attente pour cette adresse.
- Téléphone perdu ou mot de passe à changer : `manage.py changepassword <identifiant>` ferme toutes
  les sessions ouvertes.
- `/admin/` garde en plus un mot de passe HTTP basique (nginx, `docker/htpasswd`).
- Postgres n'est pas exposé hors du réseau Docker ; le port de nginx n'écoute que sur `127.0.0.1`.
- Les données ne sont pas séparées par compte : tout compte Django actif voit tout.

## Tester la pile de production en local

Sous un autre nom de projet, pour ne pas remplacer la base de développement :

```bash
mkdir -p docker && printf 'test:%s\n' "$(openssl passwd -apr1 test)" > docker/htpasswd
docker compose -f docker-compose.prod.yml -p chess_prod up -d --build
docker compose -f docker-compose.prod.yml -p chess_prod exec backend python manage.py migrate
docker compose -f docker-compose.prod.yml -p chess_prod exec backend python manage.py createsuperuser
curl -i localhost:8021/api/games/summary     # 401 attendu ; http://localhost:8021 ouvre l'écran de connexion
docker compose -f docker-compose.prod.yml -p chess_prod down -v    # nettoyage
```
