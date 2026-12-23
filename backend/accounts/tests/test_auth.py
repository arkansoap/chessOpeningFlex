"""
Tests of the sign-in, with the real Django client: real sessions, cookies and CSRF token
(django-ninja's test client fakes them, it would prove nothing here).
"""

from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import Client, RequestFactory
from django.utils import timezone

from accounts import services
from accounts.models import LoginFailure
from config.api import api
from config.testing import rep_url

PASSWORD = "un-mot-de-passe-de-test"
OPEN_ROUTES = {("GET", "/api/health"), ("GET", "/api/auth/me"), ("POST", "/api/auth/login")}
SESSION, CSRF = settings.SESSION_COOKIE_NAME, settings.CSRF_COOKIE_NAME


@pytest.fixture
def user(db):
    return User.objects.create_user("moi", password=PASSWORD)


@pytest.fixture
def browser(user):
    """A browser that checks CSRF and has already called `/auth/me`, as the interface does."""
    client = Client(enforce_csrf_checks=True)
    client.get("/api/auth/me")
    return client


def post(client, path, payload=None, ip="203.0.113.7", csrf=True):
    headers = {"X-Forwarded-For": f"{ip}, 172.18.0.1"}
    if csrf:
        headers["X-CSRFToken"] = client.cookies[CSRF].value
    return client.post(path, payload or {}, content_type="application/json", headers=headers)


def login(client, password=PASSWORD, **kwargs):
    return post(client, "/api/auth/login", {"username": "moi", "password": password}, **kwargs)


def test_every_route_is_closed_except_the_open_ones(db):
    """Walks the schema: a route added later without protection would fail this test."""
    client = Client()
    checked = 0
    for path, methods in api.get_openapi_schema()["paths"].items():
        url = path.replace("{color}", "white")
        while "{" in url:
            url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
        for method in methods:
            if (method.upper(), path) in OPEN_ROUTES:
                continue
            response = client.generic(method.upper(), url, "{}", content_type="application/json")
            assert response.status_code == 401, f"{method} {path} → {response.status_code}"
            checked += 1
    assert checked >= 25


def test_docs_are_not_public(db):
    client = Client()
    for path in ("/api/docs", "/api/openapi.json"):
        response = client.get(path)
        assert response.status_code == 302
        assert "/admin/login" in response["Location"]


def test_login_then_use_the_api_then_logout(browser):
    assert browser.get("/api/auth/me").json() == {"authenticated": False, "username": ""}
    response = login(browser)
    assert response.status_code == 200, response.content
    assert response.json() == {"authenticated": True, "username": "moi"}
    assert browser.get("/api/games/summary").status_code == 200

    assert post(browser, "/api/auth/logout").status_code == 204
    assert browser.get("/api/games/summary").status_code == 401
    assert Session.objects.count() == 0


def test_wrong_password_and_unknown_user_answer_the_same(browser):
    wrong = login(browser, password="faux")
    unknown = post(browser, "/api/auth/login", {"username": "personne", "password": "faux"})
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()


def test_inactive_user_cannot_log_in(browser, user):
    user.is_active = False
    user.save()
    assert login(browser).status_code == 400


def test_csrf_is_required_to_log_in_and_to_write(browser):
    assert login(browser, csrf=False).status_code == 403
    login(browser)
    payload = {"line": "", "move": "e4"}
    assert (
        browser.put(
            "/api" + rep_url("white", "/entry"), payload, content_type="application/json"
        ).status_code
        == 403
    )
    token = {"X-CSRFToken": browser.cookies[CSRF].value}
    assert (
        browser.put(
            "/api" + rep_url("white", "/entry"),
            payload,
            content_type="application/json",
            headers=token,
        ).status_code
        == 200
    )


def test_a_pgn_file_is_uploaded_as_the_raw_body_of_a_real_request(browser):
    """What the interface sends: text/plain, the session cookie and the CSRF header."""
    login(browser)
    response = browser.post(
        "/api" + rep_url("white", "/import-pgn?overwrite=false"),
        "1. e4 e5 2. Nf3 *",
        content_type="text/plain",
        headers={"X-CSRFToken": browser.cookies[CSRF].value},
    )
    assert response.status_code == 200, response.content
    assert response.json() == {"added": 2, "updated": 0, "kept": 0}
    export = browser.get("/api" + rep_url("white", "/export.pgn"))
    assert export.status_code == 200 and b"1. e4" in export.content


def test_too_many_failures_block_the_address_only(browser):
    for _ in range(services.MAX_FAILURES):
        assert login(browser, password="faux").status_code == 400
    blocked = login(browser)
    assert blocked.status_code == 429
    assert "quart d'heure" in blocked.json()["detail"]
    assert login(browser, ip="198.51.100.4").status_code == 200


def test_block_ends_after_the_window(browser):
    for _ in range(services.MAX_FAILURES):
        login(browser, password="faux")
    old = timezone.now() - services.WINDOW - timedelta(seconds=1)
    LoginFailure.objects.update(created_at=old)
    assert login(browser).status_code == 200
    assert not LoginFailure.objects.exists()


def test_success_clears_failures(browser):
    login(browser, password="faux")
    login(browser)
    assert not LoginFailure.objects.exists()


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("203.0.113.7, 172.18.0.1", "203.0.113.7"),
        ("1.1.1.1, 203.0.113.7, 172.18.0.1", "203.0.113.7"),
        ("203.0.113.7", "203.0.113.7"),
        ("", "127.0.0.1"),
    ],
)
def test_client_ip_ignores_what_the_visitor_claims(forwarded, expected):
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    assert services.client_ip(RequestFactory().get("/", headers=headers)) == expected


def test_opening_the_app_extends_the_session(browser):
    login(browser)
    Session.objects.update(expire_date=timezone.now() + timedelta(days=1))
    response = browser.get("/api/auth/me")
    assert Session.objects.get().expire_date > timezone.now() + timedelta(days=179)
    assert response.cookies[SESSION]["max-age"] == 180 * 24 * 3600
    assert response.cookies[SESSION]["samesite"] == "Lax"
    assert response.cookies[SESSION]["httponly"]


def test_cookies_do_not_clash_with_another_django_app_on_the_same_host(browser):
    """Cookies ignore the port: on localhost the default names are shared by every app."""
    login(browser)
    assert {SESSION, CSRF} <= set(browser.cookies)
    assert not {"sessionid", "csrftoken"} & set(browser.cookies)


def test_changing_the_password_closes_every_session(browser, user):
    login(browser)
    user.set_password("un-autre-mot-de-passe")
    user.save()
    assert browser.get("/api/games/summary").status_code == 401
