import typing as t
from datetime import date
from datetime import datetime
from datetime import time

import peewee
import pytest
from flask import Flask
from peewee import SqliteDatabase
from wtforms import fields
from wtforms import StringField
from wtforms import validators

from flask_admin import Admin
from flask_admin import form
from flask_admin._compat import as_unicode
from flask_admin._compat import iteritems
from flask_admin._types import T_PEEWEE_MODEL
from flask_admin.contrib.peewee import filters
from flask_admin.contrib.peewee import ModelView
from flask_admin.form import BaseForm
from flask_admin.form.widgets import Select2Widget
from flask_admin.model.form import InlineFormAdmin


class CustomModelView(ModelView):
    def __init__(
        self,
        model: type[T_PEEWEE_MODEL],
        name: SqliteDatabase | None = None,
        category: str | None = None,
        endpoint: str | None = None,
        url: str | None = None,
        **kwargs: t.Any,
    ) -> None:
        for k, v in iteritems(kwargs):
            setattr(self, k, v)

        super().__init__(model, name, category, endpoint, url)


class BaseModel(peewee.Model):
    id: peewee.AutoField

    class Meta:
        database = peewee.SqliteDatabase(None)


class Model1(BaseModel):
    def __init__(
        self,
        test1: t.Any = None,
        test2: t.Any = None,
        test3: t.Any = None,
        test4: t.Any = None,
        date_field: t.Any = None,
        timeonly_field: t.Any = None,
        datetime_field: t.Any = None,
        bool_field: t.Any = None,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(**kwargs)

        self.test1 = test1
        self.test2 = test2
        self.test3 = test3
        self.test4 = test4
        self.date_field = date_field
        self.timeonly_field = timeonly_field
        self.datetime_field = datetime_field
        self.bool_field = bool_field

    test1 = peewee.CharField(max_length=20, null=True)
    test2 = peewee.CharField(max_length=20, null=True)
    test3 = peewee.TextField(null=True)
    test4 = peewee.TextField(null=True)
    date_field = peewee.DateField(null=True)
    timeonly_field = peewee.TimeField(null=True)
    datetime_field = peewee.DateTimeField(null=True)
    bool_field = peewee.BooleanField(null=True)
    int_field = peewee.IntegerField(null=True)
    float_field = peewee.FloatField(null=True)

    def __str__(self) -> str:
        # "or ''" fixes error when loading choices for relation field:
        # TypeError: coercing to Unicode: need string or buffer, NoneType found
        return self.test1 or ""


class Model2(BaseModel):
    def __init__(
        self,
        char_field: t.Any = None,
        int_field: t.Any = None,
        float_field: t.Any = None,
        bool_field: t.Any = 0,
        **kwargs: t.Any,
    ) -> None:
        super().__init__(**kwargs)

        self.char_field = char_field
        self.int_field = int_field
        self.float_field = float_field
        self.bool_field = bool_field

    char_field = peewee.CharField(max_length=20)
    int_field = peewee.IntegerField(null=True)
    float_field = peewee.FloatField(null=True)
    bool_field = peewee.BooleanField(null=True)

    # Relation
    model1 = peewee.ForeignKeyField(Model1, null=True)


def create_models(
    db: peewee.SqliteDatabase,
) -> tuple[type[Model1], type[Model2]]:
    models = (Model1, Model2)
    db.bind(models)
    db.connect()
    db.create_tables(models)

    return Model1, Model2


def fill_db(Model1: type[Model1], Model2: type[Model2]) -> None:
    Model1("test1_val_1", "test2_val_1").save()
    Model1("test1_val_2", "test2_val_2").save()
    Model1("test1_val_3", "test2_val_3").save()
    Model1("test1_val_4", "test2_val_4").save()
    Model1(None, "empty_obj").save()

    Model2("char_field_val_1", None, None, bool_field=True).save()
    Model2("char_field_val_2", None, None, bool_field=False).save()
    Model2("char_field_val_3", 5000, 25.9).save()
    Model2("char_field_val_4", 9000, 75.5).save()
    Model2("char_field_val_5", 6169453081680413441).save()

    Model1("date_obj1", date_field=date(2014, 11, 17)).save()
    Model1("date_obj2", date_field=date(2013, 10, 16)).save()
    Model1("timeonly_obj1", timeonly_field=time(11, 10, 9)).save()
    Model1("timeonly_obj2", timeonly_field=time(10, 9, 8)).save()
    Model1("datetime_obj1", datetime_field=datetime(2014, 4, 3, 1, 9, 0)).save()
    Model1("datetime_obj2", datetime_field=datetime(2013, 3, 2, 0, 8, 0)).save()


def test_model(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    Model1, Model2 = create_models(db)

    view = CustomModelView(Model1)
    admin.add_view(view)

    assert view.model == Model1
    assert view.name == "Model1"
    assert view.endpoint == "model1"

    assert view._primary_key == "id"

    assert "test1" in view._sortable_columns
    assert "test2" in view._sortable_columns
    assert "test3" in view._sortable_columns
    assert "test4" in view._sortable_columns

    assert view._create_form_class is not None
    assert view._edit_form_class is not None
    assert not view._search_supported
    assert view._filters is None

    # Verify form
    assert view._create_form_class.test1.field_class == fields.StringField  # type: ignore[attr-defined]
    assert view._create_form_class.test2.field_class == fields.StringField  # type: ignore[attr-defined]
    assert view._create_form_class.test3.field_class == fields.TextAreaField  # type: ignore[attr-defined]
    assert view._create_form_class.test4.field_class == fields.TextAreaField  # type: ignore[attr-defined]

    # Make some test clients
    client = app.test_client()

    rv = client.get("/admin/model1/")
    assert rv.status_code == 200

    rv = client.get("/admin/model1/new/")
    assert rv.status_code == 200

    rv = client.post("/admin/model1/new/", data=dict(test1="test1large", test2="test2"))
    assert rv.status_code == 302

    model = Model1.select().get()
    assert model.test1 == "test1large"
    assert model.test2 == "test2"
    assert model.test3 is None or model.test3 == ""
    assert model.test4 is None or model.test4 == ""

    rv = client.get("/admin/model1/")
    assert rv.status_code == 200
    assert b"test1large" in rv.data

    url = f"/admin/model1/edit/?id={model.id}"
    rv = client.get(url)
    assert rv.status_code == 200

    rv = client.post(url, data=dict(test1="test1small", test2="test2large"))
    assert rv.status_code == 302

    model = Model1.select().get()
    assert model.test1 == "test1small"
    assert model.test2 == "test2large"
    assert model.test3 is None or model.test3 == ""
    assert model.test4 is None or model.test4 == ""

    url = f"/admin/model1/delete/?id={model.id}"
    rv = client.post(url)
    assert rv.status_code == 302
    assert Model1.select().count() == 0


def test_column_editable_list(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    Model1, Model2 = create_models(db)

    # wtf-peewee doesn't automatically add length validators for max_length
    form_args = {"test1": {"validators": [validators.Length(max=20)]}}
    view = CustomModelView(Model1, column_editable_list=["test1"], form_args=form_args)
    admin.add_view(view)

    # Test in-line editing for relations
    view = CustomModelView(Model2, column_editable_list=["model1"])
    admin.add_view(view)

    fill_db(Model1, Model2)

    client = app.test_client()

    # Test in-line edit field rendering
    rv = client.get("/admin/model1/")
    data = rv.data.decode("utf-8")
    assert 'data-role="x-editable"' in data

    # Form - Test basic in-line edit functionality
    rv = client.post(
        "/admin/model1/ajax/update/",
        data={
            "list_form_pk": "1",
            "test1": "change-success-1",
        },
    )
    data = rv.data.decode("utf-8")
    assert "Record was successfully saved." == data

    # ensure the value has changed
    rv = client.get("/admin/model1/")
    data = rv.data.decode("utf-8")
    assert "change-success-1" in data

    # Test validation error
    rv = client.post(
        "/admin/model1/ajax/update/",
        data={
            "list_form_pk": "1",
            "test1": (
                "longerthantwentycharacterslongerthantwentycharacterslonger"
                "thantwentycharacterslongerthantwentycharacters"
            ),
        },
    )
    data = rv.data.decode("utf-8")
    assert rv.status_code == 500

    # Test invalid primary key
    rv = client.post(
        "/admin/model1/ajax/update/",
        data={
            "list_form_pk": "1000",
            "test1": "problematic-input",
        },
    )
    data = rv.data.decode("utf-8")
    assert rv.status_code == 500

    # Test editing column not in column_editable_list
    rv = client.post(
        "/admin/model1/ajax/update/",
        data={
            "list_form_pk": "1",
            "test2": "problematic-input",
        },
    )
    data = rv.data.decode("utf-8")
    assert "problematic-input" not in data

    rv = client.post(
        "/admin/model2/ajax/update/",
        data={
            "list_form_pk": "1",
            "model1": "3",
        },
    )
    data = rv.data.decode("utf-8")
    assert "Record was successfully saved." == data

    # confirm the value has changed
    rv = client.get("/admin/model2/")
    data = rv.data.decode("utf-8")
    assert "test1_val_3" in data


def test_details_view(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    Model1, Model2 = create_models(db)

    view_no_details = CustomModelView(Model1)
    admin.add_view(view_no_details)

    # fields are scaffolded
    view_w_details = CustomModelView(Model2, can_view_details=True)
    admin.add_view(view_w_details)

    # show only specific fields in details w/ column_details_list
    char_field_view = CustomModelView(
        Model2,
        can_view_details=True,
        column_details_list=["char_field"],
        endpoint="cf_view",
    )
    admin.add_view(char_field_view)

    fill_db(Model1, Model2)

    client = app.test_client()

    # ensure link to details is hidden when can_view_details is disabled
    rv = client.get("/admin/model1/")
    data = rv.data.decode("utf-8")
    assert "/admin/model1/details/" not in data

    # ensure link to details view appears
    rv = client.get("/admin/model2/")
    data = rv.data.decode("utf-8")
    assert "/admin/model2/details/" in data

    # test redirection when details are disabled
    rv = client.get("/admin/model1/details/?url=%2Fadmin%2Fmodel1%2F&id=3")
    assert rv.status_code == 302

    # test if correct data appears in details view when enabled
    rv = client.get("/admin/model2/details/?url=%2Fadmin%2Fmodel2%2F&id=3")
    data = rv.data.decode("utf-8")
    assert "Char Field" in data
    assert "char_field_val_3" in data
    assert "Int Field" in data
    assert "5000" in data

    # test column_details_list
    rv = client.get("/admin/cf_view/details/?url=%2Fadmin%2Fcf_view%2F&id=3")
    data = rv.data.decode("utf-8")
    assert "Char Field" in data
    assert "char_field_val_3" in data
    assert "Int Field" not in data
    assert "5000" not in data


def test_get_one_missing_record(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    Model1, Model2 = create_models(db)

    view = CustomModelView(Model2, can_view_details=True, can_delete=True)
    admin.add_view(view)

    fill_db(Model1, Model2)

    client = app.test_client()

    # a record that does not exist is not an error: get_one returns None and the
    # view redirects with a message, rather than raising peewee's DoesNotExist
    assert view.get_one(999999) is None

    rv = client.get("/admin/model2/details/?url=%2Fadmin%2Fmodel2%2F&id=999999")
    assert rv.status_code == 302

    rv = client.get(
        "/admin/model2/details/?url=%2Fadmin%2Fmodel2%2F&id=999999",
        follow_redirects=True,
    )
    assert rv.status_code == 200
    assert "Record does not exist." in rv.data.decode("utf-8")

    rv = client.get("/admin/model2/edit/?url=%2Fadmin%2Fmodel2%2F&id=999999")
    assert rv.status_code == 302

    rv = client.post(
        "/admin/model2/delete/",
        data={"id": "999999", "url": "/admin/model2/"},
        follow_redirects=True,
    )
    assert rv.status_code == 200
    assert "Record does not exist." in rv.data.decode("utf-8")

    # an id that cannot match the primary key behaves the same way
    rv = client.get("/admin/model2/details/?url=%2Fadmin%2Fmodel2%2F&id=notanint")
    assert rv.status_code == 302


def test_column_filters(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    Model1, Model2 = create_models(db)

    fill_db(Model1, Model2)

    # Test string filter
    view = CustomModelView(Model1, column_filters=["test1"])
    admin.add_view(view)

    # Test int filter
    view2 = CustomModelView(Model2, column_filters=["int_field"])
    admin.add_view(view2)

    # Test boolean filter
    view3 = CustomModelView(Model2, column_filters=["bool_field"], endpoint="_bools")
    admin.add_view(view3)

    # Test float filter
    view4 = CustomModelView(Model2, column_filters=["float_field"], endpoint="_float")
    admin.add_view(view4)

    # Test date, time, and datetime filters
    view5 = CustomModelView(
        Model1,
        column_filters=["date_field", "datetime_field", "timeonly_field"],
        endpoint="_datetime",
    )
    admin.add_view(view5)
    assert view._filters
    assert len(view._filters) == 7
    assert view._filter_groups
    assert [(f["index"], f["operation"]) for f in view._filter_groups["Test1"]] == [
        (0, "contains"),
        (1, "not contains"),
        (2, "equals"),
        (3, "not equal"),
        (4, "empty"),
        (5, "in list"),
        (6, "not in list"),
    ]

    # Make some test clients
    client = app.test_client()

    # string - equals
    rv = client.get("/admin/model1/?flt0_0=test1_val_1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" in data
    assert "test1_val_2" not in data

    # string - not equal
    rv = client.get("/admin/model1/?flt0_1=test1_val_1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" not in data
    assert "test1_val_2" in data

    # string - contains
    rv = client.get("/admin/model1/?flt0_2=test1_val_1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" in data
    assert "test1_val_2" not in data

    # string - not contains
    rv = client.get("/admin/model1/?flt0_3=test1_val_1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" not in data
    assert "test1_val_2" in data

    # string - empty
    rv = client.get("/admin/model1/?flt0_4=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "empty_obj" in data
    assert "test1_val_1" not in data
    assert "test1_val_2" not in data

    # string - not empty
    rv = client.get("/admin/model1/?flt0_4=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "empty_obj" not in data
    assert "test1_val_1" in data
    assert "test1_val_2" in data

    # string - in list
    rv = client.get("/admin/model1/?flt0_5=test1_val_1%2Ctest1_val_2")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" in data
    assert "test2_val_2" in data
    assert "test1_val_3" not in data
    assert "test1_val_4" not in data

    # string - not in list
    rv = client.get("/admin/model1/?flt0_6=test1_val_1%2Ctest1_val_2")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2_val_1" not in data
    assert "test2_val_2" not in data
    assert "test1_val_3" in data
    assert "test1_val_4" in data
    assert view2._filter_groups
    assert [
        (f["index"], f["operation"]) for f in view2._filter_groups["Int Field"]
    ] == [
        (0, "equals"),
        (1, "not equal"),
        (2, "greater than"),
        (3, "smaller than"),
        (4, "empty"),
        (5, "in list"),
        (6, "not in list"),
    ]

    # integer - equals
    rv = client.get("/admin/model2/?flt0_0=5000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" in data
    assert "char_field_val_4" not in data

    # integer - equals (huge number)
    rv = client.get("/admin/model2/?flt0_0=6169453081680413441")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_5" in data
    assert "char_field_val_4" not in data

    # integer - equals - test validation
    rv = client.get("/admin/model2/?flt0_0=badval")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "Invalid Filter Value" in data

    # integer - not equal
    rv = client.get("/admin/model2/?flt0_1=5000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" not in data
    assert "char_field_val_4" in data

    # integer - greater
    rv = client.get("/admin/model2/?flt0_2=6000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" not in data
    assert "char_field_val_4" in data

    # integer - smaller
    rv = client.get("/admin/model2/?flt0_3=6000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" in data
    assert "char_field_val_4" not in data

    # integer - empty
    rv = client.get("/admin/model2/?flt0_4=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" not in data
    assert "char_field_val_4" not in data

    # integer - not empty
    rv = client.get("/admin/model2/?flt0_4=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" in data
    assert "char_field_val_4" in data

    # integer - in list
    rv = client.get("/admin/model2/?flt0_5=5000%2C9000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" in data
    assert "char_field_val_4" in data

    # integer - in list (huge number)
    rv = client.get("/admin/model2/?flt0_5=6169453081680413441")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_5" in data

    # integer - in list - test validation
    rv = client.get("/admin/model2/?flt0_5=5000%2Cbadval")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "Invalid Filter Value" in data

    # integer - not in list
    rv = client.get("/admin/model2/?flt0_6=5000%2C9000")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" not in data
    assert "char_field_val_4" not in data
    assert view3._filter_groups
    assert [
        (f["index"], f["operation"]) for f in view3._filter_groups["Bool Field"]
    ] == [
        (0, "equals"),
        (1, "not equal"),
    ]

    # boolean - equals - Yes
    rv = client.get("/admin/_bools/?flt0_0=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" not in data

    # boolean - equals - No
    rv = client.get("/admin/_bools/?flt0_0=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" in data

    # boolean - not equals - Yes
    rv = client.get("/admin/_bools/?flt0_1=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" in data

    # boolean - not equals - No
    rv = client.get("/admin/_bools/?flt0_1=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" not in data
    assert view4._filter_groups
    assert [
        (f["index"], f["operation"]) for f in view4._filter_groups["Float Field"]
    ] == [
        (0, "equals"),
        (1, "not equal"),
        (2, "greater than"),
        (3, "smaller than"),
        (4, "empty"),
        (5, "in list"),
        (6, "not in list"),
    ]

    # float - equals
    rv = client.get("/admin/_float/?flt0_0=25.9")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" in data
    assert "char_field_val_4" not in data

    # float - equals - test validation
    rv = client.get("/admin/_float/?flt0_0=badval")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "Invalid Filter Value" in data

    # float - not equal
    rv = client.get("/admin/_float/?flt0_1=25.9")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" not in data
    assert "char_field_val_4" in data

    # float - greater
    rv = client.get("/admin/_float/?flt0_2=60.5")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" not in data
    assert "char_field_val_4" in data

    # float - smaller
    rv = client.get("/admin/_float/?flt0_3=60.5")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_3" in data
    assert "char_field_val_4" not in data

    # float - empty
    rv = client.get("/admin/_float/?flt0_4=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" not in data
    assert "char_field_val_4" not in data

    # float - not empty
    rv = client.get("/admin/_float/?flt0_4=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" in data
    assert "char_field_val_4" in data

    # float - in list
    rv = client.get("/admin/_float/?flt0_5=25.9%2C75.5")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" not in data
    assert "char_field_val_2" not in data
    assert "char_field_val_3" in data
    assert "char_field_val_4" in data

    # float - in list - test validation
    rv = client.get("/admin/_float/?flt0_5=25.9%2Cbadval")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "Invalid Filter Value" in data

    # float - not in list
    rv = client.get("/admin/_float/?flt0_6=25.9%2C75.5")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "char_field_val_1" in data
    assert "char_field_val_2" in data
    assert "char_field_val_3" not in data
    assert "char_field_val_4" not in data
    assert view5._filter_groups
    assert [
        (f["index"], f["operation"]) for f in view5._filter_groups["Date Field"]
    ] == [
        (0, "equals"),
        (1, "not equal"),
        (2, "greater than"),
        (3, "smaller than"),
        (4, "between"),
        (5, "not between"),
        (6, "empty"),
    ]

    assert [
        (f["index"], f["operation"]) for f in view5._filter_groups["Datetime Field"]
    ] == [
        (7, "equals"),
        (8, "not equal"),
        (9, "greater than"),
        (10, "smaller than"),
        (11, "between"),
        (12, "not between"),
        (13, "empty"),
    ]

    assert [
        (f["index"], f["operation"]) for f in view5._filter_groups["Timeonly Field"]
    ] == [
        (14, "equals"),
        (15, "not equal"),
        (16, "greater than"),
        (17, "smaller than"),
        (18, "between"),
        (19, "not between"),
        (20, "empty"),
    ]

    # date - equals
    rv = client.get("/admin/_datetime/?flt0_0=2014-11-17")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" in data
    assert "date_obj2" not in data

    # date - not equal
    rv = client.get("/admin/_datetime/?flt0_1=2014-11-17")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" not in data
    assert "date_obj2" in data

    # date - greater
    rv = client.get("/admin/_datetime/?flt0_2=2014-11-16")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" in data
    assert "date_obj2" not in data

    # date - smaller
    rv = client.get("/admin/_datetime/?flt0_3=2014-11-16")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" not in data
    assert "date_obj2" in data

    # date - between
    rv = client.get("/admin/_datetime/?flt0_4=2014-11-13+to+2014-11-20")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" in data
    assert "date_obj2" not in data

    # date - not between
    rv = client.get("/admin/_datetime/?flt0_5=2014-11-13+to+2014-11-20")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "date_obj1" not in data
    assert "date_obj2" in data

    # date - empty
    rv = client.get("/admin/_datetime/?flt0_6=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" in data
    assert "date_obj1" not in data
    assert "date_obj2" not in data

    # date - empty
    rv = client.get("/admin/_datetime/?flt0_6=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" not in data
    assert "date_obj1" in data
    assert "date_obj2" in data

    # datetime - equals
    rv = client.get("/admin/_datetime/?flt0_7=2014-04-03+01%3A09%3A00")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" in data
    assert "datetime_obj2" not in data

    # datetime - not equal
    rv = client.get("/admin/_datetime/?flt0_8=2014-04-03+01%3A09%3A00")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" not in data
    assert "datetime_obj2" in data

    # datetime - greater
    rv = client.get("/admin/_datetime/?flt0_9=2014-04-03+01%3A08%3A00")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" in data
    assert "datetime_obj2" not in data

    # datetime - smaller
    rv = client.get("/admin/_datetime/?flt0_10=2014-04-03+01%3A08%3A00")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" not in data
    assert "datetime_obj2" in data

    # datetime - between
    rv = client.get(
        "/admin/_datetime/?flt0_11=2014-04-02+00%3A00%3A00+to+2014-11-20+23%3A59%3A59"
    )
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" in data
    assert "datetime_obj2" not in data

    # datetime - not between
    rv = client.get(
        "/admin/_datetime/?flt0_12=2014-04-02+00%3A00%3A00+to+2014-11-20+23%3A59%3A59"
    )
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "datetime_obj1" not in data
    assert "datetime_obj2" in data

    # datetime - empty
    rv = client.get("/admin/_datetime/?flt0_13=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" in data
    assert "datetime_obj1" not in data
    assert "datetime_obj2" not in data

    # datetime - not empty
    rv = client.get("/admin/_datetime/?flt0_13=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" not in data
    assert "datetime_obj1" in data
    assert "datetime_obj2" in data

    # time - equals
    rv = client.get("/admin/_datetime/?flt0_14=11%3A10%3A09")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" in data
    assert "timeonly_obj2" not in data

    # time - not equal
    rv = client.get("/admin/_datetime/?flt0_15=11%3A10%3A09")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" not in data
    assert "timeonly_obj2" in data

    # time - greater
    rv = client.get("/admin/_datetime/?flt0_16=11%3A09%3A09")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" in data
    assert "timeonly_obj2" not in data

    # time - smaller
    rv = client.get("/admin/_datetime/?flt0_17=11%3A09%3A09")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" not in data
    assert "timeonly_obj2" in data

    # time - between
    rv = client.get("/admin/_datetime/?flt0_18=10%3A40%3A00+to+11%3A50%3A59")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" in data
    assert "timeonly_obj2" not in data

    # time - not between
    rv = client.get("/admin/_datetime/?flt0_19=10%3A40%3A00+to+11%3A50%3A59")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "timeonly_obj1" not in data
    assert "timeonly_obj2" in data

    # time - empty
    rv = client.get("/admin/_datetime/?flt0_20=1")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" in data
    assert "timeonly_obj1" not in data
    assert "timeonly_obj2" not in data

    # time - not empty
    rv = client.get("/admin/_datetime/?flt0_20=0")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1_val_1" not in data
    assert "timeonly_obj1" in data
    assert "timeonly_obj2" in data


def test_default_sort(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    M1, _ = create_models(db)

    M1("c", 1).save()
    M1("b", 1).save()
    M1("a", 2).save()

    assert M1.select().count() == 3

    view = CustomModelView(M1, column_default_sort="test1")
    admin.add_view(view)

    _, data = view.get_list(0, None, None, None, None)

    assert data[0].test1 == "a"  # type: ignore[union-attr]
    assert data[1].test1 == "b"  # type: ignore[union-attr]
    assert data[2].test1 == "c"  # type: ignore[union-attr]

    # test default sort with multiple columns
    order = [("test2", False), ("test1", False)]
    view2 = CustomModelView(M1, column_default_sort=order, endpoint="m1_2")
    admin.add_view(view2)

    _, data = view2.get_list(0, None, None, None, None)

    assert len(data) == 3
    assert data[0].test1 == "b"  # type: ignore[union-attr]
    assert data[1].test1 == "c"  # type: ignore[union-attr]
    assert data[2].test1 == "a"  # type: ignore[union-attr]


def test_extra_fields(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    Model1, _ = create_models(db)

    view = CustomModelView(
        Model1, form_extra_fields={"extra_field": fields.StringField("Extra Field")}
    )
    admin.add_view(view)

    client = app.test_client()

    rv = client.get("/admin/model1/new/")
    assert rv.status_code == 200

    # Check presence and order
    data = rv.data.decode("utf-8")
    assert "Extra Field" in data
    pos1 = data.find("Extra Field")
    pos2 = data.find("Test1")
    assert pos2 < pos1


def test_custom_form_base(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    class TestForm(form.BaseForm):
        pass

    Model1, _ = create_models(db)

    view = CustomModelView(Model1, form_base_class=TestForm)
    admin.add_view(view)

    assert hasattr(view._create_form_class, "test1")

    create_form = view.create_form()
    assert isinstance(create_form, TestForm)


def test_form_args(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Model(BaseModel):
        test = peewee.CharField(null=False)

    Model.create_table()

    shared_form_args = {"test": {"validators": [validators.Regexp("test")]}}

    view = CustomModelView(Model, form_args=shared_form_args)
    admin.add_view(view)

    # ensure shared field_args don't create duplicate validators
    create_form = view.create_form()
    assert (
        sum(
            isinstance(v, validators.Regexp)
            for v in create_form.test.validators  # type: ignore[attr-defined]
        )
        == 1
    )

    edit_form = view.edit_form()
    assert (
        sum(
            isinstance(v, validators.Regexp)
            for v in edit_form.test.validators  # type: ignore[attr-defined]
        )
        == 1
    )


def test_form_choices(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Model(BaseModel):
        title = peewee.CharField(max_length=200)
        status = peewee.CharField(max_length=20, default="draft")
        priority = peewee.CharField(max_length=20, null=True)

    Model.create_table()

    status_choices = [
        ("draft", "Draft"),
        ("review", "In Review"),
        ("published", "Published"),
    ]
    priority_choices = [
        ("low", "Low"),
        ("high", "High"),
    ]
    view = CustomModelView(
        Model,
        form_choices={
            "status": status_choices,
            "priority": priority_choices,
        },
    )
    admin.add_view(view)

    form_obj = view.create_form()

    # Check that select field is rendered with correct choices
    assert isinstance(form_obj.status, form.Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.status.iter_choices()  # type: ignore[attr-defined]
    ] == status_choices

    # Nullable field should allow blank
    assert isinstance(form_obj.priority, form.Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.priority.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == priority_choices
    assert form_obj.priority.allow_blank is True  # type: ignore[attr-defined]

    # Non-nullable field should not allow blank
    assert form_obj.status.allow_blank is False  # type: ignore[attr-defined]

    # Fields not in form_choices should convert normally
    assert isinstance(form_obj.title, StringField)  # type: ignore[attr-defined]


def test_form_choices_persists_and_prepopulates(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class BaseModel(peewee.Model):
        id: peewee.AutoField

        class Meta:
            database = db

    class Model(BaseModel):
        title = peewee.CharField(max_length=200)
        status = peewee.CharField(max_length=20, default="draft")

    Model.create_table()

    view = CustomModelView(
        Model,
        form_choices={
            "status": [
                ("draft", "Draft"),
                ("published", "Published"),
            ],
        },
    )
    admin.add_view(view)

    client = app.test_client()

    rv = client.post(
        "/admin/model/new/",
        data={"title": "Hello", "status": "published"},
    )
    assert rv.status_code == 302

    model = Model.select().get()
    assert model.status == "published"

    rv = client.get(f"/admin/model/edit/?id={model.id}")
    assert rv.status_code == 200
    assert b'<option selected value="published">' in rv.data
    edit_form = view.edit_form(obj=model)
    assert edit_form.status.data == "published"  # type: ignore[attr-defined]


def test_form_choices_with_form_overrides(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Model(BaseModel):
        status = peewee.CharField(max_length=20, default="draft")

    Model.create_table()

    view = CustomModelView(
        Model,
        form_choices={
            "status": [("draft", "Draft"), ("published", "Published")],
        },
        form_overrides={"status": fields.TextAreaField},
    )
    admin.add_view(view)

    form_obj = view.create_form()

    # form_overrides should take priority over form_choices
    assert isinstance(form_obj.status, fields.TextAreaField)  # type: ignore[attr-defined]


def test_form_choices_with_custom_converter_field(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Model(BaseModel):
        day = peewee.DateField(null=True)

    Model.create_table()

    choices = [("2020-01-01", "New Year")]
    view = CustomModelView(Model, form_choices={"day": choices})
    admin.add_view(view)

    form_obj = view.create_form()

    # DateField goes through a converter that returns a plain tuple
    assert isinstance(form_obj.day, form.Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.day.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == choices
    assert isinstance(form_obj.day.widget, Select2Widget)  # type: ignore[attr-defined]


def test_form_choices_drops_converter_specific_kwargs(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Owner(BaseModel):
        name = peewee.CharField(max_length=20)

    class Model(BaseModel):
        # wtfpeewee passes 'places'/'rounding' for decimals and 'model' for FKs
        amount = peewee.DecimalField(null=True)
        owner = peewee.ForeignKeyField(Owner, null=True)

    db.create_tables([Owner, Model])

    amount_choices = [("1.50", "Small"), ("9.99", "Large")]
    owner_choices = [("1", "First owner")]
    view = CustomModelView(
        Model,
        form_choices={"amount": amount_choices, "owner": owner_choices},
    )
    admin.add_view(view)

    form_obj = view.create_form()

    assert isinstance(form_obj.amount, form.Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.amount.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == amount_choices
    assert isinstance(form_obj.owner, form.Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.owner.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == owner_choices


def test_form_choices_not_applied_to_inline_models(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Parent(BaseModel):
        status = peewee.CharField(max_length=20)

    class Child(BaseModel):
        parent = peewee.ForeignKeyField(Parent)
        status = peewee.CharField(max_length=20)

    db.create_tables([Parent, Child])

    view = CustomModelView(
        Parent,
        form_choices={"status": [("draft", "Draft")]},
        inline_models=(Child,),
    )
    admin.add_view(view)

    form_obj = view.create_form()

    assert isinstance(form_obj.status, form.Select2Field)  # type: ignore[attr-defined]
    inline_form_class = form_obj.child_set.unbound_field.args[0]  # type: ignore[attr-defined]
    assert inline_form_class.status.field_class is StringField


def test_ajax_fk(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    class BaseModel(peewee.Model):
        class Meta:
            database = db

    class Model1(BaseModel):
        test1 = peewee.CharField(max_length=20)
        test2 = peewee.CharField(max_length=20)

        def __str__(self) -> str:
            return self.test1

    class Model2(BaseModel):
        model1 = peewee.ForeignKeyField(Model1)

    Model1.create_table()
    Model2.create_table()

    view = CustomModelView(
        Model2, url="view", form_ajax_refs={"model1": {"fields": ("test1", "test2")}}
    )
    admin.add_view(view)

    assert "model1" in view._form_ajax_refs

    model = Model1(test1="first", test2="")
    model.save()
    model2 = Model1(test1="foo", test2="bar")
    model2.save()

    # Check loader
    loader = view._form_ajax_refs["model1"]
    mdl = loader.get_one(model.id)  # type: ignore[attr-defined]
    assert mdl.test1 == model.test1

    # a missing pk is not an error: get_one returns None so AjaxSelectField
    # can render with no selection rather than raising peewee's DoesNotExist
    assert loader.get_one(999999) is None

    with app.test_request_context("/admin/view/"):
        form = view.create_form()
        form.model1.process_formdata([as_unicode(999999)])  # type: ignore[attr-defined]
        assert form.model1.data is None  # type: ignore[attr-defined]

    items = loader.get_list("fir")
    assert len(items) == 1
    assert items[0].id == model.id  # type: ignore[attr-defined, union-attr]

    items = loader.get_list("bar")
    assert len(items) == 1
    assert items[0].test1 == "foo"  # type: ignore[union-attr]

    # Check form generation
    form = view.create_form()
    assert form.model1.__class__.__name__ == "AjaxSelectField"  # type: ignore[attr-defined]

    with app.test_request_context("/admin/view/"):
        assert 'value=""' not in form.model1()  # type: ignore[attr-defined]

        form.model1.data = model  # type: ignore[attr-defined]
        assert (
            f'data-json="[{as_unicode(model.id)}, &quot;first&quot;]"' in form.model1()  # type: ignore[attr-defined]
            or f'data-json="[{as_unicode(model.id)}, &#34;first&#34;]"'  # type: ignore[attr-defined]
        )
        assert f'value="{as_unicode(model.id)}"' in form.model1()  # type: ignore[attr-defined]

    # Check querying
    client = app.test_client()

    req = client.get("/admin/view/ajax/lookup/?name=model1&query=foo")
    assert req.data == b'[[%d, "foo"]]' % model2.id  # type: ignore[attr-defined]

    # Check submitting
    client.post("/admin/view/new/", data={"model1": as_unicode(model.id)})  # type: ignore[attr-defined]
    mdl = Model2.select().first()

    assert mdl is not None
    assert mdl.model1 is not None
    assert mdl.model1.id == model.id  # type: ignore[attr-defined]
    assert mdl.model1.test1 == "first"


def test_customising_page_size(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    with app.app_context():
        M1, _ = create_models(db)

        instances = [M1(f"instance-{x + 1:03d}") for x in range(101)]
        for instance in instances:
            instance.save()

        view1 = CustomModelView(
            M1, endpoint="view1", page_size=20, can_set_page_size=False
        )
        admin.add_view(view1)

        view2 = CustomModelView(
            M1, db, endpoint="view2", page_size=5, can_set_page_size=False
        )
        admin.add_view(view2)

        view3 = CustomModelView(
            M1, db, endpoint="view3", page_size=20, can_set_page_size=True
        )
        admin.add_view(view3)

        view4 = CustomModelView(
            M1,
            db,
            endpoint="view4",
            page_size=5,
            page_size_options=(5, 10, 15),
            can_set_page_size=True,
        )
        admin.add_view(view4)

        client = app.test_client()

        rv = client.get("/admin/view1/")
        assert "instance-020" in rv.text
        assert "instance-021" not in rv.text

        # `can_set_page_size=False`, so only the default of 20 is available.
        rv = client.get("/admin/view1/?page_size=50")
        assert "instance-020" in rv.text
        assert "instance-021" not in rv.text

        # Check view2, which has `page_size=5` to change the default page size
        rv = client.get("/admin/view2/")
        assert "instance-005" in rv.text
        assert "instance-006" not in rv.text

        # Check view3, which has `can_set_page_size=True`
        rv = client.get("/admin/view3/")
        assert "instance-020" in rv.text
        assert "instance-021" not in rv.text

        rv = client.get("/admin/view3/?page_size=50")
        assert "instance-050" in rv.text
        assert "instance-051" not in rv.text

        rv = client.get("/admin/view3/?page_size=100")
        assert "instance-100" in rv.text
        assert "instance-101" not in rv.text

        # Invalid page sizes are reset to the default
        rv = client.get("/admin/view3/?page_size=1")
        assert "instance-020" in rv.text
        assert "instance-021" not in rv.text

        # Check view4, which has custom `page_size_options`
        rv = client.get("/admin/view4/")
        assert "instance-005" in rv.text
        assert "instance-006" not in rv.text

        # Invalid page sizes are reset to the default
        rv = client.get("/admin/view4/?page_size=1")
        assert "instance-005" in rv.text
        assert "instance-006" not in rv.text

        rv = client.get("/admin/view4/?page_size=10")
        assert "instance-010" in rv.text
        assert "instance-011" not in rv.text

        rv = client.get("/admin/view4/?page_size=15")
        assert "instance-015" in rv.text
        assert "instance-016" not in rv.text


def test_export_csv(app: Flask, db: peewee.SqliteDatabase, admin: Admin) -> None:
    Model1, Model2 = create_models(db)

    view = CustomModelView(
        Model1,
        can_export=True,
        column_list=["test1", "test2"],
        export_max_rows=2,
        endpoint="row_limit_2",
    )
    admin.add_view(view)

    view2 = CustomModelView(
        Model1, can_export=True, column_list=["test1", "test2"], endpoint="no_row_limit"
    )
    admin.add_view(view2)

    for _x in range(5):
        fill_db(Model1, Model2)

    client = app.test_client()

    # test export_max_rows
    rv = client.get("/admin/row_limit_2/export/csv/")
    data = rv.data.decode("utf-8")
    assert rv.status_code == 200
    assert (
        "Test1,Test2\r\n"
        + "test1_val_1,test2_val_1\r\n"
        + "test1_val_2,test2_val_2\r\n"
        == data
    )

    # test row limit without export_max_rows
    rv = client.get("/admin/no_row_limit/export/csv/")
    data = rv.data.decode("utf-8")
    assert rv.status_code == 200
    assert len(data.splitlines()) > 21


def create_filter_params() -> list[tuple[t.Any, ...]]:
    params = [
        (filters.FilterLike, "test1", "x", "flt0_0", "flt0_test1_contains", "x"),
        (filters.FilterNotLike, "test1", "x", "flt0_1", "flt0_test1_not_contains", "x"),
        (filters.FilterEqual, "test1", "x", "flt0_2", "flt0_test1_equals", "x"),
        (filters.FilterNotEqual, "test1", "x", "flt0_3", "flt0_test1_not_equal", "x"),
        (filters.FilterEmpty, "test1", "1", "flt0_4", "flt0_test1_empty", "1"),
        (
            filters.FilterInList,
            "test1",
            ["x", "y"],
            "flt0_5",
            "flt0_test1_in_list",
            "x,y",
        ),
        (
            filters.FilterNotInList,
            "test1",
            ["x", "y"],
            "flt0_6",
            "flt0_test1_not_in_list",
            "x,y",
        ),
        (
            filters.BooleanEqualFilter,
            "bool_field",
            "1",
            "flt0_0",
            "flt0_bool_field_equals",
            "1",
        ),
        (
            filters.BooleanNotEqualFilter,
            "bool_field",
            "1",
            "flt0_1",
            "flt0_bool_field_not_equal",
            "1",
        ),
        (
            filters.IntEqualFilter,
            "int_field",
            10,
            "flt0_0",
            "flt0_int_field_equals",
            "10",
        ),
        (
            filters.IntNotEqualFilter,
            "int_field",
            10,
            "flt0_1",
            "flt0_int_field_not_equal",
            "10",
        ),
        (
            filters.IntGreaterFilter,
            "int_field",
            10,
            "flt0_2",
            "flt0_int_field_greater_than",
            "10",
        ),
        (
            filters.IntSmallerFilter,
            "int_field",
            10,
            "flt0_3",
            "flt0_int_field_smaller_than",
            "10",
        ),
        (filters.FilterEmpty, "int_field", 10, "flt0_4", "flt0_int_field_empty", "0"),
        (filters.FilterEmpty, "int_field", 0, "flt0_4", "flt0_int_field_empty", "0"),
        (filters.FilterEmpty, "int_field", 1, "flt0_4", "flt0_int_field_empty", "1"),
        (filters.FilterEmpty, "int_field", "1", "flt0_4", "flt0_int_field_empty", "1"),
        (filters.FilterEmpty, "int_field", "0", "flt0_4", "flt0_int_field_empty", "0"),
        (
            filters.IntInListFilter,
            "int_field",
            [10, 20],
            "flt0_5",
            "flt0_int_field_in_list",
            "10,20",
        ),
        (
            filters.IntNotInListFilter,
            "int_field",
            [10, 20],
            "flt0_6",
            "flt0_int_field_not_in_list",
            "10,20",
        ),
        (
            filters.FloatEqualFilter,
            "float_field",
            1.2,
            "flt0_0",
            "flt0_float_field_equals",
            "1.2",
        ),
        (
            filters.FloatNotEqualFilter,
            "float_field",
            1.2,
            "flt0_1",
            "flt0_float_field_not_equal",
            "1.2",
        ),
        (
            filters.FloatGreaterFilter,
            "float_field",
            1.2,
            "flt0_2",
            "flt0_float_field_greater_than",
            "1.2",
        ),
        (
            filters.FloatSmallerFilter,
            "float_field",
            1.2,
            "flt0_3",
            "flt0_float_field_smaller_than",
            "1.2",
        ),
        (
            filters.FilterEmpty,
            "float_field",
            10,
            "flt0_4",
            "flt0_float_field_empty",
            "0",
        ),
        (
            filters.FloatInListFilter,
            "float_field",
            [1.2, 2.4],
            "flt0_5",
            "flt0_float_field_in_list",
            "1.2,2.4",
        ),
        (
            filters.FloatNotInListFilter,
            "float_field",
            [1.2, 2.4],
            "flt0_6",
            "flt0_float_field_not_in_list",
            "1.2,2.4",
        ),
        (
            filters.DateEqualFilter,
            "date_field",
            date(2025, 11, 1),
            "flt0_0",
            "flt0_date_field_equals",
            "2025-11-01",
        ),
        (
            filters.DateNotEqualFilter,
            "date_field",
            date(2025, 11, 1),
            "flt0_1",
            "flt0_date_field_not_equal",
            "2025-11-01",
        ),
        (
            filters.DateGreaterFilter,
            "date_field",
            date(2025, 11, 1),
            "flt0_2",
            "flt0_date_field_greater_than",
            "2025-11-01",
        ),
        (
            filters.DateSmallerFilter,
            "date_field",
            date(2025, 11, 1),
            "flt0_3",
            "flt0_date_field_smaller_than",
            "2025-11-01",
        ),
        (
            filters.DateBetweenFilter,
            "date_field",
            (date(2025, 11, 1), date(2025, 11, 15)),
            "flt0_4",
            "flt0_date_field_between",
            "2025-11-01+to+2025-11-15",
        ),
        (
            filters.DateNotBetweenFilter,
            "date_field",
            (date(2025, 11, 1), date(2025, 11, 15)),
            "flt0_5",
            "flt0_date_field_not_between",
            "2025-11-01+to+2025-11-15",
        ),
        (
            filters.FilterEmpty,
            "date_field",
            (date(2025, 11, 1), date(2025, 11, 15)),
            "flt0_6",
            "flt0_date_field_empty",
            "0",
        ),
        (
            filters.TimeEqualFilter,
            "timeonly_field",
            time(15, 30, 0),
            "flt0_0",
            "flt0_timeonly_field_equals",
            "15:30:00",
        ),
        (
            filters.TimeNotEqualFilter,
            "timeonly_field",
            time(15, 30, 0),
            "flt0_1",
            "flt0_timeonly_field_not_equal",
            "15:30:00",
        ),
        (
            filters.TimeGreaterFilter,
            "timeonly_field",
            time(15, 30, 0),
            "flt0_2",
            "flt0_timeonly_field_greater_than",
            "15:30:00",
        ),
        (
            filters.TimeSmallerFilter,
            "timeonly_field",
            time(15, 30, 0),
            "flt0_3",
            "flt0_timeonly_field_smaller_than",
            "15:30:00",
        ),
        (
            filters.TimeBetweenFilter,
            "timeonly_field",
            (time(15, 30, 0), time(15, 30, 0)),
            "flt0_4",
            "flt0_timeonly_field_between",
            "15:30:00+to+15:30:00",
        ),
        (
            filters.TimeNotBetweenFilter,
            "timeonly_field",
            (time(15, 30, 0), time(15, 30, 0)),
            "flt0_5",
            "flt0_timeonly_field_not_between",
            "15:30:00+to+15:30:00",
        ),
        (
            filters.FilterEmpty,
            "timeonly_field",
            (datetime(2025, 11, 1), datetime(2025, 11, 15)),
            "flt0_6",
            "flt0_timeonly_field_empty",
            "0",
        ),
        (
            filters.DateTimeEqualFilter,
            "datetime_field",
            datetime(2025, 11, 1),
            "flt0_0",
            "flt0_datetime_field_equals",
            "2025-11-01+00:00:00",
        ),
        (
            filters.DateTimeNotEqualFilter,
            "datetime_field",
            datetime(2025, 11, 1),
            "flt0_1",
            "flt0_datetime_field_not_equal",
            "2025-11-01+00:00:00",
        ),
        (
            filters.DateTimeGreaterFilter,
            "datetime_field",
            datetime(2025, 11, 1),
            "flt0_2",
            "flt0_datetime_field_greater_than",
            "2025-11-01+00:00:00",
        ),
        (
            filters.DateTimeSmallerFilter,
            "datetime_field",
            datetime(2025, 11, 1),
            "flt0_3",
            "flt0_datetime_field_smaller_than",
            "2025-11-01+00:00:00",
        ),
        (
            filters.DateTimeBetweenFilter,
            "datetime_field",
            (datetime(2025, 11, 1), datetime(2025, 11, 15)),
            "flt0_4",
            "flt0_datetime_field_between",
            "2025-11-01+00:00:00+to+2025-11-15+00:00:00",
        ),
        (
            filters.DateTimeNotBetweenFilter,
            "datetime_field",
            (datetime(2025, 11, 1), datetime(2025, 11, 15)),
            "flt0_5",
            "flt0_datetime_field_not_between",
            "2025-11-01+00:00:00+to+2025-11-15+00:00:00",
        ),
        (
            filters.FilterEmpty,
            "datetime_field",
            (datetime(2025, 11, 1), datetime(2025, 11, 15)),
            "flt0_6",
            "flt0_datetime_field_empty",
            "0",
        ),
    ]
    return params


@pytest.mark.parametrize(
    "FilterClass, col, filter_value, arg_key, arg_named_key, expected_value",
    create_filter_params(),
)
def test_url_for(
    app: Flask,
    db: peewee.SqliteDatabase,
    admin: Admin,
    FilterClass: type[filters.BasePeeweeFilter],
    col: str,
    filter_value: t.Any,
    arg_key: str,
    arg_named_key: str,
    expected_value: str,
) -> None:
    class MyView(ModelView):
        __test__ = False

        # FilterClass(col, col),
        column_filters = [col]

    with app.app_context():
        Model1, Model2 = create_models(db)
        view = MyView(Model1, endpoint="user")
        admin.add_view(view)

    with app.test_request_context("http://localhost/admin/user/"):
        d1 = filter_value
        filtered_url = view.url_for(filters=[(FilterClass(col, "f1"), d1)])
        assert filtered_url == f"/admin/user/?{arg_key}={expected_value}"

        view.named_filter_urls = True
        d1 = filter_value
        filtered_url = view.url_for(filters=[(FilterClass(col, "f1"), d1)])
        assert filtered_url == f"/admin/user/?{arg_named_key}={expected_value}"


def test_datetime_field_uses_flask_admin_field(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    class Event(peewee.Model):
        created_at = peewee.DateTimeField(null=True)

        class Meta:
            database = db

    Event.create_table()
    view = CustomModelView(Event)
    admin.add_view(view)

    form_obj = view.create_form()
    assert isinstance(form_obj.created_at, form.DateTimeField)  # type: ignore[attr-defined]
    assert isinstance(form_obj.created_at.widget, form.DateTimePickerWidget)  # type: ignore[attr-defined]


def test_inline_form_postprocess_form_hook(
    app: Flask, db: peewee.SqliteDatabase, admin: Admin
) -> None:
    """``InlineFormAdmin.postprocess_form`` should be invoked by the Peewee
    inline-model converter, mirroring the behavior already provided by the
    SQLAlchemy backend.
    """
    Model1, Model2 = create_models(db)

    class Model2InlineForm(InlineFormAdmin):
        def postprocess_form(self, form_class: BaseForm) -> BaseForm:
            form_class.extra = fields.StringField("FooBarExtraField")  # type: ignore[attr-defined]
            return form_class

    view = CustomModelView(Model1, inline_models=(Model2InlineForm(Model2),))
    admin.add_view(view)

    # The inline relationship is exposed on the generated create-form class
    # as an UnboundField whose first positional arg is the per-row form
    # class; ``postprocess_form`` is supposed to mutate that class.
    create_form_cls = view._create_form_class
    inline_unbound = create_form_cls.model2_set  # type: ignore[attr-defined]
    inline_form_cls = inline_unbound.args[0]
    assert inline_form_cls.extra.args == ("FooBarExtraField",)
