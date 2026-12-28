import asyncio
import os
import typing as t

import pytest
from flask import abort
from flask import Flask
from flask import request
from flask import url_for
from flask.typing import ResponseReturnValue
from flask.views import MethodView
from jinja2 import StrictUndefined

from flask_admin import Admin
from flask_admin import base
from flask_admin import BaseView
from flask_admin import expose
from flask_admin.menu import MenuDivider
from flask_admin.menu import MenuLink


@pytest.fixture
def app() -> t.Generator[Flask, None, None]:
    # Overrides the `app` fixture in `flask_admin/tests/conftest.py` so that the `tests`
    # directory/import path is configured as the root path for Flask. This will
    # cause the `templates` directory here to be used for template resolution.
    app = Flask(__name__)
    app.config["SECRET_KEY"] = "1"
    app.config["WTF_CSRF_ENABLED"] = False
    app.jinja_env.undefined = StrictUndefined
    yield app


class MockView(base.BaseView):
    # Various properties
    allow_call = True
    allow_access = True
    visible = True

    @base.expose("/")
    def index(self) -> str:
        return "Success!"

    @base.expose("/test/")
    def test(self) -> str:
        return self.render("mock.html")

    def _handle_view(self, name: str, **kwargs: t.Any) -> ResponseReturnValue | None:
        if self.allow_call:
            return super()._handle_view(name, **kwargs)
        else:
            return "Failure!"

    def is_accessible(self) -> bool:
        if self.allow_access:
            return super().is_accessible()

        return False

    def is_visible(self) -> bool:
        if self.visible:
            return super().is_visible()

        return False


