"""Fixtures for the Tabler-theme end-to-end tests."""

import typing as t

import pytest

from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import start_server
from flask_admin.theme import TablerTheme


@pytest.fixture(scope="session")
def session_live_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> t.Generator[LiveServer, None, None]:
    """The shared e2e app, rendered with the Tabler theme.

    It overrides the Bootstrap 4 server for the tests in this directory, so the
    shared ``live_server`` fixture reseeds this one instead.
    """
    yield from start_server(tmp_path_factory, "e2e-tabler", theme=TablerTheme())


@pytest.fixture(scope="session")
def session_csrf_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> t.Generator[LiveServer, None, None]:
    """Like ``session_live_server``, with CSRF protection."""
    yield from start_server(
        tmp_path_factory, "e2e-tabler-csrf", csrf=True, theme=TablerTheme()
    )
