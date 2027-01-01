"""End-to-end tests for create/edit/details modals with the Tabler theme (htmx)."""

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import BookView
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row
from flask_admin.tests.e2e.helpers import url_path

LIST_PATH = "/admin/authormodal/"


def _modal(page: Page) -> Locator:
    return page.locator("#fa_modal_window")


def _open_create(page: Page, live_server: LiveServer) -> Locator:
    page.goto(f"{live_server.url}{LIST_PATH}")
    page.locator("#fa_list a[title='Create New Record']").click()
    name = _modal(page).locator("input[name=name]")
    expect(name).to_be_visible()
    return name


def _open_row_action(page: Page, name: str, title: str) -> None:
    row(page, name).get_by_text("Actions").click()
    row(page, name).locator(f'a[title="{title}"]').click()


def test_create_in_modal(page: Page, live_server: LiveServer) -> None:
    _open_create(page, live_server).fill("Modal Person")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save", exact=True).click()
    expect(row(page, "Modal Person")).to_be_visible()
    expect(page.locator("#fa_messages")).to_contain_text(
        "Record was successfully created."
    )
    assert author_names(live_server) == [
        "Charles Dickens",
        "Jane Austen",
        "Modal Person",
    ]


def test_invalid_form_stays_in_the_modal(page: Page, live_server: LiveServer) -> None:
    name = _open_create(page, live_server)
    # Skip the browser's own validation: the server has to answer.
    _modal(page).locator("form").evaluate("form => form.noValidate = true")
    with page.expect_response("**/authormodal/new/**") as response:
        _modal(page).get_by_role("button", name="Save", exact=True).click()
    assert response.value.status == 422
    expect(_modal(page)).to_contain_text("This field is required.")
    assert url_path(page) == LIST_PATH

    name.fill("Second Try")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save", exact=True).click()
    expect(row(page, "Second Try")).to_be_visible()
    # The first attempt must not be reported next to the success message
    expect(page.locator("#fa_messages")).not_to_contain_text("Failed")


def test_edit_in_modal(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    _open_row_action(page, "Charles Dickens", "Edit Record")
    name = _modal(page).locator("input[name=name]")
    expect(name).to_have_value("Charles Dickens")
    name.fill("Boz")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save", exact=True).click()
    assert author_names(live_server) == ["Boz", "Jane Austen"]


def test_details_modal_can_be_filtered(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    _open_row_action(page, "Jane Austen", "View Record")
    rows = _modal(page).locator(".searchable tr")
    expect(rows.filter(has_text="Jane Austen")).to_be_visible()
    # Not a valid regular expression
    _modal(page).locator("#fa_filter").press_sequentially("jane(")
    expect(rows.filter(has_text="Jane Austen")).to_be_hidden()
    _modal(page).locator("#fa_filter").press("Backspace")
    expect(rows.filter(has_text="Jane Austen")).to_be_visible()


def test_failed_load_is_reported(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{LIST_PATH}")
    page.route("**/authormodal/new/**", lambda route: route.fulfill(status=500))
    page.locator("#fa_list a[title='Create New Record']").click()
    expect(_modal(page).get_by_role("alert")).to_have_text(
        "Something went wrong. Please try again."
    )


def test_dropdown_search_works_in_a_modal(
    page: Page, live_server: LiveServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Bootstrap's focus trap would move the focus from the search box to the modal
    monkeypatch.setattr(BookView, "create_modal", True)
    page.goto(f"{live_server.url}/admin/book/")
    page.locator("#fa_list a[title='Create New Record']").click()
    _modal(page).locator(".select2-container").first.click()
    page.locator(".select2-drop-active input.select2-input").click()
    page.keyboard.type("Dick")
    options = page.locator(".select2-drop-active .select2-results li")
    expect(options).to_have_text(["Charles Dickens"])
    options.click()
    expect(_modal(page).locator(".select2-chosen").first).to_have_text(
        "Charles Dickens"
    )
