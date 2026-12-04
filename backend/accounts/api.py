"""
Routes under /api/auth: who am I, sign in, sign out.

`me` and `login` are the only open routes of the API along with `/health` (`auth=None`):
every other one requires a session (global setting in config/api.py).

CSRF protection: django-ninja's `SessionAuth` checks the token on closed routes. `login`
being open, it checks it itself, otherwise another site could sign the browser in behind
its back. `me`, called first by the interface, is what sets the cookie.
"""

from django.contrib import auth
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router, Status
from ninja.utils import check_csrf

from . import services
from .schemas import Detail, LoginIn, MeOut

router = Router()


def _me(request: HttpRequest) -> dict:
    user = request.user
    return {"authenticated": user.is_authenticated, "username": user.get_username()}


@router.get("/me", response=MeOut, auth=None, summary="Sign-in state")
def me(request: HttpRequest):
    get_token(request)
    if request.user.is_authenticated:
        services.keep_alive(request)
    return _me(request)


@router.post(
    "/login",
    response={200: MeOut, 400: Detail, 403: Detail, 429: Detail},
    auth=None,
    summary="Opens a session",
)
def login(request: HttpRequest, payload: LoginIn):
    if check_csrf(request):
        return Status(403, {"detail": "Page expirée : recharge l'app et réessaie."})
    try:
        services.login(request, payload.username, payload.password)
    except services.TooManyFailures as exc:
        return Status(429, {"detail": str(exc)})
    except services.LoginError as exc:
        return Status(400, {"detail": str(exc)})
    return _me(request)


@router.post("/logout", response={204: None}, summary="Closes the session")
def logout(request: HttpRequest):
    auth.logout(request)
    return Status(204, None)
