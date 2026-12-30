import pytest

from flask_admin.form import BaseForm
from flask_admin.form.fields import JSONField


class JSONForm(BaseForm):
    payload = JSONField()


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
    form.payload.process_data(value)

    assert form.payload._value() == expected
