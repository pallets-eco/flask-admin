const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const { join } = require("node:path");
const test = require("node:test");
const vm = require("node:vm");

// Use the shipped geometry and draw handlers without rendering a map or tiles.
const $ = () => ({
  on() {}, trigger() {}, get() {},
  width() { return this; },
  height() { return this; },
});
$.inArray = (value, array) => array.indexOf(value);
$.map = (array, callback) => array.flatMap(callback);
const browser = vm.createContext({
  $, screen: {}, navigator: { userAgent: "", platform: "" },
  document: {
    documentElement: { style: {} },
    createElement: () => ({ style: {} }),
  },
  FLASK_ADMIN_MAPS: true,
  FLASK_ADMIN_DEFAULT_CENTER_LAT: 1,
  FLASK_ADMIN_DEFAULT_CENTER_LONG: 1,
});
browser.window = browser;
for (const file of [
  "vendor/leaflet/leaflet.js",
  "vendor/leaflet/leaflet.draw.js",
  "admin/js/form.js",
]) {
  const path = join(__dirname, "../../static", file);
  vm.runInContext(readFileSync(path, "utf8"), browser, { filename: file });
}

const { L, faForm } = browser;
L.tileLayer = () => ({ addTo() {} });

function widget(geometry) {
  let value = JSON.stringify(geometry);
  const map = new L.Evented();
  L.map = () => map;
  map.fitBounds = () => {};
  map.addLayer = () => {};
  map.addControl = control => {
    map.group = control.options.edit.featureGroup;
  };
  faForm.applyStyle({
    data: key => key === "geometry-type" ? geometry.type.toUpperCase() : undefined,
    is: () => false,
    after() { return this; },
    hide() {},
    val(next) {
      if (next !== undefined) value = next;
      return value;
    },
  }, "leaflet");
  map.read = () => value && JSON.parse(value);
  return map;
}

const first = [
  [[0, 0], [8, 0], [8, 8], [0, 8], [0, 0]],
  [[1, 1], [1, 2], [2, 1], [1, 1]],
];
const second = [[[10, 0], [12, 0], [12, 2], [10, 0]]];
const multi = { type: "MultiPolygon", coordinates: [first, second] };

test("edit one member, cancel or save, and reload with its hole", () => {
  const map = widget(multi);
  const layers = map.group.getLayers();
  assert.equal(layers.length, 2);
  const edit = new L.EditToolbar.Edit(map, { featureGroup: map.group });
  const changed = structuredClone(first);
  changed[0][1][0] = 9;
  edit._backupLayer(layers[0]);
  layers[0].setLatLngs(L.GeoJSON.coordsToLatLngs(changed, 1));
  edit.revertLayers();
  assert.deepEqual(map.read(), multi);
  edit.save();
  assert.deepEqual(map.read(), multi);
  layers[0].setLatLngs(L.GeoJSON.coordsToLatLngs(changed, 1));
  layers[0].edited = true;
  edit.save();
  assert.deepEqual(map.read(), {
    type: "MultiPolygon", coordinates: [changed, second],
  });
  const reloaded = widget(map.read());
  assert.equal(reloaded.group.getLayers().length, 2);
  assert.equal(reloaded.group.getLayers()[0].getLatLngs().length, 2);
});

for (const index of [0, 1]) {
  test(`delete member ${index}, add it back and clear the field`, () => {
    const map = widget(multi);
    const layers = map.group.getLayers();
    assert.equal(layers.length, 2);
    const remove = new L.EditToolbar.Delete(map, { featureGroup: map.group });
    // Normally created by addHooks when the map is mounted.
    remove._deletedLayers = L.layerGroup();
    remove._removeLayer(layers[index]);
    remove.revertLayers();
    assert.equal(map.group.getLayers().length, 2);
    assert.deepEqual(map.read(), multi);
    remove._removeLayer(layers[index]);
    remove.save();
    const remaining = multi.coordinates[1 - index];
    assert.deepEqual(map.read(), { type: "MultiPolygon", coordinates: [remaining] });
    const saved = widget(map.read());
    assert.equal(saved.group.getLayers().length, 1);
    const added = multi.coordinates[index];
    const layer = L.polygon(L.GeoJSON.coordsToLatLngs(added, 1));
    saved.fire("draw:created", { layer });
    assert.deepEqual(saved.read().coordinates, [remaining, added]);
    saved.group.removeLayer(saved.group.getLayers()[0]);
    saved.fire("draw:deleted");
    assert.deepEqual(saved.read(), { type: "MultiPolygon", coordinates: [added] });
    saved.group.removeLayer(saved.group.getLayers()[0]);
    saved.fire("draw:deleted");
    assert.equal(saved.read(), "");
  });
}

test("deleting a member preserves the nine decimal places of a narrow polygon", () => {
  const narrow = [[
    [10.123456789, 0], [10.123456790, 0], [10.123456790, 1], [10.123456789, 0],
  ]];
  const map = widget({ type: "MultiPolygon", coordinates: [first, narrow] });
  map.group.removeLayer(map.group.getLayers()[0]);
  map.fire("draw:deleted");
  assert.deepEqual(map.read(), { type: "MultiPolygon", coordinates: [narrow] });
});

test("reload the uppercase type previously emitted by the widget", () => {
  const map = widget({ ...multi, type: "MULTIPOLYGON" });
  assert.equal(map.group.getLayers().length, 2);
  map.fire("draw:edited");
  assert.deepEqual(map.read(), multi);
});

test("ordinary Polygon keeps its hole and is replaced on creation", () => {
  const polygon = { type: "Polygon", coordinates: first };
  const map = widget(polygon);
  map.fire("draw:edited");
  assert.deepEqual(map.read(), polygon);
  map.fire("draw:created", { layer: L.polygon(L.GeoJSON.coordsToLatLngs(second, 1)) });
  assert.deepEqual(map.read(), { type: "Polygon", coordinates: second });
});
