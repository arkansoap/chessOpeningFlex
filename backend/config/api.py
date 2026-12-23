"""
Entry point of the API (django-ninja).

One `NinjaAPI` instance, one router per app. The interactive OpenAPI documentation is
served on /api/docs. Business errors come back as `{"detail": "..."}`.

The API is closed by default: `auth=SessionAuth()` applies to every route, so a new route
is protected without doing anything. The exceptions say so (`auth=None`). The
documentation, which describes the whole API, is reserved to the administrator account.
"""

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest
from ninja import NinjaAPI
from ninja.errors import AuthenticationError
from ninja.errors import ValidationError as NinjaValidationError
from ninja.security import SessionAuth

from accounts.api import router as auth_router
from analysis.api import router as analysis_router
from analysis.engine import EngineUnavailable
from explorer.api import router as explorer_router
from games.api import router as games_router
from games.chess_utils import InvalidLine
from repertoire.api import repertoire_router, repertoires_router, training_router
from repertoire.services import RepertoireError, RepertoireNotFound
from tactics.api import router as tactics_router

api = NinjaAPI(
    title="Chess & Flex API",
    version="1",
    description="Build an opening repertoire from your own games, and train it.",
    auth=SessionAuth(),
    docs_decorator=staff_member_required,
)

api.add_router("/auth", auth_router, tags=["auth"])
api.add_router("", games_router, tags=["games"])
api.add_router("/explorer", explorer_router, tags=["explorer"])
api.add_router("", analysis_router, tags=["analysis"])
api.add_router("/repertoires", repertoires_router, tags=["repertoire"])
api.add_router("/repertoire", repertoire_router, tags=["repertoire"])
api.add_router("/training", training_router, tags=["training"])
api.add_router("/tactics", tactics_router, tags=["tactics"])


@api.exception_handler(AuthenticationError)
def on_authentication_error(request: HttpRequest, exc: AuthenticationError):
    """No session, or an expired one → 401: the interface shows the sign-in screen."""
    return api.create_response(request, {"detail": "Connexion requise."}, status=401)


@api.exception_handler(InvalidLine)
def on_invalid_line(request: HttpRequest, exc: InvalidLine):
    """A line or a FEN that cannot be played → readable 400."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(RepertoireError)
def on_repertoire_error(request: HttpRequest, exc: RepertoireError):
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(RepertoireNotFound)
def on_repertoire_not_found(request: HttpRequest, exc: RepertoireNotFound):
    return api.create_response(request, {"detail": str(exc)}, status=404)


@api.exception_handler(EngineUnavailable)
def on_engine_unavailable(request: HttpRequest, exc: EngineUnavailable):
    """No Stockfish on the server: the browser keeps its own engine."""
    return api.create_response(request, {"detail": str(exc)}, status=503)


@api.get("/health", auth=None, tags=["meta"], summary="Checks that the API answers")
def health(request: HttpRequest):
    return {"status": "ok"}


@api.exception_handler(NinjaValidationError)
def on_validation_error(request: HttpRequest, exc: NinjaValidationError):
    """Keeps Ninja's format (`detail` = list of errors) but as a 400 rather than a 422."""
    return api.create_response(request, {"detail": exc.errors}, status=400)
