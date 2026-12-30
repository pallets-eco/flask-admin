import typing
from dataclasses import dataclass
from dataclasses import field


@dataclass
class Theme:
    folder: str  # The templates folder name to use
    base_template: str
    # What `column_editable_list` uses to edit values in the list view. With "htmx",
    # the theme has to provide the `admin/model/editable_cell*.html` templates.
    inline_editing: typing.Literal["x-editable", "htmx"] = field(
        default="x-editable", kw_only=True
    )


@dataclass
class BootstrapTheme(Theme):
    """
    Bootstrap theme for Flask-Admin.
    """

    folder: typing.Literal["bootstrap4"]
    base_template: str = "admin/base.html"
    swatch: str = "default"
    fluid: bool = False


@dataclass
class Bootstrap4Theme(BootstrapTheme):
    """
    Bootstrap 4 theme for Flask-Admin: a ``BootstrapTheme`` with ``folder``
    set to ``"bootstrap4"``.

    Usage::

        t = Bootstrap4Theme(
            base_template='my_base.html', # relative your templates folder
            swatch='cerulean',
            fluid=True
        )
        admin = Admin(app, name='microblog', theme=t)
    """

    folder: typing.Literal["bootstrap4"] = field(default="bootstrap4", kw_only=True)


TablerPrimary = typing.Literal[
    "azure",
    "blue",
    "cyan",
    "green",
    "indigo",
    "inverted",
    "lime",
    "orange",
    "pink",
    "purple",
    "red",
    "teal",
    "yellow",
]
TablerBase = typing.Literal["gray", "neutral", "pink", "slate", "stone", "zinc"]


@dataclass
class TablerTheme(Theme):
    """
    Tabler theme for Flask-Admin.

    :param base_template: Base template, relative to your templates folder.
    :param fluid: Use the full page width instead of ``container-xl``.
    :param primary: Tabler primary colour. ``None`` keeps Tabler's default.
    :param base: Tabler base (gray scale) palette. ``None`` keeps Tabler's default.

    Usage::

        t = TablerTheme(
            base_template='my_base.html',
            fluid=True,
            primary='teal',
            base='slate',
        )
        admin = Admin(app, name='microblog', theme=t)
    """

    folder: typing.Literal["tabler"] = field(default="tabler", kw_only=True)
    inline_editing: typing.Literal["htmx"] = field(default="htmx", kw_only=True)
    base_template: str = "admin/base.html"
    fluid: bool = False
    primary: TablerPrimary | None = None
    base: TablerBase | None = None
