"""
Sign-in rules: who may try, and what happens when the attempt fails.

The password of the app is the only barrier in front of the data: after `MAX_FAILURES`
failed attempts from one address, that address waits `WINDOW` before it can try again,
even with the right password. A session that is already open is not affected, and
neither is another address: nobody can lock the owner out.
"""

from datetime import timedelta

from django.contrib import auth
from django.http import HttpRequest
from django.utils import timezone

from .models import LoginFailure

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)


class LoginError(Exception):
    """Sign-in refused, with a message that can be shown."""


class TooManyFailures(LoginError):
    """Too many failed attempts from this address."""


def client_ip(request: HttpRequest) -> str:
    """
    Address of the visitor, read from `X-Forwarded-For`.

    In production two proxies follow each other (the one of the machine, then the nginx
    of the container) and each appends the address of its caller: the visitor is the
    last but one item. Everything before it comes from the visitor, hence cannot be
    trusted: reading the first item would let one bypass the limit by making up an
    address.
    """
    forwarded = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",")]
    hops = [p for p in forwarded if p]
    if len(hops) >= 2:
        ip = hops[-2]
    elif hops:
        ip = hops[0]
    else:
        ip = request.META.get("REMOTE_ADDR", "")
    return ip[:45]


def login(request: HttpRequest, username: str, password: str):
    """Open the session, or raise `LoginError`. A success clears the address's failures."""
    ip = client_ip(request)
    LoginFailure.objects.filter(created_at__lt=timezone.now() - WINDOW).delete()
    if LoginFailure.objects.filter(ip=ip).count() >= MAX_FAILURES:
        raise TooManyFailures("Trop d'essais ratés. Réessaie dans un quart d'heure.")

    user = auth.authenticate(request, username=username, password=password)
    if user is None:
        LoginFailure.objects.create(ip=ip)
        raise LoginError("Identifiant ou mot de passe incorrect.")

    LoginFailure.objects.filter(ip=ip).delete()
    auth.login(request, user)
    return user


def keep_alive(request: HttpRequest) -> None:
    """
    Push back the expiry of the session (`SESSION_COOKIE_AGE`).

    Called each time the app is opened, by `/auth/me`: as long as it is used, one stays
    signed in. Marking the session as modified is enough, Django rewrites the database
    row and the cookie.
    """
    request.session.modified = True
