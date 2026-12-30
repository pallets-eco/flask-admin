import inspect

from flask_admin.theme import Bootstrap4Theme
from flask_admin.theme import BootstrapTheme


def test_bootstrap4_defaults() -> None:
    theme = Bootstrap4Theme()

    assert isinstance(theme, BootstrapTheme)
    assert theme.folder == "bootstrap4"
    assert theme.base_template == "admin/base.html"
    assert theme.swatch == "default"
    assert theme.fluid is False


def test_bootstrap4_custom_options() -> None:
    theme = Bootstrap4Theme(
        base_template="custom.html",
        swatch="cerulean",
        fluid=True,
    )

    assert theme.folder == "bootstrap4"
    assert theme.base_template == "custom.html"
    assert theme.swatch == "cerulean"
    assert theme.fluid is True


def test_bootstrap4_accepts_folder_keyword_for_compatibility() -> None:
    theme = Bootstrap4Theme(folder="bootstrap4", swatch="cerulean")

    assert theme.folder == "bootstrap4"
    assert theme.swatch == "cerulean"


def test_bootstrap4_folder_is_keyword_only() -> None:
    params = inspect.signature(Bootstrap4Theme).parameters

    assert params["folder"].kind is inspect.Parameter.KEYWORD_ONLY
    assert list(params)[:3] == ["base_template", "swatch", "fluid"]
