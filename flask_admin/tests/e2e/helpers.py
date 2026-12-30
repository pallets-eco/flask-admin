"""Helpers shared by the end-to-end browser tests."""

import datetime
import threading
import typing as t
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs
from urllib.parse import urlsplit

import pytest
from flask import Flask
from playwright.sync_api import Locator
from playwright.sync_api import Page
from sqlalchemy import Engine
from sqlalchemy import func
from sqlalchemy import select
from sqlalchemy.orm import Session
from werkzeug.serving import make_server

from flask_admin.tests.e2e.app_factory import Author
from flask_admin.tests.e2e.app_factory import Book
from flask_admin.tests.e2e.app_factory import create_app
from flask_admin.tests.e2e.app_factory import db
from flask_admin.theme import Theme


@dataclass(frozen=True)
class LiveServer:
    """A Flask app served over HTTP in a background thread."""

    app: Flask
    url: str
    files_dir: Path

    @property
    def engine(self) -> Engine:
        # The app context is only needed to look the engine up; all queries
        # then run on short-lived ``Session`` objects.
        with self.app.app_context():
            return db.engine


# -- server ------------------------------------------------------------------


def start_server(
    tmp_path_factory: pytest.TempPathFactory,
    name: str,
    csrf: bool = False,
    theme: Theme | None = None,
) -> t.Generator[LiveServer, None, None]:
    """Serve a fresh e2e app in a background thread until the generator closes."""
    workdir = tmp_path_factory.mktemp(name)
    app = create_app(workdir, csrf=csrf, theme=theme)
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


# -- page helpers -------------------------------------------------------------


def row(page: Page, name: str) -> Locator:
    """The list-view table row containing ``name``."""
    return page.locator("table.model-list tbody tr").filter(has_text=name)


def url_path(page: Page) -> str:
    return urlsplit(page.url).path


def url_query(page: Page) -> dict[str, list[str]]:
    return parse_qs(urlsplit(page.url).query)


# -- database helpers ---------------------------------------------------------


def add_authors(server: LiveServer, *names: str) -> None:
    with Session(server.engine) as session:
        session.add_all(Author(name=name) for name in names)
        session.commit()


def get_author(server: LiveServer, author_id: int) -> Author | None:
    with Session(server.engine) as session:
        return session.get(Author, author_id)


def first_author(server: LiveServer) -> Author:
    """The author with the lowest id: "Jane Austen" in the seeded database."""
    with Session(server.engine) as session:
        return session.scalars(select(Author).order_by(Author.id).limit(1)).one()


def author_names(server: LiveServer) -> list[str]:
    with Session(server.engine) as session:
        return sorted(session.scalars(select(Author.name)))


def author_id(server: LiveServer, name: str) -> int:
    with Session(server.engine) as session:
        return session.scalars(select(Author.id).where(Author.name == name)).one()


def author_book_titles(server: LiveServer, author_name: str) -> list[str]:
    with Session(server.engine) as session:
        return sorted(
            session.scalars(
                select(Book.title).join(Author).where(Author.name == author_name)
            )
        )


def add_books(server: LiveServer, *books: Book) -> None:
    with Session(server.engine) as session:
        session.add_all(books)
        session.commit()


def book_id(server: LiveServer, title: str) -> int:
    with Session(server.engine) as session:
        return session.scalars(select(Book.id).where(Book.title == title)).one()


def book_author_name(server: LiveServer, title: str) -> str | None:
    with Session(server.engine) as session:
        return session.scalars(
            select(Author.name).join(Book).where(Book.title == title)
        ).one_or_none()


def book_published(server: LiveServer, title: str) -> datetime.date | None:
    with Session(server.engine) as session:
        return session.scalars(select(Book.published).where(Book.title == title)).one()


def book_created_at(server: LiveServer, title: str) -> datetime.datetime | None:
    with Session(server.engine) as session:
        return session.scalars(select(Book.created_at).where(Book.title == title)).one()


def book_count(server: LiveServer) -> int:
    with Session(server.engine) as session:
        return session.scalar(select(func.count()).select_from(Book)) or 0
