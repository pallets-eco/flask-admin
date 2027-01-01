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

    Set ``horizontal=True`` to show form labels next to their fields instead of
    above them. Fields inside a :class:`~flask_admin.form.rules.Row` rule keep
    their labels above.
    """

    folder: typing.Literal["bootstrap4"]
    base_template: str = "admin/base.html"
    swatch: str = "default"
    fluid: bool = False
    horizontal: bool = False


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
