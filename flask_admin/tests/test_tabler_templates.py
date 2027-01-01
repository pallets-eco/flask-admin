import re
from pathlib import Path
from types import SimpleNamespace

import pytest
from bs4 import BeautifulSoup
from flask import Flask
from jinja2 import StrictUndefined
from wtforms import fields
from wtforms.validators import DataRequired

import flask_admin
from flask_admin import Admin
from flask_admin import BaseView
from flask_admin import expose
from flask_admin import form
from flask_admin._types import T_TRANSLATABLE
from flask_admin.babel import lazy_gettext
from flask_admin.contrib.fileadmin import FileAdmin
from flask_admin.menu import MenuDivider
from flask_admin.menu import MenuLink
from flask_admin.model.form import create_editable_list_form
from flask_admin.model.template import macro
from flask_admin.model.widgets import XEditableWidget
from flask_admin.tests import flask_babel_test_decorator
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


def _get(app: Flask, path: str) -> BeautifulSoup:
    rv = app.test_client().get(path)
    assert rv.status_code == 200
    return BeautifulSoup(rv.data, "html.parser")


class EditableMockModelView(MockModelView):
    list_form_base_class: type[form.BaseForm] = form.BaseForm

    def scaffold_list_form(self, widget=None, validators=None):  # type: ignore[no-untyped-def]
        # create_editable_list_form swaps the widget on the form's unbound fields,
        # so every view gets its own form.
        class EditableForm(form.BaseForm):
            col1 = fields.StringField()

        return create_editable_list_form(
            self.list_form_base_class, EditableForm, widget
        )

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

    soup = _get(app, "/admin/model/")

    link = soup.select_one('.page-header a[title="Create New Record"]')
    assert link is not None
    assert str(link["href"]).startswith("/admin/model/new/?url=")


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
@pytest.mark.parametrize(
    "path",
    [
        "/admin/",
        "/admin/model/",
        "/admin/model/new/",
        "/admin/model/new/?modal=True",
        "/admin/model/edit/?id=1",
        "/admin/model/details/?id=1",
        "/admin/files/",
    ],
)
def test_tabler_works_with_a_strict_csp(tmp_path: Path, path: str) -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme(), csp_nonce_generator=lambda: "n0nce")
    admin.add_view(
        EditableMockModelView(
            Model,
            column_editable_list=["col1"],
            column_filters=["col1"],
            can_view_details=True,
        )
    )
    admin.add_view(FileAdmin(str(tmp_path), name="Files", endpoint="files"))

    soup = _get(app, path)

    assert soup.select("script:not([nonce=n0nce])") == []
    assert soup.select("style") == []
    assert soup.select("[style]") == []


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


