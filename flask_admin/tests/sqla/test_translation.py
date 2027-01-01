import pytest
from flask import Flask
from sqlalchemy import Column
from sqlalchemy import Integer
from sqlalchemy import String

from flask_admin.babel import gettext
from flask_admin.babel import lazy_gettext

from ... import Admin
from ...contrib.sqla import ModelView
from .. import flask_babel_test_decorator
from ..conftest import skip_or_return_session_or_db
from ..conftest import SQLAProviderProtocol
from ..conftest import T_LITERAL_SESSION_OR_DB
from .test_basic import create_models
from .test_basic import CustomModelView

try:
    from flask_babel import force_locale
except ImportError:
    pass  # The decorator marks translation tests as xfail without Flask-Babel.


@flask_babel_test_decorator
def test_column_label_translation(
    request: pytest.FixtureRequest,
    app: Flask,
    session_or_db: T_LITERAL_SESSION_OR_DB,
    sqla_db_ext: SQLAProviderProtocol,
) -> None:
    # We need to configure the default Babel locale _before_ the `babel` fixture is
    # initialised, so we have to use `request.getfixturevalue` to pull the fixture
    # within the test function rather than the test signature. The `admin` fixture
    # pulls in the `babel` fixture, which will then use the configuration here.
    app.config["BABEL_DEFAULT_LOCALE"] = "es"
    admin = request.getfixturevalue("admin")

    with app.app_context():
        Model1, _ = create_models(sqla_db_ext)

        label = gettext("Name")

    param = skip_or_return_session_or_db(sqla_db_ext, session_or_db)
    view = CustomModelView(
        Model1,
        param,
        column_list=["test1", "test3"],
        column_labels=dict(test1=label),
        column_filters=("test1",),
    )
    admin.add_view(view)

    client = app.test_client()

    rv = client.get("/admin/model1/?flt1_0=test")
    assert rv.status_code == 200
    assert '{"Nombre":' in rv.data.decode("utf-8")


@flask_babel_test_decorator
def test_unique_validator_translation_is_dynamic(
    app: Flask,
    sqla_db_ext: SQLAProviderProtocol,
    admin: Admin,
    session_or_db: T_LITERAL_SESSION_OR_DB,
) -> None:
    with app.app_context():

        class UniqueTable(sqla_db_ext.Base):  # type: ignore[misc, name-defined]
            __tablename__ = "uniquetable"
            id = Column(Integer, primary_key=True)
            value = Column(String, unique=True)

        sqla_db_ext.create_all()

        param = skip_or_return_session_or_db(sqla_db_ext, session_or_db)
        view = ModelView(UniqueTable, param)
        view.can_create = True
        admin.add_view(view)

        client = app.test_client()
        rv = client.post(
            "/admin/uniquetable/new",
            data=dict(id="1", value="hello"),
            follow_redirects=True,
        )
        assert rv.status_code == 200

        rv = client.post(
            "/admin/uniquetable/new",
            data=dict(id="1", value="hello"),
            follow_redirects=True,
        )
        assert rv.status_code == 200
        assert "Already exists." in rv.text

        with force_locale("fr"):
            rv = client.post(
                "/admin/uniquetable/new",
                data=dict(id="1", value="hello"),
                follow_redirects=True,
            )
            assert rv.status_code == 200
            assert "Existe déjà." in rv.text


@flask_babel_test_decorator
@pytest.mark.parametrize(
    "column, prefix", [("model1", ""), ("model1.test1", "model1 / ")]
)
def test_relationship_filter_localization(
    app: Flask,
    admin: Admin,
    session_or_db: T_LITERAL_SESSION_OR_DB,
    sqla_db_ext: SQLAProviderProtocol,
    column: str,
    prefix: str,
) -> None:
    param = skip_or_return_session_or_db(sqla_db_ext, session_or_db)
    # Reuse one view across locales so rebuilding the filters cannot hide eager labels.
    with app.test_request_context("/?flt1_0=test"), force_locale("en"):
        _, Model2 = create_models(sqla_db_ext)
        view = CustomModelView(
            Model2,
            param,
            column_filters=[column],
            column_labels={
                "model1": lazy_gettext("Edit"),
                "test1": lazy_gettext("Delete"),
            },
        )
        admin.add_view(view)
        groups = view._get_filter_groups()
        assert groups and f"{prefix}Edit / Delete" in groups

        with force_locale("de"):
            groups = view._get_filter_groups()
            assert groups and f"{prefix}Bearbeiten / Löschen" in groups
            assert view._get_list_filter_args() == [
                (0, f"{prefix}Bearbeiten / Löschen", "test")
            ]
