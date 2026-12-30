import typing as t

from bson import ObjectId
from bson.dbref import DBRef
from flask import Flask
from mongoengine import DateTimeField as MongoDateTimeField
from mongoengine import Document
from mongoengine import EmbeddedDocument
from mongoengine import EmbeddedDocumentField
from mongoengine import FileField
from mongoengine import ListField
from mongoengine import ReferenceField
from mongoengine import StringField
from mongoengine.connection import get_db
from wtforms import fields
from wtforms import form

from flask_admin import Admin
from flask_admin.contrib.mongoengine import filters
from flask_admin.contrib.mongoengine import ModelView
from flask_admin.contrib.mongoengine.ajax import QueryAjaxModelLoader
from flask_admin.form import DateTimeField
from flask_admin.form import DateTimePickerWidget
from flask_admin.form import Select2Field


class Test(Document):  # type: ignore[misc]
    __test__ = False
    test1 = StringField()
    test2 = StringField()


class TestForm(form.Form):
    __test__ = False
    test1 = fields.StringField("Test1")
    test2 = fields.StringField("Test2")


class TestView(ModelView):
    __test__ = False
    column_list = ("test1", "test2", "test3", "test4")
    column_sortable_list = ("test1", "test2")

    form = TestForm

    column_filters = (
        "test1",
        filters.FilterEqual("test1", "test1"),
        filters.FilterEqual("test2", "test2"),
    )


def test_model(app: Flask, db: t.Any, admin: Admin) -> None:
    view = TestView(Test, "Test", endpoint="testview")
    admin.add_view(view)

    # Drop existing data (if any)
    db = get_db()
    for name in db.list_collection_names():
        db.drop_collection(name)

    assert view.name == "Test"
    assert view.endpoint == "testview"

    assert "test1" in view._sortable_columns
    assert "test2" in view._sortable_columns

    assert view._create_form_class is not None
    assert view._edit_form_class is not None
    assert not view._search_supported
    assert view._filters
    for f, f_type in zip(
        view._filters,
        (
            filters.FilterLike,
            filters.FilterNotLike,
            filters.FilterEqual,
            filters.FilterNotEqual,
            filters.FilterEmpty,
            filters.FilterInList,
            filters.FilterNotInList,
            filters.FilterEqual,
            filters.FilterEqual,
        ),
        strict=True,
    ):
        assert isinstance(f, f_type)
    assert [f.__dict__ for f in view._filters[-2:]] == [
        {
            "name": "test1",
            "options": None,
            "data_type": None,
            "key_name": None,
            "column": "test1",
        },
        {
            "name": "test2",
            "options": None,
            "data_type": None,
            "key_name": None,
            "column": "test2",
        },
    ]

    # Make some test clients
    client = app.test_client()

    rv = client.get("/admin/testview/")
    assert rv.status_code == 200

    rv = client.get("/admin/testview/new/")
    assert rv.status_code == 200

    rv = client.post(
        "/admin/testview/new/", data=dict(test1="test1large", test2="test2")
    )
    assert rv.status_code == 302
    model = Test.objects.first()
    print(model)
    assert model["test1"] == "test1large"
    assert model["test2"] == "test2"

    rv = client.get("/admin/testview/")
    assert rv.status_code == 200
    assert "test1large" in rv.data.decode("utf-8")

    url = f"/admin/testview/edit/?id={model.pk}"
    rv = client.get(url)
    assert rv.status_code == 200

    rv = client.post(url, data=dict(test1="test1small", test2="test2large"))
    assert rv.status_code == 302

    print(db.test.find()[0])

    model = db.test.find()[0]
    assert model["test1"] == "test1small"
    assert model["test2"] == "test2large"

    url = "/admin/testview/delete/?id={}".format(model["_id"])
    rv = client.post(url)
    assert rv.status_code == 302
    assert db.test.estimated_document_count() == 0

    # Filter: test1 equals "test1large"
    rv = client.get("/admin/testview/?flt1_0=test1large")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test1large" in data
    assert "test1small" not in data

    # Filter: test2 equals "test2"
    rv = client.get("/admin/testview/?flt2_0=test2")
    assert rv.status_code == 200
    data = rv.data.decode("utf-8")
    assert "test2large" not in data
    assert "test2" in data


def test_query_ajax_model_loader_format_handles_dbref(db: t.Any) -> None:
    """Regression test for #2917: ``QueryAjaxModelLoader.format`` must not
    crash with ``AttributeError`` when MongoEngine cannot dereference a
    ``ReferenceField`` and returns a raw ``DBRef`` instead of a ``Document``.
    """

    class RefTarget(Document):  # type: ignore[misc]
        meta = {"collection": "ref_target"}
        name = StringField()

    loader = QueryAjaxModelLoader("ref", RefTarget, fields=["name"])

    missing_id = ObjectId()
    dbref = DBRef(collection="ref_target", id=missing_id)

    result = loader.format(dbref)

    assert result is not None
    value, label = result
    assert value == str(missing_id)
    assert "missing" in label
    assert str(missing_id) in label


