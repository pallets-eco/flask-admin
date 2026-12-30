import flask
from werkzeug.datastructures import MultiDict
from wtforms import FieldList
from wtforms import Form
from wtforms import FormField
from wtforms import StringField
from wtforms.validators import DataRequired

from flask_admin import helpers
from flask_admin.babel import lazy_gettext
from flask_admin.form import BaseForm


def test_is_safe_url() -> None:
    app = flask.Flask(__name__)

    with app.test_request_context("http://127.0.0.1/admin/car/edit/"):
        assert helpers.is_safe_url("http://127.0.0.1/admin/car/")
        assert helpers.is_safe_url("https://127.0.0.1/admin/car/")
        assert helpers.is_safe_url("/admin/car/")
        assert helpers.is_safe_url("admin/car/")
        assert helpers.is_safe_url("http////www.google.com")

        assert not helpers.is_safe_url("http://127.0.0.2/admin/car/")
        assert not helpers.is_safe_url(" javascript:alert(document.domain)")
        assert not helpers.is_safe_url("javascript:alert(document.domain)")
        assert not helpers.is_safe_url("javascrip\nt:alert(document.domain)")
        assert not helpers.is_safe_url(r"\\www.google.com")
        assert not helpers.is_safe_url(r"\\/www.google.com")
        assert not helpers.is_safe_url("/////www.google.com")
        assert not helpers.is_safe_url("http:///www.google.com")
        assert not helpers.is_safe_url("https:////www.google.com")

        assert not helpers.is_safe_url("/admin/article/edit/?id=1&url=http:google.com")


class _EmailForm(Form):
    email = StringField("Email", validators=[DataRequired()])


class _PhoneListForm(Form):
    phones = FieldList(StringField("Phone", validators=[DataRequired()]), min_entries=2)


class _ContactForm(BaseForm):
    name = StringField("Name", validators=[DataRequired()])
    contact = FormField(_EmailForm)
    emails = FieldList(FormField(_EmailForm), min_entries=1)
    nested = FieldList(FormField(_PhoneListForm), min_entries=1)


def test_flash_errors_with_nested_errors(
    app: flask.Flask, babel: object | None
) -> None:
    with app.test_request_context():
        form = _ContactForm(MultiDict())
        assert not form.validate()

        helpers.flash_errors(form, message="Failed. %(error)s")

        required = "This field is required."
        assert flask.get_flashed_messages(with_categories=True) == [
            ("error", f"Failed. Name: {required}"),
            ("error", f"Failed. Contact: {required}"),
            ("error", f"Failed. Emails: {required}"),
            ("error", f"Failed. Nested: {required}, {required}"),
        ]


def test_flash_errors_with_lazy_label_and_message(
    app: flask.Flask, babel: object | None
) -> None:
    class LazyForm(BaseForm):
        name = StringField(
            lazy_gettext("Name"),
            validators=[DataRequired(message=lazy_gettext("Name is required."))],
        )

    with app.test_request_context():
        form = LazyForm(MultiDict())
        assert not form.validate()

        helpers.flash_errors(form, message="Failed. %(error)s")

        assert flask.get_flashed_messages(with_categories=True) == [
            ("error", "Failed. Name: Name is required.")
        ]