@flask_babel_test_decorator
@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
@pytest.mark.parametrize(
    "message",
    ["Please fill this in.", lazy_gettext("Please fill this in.")],
    ids=["str", "lazy"],
)
def test_tabler_shows_field_errors(message: T_TRANSLATABLE) -> None:
    class RequiredForm(form.BaseForm):
        col1 = fields.StringField(validators=[DataRequired(message)])

    class RequiredView(MockModelView):
        def scaffold_form(self) -> type[form.BaseForm]:
            return RequiredForm

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(RequiredView(Model))

    rv = app.test_client().post("/admin/model/new/", data={"col1": ""})

    soup = BeautifulSoup(rv.data, "html.parser")
    assert soup.select_one("input#col1.is-invalid") is not None
    errors = soup.select(".invalid-feedback li")
    assert [error.get_text() for error in errors] == ["Please fill this in."]


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_list_controls() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(
        MockModelView(
            Model,
            column_filters=["col1"],
            can_set_page_size=True,
            page_size=5,
            page_size_options=(5, 25),
        )
    )

    soup = _get(app, "/admin/model/?sort=0&custom=kept")
    page_sizes = soup.select(".card-header a.dropdown-item[href*=page_size]")
    assert [link.get_text() for link in page_sizes] == ["5 items", "25 items"]
    # Arguments of the application are not lost when filtering
    custom = soup.select_one("#filter_form input[name=custom]")
    assert custom is not None
    assert custom["value"] == "kept"

    # Same icons as in the Bootstrap 4 theme
    for url, icon in [
        ("?sort=0", "fa-chevron-up"),
        ("?sort=0&desc=1", "fa-chevron-down"),
    ]:
        chevron = _get(app, f"/admin/model/{url}").select_one("th.col-col1 span")
        assert chevron is not None
        assert chevron["class"] == ["fa", icon]


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_menu_divider_and_link_target() -> None:
    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(MockModelView(Model, category="Models"))
    admin.add_menu_item(MenuDivider(), target_category="Models")
    admin.add_menu_item(MenuLink(name="Docs", url="/docs", target="_blank"))

    soup = _get(app, "/admin/")

    divider = soup.select_one(".dropdown-menu .dropdown-divider")
    assert divider is not None
    assert divider.name == "div"
    link = soup.select_one('a[href="/docs"]')
    assert link is not None
    assert link["target"] == "_blank"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_tabler_modal_form_responses() -> None:
    class RejectingView(MockModelView):
        def validate_form(self, form):  # type: ignore[no-untyped-def]
            return False

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(MockModelView(Model, create_modal=True))
    admin.add_view(RejectingView(Model, create_modal=True, endpoint="rejecting"))
    client = app.test_client()
    htmx = {"HX-Request": "true"}
    data = {"col1": "a", "col2": "b", "col3": "c"}

    rv = client.post("/admin/rejecting/new/?modal=True", data=data, headers=htmx)
    assert rv.status_code == 422
    soup = BeautifulSoup(rv.data, "html.parser")
    alert = soup.select_one(".modal-body .alert")
    assert alert is not None
    assert "Failed to create record." in alert.get_text()

    rv = client.post("/admin/model/new/?modal=True", data=data, headers=htmx)
    assert rv.status_code == 204
    assert rv.headers["HX-Redirect"] == "/admin/model/"
    assert "Location" not in rv.headers

    # Without htmx nothing changes
    rv = client.post("/admin/model/new/?modal=True", data=data)
    assert rv.status_code == 302
    assert rv.location == "/admin/model/"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_bootstrap4_modal_responses_do_not_depend_on_htmx() -> None:
    app = _make_app()
    admin = Admin(app, theme=Bootstrap4Theme())
    admin.add_view(MockModelView(Model, create_modal=True))

    rv = app.test_client().post(
        "/admin/model/new/?modal=True",
        data={"col1": "a", "col2": "b", "col3": "c"},
        headers={"HX-Request": "true"},
    )

    assert rv.status_code == 302
    assert rv.location == "/admin/model/"
    assert "HX-Redirect" not in rv.headers


def test_exposed_view_runs_without_a_request() -> None:
    class PlainView(BaseView):
        @expose("/")
        def index(self) -> str:
            return "ok"

    app = _make_app()
    view = PlainView(endpoint="plain")
    Admin(app).add_view(view)

    with app.app_context():
        assert view.index() == "ok"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_theme_object_without_inline_editing_uses_x_editable() -> None:
    app = _make_app()
    theme = SimpleNamespace(
        folder="bootstrap4",
        base_template="admin/base.html",
        swatch="default",
        fluid=False,
    )
    admin = Admin(app, theme=theme)  # type: ignore[arg-type]
    admin.add_view(EditableMockModelView(Model, column_editable_list=["col1"]))

    page = _get(app, "/admin/model/")

    assert page.select("a[data-role='x-editable']")
    assert not page.select("[hx-get]")


def test_bootstrap4_view_can_use_the_ajax_edit_url_itself() -> None:
    class OwnEditorView(EditableMockModelView):
        @expose("/ajax/edit/")
        def own_editor(self) -> str:
            return "own editor"

    app = _make_app()
    admin = Admin(app, theme=Bootstrap4Theme())
    admin.add_view(OwnEditorView(Model, column_editable_list=["col1"]))
    admin.add_view(EditableMockModelView(Model, endpoint="other"))

    assert app.test_client().get("/admin/model/ajax/edit/").text == "own editor"
    rules = [str(rule) for rule in app.url_map.iter_rules()]
    assert "/admin/other/ajax/edit/" not in rules


def test_default_list_widget_is_still_an_x_editable_widget() -> None:
    class EditableForm(form.BaseForm):
        col1 = fields.StringField()

    list_form = create_editable_list_form(form.BaseForm, EditableForm)

    assert isinstance(list_form()["col1"].widget, XEditableWidget)


