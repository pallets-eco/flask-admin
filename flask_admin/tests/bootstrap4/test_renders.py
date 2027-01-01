import typing as t

from flask import Flask
from flask import render_template_string
from flask_admin import Admin
from flask_admin import helpers
from flask_admin.contrib.sqla.view import ModelView
from flask_admin.form import BaseForm
from flask_admin.form import Select2Field
from flask_admin.tests.conftest import SQLAProviderProtocol
from sqlalchemy import Column
from sqlalchemy import ForeignKey
from sqlalchemy import Integer
from sqlalchemy import String
from sqlalchemy.orm import backref
from sqlalchemy.orm import relationship
from werkzeug.datastructures import MultiDict
from wtforms.validators import DataRequired


def create_models(
    sqla_db_ext: SQLAProviderProtocol,
) -> tuple[type[t.Any], type[t.Any]]:
    class User(sqla_db_ext.Base):  # type: ignore[misc, name-defined]
        __tablename__ = "user"
        id = Column(Integer, primary_key=True)
        first_name = Column(String(20))
        last_name = Column(String(20))

        def __str__(self) -> str:
            return self.first_name  # type: ignore[return-value]

    class Post(sqla_db_ext.Base):  # type: ignore[misc, name-defined]
        __tablename__ = "post"
        id = Column(Integer, primary_key=True)
        title = Column(String(20))
        desc = Column(String(20))
        author_id = Column(Integer, ForeignKey("user.id"))
        author = relationship("User", backref=backref("posts", lazy="dynamic"))

    sqla_db_ext.create_all()

    return User, Post


def fill_data(
    sqla_db_ext: SQLAProviderProtocol, User: type[t.Any], Post: type[t.Any]
) -> None:
    u1 = User(first_name="user1", last_name="userdesc1")
    u2 = User(first_name="user2", last_name="userdesc2")

    sqla_db_ext.db.session.add_all(
        [
            u1,
            u2,
            Post(title="post1", desc="postdesc1", author=u1),
            Post(title="post2", desc="postdesc2", author=u2),
        ]
    )
    sqla_db_ext.db.session.commit()


def test_css_class_with_combined(
    app: Flask, sqla_db_ext: SQLAProviderProtocol, admin: Admin
) -> None:
    with app.app_context():
        User, Post = create_models(sqla_db_ext)
        fill_data(sqla_db_ext, User, Post)

        class PostView(ModelView):
            column_list = ["title", "author.first_name"]

        admin.add_view(PostView(Post, sqla_db_ext.db))

        client = app.test_client()
        response = client.get("/admin/post/")
        data = response.data.decode("utf-8")
        assert response.status_code == 200

        # Check that bootstrap4 classes are present
        assert "table table-striped table-bordered table-hover" in data

        # Check that custom column classes are applied
        assert "column-header col-title" in data
        assert "column-header col-author-first_name" in data


def test_render_field_select2_with_errors_and_description(
    app: Flask, admin: Admin
) -> None:
    # Select2Widget has no input_type, so rendering its validation errors or
    # description must not raise UndefinedError under StrictUndefined.
    class DropdownForm(BaseForm):
        dropdown = Select2Field(
            "Dropdown",
            choices=[("a", "A")],
            validators=[DataRequired()],
            allow_blank=True,
            description="Pick one",
        )

    template = (
        "{% import 'admin/lib.html' as lib with context %}"
        "{{ lib.render_field(form, form.dropdown) }}"
    )

    with app.test_request_context():
        form = DropdownForm(MultiDict({"dropdown": ""}))
        assert not form.validate()

        html = render_template_string(template, form=form, h=helpers)
        assert "This field is required." in html

        html = render_template_string(template, form=DropdownForm(), h=helpers)
        assert "Pick one" in html


# FIXME: move all bootstrap4 tests to here
