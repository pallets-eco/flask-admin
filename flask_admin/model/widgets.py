import typing as t
import warnings
from urllib.parse import quote
from urllib.parse import urlencode

from flask import json
from markupsafe import escape
from markupsafe import Markup
from wtforms import Field
from wtforms import SelectField
from wtforms.widgets import html_params

from flask_admin._compat import _iter_raw_choices
from flask_admin._compat import as_unicode
from flask_admin._compat import text_type
from flask_admin._types import T_AJAX_SELECT_FIELD
from flask_admin.babel import gettext
from flask_admin.form import RenderTemplateWidget
from flask_admin.form import Select2Field
from flask_admin.helpers import get_current_view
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


def _theme_uses_htmx() -> bool:
    view = get_current_view()
    return bool(view and view.admin and view.admin.theme.inline_editing == "htmx")


class XEditableWidget:
    """
    WTForms widget that provides in-line editing for the list view.

    Determines how to display the x-editable/ajax form based on the
    field inside of the FieldList (StringField, IntegerField, etc).
    """

    def __call__(self, field: Field, **kwargs: t.Any) -> str:
        if _theme_uses_htmx():
            warnings.warn(
                f"{type(self).__name__} can't be edited in this theme, because it"
                " doesn't load x-editable. Subclass HTMXEditableWidget instead.",
                stacklevel=2,
            )

        display_value = kwargs.pop("display_value", "")
        kwargs.setdefault("data-value", display_value)

        kwargs.setdefault("data-role", "x-editable")
        kwargs.setdefault("data-url", "./ajax/update/")

        kwargs.setdefault("id", field.id)
        kwargs.setdefault("name", field.name)
        kwargs.setdefault("href", "#")

        if not kwargs.get("pk"):
            raise Exception("pk required")
        kwargs["data-pk"] = str(kwargs.pop("pk"))

        kwargs["data-csrf"] = kwargs.pop("csrf", "")

        kwargs = self.get_kwargs(field, kwargs)

        return Markup(f"<a {html_params(**kwargs)}>{escape(display_value)}</a>")

    def get_kwargs(self, field: Field, kwargs: dict[str, str]) -> dict[str, str]:
        """
        Return extra kwargs based on the field type.
        """
        if field.type == "StringField":
            kwargs["data-type"] = "text"
        elif field.type == "TextAreaField":
            kwargs["data-type"] = "textarea"
            kwargs["data-rows"] = "5"
        elif field.type == "BooleanField":
            kwargs["data-type"] = "select2"
            kwargs["data-value"] = "1" if field.data else ""
            # data-source = dropdown options
            kwargs["data-source"] = json.dumps(
                [
                    {"value": "", "text": gettext("No")},
                    {"value": "1", "text": gettext("Yes")},
                ]
            )
            kwargs["data-role"] = "x-editable-boolean"
        elif field.type in ["Select2Field", "SelectField"]:
            field = t.cast(Select2Field | SelectField, field)
            kwargs["data-type"] = "select2"
            choices = [
                {"value": x, "text": y} for x, y, _ in _iter_raw_choices(field.choices)
            ]

            # prepend a blank field to choices if allow_blank = True
            if getattr(field, "allow_blank", False):
                choices.insert(0, {"value": "__None", "text": ""})

            # json.dumps fixes issue with unicode strings not loading correctly
            kwargs["data-source"] = json.dumps(choices)
        elif field.type == "DateField":
            kwargs["data-type"] = "combodate"
            kwargs["data-format"] = "YYYY-MM-DD"
            kwargs["data-template"] = "YYYY-MM-DD"
            kwargs["data-role"] = "x-editable-combodate"
        elif field.type == "DateTimeField":
            kwargs["data-type"] = "combodate"
            kwargs["data-format"] = "YYYY-MM-DD HH:mm:ss"
            kwargs["data-template"] = "YYYY-MM-DD  HH:mm:ss"
            # x-editable-combodate uses 1 minute increments
            kwargs["data-role"] = "x-editable-combodate"
        elif field.type == "TimeField":
            kwargs["data-type"] = "combodate"
            kwargs["data-format"] = "HH:mm:ss"
            kwargs["data-template"] = "HH:mm:ss"
            kwargs["data-role"] = "x-editable-combodate"
        elif field.type == "IntegerField":
            kwargs["data-type"] = "number"
        elif field.type in ["FloatField", "DecimalField"]:
            kwargs["data-type"] = "number"
            kwargs["data-step"] = "any"
        elif field.type in [
            "QuerySelectField",
            "ModelSelectField",
            "QuerySelectMultipleField",
            "KeyPropertyField",
        ]:
            field = t.cast(SelectField, field)
            # QuerySelectField and ModelSelectField are for relations
            kwargs["data-type"] = "select2"

            choices = []
            selected_ids = []
            for field_choices in field.iter_choices():
                if len(field_choices) == 3:  # wtforms <3.1, >=3.1.1, <3.2
                    field_choices = t.cast(tuple[t.Any, t.Any, bool], field_choices)
                    value, label, selected = field_choices
                else:
                    value, label, selected, _ = field_choices
                try:
                    label = text_type(label)
                except TypeError:
                    # unable to display text value
                    label = ""
                choices.append({"value": text_type(value), "text": label})
                if selected:
                    selected_ids.append(value)

            # blank field is already included if allow_blank
            kwargs["data-source"] = json.dumps(choices)

            if field.type == "QuerySelectMultipleField":
                kwargs["data-role"] = "x-editable-select2-multiple"

                # must use id instead of text or prefilled values won't work
                separator = getattr(field, "separator", ",")
                kwargs["data-value"] = separator.join(selected_ids)
            else:
                kwargs["data-value"] = text_type(selected_ids[0])
        else:
            raise Exception(f"Unsupported field type: {type(field)}")

        return kwargs


def get_editable_cell_id(pk: object, field_name: str) -> str:
    """
    Return the ``id`` of the table cell holding an inline editable value.

    Both parts are percent-encoded, so any primary key is safe to use inside an
    attribute selector.
    """
    return f"editable-cell-{quote(field_name, safe='')}-{quote(str(pk), safe='')}"


def get_editable_url(pk: object, field_name: str) -> str:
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
            # Without a settle delay, htmx handles the form as soon as it is shown.
            # Otherwise a quick Enter would submit it natively and lose the value.
            "hx-swap": "innerHTML settle:0ms",
            # only the last clicked cell may open the popover
            "hx-sync": "#editable-popover:replace",
            # a hung request would keep the editor from closing
            "hx-request": '{"timeout": 30000}',
        }
        return Markup(f"<button {html_params(**params)}>{display_value}</button>")


class EditableWidget:
    """
    Default widget of the editable list view. Renders what the theme's
    ``inline_editing`` setting asks for.
    """

    def __init__(self) -> None:
        self._htmx_widget = HTMXEditableWidget()
        self._x_editable_widget = XEditableWidget()

    def __call__(self, field: Field, **kwargs: t.Any) -> str:
        if _theme_uses_htmx():
            return self._htmx_widget(field, **kwargs)
        return self._x_editable_widget(field, **kwargs)
