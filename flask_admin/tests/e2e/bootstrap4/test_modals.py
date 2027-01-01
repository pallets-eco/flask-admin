"""End-to-end tests for create/edit/details modals (Bootstrap 4 AJAX modals)."""

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import author_id
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row
from flask_admin.tests.e2e.helpers import url_path

LIST_PATH = "/admin/authormodal/"


def _modal(page: Page) -> Locator:
    return page.locator("#fa_modal_window")


def test_create_modal_is_loaded_via_ajax(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    # The modal shell is on the page but empty until its content is fetched.
    expect(_modal(page).locator(".modal-content")).to_be_empty()
    with page.expect_response("**/admin/authormodal/new/**") as response_info:
        page.get_by_role("link", name="Create", exact=True).click()
    assert response_info.value.ok
    expect(_modal(page)).to_be_visible()
    expect(_modal(page).locator(".modal-title")).to_have_text("Create New Record")
    expect(_modal(page).get_by_label("Name *")).to_be_visible()
    # The list page itself was not navigated away from.
    assert url_path(page) == LIST_PATH


def test_create_in_modal_saves_and_shows_in_list(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    page.get_by_role("link", name="Create", exact=True).click()
    _modal(page).get_by_label("Name *").fill("Modal Person")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save").click()
    expect(row(page, "Modal Person")).to_be_visible()
    assert author_names(live_server) == [
        "Charles Dickens",
        "Jane Austen",
        "Modal Person",
    ]


def test_create_in_modal_cancel_keeps_data(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    page.get_by_role("link", name="Create", exact=True).click()
    _modal(page).get_by_label("Name *").fill("Never Saved")
    _modal(page).get_by_role("button", name="Cancel").click()
    expect(_modal(page)).to_be_hidden()
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_modal_is_prefilled_and_saves(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Charles Dickens")
    page.goto(f"{live_server.url}{LIST_PATH}")
    with page.expect_response("**/admin/authormodal/edit/**") as response_info:
        row(page, "Charles Dickens").locator('a[title="Edit Record"]').click()
    assert response_info.value.ok
    expect(_modal(page).locator(".modal-title")).to_have_text(
        f"Edit Record #{record_id}"
    )
    name_input = _modal(page).get_by_label("Name *")
    expect(name_input).to_have_value("Charles Dickens")
    name_input.fill("Charles J. H. Dickens")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save").click()
    expect(row(page, "Charles J. H. Dickens")).to_be_visible()
    expect(page.get_by_text("Charles Dickens", exact=True)).to_have_count(0)
    assert author_names(live_server) == ["Charles J. H. Dickens", "Jane Austen"]


def test_details_modal_shows_record(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    page.goto(f"{live_server.url}{LIST_PATH}")
    with page.expect_response("**/admin/authormodal/details/**") as response_info:
        row(page, "Jane Austen").locator('a[title="View Record"]').click()
    assert response_info.value.ok
    expect(_modal(page).locator(".modal-title")).to_have_text(
        f"View Record #{record_id}"
    )
    name_row = (
        _modal(page)
        .locator("table.searchable tr")
        .filter(has=page.get_by_text("Name", exact=True))
    )
    expect(name_row).to_contain_text("Jane Austen")
    assert url_path(page) == LIST_PATH
