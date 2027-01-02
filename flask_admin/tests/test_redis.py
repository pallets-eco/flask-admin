import os
import re
import typing as t

import pytest
from flask import Flask
from flask_wtf.csrf import CSRFProtect
from markupsafe import escape
from redis import Redis

from flask_admin import Admin
from flask_admin.contrib.rediscli import RedisCli
from flask_admin.form import SecureForm

# Redis CLI form rendering needs Flask-Babel; skip this module in the no-Babel job.
flask_babel: t.Any = pytest.importorskip("flask_babel")
Babel = flask_babel.Babel


@pytest.fixture(scope="session")
def redis_client() -> t.Generator[Redis, None, None]:
    """Connect to a Redis instance for the whole test session."""
    client = Redis(
        host=os.getenv("REDIS_HOST", "localhost"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        decode_responses=True,
    )

    try:
        client.ping()
        client.flushdb()
        yield client
    finally:
        client.close()


def create_app(redis_client: Redis, csrf_method: str = "SecureForm") -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "test-secret-key"
    app.config["WTF_CSRF_ENABLED"] = True

    Babel(app)

    if csrf_method == "CSRFProtect":
        CSRFProtect(app)

    admin = Admin(app)
    view_kwargs: dict[str, t.Any] = {
        "redis": redis_client,
        "name": "Redis CLI",
        "endpoint": "rediscli",
    }
    if csrf_method == "SecureForm":
        view_kwargs["form_base_class"] = SecureForm

    admin.add_view(RedisCli(**view_kwargs))
    return app


@pytest.fixture
def app(redis_client: Redis) -> t.Generator[Flask, None, None]:
    """Default app fixture for non-CSRF behavior tests."""
    yield create_app(redis_client, csrf_method="SecureForm")


def get_csrf_token(data: str) -> str:
    pattern = re.compile(r'<input[^>]*?name="csrf_token"[^>]*?value="(.*?)".*?>')
    found = pattern.findall(data)
    return found[0] if found else ""


def post_with_token(client: t.Any, cmd: str) -> t.Any:
    get_resp = client.get("/admin/rediscli/")
    token = get_csrf_token(get_resp.get_data(as_text=True))

    data: dict[str, str] = {"cmd": cmd}
    if token:
        data["csrf_token"] = token

    return client.post("/admin/rediscli/run/", data=data)


@pytest.mark.parametrize("csrf_method", ["SecureForm", "CSRFProtect"])
def test_rediscli_csrf_protection(redis_client: Redis, csrf_method: str) -> None:
    """Verify CSRF rejects missing tokens and accepts valid ones for both mechanisms."""
    csrf_app = create_app(redis_client, csrf_method=csrf_method)

    with csrf_app.test_client() as client:
        rejected = client.post("/admin/rediscli/run/", data={"cmd": "PING"})
        assert rejected.status_code == 400
        assert b"CSRF token" in rejected.data

        accepted = post_with_token(client, cmd="PING")
        assert accepted.status_code == 200


def test_rediscli_result_escaping_xss(app: Flask) -> None:
    """Test that command results containing HTML are escaped."""
    payload = "<img src=x onerror=alert('xss')>"

    with app.test_client() as client:
        response = post_with_token(client, cmd=f'ECHO "{payload}"')

    html = response.get_data(as_text=True)
    assert payload not in html, "Unescaped HTML found in response"
    assert str(escape(payload)) in html, "Escaped payload missing from response"


def test_rediscli_error_response_is_plain_text() -> None:
    """Test that error responses are plain text, not HTML."""
    view = RedisCli(Redis())
    payload = "<img src=x onerror=alert('xss')>"

    response = view._error(payload)

    assert response.status_code == 400
    assert response.mimetype == "text/plain"
    assert response.get_data(as_text=True) == payload


def test_rediscli_exception_path_is_plain_text() -> None:
    """Test that exceptions raised by command handlers are not rendered as HTML."""
    app = create_app(Redis(), csrf_method="SecureForm")
    view = next(
        view for view in app.extensions["admin"][0]._views if isinstance(view, RedisCli)
    )
    payload = "<img src=x onerror=alert('xss')>"

    def boom(*args: t.Any) -> None:
        raise RuntimeError(payload)

    view.commands["boom"] = (boom, "")

    with app.test_client() as client:
        response = post_with_token(client, cmd="BOOM x")

    assert response.status_code == 400
    assert response.mimetype == "text/plain"
    assert response.get_data(as_text=True) == f"Cli: {payload}"


def test_rediscli_script_commands_are_excluded() -> None:
    """Verify the generic and variant script execution paths are excluded."""
    assert {
        "execute_command",
        "eval",
        "evalsha",
        "eval_ro",
        "evalsha_ro",
        "fcall",
        "fcall_ro",
        "function_load",
        "function_restore",
        "script",
        "script_load",
    } <= RedisCli.excluded_commands


@pytest.mark.parametrize(
    "cmd",
    [
        'EVAL "return 1" 0',
        'EVALSHA "abc" 0',
        'SCRIPT LOAD "return 1"',
        'execute_command EVAL "return 1" 0',
        'eval_ro "return 1" 0',
        'evalsha_ro "abc" 0',
        "fcall some_function 0",
        'function_load "..."',
        'function_restore "..."',
        'script_load "return 1"',
    ],
)
def test_rediscli_script_command_exclusion(app: Flask, cmd: str) -> None:
    """Verify direct and alias script execution paths are blocked."""
    with app.test_client() as client:
        response = post_with_token(client, cmd=cmd)

    response_data = response.get_data(as_text=True)
    assert "command not allowed" in response_data.lower(), f"{cmd} is not blocked."
