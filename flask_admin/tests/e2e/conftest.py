"""Shared fixtures for the end-to-end browser tests."""

import datetime
import shutil
import threading
import typing as t
from pathlib import Path

import pytest

# NOTE: this guard only matters when the e2e directory is targeted explicitly
# in an environment without Playwright installed (``norecursedirs`` already
# keeps it out of plain ``pytest`` runs). It must stay before the Playwright
# imports below so such a run skips this directory instead of failing collection.
pytest.importorskip("playwright")

from playwright.sync_api import Browser  # noqa: E402
from playwright.sync_api import Page  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402
from werkzeug.serving import make_server  # noqa: E402

from flask_admin.tests.e2e.app_factory import Author  # noqa: E402
from flask_admin.tests.e2e.app_factory import Book  # noqa: E402
from flask_admin.tests.e2e.app_factory import create_app  # noqa: E402
from flask_admin.tests.e2e.app_factory import db  # noqa: E402
from flask_admin.tests.e2e.helpers import LiveServer  # noqa: E402

E2E_DIR = Path(__file__).parent


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """Ignore unclosed-file warnings for every test below this directory.

    This is a hook because pytest configuration cannot scope a warning filter to
    one directory, and putting the filter in ``pyproject.toml`` would silence it
    for the unit tests too. The filter is needed for the live server thread: when
    a test navigates away mid-request, the browser drops the connection and
    Werkzeug leaves the static file it was sending unclosed, which
    ``filterwarnings = error`` would turn into an error in whichever test is
    running.
    """
    for item in items:
        if E2E_DIR in Path(str(item.path)).parents:
            item.add_marker(
                pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
            )


def _start_server(
    tmp_path_factory: pytest.TempPathFactory, name: str, csrf: bool
) -> t.Generator[LiveServer, None, None]:
    workdir = tmp_path_factory.mktemp(name)
    app = create_app(workdir, csrf=csrf)
    server = make_server("127.0.0.1", 0, app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield LiveServer(
            app=app,
            url=f"http://127.0.0.1:{server.server_address[1]}",
            files_dir=workdir / "files",
        )
    finally:
        server.shutdown()
        thread.join(timeout=10)
        server.server_close()


def _seed_database(server: LiveServer) -> None:
    # ``drop_all``/``create_all`` need an app context; the rows are then written
    # through a plain ``Session`` on the engine.
    with server.app.app_context():
        db.drop_all()
        db.create_all()
    with Session(server.engine) as session:
        author = Author(name="Jane Austen")
        session.add(author)
        session.add(
            Book(
                title="Pride and Prejudice",
                author=author,
                pages=279,
                published=datetime.date(1813, 1, 28),
            )
        )
        session.add(Author(name="Charles Dickens"))
        session.commit()


@pytest.fixture(scope="session")
def session_live_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> t.Generator[LiveServer, None, None]:
    yield from _start_server(tmp_path_factory, "e2e", csrf=False)


@pytest.fixture(scope="session")
def session_csrf_server(
    tmp_path_factory: pytest.TempPathFactory,
) -> t.Generator[LiveServer, None, None]:
    yield from _start_server(tmp_path_factory, "e2e-csrf", csrf=True)


@pytest.fixture()
def csrf_server(session_csrf_server: LiveServer) -> LiveServer:
    """The CSRF-enabled server with a freshly seeded database."""
    _seed_database(session_csrf_server)
    return session_csrf_server


@pytest.fixture()
def live_server(session_live_server: LiveServer) -> LiveServer:
    """The server with a freshly seeded database and files directory.

    The server itself lives for the whole session; tests change its rows and
    files, so both are reset before each test that uses it.
    """
    _seed_database(session_live_server)

    files_dir = session_live_server.files_dir
    for child in files_dir.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()
    (files_dir / "hello.txt").write_text("hello e2e")
    (files_dir / "data.csv").write_text("a,b\n1,2\n")

    return session_live_server


@pytest.fixture(scope="session")
def browser() -> t.Generator[Browser, None, None]:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        yield browser
        browser.close()


@pytest.fixture()
def page(browser: Browser) -> t.Generator[Page, None, None]:
    page = browser.new_page()
    yield page
    page.close()
