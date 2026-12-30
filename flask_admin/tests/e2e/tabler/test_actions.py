"""End-to-end tests for bulk actions, row delete and CSRF with the Tabler theme."""

import re

from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row


def _delete_selected(page: Page) -> None:
    page.get_by_text("With selected").click()
    page.locator(".dropdown-menu .dropdown-item", has_text="Delete").first.click()


def test_bulk_delete(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _delete_selected(page)
    assert author_names(csrf_server) == ["Jane Austen"]


def test_row_delete(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Charles Dickens").get_by_text("Actions").click()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        row(page, "Charles Dickens").get_by_role("button", name="Delete Record").click()
    assert author_names(csrf_server) == ["Jane Austen"]


def test_select_all_follows_the_rows(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    select_all = page.locator(".action-rowtoggle")
    select_all.check()
    row(page, "Jane Austen").locator("input.action-checkbox").uncheck()
    expect(select_all).not_to_be_checked()
    row(page, "Jane Austen").locator("input.action-checkbox").check()
    expect(select_all).to_be_checked()


def test_inline_edit_with_token(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Jane Austen").locator("td.col-name button.editable-cell").click()
    editor = page.locator("#editable-popover input[name=name]")
    editor.fill("Jane")
    editor.press("Enter")
    expect(page.locator("td.col-name").first).to_have_text(re.compile(r"^\s*Jane\s*$"))
    assert author_names(csrf_server) == ["Charles Dickens", "Jane"]


def test_inline_edit_without_token_is_rejected(
    page: Page, csrf_server: LiveServer
) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Jane Austen").locator("td.col-name button.editable-cell").click()
    page.locator("#editable-popover input[name=csrf_token]").evaluate(
        "input => input.remove()"
    )
    with page.expect_response("**/ajax/edit/**") as response:
        page.locator("#editable-popover button[type=submit]").click()
    assert response.value.status == 422
    expect(page.locator("#editable-popover [role=alert]")).to_be_visible()
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]
