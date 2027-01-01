import typing as t
from re import compile
from re import sub
from urllib.parse import parse_qs
from urllib.parse import urljoin
from urllib.parse import urlparse

from flask import current_app
from flask import flash
from flask import g
from flask import has_request_context
from flask import request
from flask import url_for
from flask.typing import ResponseReturnValue
from flask.wrappers import Response
from jinja2 import pass_context
from jinja2.runtime import Context
from werkzeug.datastructures import ImmutableMultiDict
from wtforms.fields.core import Field
from wtforms.form import BaseForm
from wtforms.form import Form
from wtforms.validators import DataRequired
from wtforms.validators import InputRequired

from flask_admin._compat import iteritems

from ._compat import string_types
from ._types import T_MODEL_VIEW

VALID_SCHEMES = ["http", "https"]
_substitute_whitespace = compile(r"[\s\x00-\x08\x0B\x0C\x0E-\x19]+").sub
_fix_multiple_slashes = compile(r"(^([^/]+:)?//)/*").sub


def set_current_view(view: T_MODEL_VIEW) -> None:
    g._admin_view = view


def get_current_view() -> t.Any | None:
    """
    Get current administrative view.
    """
    return getattr(g, "_admin_view", None)


def is_htmx_theme() -> bool:
    """
    Check if the theme of the current administrative view uses htmx.
    """
    view = get_current_view()
    return bool(
        view
        and view.admin
        # a custom theme object may not derive from Theme
        and getattr(view.admin.theme, "inline_editing", None) == "htmx"
    )


def is_htmx_modal_request() -> bool:
    """
    Check if a modal window of an htmx theme sent the current request.
    """
    return (
        has_request_context()
        and "HX-Request" in request.headers
        and bool(request.args.get("modal"))
        and is_htmx_theme()
    )


def make_htmx_modal_response(rv: ResponseReturnValue) -> Response:
    """
    Turn the response of a form view into one for a form in a modal window.

    A redirect means that the form is done, so the whole page follows it. Otherwise
    a submitted form comes back with its errors and stays in the modal.
    """
    response = current_app.make_response(rv)
    if response.location:
        response.headers["HX-Redirect"] = response.headers.pop("Location")
        response.status_code = 204
        response.set_data(b"")
    elif request.method == "POST" and response.status_code == 200:
        response.status_code = 422
    return response


def get_url(endpoint: str, **kwargs: t.Any) -> str:
    """
    Alternative to Flask `url_for`.
    If there's current administrative view, will call its `get_url`. If there's
    none - will use generic `url_for`.

    :param endpoint:
        Endpoint name
    :param kwargs:
        View arguments
    """
    view = get_current_view()

    if not view:
        return url_for(endpoint, **kwargs)

    return view.get_url(endpoint, **kwargs)


def is_required_form_field(field: Field) -> bool:
    """
    Check if form field has `DataRequired`, `InputRequired`, or
    `FieldListInputRequired` validators.

    :param field:
        WTForms field to check
    """
    from flask_admin.form.validators import FieldListInputRequired

    for validator in field.validators:
        if isinstance(validator, DataRequired | InputRequired | FieldListInputRequired):
            return True
    return False


def is_form_submitted() -> bool:
    """
    Check if current method is PUT or POST
    """
    return bool(request and request.method in ("PUT", "POST"))


def validate_form_on_submit(form: Form) -> bool:
    """
    If current method is PUT or POST, validate form and return validation status.
    """
    return is_form_submitted() and form.validate()


def get_form_data() -> ImmutableMultiDict[str, str] | None:
    """
    If current method is PUT or POST, return concatenated `request.form` with
    `request.files` or `None` otherwise.
    """
    if is_form_submitted():
        formdata = request.form
        if request.files:
            formdata = formdata.copy()  # type: ignore[assignment]
            formdata.update(request.files)
        return formdata

    return None


def is_string(value: t.Any) -> bool:
    """
    Check if the value is a string or LazyString.
    """

    return isinstance(value, string_types)


def is_field_error(errors: list[t.Any] | tuple[t.Any, ...] | None) -> bool:
    """
    Check if wtforms field has error without checking its children.

    :param errors:
        Errors list.
    """

    if isinstance(errors, list | tuple):
        return any(is_string(e) for e in errors)

    return False


def _iter_error_messages(errors: object) -> t.Iterator[str]:
    # FormField errors are a dict and FieldList errors a list of the entries'
    # errors, so nested fields can hold dicts and lists at any depth.
    if isinstance(errors, dict):
        for value in errors.values():
            yield from _iter_error_messages(value)
    elif isinstance(errors, list | tuple):
        for value in errors:
            yield from _iter_error_messages(value)
    else:
        yield str(errors)


def flash_errors(form: BaseForm, message: str) -> None:
    from flask_admin.babel import gettext

    for field_name, errors in iteritems(form.errors):
        errors = (
            form[field_name].label.text + ": " + ", ".join(_iter_error_messages(errors))
        )
        flash(gettext(message, error=str(errors)), "error")


@pass_context
def resolve_ctx(context: Context) -> None:
    """
    Resolve current Jinja2 context and store it for general consumption.
    """
    g._admin_render_ctx = context


def get_render_ctx() -> Context | None:
    """
    Get view template context.
    """
    return getattr(g, "_admin_render_ctx", None)


def prettify_class_name(name: str) -> str:
    """
    Split words in PascalCase string into separate words.

    :param name:
        String to split
    """
    return sub(r"(?<=.)([A-Z])", r" \1", name)


def is_safe_url(target: str) -> bool:
    # prevent urls like "\\www.google.com"
    # some browser will change \\ to // (eg: Chrome)
    # refs https://stackoverflow.com/questions/10438008
    target = target.replace("\\", "/")

    # handle cases like "j a v a s c r i p t:"
    target = _substitute_whitespace("", target)

    # Chrome and FireFox "fix" more than two slashes into two after protocol
    target = _fix_multiple_slashes(lambda m: m.group(1), target, 1)

    # prevent urls starting with "javascript:"
    target_info = urlparse(target)
    target_scheme = target_info.scheme
    if target_scheme and target_scheme not in VALID_SCHEMES:
        return False

    ref_url = urlparse(request.host_url)
    test_url = urlparse(urljoin(request.host_url, target))

    # Outer URL must be on the same host.
    if ref_url.netloc != test_url.netloc:
        return False

    # If target contains ?url=..., that URL must also be on our host.
    query_url = parse_qs(test_url.query).get("url")
    if query_url:
        nested_url = urlparse(query_url[0])

        # If it has a scheme, it must be a valid HTTP(S) URL.
        if nested_url.scheme and nested_url.scheme not in VALID_SCHEMES:
            return False

        # If it has a hostname, it must be our host.
        if nested_url.netloc and nested_url.netloc != ref_url.netloc:
            return False

        # "http:google.com" / "https:google.com" are malformed
        # absolute URLs: they have a scheme but no hostname.
        if nested_url.scheme and not nested_url.netloc:
            return False

    return True


def get_redirect_target(param_name: str = "url") -> str | None:
    target = request.values.get(param_name)

    if target and is_safe_url(target):
        return target
    return None
