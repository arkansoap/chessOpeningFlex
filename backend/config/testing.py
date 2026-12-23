"""
A test client that is already signed in.

The whole API requires a session (config/api.py). The tests of a domain are not about
signing in: they use this client, which attaches a user to every request. The sign-in
rules have their own tests, with real sessions (accounts/tests/).
"""

from urllib.parse import urlencode

from django.contrib.auth.models import User
from ninja.testing import TestClient


class LoggedInClient(TestClient):
    def request(self, method, path, data=None, json=None, **request_params):
        request_params.setdefault("user", User(username="test"))
        # `params={...}` like the usual HTTP clients, rather than a hand-written query.
        params = request_params.pop("params", None)
        if params:
            path = f"{path}?{urlencode(params)}"
        return super().request(method, path, data, json, **request_params)


def rep_url(color: str, suffix: str = "") -> str:
    """URL of the default repertoire of a colour, as the routes `/repertoires/{id}...`."""
    from repertoire.services import get_repertoire

    return f"/repertoires/{get_repertoire(color).id}{suffix}"
