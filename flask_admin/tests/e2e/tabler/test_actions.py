"""End-to-end tests for bulk actions, row delete and CSRF with the Tabler theme."""

import re

import pytest
from flask import request
from flask import Response
from playwright.sync_api import Dialog
from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.contrib.sqla import ModelView
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row
from flask_admin.tests.e2e.helpers import url_query


def _delete_selected(page: Page) -> None:
    page.get_by_text("With selected").click()
    page.locator("button[form=action_form]", has_text="Delete").click()


def test_bulk_delete(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _delete_selected(page)
    assert author_names(csrf_server) == ["Jane Austen"]


def test_bulk_delete_can_be_dismissed(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    messages: list[str] = []

    def dismiss(dialog: Dialog) -> None:
        messages.append(dialog.message)
        dialog.dismiss()

    page.on("dialog", dismiss)
    _delete_selected(page)
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    _delete_selected(page)
    assert messages == [
        "Please select at least one record.",
        "Are you sure you want to delete selected records?",
    ]
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_bulk_delete_returns_to_the_sorted_list(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.get_by_role("link", name="Name", exact=True).click()
    expect(page).to_have_url(f"{live_server.url}/admin/author/?sort=0&page_size=20")
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _delete_selected(page)
    assert url_query(page)["sort"] == ["0"]
    assert author_names(live_server) == ["Jane Austen"]


def test_bulk_delete_files(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/fileadmin/")
    page.locator(".action-rowtoggle").check()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _delete_selected(page)
    assert list(live_server.files_dir.iterdir()) == []


def test_action_can_return_a_file(
    page: Page, live_server: LiveServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        ModelView,
        "handle_action",
        lambda self: Response(
            ",".join(request.form.getlist("rowid")),
            headers={"Content-Disposition": "attachment; filename=ids.csv"},
        ),
    )
    page.goto(f"{live_server.url}/admin/author/")
    page.locator(".action-rowtoggle").check()
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_download() as download:
        _delete_selected(page)
    assert download.value.path().read_text() == "1,2"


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
