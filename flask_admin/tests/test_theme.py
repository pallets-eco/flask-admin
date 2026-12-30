import inspect

from flask import Flask
from wtforms import BooleanField
from wtforms import Form
from wtforms import FormField
from wtforms import StringField

from flask_admin import Admin
from flask_admin import BaseView
from flask_admin import expose
from flask_admin.form import FormOpts
from flask_admin.form.rules import BaseRule
from flask_admin.form.rules import Group
from flask_admin.form.rules import Row
from flask_admin.form.rules import RuleSet
from flask_admin.model.widgets import InlineFormWidget
from flask_admin.theme import Bootstrap4Theme
from flask_admin.theme import BootstrapTheme
from flask_admin.theme import Theme


def test_bootstrap4_defaults() -> None:
    theme = Bootstrap4Theme()

    assert isinstance(theme, BootstrapTheme)
    assert theme.folder == "bootstrap4"
    assert theme.base_template == "admin/base.html"
    assert theme.swatch == "default"
    assert theme.fluid is False
    assert theme.horizontal is False


def test_bootstrap4_custom_options() -> None:
    theme = Bootstrap4Theme(
        base_template="custom.html",
        swatch="cerulean",
        fluid=True,
        horizontal=True,
    )

    assert theme.folder == "bootstrap4"
    assert theme.base_template == "custom.html"
    assert theme.swatch == "cerulean"
    assert theme.fluid is True
    assert theme.horizontal is True


def test_bootstrap4_accepts_folder_keyword_for_compatibility() -> None:
    theme = Bootstrap4Theme(folder="bootstrap4", swatch="cerulean")

    assert theme.folder == "bootstrap4"
    assert theme.swatch == "cerulean"


def test_bootstrap4_folder_is_keyword_only() -> None:
    params = inspect.signature(Bootstrap4Theme).parameters

    assert params["folder"].kind is inspect.Parameter.KEYWORD_ONLY
    assert list(params)[:3] == ["base_template", "swatch", "fluid"]


class InlineForm(Form):
    street = StringField()


class PersonForm(Form):
    name = StringField()
    active = BooleanField()
    address = FormField(InlineForm, widget=InlineFormWidget())  # type: ignore[arg-type]


class FormView(BaseView):
    form_rules: RuleSet | None = None

    @expose("/")
    def index(self) -> str:
        return self.render(
            "form_fields.html",
            form=PersonForm(),
            form_opts=FormOpts(form_rules=self.form_rules),
        )


def render_form(
    app: Flask, theme: Theme, rules: list[str | BaseRule] | None = None
) -> str:
    view = FormView(endpoint="form", url="form")
    if rules:
        view.form_rules = RuleSet(view, rules)  # type: ignore[arg-type]
    Admin(app, theme=theme).add_view(view)
    return app.test_client().get("/admin/form/").text


def test_forms_are_vertical_by_default(app: Flask) -> None:
    html = render_form(app, Bootstrap4Theme())

    assert html.count('<div class="form-group ">') == 4
    assert "col-sm-" not in html


def test_horizontal_forms_include_inline_forms(app: Flask) -> None:
    html = render_form(app, Bootstrap4Theme(horizontal=True))

    # name, active, address and the inline street field
    assert html.count('<div class="form-group row">') == 4
    assert html.count('class="col-form-label col-sm-2"') == 4
    assert html.count('<div class="col-sm-10') == 4
    assert html.count("<div") == html.count("</div>")


def test_horizontal_is_set_per_admin(app: Flask) -> None:
    horizontal = Admin(
        app, url="/a", endpoint="a", theme=Bootstrap4Theme(horizontal=True)
    )
    horizontal.add_view(FormView(endpoint="a_form", url="form"))
    vertical = Admin(app, url="/b", endpoint="b", theme=Bootstrap4Theme())
    vertical.add_view(FormView(endpoint="b_form", url="form"))
    client = app.test_client()

    assert client.get("/a/form/").text.count('<div class="col-sm-10') == 4
    assert client.get("/b/form/").text.count('<div class="col-sm-10') == 0


def test_horizontal_keeps_row_rule_fields_vertical(app: Flask) -> None:
    html = render_form(
        app,
        Bootstrap4Theme(horizontal=True),
        rules=[Row("name", "active"), Group("address", prepend="@")],
    )

    assert html.count('<div class="form-group col">') == 2
    # address and its inline street field
    assert html.count('<div class="form-group row">') == 2
    assert html.count("<div") == html.count("</div>")


def test_theme_without_horizontal_option_renders_vertical(app: Flask) -> None:
    html = render_form(app, Theme(folder="bootstrap4", base_template="admin/base.html"))

    assert html.count('<div class="form-group ">') == 4
