"""End-to-end tests for bulk actions and row delete (with JS confirm dialogs)."""

from playwright.sync_api import Dialog
from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import add_authors
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row


def _choose_bulk_delete(page: Page) -> None:
    page.get_by_role("button", name="With selected").click()
    page.locator(".dropdown-menu .dropdown-item", has_text="Delete").click()


def test_bulk_delete_accepting_confirm_removes_rows(
    page: Page, live_server: LiveServer
) -> None:
    add_authors(live_server, "Emily Bronte", "George Eliot")
    page.goto(f"{live_server.url}/admin/author/")
    row(page, "Emily Bronte").locator("input.action-checkbox").check()
    row(page, "George Eliot").locator("input.action-checkbox").check()

    messages: list[str] = []

    def accept(dialog: Dialog) -> None:
        messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept)
    with page.expect_navigation():
        _choose_bulk_delete(page)

    assert messages == ["Are you sure you want to delete selected records?"]
    expect(page.get_by_text("Emily Bronte")).to_have_count(0)
    expect(page.get_by_text("George Eliot")).to_have_count(0)
    expect(page.get_by_text("Jane Austen")).to_be_visible()
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_bulk_delete_select_all_toggle(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.locator("input.action-rowtoggle").check()
    expect(page.locator("input.action-checkbox:checked")).to_have_count(2)
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _choose_bulk_delete(page)
    assert author_names(live_server) == []


def test_bulk_delete_dismissing_confirm_keeps_rows(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.dismiss())
    _choose_bulk_delete(page)
    # Nothing was submitted: the checkbox is still checked and both rows remain.
    expect(
        row(page, "Charles Dickens").locator("input.action-checkbox")
    ).to_be_checked()
    expect(page.locator("table.model-list tbody tr")).to_have_count(2)
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_bulk_action_without_selection_alerts(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    messages: list[str] = []

    def dismiss(dialog: Dialog) -> None:
        messages.append(dialog.message)
        dialog.dismiss()

    page.once("dialog", dismiss)
    _choose_bulk_delete(page)
    expect(page.locator("table.model-list tbody tr")).to_have_count(2)
    assert messages == ["Please select at least one record."]
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_row_delete_accepting_confirm_removesrow(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    messages: list[str] = []

    def accept(dialog: Dialog) -> None:
        messages.append(dialog.message)
        dialog.accept()

    page.once("dialog", accept)
    with page.expect_navigation():
        row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    assert messages == ["Are you sure you want to delete this record?"]
    expect(page.get_by_text("Charles Dickens")).to_have_count(0)
    expect(page.get_by_text("Jane Austen")).to_be_visible()
    assert author_names(live_server) == ["Jane Austen"]


def test_row_delete_dismissing_confirm_keepsrow(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.once("dialog", lambda dialog: dialog.dismiss())
    row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]