EDIT_URL = "/admin/model/ajax/edit/?pk=1&field=col1"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_saved_cell_is_formatted_by_a_template_macro(tmp_path: Path) -> None:
    (tmp_path / "my_list.html").write_text(
        "{% extends 'admin/model/list.html' %}"
        "{% macro shout(model, column) %}"
        "<b>{{ model[column]|upper }}!</b>"
        "{% endmacro %}"
    )
    app = _make_app(tmp_path)
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(
        EditableMockModelView(
            Model,
            data={1: Model(1, "a")},
            column_editable_list=["col1"],
            column_formatters={"col1": macro("shout")},
            list_template="my_list.html",
        )
    )

    rv = app.test_client().post(EDIT_URL, data={"col1": "saved"})

    assert rv.status_code == 200
    cell = BeautifulSoup(rv.data, "html.parser").select_one("button.editable-cell")
    assert cell is not None
    assert cell.get_text(strip=True) == "SAVED!"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_saved_cell_of_a_record_that_left_the_query() -> None:
    class DraftsView(EditableMockModelView):
        def get_one(self, id):  # type: ignore[no-untyped-def]
            model = super().get_one(id)
            return model if model and model.col1 == "draft" else None

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(
        DraftsView(Model, data={1: Model(1, "draft")}, column_editable_list=["col1"])
    )

    rv = app.test_client().post(EDIT_URL, data={"col1": "published"})

    cell = BeautifulSoup(rv.data, "html.parser").select_one("button.editable-cell")
    assert cell is not None
    assert cell.get_text() == "published"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_changing_the_primary_key_refreshes_the_list() -> None:
    class PkView(EditableMockModelView):
        def get_pk_value(self, model):  # type: ignore[no-untyped-def]
            return model.col1

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(
        PkView(Model, data={1: Model(1, "1")}, column_editable_list=["col1"])
    )
    client = app.test_client()

    assert "HX-Refresh" not in client.post(EDIT_URL, data={"col1": "1"}).headers
    assert client.post(EDIT_URL, data={"col1": "2"}).headers["HX-Refresh"] == "true"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_inline_editor_with_a_custom_csrf_field_name() -> None:
    class CustomSecureForm(form.SecureForm):
        class Meta(form.SecureForm.Meta):
            csrf_field_name = "my_token"

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    view = EditableMockModelView(
        Model,
        data={1: Model(1, "a")},
        column_editable_list=["col1"],
        list_form_base_class=CustomSecureForm,
    )
    admin.add_view(view)
    client = app.test_client()

    rv = client.post(EDIT_URL, data={"col1": "forged"})
    assert rv.status_code == 422
    assert view.updated_models == []

    token = BeautifulSoup(client.get(EDIT_URL).data, "html.parser").select_one(
        "input[name=my_token]"
    )
    assert token is not None
    rv = client.post(EDIT_URL, data={"col1": "b", "my_token": token["value"]})
    assert rv.status_code == 200
    assert [model.col1 for model in view.updated_models] == ["b"]


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_inline_editor_respects_is_editable() -> None:
    class ReadOnlyView(EditableMockModelView):
        def is_editable(self, name: str) -> bool:
            return False

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(ReadOnlyView(Model, column_editable_list=["col1"]))

    assert app.test_client().get(EDIT_URL).status_code == 404


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_x_editable_widget_warns_when_the_theme_uses_htmx() -> None:
    class XEditableView(EditableMockModelView):
        def get_list_form(self):  # type: ignore[no-untyped-def]
            return super().scaffold_list_form(widget=XEditableWidget())  # type: ignore[no-untyped-call]

    app = _make_app()
    admin = Admin(app, theme=TablerTheme())
    admin.add_view(XEditableView(Model, column_editable_list=["col1"]))

    with pytest.warns(UserWarning, match="Subclass HTMXEditableWidget instead"):
        app.test_client().get("/admin/model/")


def test_tabler_uses_nothing_of_bootstrap_4() -> None:
    package = Path(flask_admin.__file__).parent
    files = [
        path
        for folder in ("templates/tabler", "static/admin/css/tabler")
        for path in (package / folder).rglob("*.*")
    ]
    files += (package / "static/admin/js").glob("tabler_*.js")
    assert files

    pattern = re.compile("bootstrap-?4|bs4", re.IGNORECASE)
    assert [path for path in files if pattern.search(path.read_text())] == []
