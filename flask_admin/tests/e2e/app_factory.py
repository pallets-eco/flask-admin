"""Flask app factory for the end-to-end browser tests.

Builds a small SQLAlchemy-backed admin (Author with inline Books, Book views
exercising select2, date pickers, filters, export and page-size options, a
modal-enabled Author view, plus a FileAdmin instance). The admin is rendered
with the Bootstrap 4 theme unless another ``theme`` is passed to
:func:`create_app`.

Passing ``csrf=True`` to :func:`create_app` builds the same views on top of
Flask-Admin's session-based ``SecureForm`` so CSRF handling can be exercised.
"""

from pathlib import Path

from flask import Flask
from flask_babel import Babel
from flask_sqlalchemy import SQLAlchemy
from wtforms.validators import InputRequired

from flask_admin import Admin
from flask_admin.contrib.fileadmin import FileAdmin
from flask_admin.contrib.sqla import ModelView
from flask_admin.contrib.sqla.filters import FilterEqual
from flask_admin.form import rules
from flask_admin.form import SecureForm
from flask_admin.model.form import InlineFormAdmin
from flask_admin.theme import Bootstrap4Theme
from flask_admin.theme import Theme

db = SQLAlchemy()


class Author(db.Model):  # type: ignore[misc, name-defined]
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(64), nullable=False)
    nickname = db.Column(db.String(64))
    born_on = db.Column(db.Date)

    def __str__(self) -> str:
        return self.name


class Book(db.Model):  # type: ignore[misc, name-defined]
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(128), nullable=False)
    pages = db.Column(db.Integer)
    published = db.Column(db.Date)
    created_at = db.Column(db.DateTime)
    author_id = db.Column(db.Integer, db.ForeignKey(Author.id))
    author = db.relationship(Author, backref="books")

    def __str__(self) -> str:
        return self.title


class BookInline(InlineFormAdmin):
    # Only the title is edited inline, so each inline card has a single input.
    form_columns = ("id", "title")


class AuthorView(ModelView):
    can_view_details = True
    column_filters = ["name"]
    column_searchable_list = ["name"]
    column_editable_list = ["name", "nickname", "born_on"]
    form_args = {
        "name": {"validators": [InputRequired()]},
    }
    inline_models = (BookInline(Book),)


class AuthorModalView(ModelView):
    can_view_details = True
    create_modal = True
    edit_modal = True
    details_modal = True
    form_args = {
        "name": {"validators": [InputRequired()]},
    }


# Filter options are read once when the view is created, before any rows exist,
# so they are fixed here to match the ids of the two seeded authors.
AUTHOR_FILTER_OPTIONS = [("1", "Jane Austen"), ("2", "Charles Dickens")]


class BookView(ModelView):
    """Plain Book view: select2 author field, pickers, filters, export, paging."""

    can_export = True
    export_types = ["csv"]
    can_set_page_size = True
    page_size_options = (10, 20, 50)
    column_list = ["title", "author", "pages", "published", "created_at"]
    column_searchable_list = ["title"]
    column_editable_list = ["author"]
    column_filters = [
        "title",
        "pages",
        "published",
        "author",
        # A filter with fixed options renders as a dropdown instead of free text.
        FilterEqual(Book.author_id, "Author Dropdown", options=AUTHOR_FILTER_OPTIONS),
    ]
    form_columns = ["title", "author", "pages", "published", "created_at"]
    form_args = {
        "title": {"validators": [InputRequired()]},
    }


class BookAjaxView(ModelView):
    """Book view with an AJAX-backed select2 author field, next to the title."""

    column_list = ["title", "author"]
    form_columns = ["title", "author"]
    form_ajax_refs = {"author": {"fields": ["name"]}}
    form_rules = [rules.Row("title", "author")]


class E2EFileAdmin(FileAdmin):
    # Text files open in the editor; everything else (e.g. .csv) is downloaded.
    editable_extensions = ("txt",)


class AuthorSecureView(AuthorView):
    form_base_class = SecureForm


class BookSecureView(BookView):
    form_base_class = SecureForm


def create_app(workdir: Path, csrf: bool = False, theme: Theme | None = None) -> Flask:
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "e2e-secret"
    app.config["WTF_CSRF_ENABLED"] = False
    app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{workdir / 'e2e.db'}"
    # The live server runs in a separate thread, so allow cross-thread use.
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "connect_args": {"check_same_thread": False}
    }

    Babel(app)
    db.init_app(app)

    admin = Admin(app, name="E2E", theme=theme or Bootstrap4Theme())
    if csrf:
        admin.add_view(AuthorSecureView(Author, db.session, endpoint="author"))
        admin.add_view(BookSecureView(Book, db.session, name="Books", endpoint="book"))
    else:
        admin.add_view(AuthorView(Author, db.session))
        admin.add_view(
            AuthorModalView(
                Author, db.session, name="Author Modal", endpoint="authormodal"
            )
        )
        admin.add_view(BookView(Book, db.session, name="Books"))
        admin.add_view(
            BookAjaxView(Book, db.session, name="Book Ajax", endpoint="bookajax")
        )

    files_dir = workdir / "files"
    files_dir.mkdir(exist_ok=True)
    # No base_url: with one set, downloads redirect to that URL instead of being
    # served by the download view.
    admin.add_view(E2EFileAdmin(str(files_dir), name="Files", endpoint="fileadmin"))

    return app
