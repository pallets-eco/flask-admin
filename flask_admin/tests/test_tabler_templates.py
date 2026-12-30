from pathlib import Path

import pytest
from flask import Flask
from jinja2 import StrictUndefined
from wtforms import fields

from flask_admin import Admin
from flask_admin import form
from flask_admin.model.form import create_editable_list_form
from flask_admin.tests.test_model import MockModelView
from flask_admin.tests.test_model import Model
from flask_admin.theme import Bootstrap4Theme
from flask_admin.theme import BootstrapTheme
from flask_admin.theme import TablerTheme
from flask_admin.theme import Theme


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


class EditableForm(form.BaseForm):
    col1 = fields.StringField()


class EditableMockModelView(MockModelView):
    def scaffold_list_form(self, widget=None, validators=None):  # type: ignore[no-untyped-def]
        # create_editable_list_form swaps the widget on the form's unbound fields,
        # so it gets its own form instead of test_model's shared one.
        return create_editable_list_form(form.BaseForm, EditableForm, widget)

    def get_list(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        # The list view goes over the rows twice when columns are editable
        count, rows = super().get_list(*args, **kwargs)
        return count, list(rows)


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
def test_inline_editing_is_chosen_by_the_theme() -> None:
    def list_view(theme: Theme) -> str:
        app = _make_app()
        admin = Admin(app, theme=theme)
        admin.add_view(EditableMockModelView(Model, column_editable_list=["col1"]))
        client = app.test_client()
        # x-editable themes have no templates for the htmx endpoint
        uses_htmx = theme.inline_editing == "htmx"
        rv = client.get("/admin/model/ajax/edit/?pk=1&field=col1")
        assert rv.status_code == (200 if uses_htmx else 404)
        return client.get("/admin/model/").get_data(as_text=True)

    data = list_view(TablerTheme())
    assert 'class="editable-cell' in data
    assert 'id="editable-popover"' in data
    assert "vendor/htmx/htmx.min.js" in data
    assert "x-editable" not in data

    data = list_view(Bootstrap4Theme())
    assert 'data-role="x-editable"' in data
    assert "vendor/x-editable/js/bootstrap4-editable.min.js" in data
    assert "htmx" not in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
@pytest.mark.parametrize(
    ("theme", "html"),
    [
        (TablerTheme(primary="teal"), '<html data-bs-theme-primary="teal">'),
        (TablerTheme(base="slate"), '<html data-bs-theme-base="slate">'),
        (
            TablerTheme(primary="red", base="zinc"),
            '<html data-bs-theme-primary="red" data-bs-theme-base="zinc">',
        ),
    ],
)
def test_tabler_primary_and_base_set_theme_attributes(
    theme: TablerTheme, html: str
) -> None:
    app = _make_app()
    Admin(app, theme=theme)

    data = app.test_client().get("/admin/").get_data(as_text=True)

    assert html in data
    assert data.count("vendor/tabler/css/tabler-themes.min.css") == 1


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_default_theme_loads_no_colour_theme() -> None:
    app = _make_app()
    Admin(app, theme=TablerTheme())

    data = app.test_client().get("/admin/").get_data(as_text=True)

    assert "<html>" in data
    assert "tabler-themes.min.css" not in data


def test_tabler_theme_is_not_a_bootstrap_theme() -> None:
    theme = TablerTheme()

    assert not isinstance(theme, BootstrapTheme)
    assert not hasattr(theme, "swatch")
    assert theme.folder == "tabler"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
@pytest.mark.parametrize(
    ("fluid", "container"), [(False, "container-xl"), (True, "container-fluid")]
)
def test_tabler_fluid_controls_page_container(fluid: bool, container: str) -> None:
    app = _make_app()
    Admin(app, theme=TablerTheme(fluid=fluid))

    data = app.test_client().get("/admin/").get_data(as_text=True)
    page = data[data.index('class="page-wrapper"') :]

    assert f'<div class="{container}">' in page
    assert "container-xl" not in page if fluid else "container-fluid" not in page


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_theme_script_runs_before_body() -> None:
    app = _make_app()
    Admin(app, theme=TablerTheme())

    data = app.test_client().get("/admin/").get_data(as_text=True)

    assert data.index("admin/js/tabler_theme.js") < data.index("<body>")
    assert data.count("admin/js/tabler_theme.js") == 1


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_has_no_inline_style_block() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme(), csp_nonce_generator=lambda: "n0nce")
    admin.add_view(MockModelView(Model))

    data = app.test_client().get("/admin/model/new/").get_data(as_text=True)

    assert "<style" not in data
    assert "<script>" not in data


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_prepend_and_append_use_input_group_text() -> None:
    from flask_admin.form import rules

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(
        MockModelView(
            Model,
            form_create_rules=(
                rules.Group("col1", prepend="BEFORE", append="AFTER"),
                "col2",
                "col3",
                "age",
            ),
        )
    )

    data = app.test_client().get("/admin/model/new/").get_data(as_text=True)

    assert '<span class="input-group-text">BEFORE</span>' in data
    assert '<span class="input-group-text">AFTER</span>' in data
    assert "input-group-prepend" not in data
    assert "input-group-append" not in data
