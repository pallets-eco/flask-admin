from pathlib import Path

import pytest
from flask import Flask
from jinja2 import StrictUndefined

from flask_admin import Admin
from flask_admin import form
from flask_admin.model.form import create_editable_list_form
from flask_admin.tests.test_model import MockModelView
from flask_admin.tests.test_model import Model
from flask_admin.theme import TablerTheme


def _make_app(template_folder: Path | None = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=str(template_folder) if template_folder else None,
    )
    app.config["SECRET_KEY"] = "1"
    app.testing = True
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_env.undefined = StrictUndefined
    try:
        from flask_babel import Babel
    except ImportError:
        pass
    else:
        Babel(app)
    return app


class EditableMockModelView(MockModelView):
    def scaffold_list_form(self, widget=None, validators=None):  # type: ignore[no-untyped-def]
        return create_editable_list_form(form.BaseForm, self.scaffold_form(), widget)


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_maps_use_flask_admin_config_keys() -> None:
    app = _make_app()
    app.config["FLASK_ADMIN_MAPS"] = True
    app.config["FLASK_ADMIN_MAPBOX_MAP_ID"] = "map-id"
    app.config["FLASK_ADMIN_MAPBOX_ACCESS_TOKEN"] = "map-token"
    app.config["FLASK_ADMIN_DEFAULT_CENTER_LAT"] = "1.5"
    app.config["FLASK_ADMIN_DEFAULT_CENTER_LONG"] = "2.5"
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(MockModelView(Model))

    data = app.test_client().get("/admin/model/new/").get_data(as_text=True)

    assert "window.FLASK_ADMIN_MAPS = true;" in data
    assert 'window.FLASK_ADMIN_MAPBOX_MAP_ID = "map-id";' in data
    assert 'window.FLASK_ADMIN_MAPBOX_ACCESS_TOKEN = "map-token";' in data
    assert 'window.FLASK_ADMIN_DEFAULT_CENTER_LAT = "1.5";' in data
    assert "vendor/leaflet/leaflet.js" in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_maps_disabled_by_default() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(MockModelView(Model))

    data = app.test_client().get("/admin/model/new/").get_data(as_text=True)

    assert "FLASK_ADMIN_MAPS" not in data
    assert "vendor/leaflet/leaflet.js" not in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
@pytest.mark.parametrize(
    "path", ["/admin/", "/admin/model/", "/admin/model/new/", "/admin/model/edit/?id=1"]
)
def test_tabler_brand_and_page_title_overridable_from_base(
    tmp_path: Path, path: str
) -> None:
    (tmp_path / "my_base.html").write_text(
        "{% extends 'admin/base.html' %}"
        "{% block brand %}CUSTOM-BRAND{% endblock %}"
        "{% block page_title %}CUSTOM-TITLE{% endblock %}"
    )
    app = _make_app(tmp_path)
    admin = Admin(app, theme=TablerTheme(base_template="my_base.html"))
    admin.add_view(MockModelView(Model))

    rv = app.test_client().get(path)

    assert rv.status_code == 200
    data = rv.get_data(as_text=True)
    assert "CUSTOM-BRAND" in data
    assert "CUSTOM-TITLE" in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_list_keeps_create_action_in_header() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(MockModelView(Model))

    data = app.test_client().get("/admin/model/").get_data(as_text=True)

    assert 'title="Create New Record"' in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_brand_links_to_index_view() -> None:
    app = _make_app()
    Admin(app, theme=TablerTheme(), url="/backoffice")

    data = app.test_client().get("/backoffice/").get_data(as_text=True)

    assert 'class="brand-link" href="/backoffice/"' in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_editable_columns_expose_bootstrap_global() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(EditableMockModelView(Model, column_editable_list=["col1"]))

    data = app.test_client().get("/admin/model/").get_data(as_text=True)

    alias = "window.bootstrap = window.bootstrap || window.tabler;"
    editable = "bootstrap5-editable/js/bootstrap-editable.min.js"
    assert alias in data
    assert data.index(alias) < data.index(editable)