def test_api_file_view_sets_content_disposition(
    app: Flask, db: t.Any, admin: Admin
) -> None:
    """Regression test for #2916: api_file_view must expose the original
    GridFS filename via Content-Disposition so browsers don't save the file
    as ``file`` with no extension.
    """

    class FileDoc(Document):  # type: ignore[misc]
        meta = {"collection": "file_doc"}
        name = StringField()
        upload = FileField()

    class FileDocView(ModelView):
        pass

    # Drop existing data
    raw_db = get_db()
    for name in raw_db.list_collection_names():
        raw_db.drop_collection(name)

    admin.add_view(FileDocView(FileDoc, "FileDoc", endpoint="filedocview"))

    doc = FileDoc(name="report")
    doc.upload.put(b"hello world", filename="report.txt", content_type="text/plain")
    doc.save()

    client = app.test_client()
    grid_id = doc.upload.grid_id
    rv = client.get(f"/admin/filedocview/api/file/?id={grid_id}&coll=fs&db=default")

    assert rv.status_code == 200
    assert rv.data == b"hello world"
    assert rv.mimetype == "text/plain"
    assert "report.txt" in rv.headers.get("Content-Disposition", "")


def test_query_ajax_model_loader_initialization(db: t.Any) -> None:
    class TestModel(Document):  # type: ignore[misc]
        meta = {"collection": "test_ajax_loader"}
        name = StringField()

    loader = QueryAjaxModelLoader("test_field", TestModel, fields=["name"])

    assert loader.name == "test_field"
    assert loader.options == {"fields": ["name"]}


def test_column_editable_list(app: Flask, db: t.Any, admin: Admin) -> None:
    class EditableModel(Document):  # type: ignore[misc]
        meta = {"collection": "editable_test"}
        test1 = StringField(max_length=20)
        test2 = StringField()

    class RelatedModel(Document):  # type: ignore[misc]
        meta = {"collection": "editable_related_test"}
        name = StringField()
        ref = ReferenceField(EditableModel)

        def __str__(self) -> str:
            return self.name or ""

    # Drop existing data
    mongo_db = get_db()
    for name in ("editable_test", "editable_related_test"):
        mongo_db.drop_collection(name)

    class EditableModelView(ModelView):
        column_editable_list = ["test1"]

    class RelatedModelView(ModelView):
        column_editable_list = ["ref"]

    view = EditableModelView(EditableModel, "EditableModel", endpoint="editable_model")
    admin.add_view(view)

    view2 = RelatedModelView(RelatedModel, "RelatedModel", endpoint="editable_related")
    admin.add_view(view2)

    # Seed data
    obj1 = EditableModel(test1="val1", test2="val2").save()
    obj2 = EditableModel(test1="val2", test2="val3").save()
    related_obj = RelatedModel(name="related1", ref=obj1).save()

    client = app.test_client()

    # Test in-line edit field rendering
    rv = client.get("/admin/editable_model/")
    data = rv.data.decode("utf-8")
    assert "hx-get=" in data
    assert 'class="editable-cell"' in data

    # Test basic in-line edit functionality
    rv = client.post(
        "/admin/editable_model/ajax/update/",
        data={
            "list_form_pk": str(obj1.pk),
            "test1": "change-success-1",
        },
    )
    data = rv.data.decode("utf-8")
    assert "change-success-1" in data
    assert 'class="editable-cell"' in data

    # Ensure the value has changed
    rv = client.get("/admin/editable_model/")
    data = rv.data.decode("utf-8")
    assert "change-success-1" in data

    # Test editing column not in column_editable_list
    rv = client.post(
        "/admin/editable_model/ajax/update/",
        data={
            "list_form_pk": str(obj1.pk),
            "test2": "problematic-input",
        },
    )
    assert rv.status_code == 404

    # Test ajax_edit endpoint
    rv = client.get(f"/admin/editable_model/ajax/edit/?pk={obj1.pk}&field=test1")
    data = rv.data.decode("utf-8")
    assert rv.status_code == 200
    assert 'hx-post="./ajax/update/"' in data
    assert 'name="test1"' in data

    # Test ajax_edit for non-editable field
    rv = client.get(f"/admin/editable_model/ajax/edit/?pk={obj1.pk}&field=test2")
    assert rv.status_code == 404

    # Test relation editing
    rv = client.post(
        "/admin/editable_related/ajax/update/",
        data={
            "list_form_pk": str(related_obj.pk),
            "ref": str(obj2.pk),
        },
    )
    data = rv.data.decode("utf-8")
    assert 'class="editable-cell"' in data

    # Verify the relation actually changed in the database
    related_obj.reload()
    assert related_obj.ref.pk == obj2.pk
    # Also verify the related object's name appears in the response
    assert str(obj2) in data


