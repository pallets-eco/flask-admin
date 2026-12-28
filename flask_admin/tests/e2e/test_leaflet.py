"""Browser tests for editing existing GeoJSON with the bundled Leaflet.draw."""

import json
import typing as t

import pytest
from wtforms import Form
from wtforms import TextAreaField

from flask_admin.contrib.geoa.widgets import LeafletWidget

# Keep ordinary pytest collection working until the e2e fixtures land in #3042.
pytest.importorskip("flask_admin.tests.e2e.app_factory")

Geometry = dict[str, t.Any]
OpenMap = t.Callable[[Geometry], None]

LEFT = [
    [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]],
    [[1, 1], [1, 2], [2, 1], [1, 1]],
]
RIGHT = [[[6, 0], [10, 0], [10, 4], [6, 4], [6, 0]]]
MULTI: Geometry = {"type": "MultiPolygon", "coordinates": [LEFT, RIGHT]}


class MapForm(Form):
    boundary = TextAreaField(widget=LeafletWidget(width="800px", height=400))


@pytest.fixture()
def open_map(page: t.Any, live_server: dict[str, t.Any]) -> OpenMap:
    # Only the local widget assets are needed, not PostGIS or a tile service.
    page.route("**/tiles/**", lambda route: route.abort())
    static = f"{live_server['url']}/admin/static"

    def load(geometry: Geometry) -> None:
        form = MapForm(boundary=json.dumps(geometry))
        field = form.boundary(
            data_geometry_type=geometry["type"].upper(),
            data_tile_layer_url="localhost/tiles/{z}/{x}/{y}",
        )
        page.set_content(f"""
            <!doctype html>
            <base href="{static}/">
            <link rel="stylesheet" href="vendor/leaflet/leaflet.css">
            <link rel="stylesheet" href="vendor/leaflet/leaflet.draw.css">
            {field}
            <script>
                window.FLASK_ADMIN_MAPS = true;
                window.FLASK_ADMIN_DEFAULT_CENTER_LAT = 1;
                window.FLASK_ADMIN_DEFAULT_CENTER_LONG = 1;
            </script>
            <script src="vendor/jquery.min.js"></script>
            <script src="vendor/leaflet/leaflet.js"></script>
            <script src="vendor/leaflet/leaflet.draw.js"></script>
            <script src="admin/js/form.js"></script>
        """)
        page.locator(".leaflet-draw-edit-edit").wait_for()

    return load


def _action(page: t.Any, name: str) -> None:
    page.locator(".leaflet-draw-actions:visible").get_by_text(name, exact=True).click()


def _draw_rectangle(page: t.Any) -> None:
    page.locator(".leaflet-draw-draw-rectangle").click()
    box = page.locator(".leaflet-container").bounding_box()
    assert box is not None
    page.mouse.move(box["x"] + 100, box["y"] + 50)
    page.mouse.down()
    page.mouse.move(box["x"] + 160, box["y"] + 100, steps=5)
    page.mouse.up()


def test_edit_multipolygon(page: t.Any, open_map: OpenMap) -> None:
    open_map(MULTI)
    field = page.locator("#boundary")
    paths = page.locator("path.leaflet-interactive")
    assert paths.count() == 2

    original = paths.first.get_attribute("d")

    def move_vertex() -> None:
        page.locator(".leaflet-draw-edit-edit").click()
        handle = page.locator(".leaflet-editing-icon").first
        box = handle.bounding_box()
        assert box is not None
        x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        page.mouse.move(x, y)
        page.mouse.down()
        page.mouse.move(x + 25, y - 10, steps=5)
        page.mouse.up()

    move_vertex()
    assert paths.first.get_attribute("d") != original
    _action(page, "Cancel")
    assert paths.first.get_attribute("d") == original
    assert json.loads(field.input_value()) == MULTI
    move_vertex()
    _action(page, "Save")
    saved = json.loads(field.input_value())
    assert saved["type"] == "MultiPolygon"
    left, right = saved["coordinates"]
    assert left[0] != LEFT[0]
    assert left[1] == LEFT[1]
    assert right == RIGHT
    open_map(saved)
    assert paths.count() == 2
    page.locator(".leaflet-draw-edit-edit").click()
    _action(page, "Save")
    assert json.loads(field.input_value()) == saved


@pytest.mark.parametrize("index", [0, 1])
def test_delete_multipolygon_member(page: t.Any, open_map: OpenMap, index: int) -> None:
    open_map(MULTI)
    field = page.locator("#boundary")
    paths = page.locator("path.leaflet-interactive")
    remove = page.locator(".leaflet-draw-edit-remove")
    assert paths.count() == 2
    remove.click()
    # Cancel re-adds the deleted path, which can change its order in the SVG.
    box = paths.nth(index).bounding_box()
    assert box is not None
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.click(x, y)
    assert paths.count() == 1
    _action(page, "Cancel")
    assert paths.count() == 2
    assert json.loads(field.input_value()) == MULTI

    remove.click()
    page.mouse.click(x, y)
    _action(page, "Save")
    remaining = [LEFT, RIGHT][1 - index]
    saved = json.loads(field.input_value())
    assert saved == {"type": "MultiPolygon", "coordinates": [remaining]}

    open_map(saved)
    _draw_rectangle(page)
    added = json.loads(field.input_value())
    assert len(added["coordinates"]) == 2
    assert added["coordinates"][0] == remaining
    remove.click()
    paths.first.click()
    _action(page, "Save")
    assert json.loads(field.input_value()) == {
        "type": "MultiPolygon",
        "coordinates": added["coordinates"][1:],
    }
    remove.click()
    paths.first.click()
    _action(page, "Save")
    assert field.input_value() == ""


def test_delete_preserves_narrow_polygon(page: t.Any, open_map: OpenMap) -> None:
    narrow = [[[6.123456789, 0], [6.123456790, 0], [6.123456790, 1], [6.123456789, 0]]]
    open_map({"type": "MultiPolygon", "coordinates": [LEFT, narrow]})
    page.locator(".leaflet-draw-edit-remove").click()
    page.locator("path.leaflet-interactive").first.click()
    _action(page, "Save")
    assert json.loads(page.locator("#boundary").input_value()) == {
        "type": "MultiPolygon",
        "coordinates": [narrow],
    }


def test_legacy_uppercase_multipolygon(page: t.Any, open_map: OpenMap) -> None:
    open_map({**MULTI, "type": "MULTIPOLYGON"})
    assert page.locator("path.leaflet-interactive").count() == 2
    page.locator(".leaflet-draw-edit-edit").click()
    _action(page, "Save")
    assert json.loads(page.locator("#boundary").input_value()) == MULTI


def test_draw_replaces_ordinary_polygon(page: t.Any, open_map: OpenMap) -> None:
    open_map({"type": "Polygon", "coordinates": LEFT})
    page.locator(".leaflet-draw-edit-edit").click()
    _action(page, "Save")
    assert json.loads(page.locator("#boundary").input_value()) == {
        "type": "Polygon",
        "coordinates": LEFT,
    }
    _draw_rectangle(page)
    saved = json.loads(page.locator("#boundary").input_value())
    assert saved["type"] == "Polygon"
    assert len(saved["coordinates"]) == 1
    assert saved["coordinates"][0] != LEFT[0]
    assert page.locator("path.leaflet-interactive").count() == 1
