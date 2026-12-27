import typing
from dataclasses import dataclass
from dataclasses import field


@dataclass
class Theme:
    folder: str  # The templates folder name to use
    base_template: str


@dataclass
class BootstrapTheme(Theme):
    """
    Bootstrap theme for Flask-Admin.
    """

    folder: typing.Literal["bootstrap4", "tabler"]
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


@dataclass
class TablerTheme(BootstrapTheme):
    """
    Tabler theme for Flask-Admin: a ``BootstrapTheme`` with ``folder``
    set to ``"tabler"``.

    Usage::

        t = TablerTheme(
            base_template='my_base.html', # relative your templates folder
            fluid=True
        )
        admin = Admin(app, name='microblog', theme=t)
    """

    folder: typing.Literal["tabler"] = field(default="tabler", kw_only=True)