def test_form_choices(app: Flask, db: t.Any, admin: Admin) -> None:
    class ChoicesDoc(Document):  # type: ignore[misc]
        meta = {"collection": "choices_doc"}
        title = StringField()
        status = StringField(required=True)
        priority = StringField()

    status_choices = [("draft", "Draft"), ("published", "Published")]
    priority_choices = [("low", "Low"), ("high", "High")]

    class ChoicesDocView(ModelView):
        form_choices = {"status": status_choices, "priority": priority_choices}

    view = ChoicesDocView(ChoicesDoc, endpoint="choicesdoc")
    admin.add_view(view)

    form_obj = view.create_form()

    assert isinstance(form_obj.status, Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.status.iter_choices()  # type: ignore[attr-defined]
    ] == status_choices
    assert form_obj.status.allow_blank is False  # type: ignore[attr-defined]

    assert isinstance(form_obj.priority, Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.priority.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == priority_choices
    assert form_obj.priority.allow_blank is True  # type: ignore[attr-defined]

    # Fields not in form_choices should convert normally
    assert not isinstance(form_obj.title, Select2Field)  # type: ignore[attr-defined]


def test_form_choices_with_form_overrides(app: Flask, db: t.Any, admin: Admin) -> None:
    class ChoicesDoc(Document):  # type: ignore[misc]
        meta = {"collection": "choices_doc"}
        status = StringField()

    class ChoicesDocView(ModelView):
        form_choices = {"status": [("draft", "Draft")]}
        form_overrides = {"status": fields.TextAreaField}

    view = ChoicesDocView(ChoicesDoc, endpoint="choicesdoc")
    admin.add_view(view)

    form_obj = view.create_form()

    # form_overrides should take priority over form_choices
    assert isinstance(form_obj.status, fields.TextAreaField)  # type: ignore[attr-defined]


def test_form_choices_replace_model_choices(
    app: Flask, db: t.Any, admin: Admin
) -> None:
    class ChoicesDoc(Document):  # type: ignore[misc]
        meta = {"collection": "choices_doc"}
        status = StringField(choices=("a", "b"))

    choices = [("a", "Option A"), ("b", "Option B")]

    class ChoicesDocView(ModelView):
        form_choices = {"status": choices}

    view = ChoicesDocView(ChoicesDoc, endpoint="choicesdoc")
    admin.add_view(view)

    form_obj = view.create_form()

    assert isinstance(form_obj.status, Select2Field)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.status.iter_choices()  # type: ignore[attr-defined]
        if val != "__None"
    ] == choices


def test_form_choices_not_applied_to_embedded_documents(
    app: Flask, db: t.Any, admin: Admin
) -> None:
    class Inner(EmbeddedDocument):  # type: ignore[misc]
        status = StringField()

    class ChoicesDoc(Document):  # type: ignore[misc]
        meta = {"collection": "choices_doc"}
        status = StringField()
        inner = EmbeddedDocumentField(Inner)

    class ChoicesDocView(ModelView):
        form_choices = {"status": [("draft", "Draft")]}

    view = ChoicesDocView(ChoicesDoc, endpoint="choicesdoc")
    admin.add_view(view)

    form_obj = view.create_form()

    assert isinstance(form_obj.status, Select2Field)  # type: ignore[attr-defined]
    assert not isinstance(form_obj.inner.form.status, Select2Field)  # type: ignore[attr-defined]


def test_datetime_field_and_model_choices_conversion(
    app: Flask, db: t.Any, admin: Admin
) -> None:
    class EventDoc(Document):  # type: ignore[misc]
        meta = {"collection": "event_doc"}
        created_at = MongoDateTimeField()
        status = StringField(choices=(("a", "Alpha"), ("b", "Beta")))
        tags = ListField(StringField(choices=[("x", "X"), ("y", "Y")]))

    view = ModelView(EventDoc, endpoint="eventdoc")
    admin.add_view(view)

    form_obj = view.create_form()
    assert isinstance(form_obj.created_at, DateTimeField)  # type: ignore[attr-defined]
    assert isinstance(form_obj.created_at.widget, DateTimePickerWidget)  # type: ignore[attr-defined]
    assert [
        (val, label)
        for val, label, *_ in form_obj.status.iter_choices()  # type: ignore[attr-defined]
    ] == [("a", "Alpha"), ("b", "Beta")]
    assert [
        (val, label)
        for val, label, *_ in form_obj.tags.iter_choices()  # type: ignore[attr-defined]
    ] == [("x", "X"), ("y", "Y")]
