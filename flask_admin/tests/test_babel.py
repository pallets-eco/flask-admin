from unittest import mock
from unittest.mock import MagicMock

import pytest
from werkzeug.datastructures import MultiDict
from wtforms import StringField
from wtforms.validators import DataRequired

from flask_admin import babel
from flask_admin import helpers as h

# from flask_admin.babel import lazy_gettext
from flask_admin import translations
from flask_admin._types import T_TRANSLATABLE
from flask_admin.form import BaseForm

from . import flask_babel_test_decorator


@flask_babel_test_decorator
@pytest.mark.parametrize("dirname", [None, "foo/bar"])
@mock.patch("flask_admin.babel.get_current_view")
@mock.patch("flask_babel.Domain.get_translations_cache")
@mock.patch("flask_babel._get_current_context")
@mock.patch("flask_babel.get_locale", return_value="qux")
@mock.patch("babel.support.Translations")
def test_translations_path(
    _Translations: MagicMock,
    _get_locale: MagicMock,
    _get_current_context: MagicMock,
    _get_translations_cache: MagicMock,
    _get_current_view: MagicMock,
    dirname: str | None,
) -> None:
    _get_current_view.return_value.admin.translations_path = dirname
    _get_translations_cache.return_value = {}
    _dirname = dirname or translations.__path__[0]
    domain = babel.CustomDomain()
    assert domain.get_translations() == _Translations.return_value
    calls = [mock.call.load(translations.__path__[0], ["qux"], "admin")]
    if dirname:
        calls = [mock.call.load(dirname, ["qux"], "admin")] + calls
    assert _Translations.method_calls == calls


@flask_babel_test_decorator
@pytest.mark.parametrize(
    "msg", ["This field is required.", babel.lazy_gettext("This field is required.")]
)
def test_field_error_with_lazy_gettext(msg: T_TRANSLATABLE) -> None:
    class AForm(BaseForm):
        name = StringField("Name", validators=[DataRequired(msg)])

    frm = AForm(MultiDict())
    frm.validate()

    assert h.is_field_error(list(frm.name.errors)) is True
