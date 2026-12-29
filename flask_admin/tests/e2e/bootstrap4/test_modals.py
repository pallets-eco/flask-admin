"""End-to-end tests for create/edit/details modals (Bootstrap 4 AJAX modals)."""

import typing as t

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Author

LIST_PATH = "/admin/authormodal/"


def _author_id(live_server: dict[str, t.Any], name: str) -> int:
    with live_server["app"].app_context():
        return Author.query.filter_by(name=name).one().id


def _author_names(live_server: dict[str, t.Any]) -> list[str]:
    with live_server["app"].app_context():
        return sorted(author.name for author in Author.query.all())


def _modal(page: Page) -> Locator:
    return page.locator("#fa_modal_window")


def _row(page: Page, name: str) -> Locator:
    return page.locator("table.model-list tbody tr").filter(has_text=name)


def test_create_modal_is_loaded_via_ajax(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}{LIST_PATH}")
    # The modal shell is on the page but empty until its content is fetched.
    expect(_modal(page).locator(".modal-content")).to_be_empty()
    with page.expect_response("**/admin/authormodal/new/**") as response_info:
        page.get_by_role("link", name="Create", exact=True).click()
    assert response_info.value.ok
    expect(_modal(page)).to_be_visible()
    expect(_modal(page).locator(".modal-title")).to_have_text("Create New Record")
    expect(_modal(page).get_by_label("Name")).to_be_visible()
    # The list page itself was not navigated away from.
    assert page.url.endswith(LIST_PATH)


def test_create_in_modal_saves_and_shows_in_list(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}{LIST_PATH}")
    page.get_by_role("link", name="Create", exact=True).click()
    _modal(page).get_by_label("Name").fill("Modal Person")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save").click()
    expect(_row(page, "Modal Person")).to_be_visible()
    assert _author_names(live_server) == [
        "Charles Dickens",
        "Jane Austen",
        "Modal Person",
    ]


def test_create_in_modal_cancel_keeps_data(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}{LIST_PATH}")
    page.get_by_role("link", name="Create", exact=True).click()
    _modal(page).get_by_label("Name").fill("Never Saved")
    _modal(page).get_by_role("button", name="Cancel").click()
    expect(_modal(page)).to_be_hidden()
    assert _author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_modal_is_prefilled_and_saves(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    author_id = _author_id(live_server, "Charles Dickens")
    page.goto(f"{live_server['url']}{LIST_PATH}")
    with page.expect_response("**/admin/authormodal/edit/**") as response_info:
        _row(page, "Charles Dickens").locator('a[title="Edit Record"]').click()
    assert response_info.value.ok
    expect(_modal(page).locator(".modal-title")).to_have_text(
        f"Edit Record #{author_id}"
    )
    name_input = _modal(page).get_by_label("Name")
    expect(name_input).to_have_value("Charles Dickens")
    name_input.fill("Charles J. H. Dickens")
    with page.expect_navigation():
        _modal(page).get_by_role("button", name="Save").click()
    expect(_row(page, "Charles J. H. Dickens")).to_be_visible()
    expect(page.get_by_text("Charles Dickens", exact=True)).to_have_count(0)
    assert _author_names(live_server) == ["Charles J. H. Dickens", "Jane Austen"]


def test_details_modal_shows_record(page: Page, live_server: dict[str, t.Any]) -> None:
    author_id = _author_id(live_server, "Jane Austen")
    page.goto(f"{live_server['url']}{LIST_PATH}")
    with page.expect_response("**/admin/authormodal/details/**") as response_info:
        _row(page, "Jane Austen").locator('a[title="View Record"]').click()
    assert response_info.value.ok
    expect(_modal(page).locator(".modal-title")).to_have_text(
        f"View Record #{author_id}"
    )
    name_row = (
        _modal(page)
        .locator("table.searchable tr")
        .filter(has=page.get_by_text("Name", exact=True))
    )
    expect(name_row).to_contain_text("Jane Austen")
    assert page.url.endswith(LIST_PATH)
