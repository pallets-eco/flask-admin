import pytest
from wtforms import Form

from flask_admin.form.fields import JSONField


class JSONForm(Form):
    data = JSONField()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "0"),
        (0.0, "0.0"),
        (False, "false"),
        ("", '""'),
        ([], "[]"),
        ({}, "{}"),
        ({"a": 1}, '{"a": 1}'),
        (None, "{}"),
    ],
)
def test_json_field_value_renders_falsy_json(value: object, expected: str) -> None:
    form = JSONForm()
    form.data.process_data(value)

    assert form.data._value() == expected
