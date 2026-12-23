"""
Django settings of Chess & Flex.

Everything that differs between a laptop and the server comes from environment
variables (the `.env` file at the repository root, read by python-dotenv). See
`.env.example`.
"""

import os
from pathlib import Path

import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = BASE_DIR.parent

load_dotenv(REPO_DIR / ".env")


def env_bool(name: str, default: bool) -> bool:
    """Read a boolean from the environment ("1", "true", "yes", "on" are true)."""
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    """Read an integer from the environment; an empty value means the default."""
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated list, ignoring empty items."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key-change-me")
DEBUG = env_bool("DJANGO_DEBUG", True)

# localhost is always accepted: health checks (the container's own, scripts/deploy.sh)
# call the API without going through the public domain name.
ALLOWED_HOSTS = sorted({*env_list("DJANGO_ALLOWED_HOSTS"), "localhost", "127.0.0.1"})
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "ninja",
    "accounts",
    "jobs",
    "games",
    "analysis",
    "repertoire",
    "explorer",
    "tactics",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": dj_database_url.config(
        default="postgres://chess:chess@localhost:5446/chess",
        conn_max_age=60,
    )
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = os.environ.get("TZ", "Europe/Paris")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Long sessions: one stays signed in on one's own devices. The delay starts again each
# time the app is opened (accounts.services.keep_alive). Changing the password closes
# every session.
SESSION_COOKIE_AGE = 180 * 24 * 3600
SESSION_COOKIE_SAMESITE = "Lax"
# Cookies are shared by every port of a host: on a laptop running several Django apps
# on localhost, the default names would make each app sign the other one out.
SESSION_COOKIE_NAME = "chess_sessionid"
CSRF_COOKIE_NAME = "chess_csrftoken"

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

# A PGN file is sent as the raw request body (games or repertoire import).
DATA_UPLOAD_MAX_MEMORY_SIZE = 50 * 1024 * 1024

# --- Chess ---------------------------------------------------------------------------

# Stockfish binary. When unset: the copy installed by `scripts/fetch_stockfish.py`,
# then `stockfish` on PATH.
STOCKFISH_PATH = os.environ.get("STOCKFISH_PATH", "")
# Depth of the batch analysis of opening positions.
ANALYSIS_DEPTH = env_int("ANALYSIS_DEPTH", 16)
ANALYSIS_THREADS = env_int("ANALYSIS_THREADS", 4)
ANALYSIS_HASH_MB = env_int("ANALYSIS_HASH_MB", 128)
# Scan of whole games for missed tactics: shallower, on one core so that the app stays
# responsive during a run of several hours.
TACTICS_DEPTH = env_int("TACTICS_DEPTH", 12)
TACTICS_THREADS = env_int("TACTICS_THREADS", 1)
TACTICS_HASH_MB = env_int("TACTICS_HASH_MB", 64)
# Each missed tactic is checked deeper, with the two best moves at every step, before it
# becomes an exercise.
TACTICS_VERIFY_DEPTH = env_int("TACTICS_VERIFY_DEPTH", 16)
# After a sync, the new games are scanned on their own when there are no more than this
# many games waiting (0 turns it off).
TACTICS_AUTO_SCAN_MAX = env_int("TACTICS_AUTO_SCAN_MAX", 50)

# How many plies of each game are indexed in the opening tree (40 = 20 moves).
MAX_INDEXED_PLIES = env_int("MAX_INDEXED_PLIES", 40)
# The batch analysis stops at this ply: beyond it positions rarely repeat.
MAX_ANALYSED_PLIES = env_int("MAX_ANALYSED_PLIES", 30)

CHESSCOM_API_BASE = os.environ.get("CHESSCOM_API_BASE", "https://api.chess.com/pub")
LICHESS_BASE = os.environ.get("LICHESS_BASE", "https://lichess.org")
LICHESS_EXPLORER_BASE = os.environ.get("LICHESS_EXPLORER_BASE", "https://explorer.lichess.org")
# Personal Lichess API token. Optional for importing games (it only raises the download
# speed), required for the opening explorer statistics.
LICHESS_TOKEN = os.environ.get("LICHESS_TOKEN", "")
# Identifies this app to chess.com and Lichess, which both reject anonymous clients.
HTTP_USER_AGENT = os.environ.get(
    "HTTP_USER_AGENT",
    "ChessAndFlex/0.4 (https://github.com/arkansoap/chessOpeningFlex)",
)