class MockMethodView(base.BaseView):
    @base.expose("/")
    def index(self) -> str:
        return "Success!"

    @base.expose_plugview("/_api/1")
    class API1(MethodView):
        def get(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API1")

        def post(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API1")

        def put(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API1")

        def delete(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API1")

    @base.expose_plugview("/_api/2")
    class API2(MethodView):
        def get(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API2")

        def post(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API2")

    @base.expose_plugview("/_api/3")
    @base.expose_plugview("/_api/4")
    class DoubleExpose(MethodView):
        def get(self, cls: "MockMethodView") -> str:
            return cls.render("method.html", request=request, name="API3")


def test_baseview_defaults() -> None:
    view = MockView()
    assert view.name is None
    assert view.category is None
    assert view.endpoint == "mockview"
    assert view.url is None
    assert view.static_folder is None
    assert view.admin is None
    assert view.blueprint is None


def test_base_defaults() -> None:
    admin = base.Admin()
    assert admin.name == "Admin"
    assert admin.url == "/admin"
    assert admin.endpoint == "admin"
    assert admin.app is None
    assert admin.index_view is not None
    assert (
        isinstance(admin.index_view, base.AdminIndexView)
        and admin.index_view._template == "admin/index.html"
    )

    # Check if default view was added
    assert len(admin._views) == 1
    assert admin._views[0] == admin.index_view


def test_brand_link_uses_application_root(app: Flask, babel: object | None) -> None:
    app.config["APPLICATION_ROOT"] = "/manage"
    Admin(app, endpoint="dashboard", url="/staff")
    client = app.test_client()

    response = client.get("/staff/")
    assert response.status_code == 200
    assert b'class="navbar-brand" href="/manage/staff/"' in response.data

    response = client.get("/staff/", environ_overrides={"SCRIPT_NAME": ""})
    assert response.status_code == 200
    assert b'class="navbar-brand" href="/staff/"' in response.data


def test_custom_index_view() -> None:
    view = base.AdminIndexView(
        name="a", category="b", endpoint="c", url="/d", template="e"
    )
    admin = base.Admin(index_view=view)

    assert admin.endpoint == "c"
    assert admin.url == "/d"
    assert admin.index_view is view
    assert view.name == "a"
    assert view.category == "b"
    assert view._template == "e"

    # Check if view was added
    assert len(admin._views) == 1
    assert admin._views[0] == view


def test_custom_index_view_in_init_app(app: Flask, babel: object | None) -> None:
    view = base.AdminIndexView(
        name="a", category="b", endpoint="c", url="/d", template="e"
    )
    admin = base.Admin()
    admin.init_app(app, index_view=view)

    assert admin.endpoint == "c"
    assert admin.url == "/d"
    assert admin.index_view is view
    assert view.name == "a"
    assert view.category == "b"
    assert view._template == "e"

    # Check if view was added
    assert len(admin._views) == 1
    assert admin._views[0] == view


def test_base_registration(app: Flask, admin: Admin) -> None:
    assert admin.app == app
    assert admin.index_view.blueprint is not None


def test_admin_customizations(app: Flask, babel: object | None) -> None:
    admin = base.Admin(
        app, name="Test", url="/foobar", static_url_path="/static/my/admin"
    )
    assert admin.name == "Test"
    assert admin.url == "/foobar"
    assert admin.index_view.blueprint
    assert admin.index_view.blueprint.static_url_path == "/static/my/admin"

    client = app.test_client()
    rv = client.get("/foobar/")
    assert rv.status_code == 200

    # test custom static_url_path
    with app.test_request_context("/"):
        rv = client.get(
            url_for(
                "admin.static", filename="bootstrap/bootstrap4/css/bootstrap.min.css"
            )
        )
    assert rv.status_code == 200


def test_baseview_registration() -> None:
    admin = base.Admin()

    view = MockView()
    bp = view.create_blueprint(admin)

    # Base properties
    assert view.admin == admin
    assert view.blueprint is not None

    # Calculated properties
    assert view.endpoint == "mockview"
    assert view.url == "/admin/mockview"
    assert view.name == "Mock View"

    # Verify generated blueprint properties
    assert bp.name == view.endpoint
    assert bp.url_prefix == view.url
    assert bp.template_folder == os.path.join("templates", "bootstrap4")
    assert bp.static_folder == view.static_folder

    # Verify customizations
    view = MockView(name="Test", endpoint="foobar")
    view.create_blueprint(base.Admin())

    assert view.name == "Test"
    assert view.endpoint == "foobar"
    assert view.url == "/admin/foobar"

    view = MockView(url="test")
    view.create_blueprint(base.Admin())
    assert view.url == "/admin/test"

    view = MockView(url="/test/test")
    view.create_blueprint(base.Admin())
    assert view.url == "/test/test"

    view = MockView(endpoint="test")
    view.create_blueprint(base.Admin(url="/"))
    assert view.url == "/test"

    view = MockView(static_url_path="/static/my/test")
    view.create_blueprint(base.Admin())
    assert view.blueprint
    assert view.blueprint.static_url_path == "/static/my/test"


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_baseview_urls(admin: Admin) -> None:
    view = MockView()
    admin.add_view(view)

    assert len(view._urls) == 2  # type: ignore[attr-defined]


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_add_views(admin: Admin) -> None:
    admin.add_views(MockView(endpoint="test1"), MockView(endpoint="test2"))

    assert len(admin.menu()) == 3


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_add_category(admin: Admin) -> None:
    admin.add_category("Category1", "class-name", "icon-type", "icon-value")
    admin.add_view(MockView(name="Test 1", endpoint="test1", category="Category1"))
    admin.add_view(MockView(name="Test 2", endpoint="test2", category="Category2"))

    assert len(admin.menu()) == 3

    # Test 1 should be underneath Category1
    assert admin.menu()[1].name == "Category1"
    assert admin.menu()[1].get_class_name() == "class-name"
    assert admin.menu()[1].get_icon_type() == "icon-type"
    assert admin.menu()[1].get_icon_value() == "icon-value"
    assert len(admin.menu()[1].get_children()) == 1
    assert admin.menu()[1].get_children()[0].name == "Test 1"

    # Test 2 should be underneath Category2
    assert admin.menu()[2].name == "Category2"
    assert admin.menu()[2].get_class_name() is None
    assert admin.menu()[2].get_icon_type() is None
    assert admin.menu()[2].get_icon_value() is None
    assert len(admin.menu()[2].get_children()) == 1
    assert admin.menu()[2].get_children()[0].name == "Test 2"


@pytest.mark.xfail(raises=Exception)
def test_no_default(admin: Admin) -> None:
    admin.add_view(base.BaseView())


def test_call(app: Flask, admin: Admin) -> None:
    view = MockView()
    admin.add_view(view)
    client = app.test_client()

    rv = client.get("/admin/")
    assert rv.status_code == 200

    rv = client.get("/admin/mockview/")
    assert rv.data == b"Success!"

    rv = client.get("/admin/mockview/test/")
    assert rv.data == b"Success!"

    # Check authentication failure
    view.allow_call = False
    rv = client.get("/admin/mockview/")
    assert rv.data == b"Failure!"


def test_permissions(app: Flask, admin: Admin) -> None:
    view = MockView()
    admin.add_view(view)
    client = app.test_client()

    view.allow_access = False

    rv = client.get("/admin/mockview/")
    assert rv.status_code == 403


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_inaccessible_callback(app: Flask, admin: Admin) -> None:
    view = MockView()
    admin.add_view(view)
    client = app.test_client()

    view.allow_access = False
    view.inaccessible_callback = lambda *args, **kwargs: abort(418)  # type: ignore[method-assign]

    rv = client.get("/admin/mockview/")
    assert rv.status_code == 418

    # if inaccessible_callback returns None
    view.allow_access = False
    view.inaccessible_callback = lambda *args, **kwargs: None  # type: ignore[method-assign,assignment]

    rv = client.get("/admin/mockview/")
    assert rv.status_code == 403


def get_visibility(app: Flask, admin: Admin) -> None:
    view = MockView(name="TestMenuItem")
    view.visible = False

    admin.add_view(view)

    client = app.test_client()

    rv = client.get("/admin/mockview/")
    assert "TestMenuItem" not in rv.data.decode("utf-8")


def test_submenu(admin: Admin) -> None:
    admin.add_view(MockView(name="Test 1", category="Test", endpoint="test1"))

    # Second view is not normally accessible
    view = MockView(name="Test 2", category="Test", endpoint="test2")
    view.allow_access = False
    admin.add_view(view)

    assert "Test" in admin._menu_categories
    assert len(admin._menu) == 2
    assert admin._menu[1].name == "Test"
    assert len(admin._menu[1]._children) == 2

    # Categories don't have URLs
    assert admin._menu[1].get_url() is None

    # Categories are only accessible if there is at least one accessible child
    assert admin._menu[1].is_accessible()

    children = admin._menu[1].get_children()
    assert len(children) == 1

    assert children[0].is_accessible()


def test_menu_divider(app: Flask, admin: Admin) -> None:
    # admin.add_view(MockView(name="Test 1", category="Test", endpoint="test1"))
    # admin.add_view(MockView(name="Test 2", category="Test", endpoint="test2"))
    admin.add_link(
        MenuLink(name="link1", url="http://www.example.com/", category="Links")
    )
    admin.add_link(
        MenuLink(name="link2", url="http://www.example.com/", category="Links")
    )
    admin.add_menu_item(MenuDivider(), target_category="Links")
    admin.add_link(
        MenuLink(name="link3", url="http://www.example.com/", category="Links")
    )

    assert admin.menu()[1].name == "Links"
    assert len(admin._menu) == 2
    assert admin._menu[1].name == "Links"
    assert len(admin._menu[1]._children) == 4

    client = app.test_client()

    rv = client.get("/admin/")
    assert rv.status_code == 200

    data = rv.data.decode("utf-8")
    pos1 = data.find("link1")
    pos2 = data.find("link2")
    pos3 = data.find('<li class="dropdown-divider"></li>')
    pos4 = data.find("link3")
    assert pos2 > pos1
    assert pos3 > pos2
    assert pos4 > pos3


def test_delayed_init(app: Flask, admin: Admin) -> None:
    admin.add_view(MockView())

    client = app.test_client()

    rv = client.get("/admin/mockview/")
    assert rv.data == b"Success!"


def test_multi_instances_init(app: Flask, admin: Admin) -> None:
    class ManageIndex(base.AdminIndexView):
        pass

    _ = base.Admin(app, index_view=ManageIndex(url="/manage", endpoint="manage"))


@pytest.mark.xfail(raises=Exception)
def test_double_init(app: Flask, admin: Admin) -> None:
    admin.init_app(app)


def test_nested_flask_views(app: Flask, admin: Admin) -> None:
    view = MockMethodView()
    admin.add_view(view)

    client = app.test_client()

    rv = client.get("/admin/mockmethodview/_api/1")
    print('"', rv.data, '"')
    assert rv.data == b"GET - API1"
    rv = client.put("/admin/mockmethodview/_api/1")
    assert rv.data == b"PUT - API1"
    rv = client.post("/admin/mockmethodview/_api/1")
    assert rv.data == b"POST - API1"
    rv = client.delete("/admin/mockmethodview/_api/1")
    assert rv.data == b"DELETE - API1"

    rv = client.get("/admin/mockmethodview/_api/2")
    assert rv.data == b"GET - API2"
    rv = client.post("/admin/mockmethodview/_api/2")
    assert rv.data == b"POST - API2"
    rv = client.delete("/admin/mockmethodview/_api/2")
    assert rv.status_code == 405
    rv = client.put("/admin/mockmethodview/_api/2")
    assert rv.status_code == 405

    rv = client.get("/admin/mockmethodview/_api/3")
    assert rv.data == b"GET - API3"
    rv = client.get("/admin/mockmethodview/_api/4")
    assert rv.data == b"GET - API3"


def test_root_mount(app: Flask, babel: object | None) -> None:
    admin = base.Admin(app, url="/")
    admin.add_view(MockView())

    client = app.test_client()
    rv = client.get("/mockview/")
    assert rv.data == b"Success!"

    # test static files when url='/'
    with app.test_request_context("/"):
        rv = client.get(
            url_for(
                "admin.static", filename="bootstrap/bootstrap4/css/bootstrap.min.css"
            )
        )
        rv.close()
    assert rv.status_code == 200


@pytest.mark.filterwarnings("ignore:unclosed file:ResourceWarning")
def test_menu_links(app: Flask, admin: Admin) -> None:
    admin.add_link(base.MenuLink("TestMenuLink1", endpoint=".index"))
    admin.add_link(base.MenuLink("TestMenuLink2", url="http://python.org/"))

    client = app.test_client()
    rv = client.get("/admin/")

    data = rv.data.decode("utf-8")
    assert "TestMenuLink1" in data
    assert "TestMenuLink2" in data


def test_add_links(app: Flask, admin: Admin) -> None:
    admin.add_links(
        base.MenuLink("TestMenuLink1", endpoint=".index"),
        base.MenuLink("TestMenuLink2", url="http://python.org/"),
    )

    client = app.test_client()
    rv = client.get("/admin/")

    data = rv.data.decode("utf-8")
    assert "TestMenuLink1" in data
    assert "TestMenuLink2" in data


def test_async_admin_view(app: Flask, admin: Admin) -> None:
    """
    Test admin with async view.
    """

    class AsyncView(BaseView):
        @expose("/")
        async def index(self) -> str:
            await asyncio.sleep(0.05)
            return "Async Hello world"

    admin.add_view(AsyncView(name="Async"))
    client = app.test_client()

    # Test async admin view
    rv = client.get("/admin/asyncview/")
    assert rv.status_code == 200
    assert b"Async Hello world" == rv.data


def test_with_async_routes(app: Flask, admin: Admin) -> None:
    """
    Test flask-admin working at same time of async routes.
    """
    import asyncio

    @app.route("/compute", methods=["POST"])
    async def compute() -> dict[str, bool]:
        await asyncio.sleep(0.1)
        return {"success": True}

    admin.add_view(MockView())
    client = app.test_client()
    rv = client.post("/compute")
    data = rv.get_json()
    assert data["success"] is True

    rv = client.get("/admin/mockview/")
    assert rv.data == b"Success!"


def test_run_view_does_not_mask_type_error(app: Flask, admin: Admin) -> None:
    """A TypeError raised inside an exposed view must propagate unchanged
    and must not cause _run_view to invoke the view a second time with cls=self."""
    app.testing = True
    calls = 0
    plugview_calls = 0

    class FailingView(BaseView):
        @expose("/")
        def index(self) -> str:
            nonlocal calls
            calls += 1
            raise TypeError("real error inside view")

        @base.expose_plugview("/plug/<item>")
        class PlugView(MethodView):
            def get(self, cls: "FailingView", item: str) -> str:
                nonlocal plugview_calls
                plugview_calls += 1
                if item == "boom":
                    raise TypeError("real error inside plugview")
                return f"{cls.__class__.__name__}:{item}"

    admin.add_view(FailingView())
    client = app.test_client()

    with pytest.raises(TypeError, match="real error inside view"):
        client.get("/admin/failingview/")
    assert calls == 1

    rv = client.get("/admin/failingview/plug/ok")
    assert rv.status_code == 200
    assert rv.data == b"FailingView:ok"
    assert plugview_calls == 1

    with pytest.raises(TypeError, match="real error inside plugview"):
        client.get("/admin/failingview/plug/boom")
    assert plugview_calls == 2


def check_class_name() -> None:
    view = MockView()
    assert view.name == "Mock View"


def check_endpoint() -> None:
    class CustomView(MockView):
        def _get_endpoint(self, endpoint: str | None) -> str:
            return "admin." + super()._get_endpoint(endpoint)

    view = CustomView()
    assert view.endpoint == "admin.customview"
