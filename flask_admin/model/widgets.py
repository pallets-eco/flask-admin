import typing as t
import warnings
from urllib.parse import quote
from urllib.parse import urlencode

from flask import json
from markupsafe import escape
from markupsafe import Markup
from wtforms import Field
from wtforms.widgets import html_params

from flask_admin._compat import as_unicode
from flask_admin._types import T_AJAX_SELECT_FIELD
from flask_admin.babel import gettext
from flask_admin.form import RenderTemplateWidget
from flask_admin.helpers import get_url


class InlineFieldListWidget(RenderTemplateWidget):
    def __init__(self) -> None:
        super().__init__("admin/model/inline_field_list.html")


class InlineFormWidget(RenderTemplateWidget):
    def __init__(self) -> None:
        super().__init__("admin/model/inline_form.html")

    def __call__(self, field: Field, **kwargs: t.Any) -> str:
        kwargs.setdefault("form_opts", getattr(field, "form_opts", None))
        return super().__call__(field, **kwargs)


class AjaxSelect2Widget:
    def __init__(self, multiple: bool = False) -> None:
        self.multiple = multiple

    def __call__(self, field: T_AJAX_SELECT_FIELD, **kwargs: t.Any) -> str:
        kwargs.setdefault("data-role", "select2-ajax")
        kwargs.setdefault("data-url", get_url(".ajax_lookup", name=field.loader.name))

        allow_blank = getattr(field, "allow_blank", False)
        if allow_blank and not self.multiple:
            kwargs["data-allow-blank"] = "1"

        kwargs.setdefault("id", field.id)
        kwargs.setdefault("type", "hidden")

        if self.multiple:
            result = []
            ids: list[str] = []

            for value in field.data:
                data = field.loader.format(value)
                result.append(data)
                ids.append(as_unicode(data[0]))  # type: ignore[index]

            separator = getattr(field, "separator", ",")

            kwargs["value"] = separator.join(ids)
            kwargs["data-json"] = json.dumps(result)
            kwargs["data-multiple"] = "1"
            kwargs["data-separator"] = separator
        else:
            data = field.loader.format(field.data)

            if data:
                kwargs["value"] = data[0]
                kwargs["data-json"] = json.dumps(data)

        placeholder = field.loader.options.get(
            "placeholder", gettext("Please select model")
        )
        kwargs.setdefault("data-placeholder", placeholder)

        minimum_input_length = int(field.loader.options.get("minimum_input_length", 1))
        kwargs.setdefault("data-minimum-input-length", minimum_input_length)

        kwargs.setdefault("data-separator", ",")

        return Markup(f"<input {html_params(name=field.name, **kwargs)}>")


def get_editable_cell_id(pk: t.Any, field_name: str) -> str:
    """
    Return the ``id`` of the table cell holding an inline editable value.

    Both parts are percent-encoded, so any primary key is safe to use inside an
    attribute selector.
    """
    return f"editable-cell-{quote(field_name, safe='')}-{quote(str(pk), safe='')}"


def get_editable_url(pk: t.Any, field_name: str) -> str:
    """
    Return the inline edit URL of a value, relative to the list view.
    """
    return f"./ajax/edit/?{urlencode({'pk': str(pk), 'field': field_name})}"


class HTMXEditableWidget:
    """
    WTForms widget providing HTMX-powered inline editing.

    Renders a button that loads the edit form from the ``ajax_edit`` endpoint
    into the popover shared by all cells of the list view.
    """

    def __call__(self, field: Field, **kwargs: t.Any) -> str:
        pk = kwargs.pop("pk", None)
        if pk is None:
            raise ValueError("HTMXEditableWidget requires 'pk'")

        display_value = escape(kwargs.get("display_value", ""))
        css_class = "editable-cell"
        if not display_value.strip():
            # an empty button would leave nothing to click on
            display_value = escape(gettext("Empty"))
            css_class += " editable-empty"

        params = {
            "type": "button",
            "id": f"editable-{field.name}-{pk}",
            "class": css_class,
            "title": gettext("Click to edit"),
            "aria-haspopup": "dialog",
            "hx-get": get_editable_url(pk, field.name),
            "hx-target": "#editable-popover",
            "hx-swap": "innerHTML",
            # only the last clicked cell may open the popover
            "hx-sync": "#editable-popover:replace",
        }
        return Markup(f"<button {html_params(**params)}>{display_value}</button>")


class XEditableWidget(HTMXEditableWidget):
    """
    Backwards compatibility alias raising DeprecationWarning.
    """

    warned = False

    def __call__(self, field: Field, **kwargs: t.Any) -> str:
        if not self.warned:
            self.warned = True
            warnings.warn(
                "XEditableWidget is deprecated; use HTMXEditableWidget instead",
                DeprecationWarning,
                stacklevel=2,
            )
        return super().__call__(field, **kwargs)
