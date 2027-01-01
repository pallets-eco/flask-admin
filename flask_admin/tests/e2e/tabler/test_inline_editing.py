"""End-to-end tests for ``column_editable_list`` with the Tabler theme (htmx)."""

import datetime
import re
import typing as t

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page
from playwright.sync_api import Route

from flask_admin.tests.e2e.helpers import book_author_name
from flask_admin.tests.e2e.helpers import first_author
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import url_path
from flask_admin.tests.e2e.helpers import url_query

# The date picker opens on the browser's current month, so the clock is pinned
# to keep the date test independent of the day it runs on.
NOW = datetime.datetime(2027, 2, 10, 12, 0)


@pytest.fixture()
def row(page: Page, live_server: LiveServer) -> t.Generator[Locator, None, None]:
    """First row of the author list. No test may cause a JavaScript error."""
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.clock.set_fixed_time(NOW)
    page.goto(f"{live_server.url}/admin/author/")
    yield page.locator("table.model-list tbody tr").first
    assert errors == []


def _cell(row: Locator, field: str) -> Locator:
    return row.locator(f"td.col-{field} button.editable-cell")


def test_save_with_keyboard_only(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    _cell(row, "name").focus()
    page.keyboard.press("Enter")
    editor = page.locator("#editable-popover input[name=name]")
    expect(editor).to_be_focused()
    editor.fill("Jane Austen-Leigh")
    editor.press("Enter")

    expect(_cell(row, "name")).to_have_text("Jane Austen-Leigh")
    expect(_cell(row, "name")).to_be_focused()
    expect(page.locator(".editable-popover")).to_have_count(0)
    assert first_author(live_server).name == "Jane Austen-Leigh"


def test_submit_right_after_the_editor_opens(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    # htmx has to handle the form from the moment it is in the page. Otherwise the
    # browser submits it natively: the page reloads and the value is lost.
    page.evaluate(
        """() => {
            const popover = document.getElementById("editable-popover");
            new MutationObserver((_, observer) => {
                const form = popover.querySelector("form");
                if (!form) return;
                observer.disconnect();
                form.elements.name.value = "Quick";
                form.requestSubmit();
            }).observe(popover, {childList: true});
        }"""
    )
    _cell(row, "name").click()
    expect(_cell(row, "name")).to_have_text("Quick")
    assert url_path(page) == "/admin/author/"
    assert url_query(page) == {}
    assert first_author(live_server).name == "Quick"


def test_empty_value_can_be_edited(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    expect(_cell(row, "nickname")).to_have_text("Empty")
    _cell(row, "nickname").click()
    editor = page.locator("#editable-popover input[name=nickname]")
    editor.fill("Jenny")
    editor.press("Enter")
    expect(_cell(row, "nickname")).to_have_text("Jenny")
    assert first_author(live_server).nickname == "Jenny"


def test_date_picker_keeps_the_editor_open(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    _cell(row, "born_on").click()
    editor = page.locator("#editable-popover input[name=born_on]")
    # The author has no date yet, so the picker opens on the pinned month.
    calendar = page.locator(".daterangepicker:visible .calendar.first")
    calendar.locator("td.available:not(.off)").get_by_text("16", exact=True).click()
    expected = datetime.date(2027, 2, 16)
    expect(editor).to_have_value(expected.isoformat())
    page.locator("#editable-popover button[type=submit]").click()
    expect(_cell(row, "born_on")).to_have_text(expected.isoformat())
    expect(page.locator(".daterangepicker")).to_have_count(0)
    assert first_author(live_server).born_on == expected


def test_dropdown_keeps_the_editor_open(page: Page, live_server: LiveServer) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{live_server.url}/admin/book/")
    cell = _cell(page.locator("table.model-list tbody tr").first, "author")
    expect(cell).to_have_text("Jane Austen")
    cell.click()
    editor = page.locator("#editable-popover")
    expect(editor.locator(".select2-chosen")).to_have_text("Jane Austen")

    # Select2 renders its dropdown outside of the editor, over a mask that covers
    # the page. A click on the mask only closes the dropdown.
    dropdown = page.locator(".select2-drop-active")
    editor.locator(".select2-choice").click()
    expect(dropdown).to_be_visible()
    page.mouse.click(5, 5)
    expect(dropdown).to_be_hidden()
    expect(editor.locator(".select2-chosen")).to_be_visible()

    editor.locator(".select2-choice").click()
    dropdown.locator("input.select2-input").click()
    page.keyboard.type("Dick")
    options = dropdown.locator(".select2-results li")
    expect(options).to_have_text(["Charles Dickens"])
    options.click()
    expect(editor.locator(".select2-chosen")).to_have_text("Charles Dickens")

    editor.locator("button[type=submit]").click()
    expect(cell).to_have_text("Charles Dickens")
    expect(page.locator(".editable-popover, .select2-drop")).to_have_count(0)
    assert book_author_name(live_server, "Pride and Prejudice") == "Charles Dickens"
    assert errors == []


def test_validation_error_is_shown_in_the_editor(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    _cell(row, "name").click()
    editor = page.locator("#editable-popover input[name=name]")
    # Skip the browser's own validation: the server has to answer.
    page.locator("#editable-popover form").evaluate("form => form.noValidate = true")
    editor.fill("")
    with page.expect_response("**/ajax/edit/**") as response:
        editor.press("Enter")
    assert response.value.status == 422
    expect(page.locator("#editable-popover [role=alert]")).to_have_text(
        "This field is required."
    )
    expect(editor).to_be_focused()
    assert first_author(live_server).name == "Jane Austen"


def test_failed_save_is_reported(page: Page, row: Locator) -> None:
    _cell(row, "name").click()
    page.route("**/ajax/edit/**", lambda route: route.fulfill(status=500, body="boom"))
    page.locator("#editable-popover button[type=submit]").click()
    expect(page.locator("#editable-popover [role=alert]")).to_have_text(
        "Something went wrong. Please try again."
    )


@pytest.mark.parametrize("how", ["escape", "cancel", "outside"])
def test_closing_the_editor_discards_changes(
    page: Page, live_server: LiveServer, row: Locator, how: str
) -> None:
    _cell(row, "name").click()
    page.locator("#editable-popover input[name=name]").fill("Discarded")
    if how == "escape":
        page.keyboard.press("Escape")
    elif how == "cancel":
        page.locator(".editable-popover-cancel").click()
    else:
        page.mouse.click(5, 5)
    expect(page.locator(".editable-popover")).to_have_count(0)
    expect(_cell(row, "name")).to_have_text("Jane Austen")
    assert first_author(live_server).name == "Jane Austen"


def test_only_one_editor_is_open(page: Page, row: Locator) -> None:
    _cell(row, "name").click()
    expect(page.locator("#editable-popover input[name=name]")).to_be_visible()
    _cell(row, "nickname").click()
    expect(page.locator("#editable-popover input[name=nickname]")).to_be_visible()
    expect(page.locator(".editable-popover")).to_have_count(1)


@pytest.mark.parametrize(
    ("respond", "message"),
    [
        (
            lambda route: route.fulfill(status=500),
            "Something went wrong. Please try again.",
        ),
        (lambda route: route.abort(), "Network error. Please try again."),
    ],
    ids=["server", "network"],
)
def test_editor_that_fails_to_open_is_reported(
    page: Page, row: Locator, respond: t.Callable[[Route], None], message: str
) -> None:
    page.route("**/ajax/edit/**", respond)
    _cell(row, "name").click()
    expect(page.locator("#editable-popover [role=alert]")).to_have_text(message)


def test_closing_a_loading_editor_keeps_it_closed(page: Page, row: Locator) -> None:
    pending: list[Route] = []
    page.route("**/ajax/edit/**", pending.append)
    _cell(row, "name").click()
    expect(_cell(row, "name")).to_have_class(re.compile("htmx-request"))
    page.keyboard.press("Escape")
    expect(_cell(row, "name")).not_to_have_class(re.compile("htmx-request"))
    expect(page.locator(".editable-popover")).to_have_count(0)


def test_expired_session_is_not_shown_in_the_editor(
    page: Page, live_server: LiveServer, row: Locator
) -> None:
    page.evaluate("window.notReloaded = true")
    page.route(
        "**/ajax/edit/**",
        lambda route: route.fulfill(
            status=302, headers={"Location": f"{live_server.url}/admin/"}
        ),
    )
    with page.expect_navigation():
        _cell(row, "name").click()
    assert page.evaluate("window.notReloaded") is None
    assert url_path(page) == "/admin/author/"
