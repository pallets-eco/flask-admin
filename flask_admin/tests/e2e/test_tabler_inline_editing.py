"""End-to-end tests for ``column_editable_list`` with the Tabler theme (htmx)."""

import typing as t
from datetime import date

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Author


@pytest.fixture()
def row(page: Page, live_server: dict[str, t.Any]) -> t.Generator[Locator, None, None]:
    """First row of the author list. No test may cause a JavaScript error."""
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{live_server['url']}/admin/author/")
    yield page.locator("tbody tr, table tr").filter(has=page.locator("td")).first
    assert errors == []


def _cell(row: Locator, field: str) -> Locator:
    return row.locator(f"td.col-{field} button.editable-cell")


def _author(live_server: dict[str, t.Any]) -> t.Any:
    with live_server["app"].app_context():
        return Author.query.order_by(Author.id).first()


def test_save_with_keyboard_only(
    page: Page, live_server: dict[str, t.Any], row: Locator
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
    assert _author(live_server).name == "Jane Austen-Leigh"


def test_submit_right_after_the_editor_opens(
    page: Page, live_server: dict[str, t.Any], row: Locator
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
    assert "?" not in page.url
    assert _author(live_server).name == "Quick"


def test_empty_value_can_be_edited(
    page: Page, live_server: dict[str, t.Any], row: Locator
) -> None:
    expect(_cell(row, "nickname")).to_have_text("Empty")
    _cell(row, "nickname").click()
    editor = page.locator("#editable-popover input[name=nickname]")
    editor.fill("Jenny")
    editor.press("Enter")
    expect(_cell(row, "nickname")).to_have_text("Jenny")
    assert _author(live_server).nickname == "Jenny"


def test_date_picker_keeps_the_editor_open(
    page: Page, live_server: dict[str, t.Any], row: Locator
) -> None:
    _cell(row, "born_on").click()
    editor = page.locator("#editable-popover input[name=born_on]")
    # The picker opens on the current month, as the author has no date yet
    day = date.today().replace(day=16)
    page.locator(".daterangepicker:visible td.available:not(.off)").get_by_text(
        "16", exact=True
    ).first.click()
    expect(editor).to_have_value(day.isoformat())
    page.locator("#editable-popover button[type=submit]").click()
    expect(_cell(row, "born_on")).to_have_text(day.isoformat())
    expect(page.locator(".daterangepicker")).to_have_count(0)
    assert _author(live_server).born_on == day


def test_validation_error_is_shown_in_the_editor(
    page: Page, live_server: dict[str, t.Any], row: Locator
) -> None:
    _cell(row, "name").click()
    editor = page.locator("#editable-popover input[name=name]")
    # skip the browser's own validation, the server has to answer
    page.locator("#editable-popover form").evaluate("form => form.noValidate = true")
    editor.fill("")
    with page.expect_response("**/ajax/edit/**") as response:
        editor.press("Enter")
    assert response.value.status == 422
    expect(page.locator("#editable-popover [role=alert]")).to_contain_text("required")
    expect(editor).to_be_focused()
    assert _author(live_server).name == "Jane Austen"


def test_failed_save_is_reported(page: Page, row: Locator) -> None:
    _cell(row, "name").click()
    page.route("**/ajax/edit/**", lambda route: route.fulfill(status=500, body="boom"))
    page.locator("#editable-popover button[type=submit]").click()
    expect(page.locator("#editable-popover [role=alert]")).to_have_text(
        "Something went wrong. Please try again."
    )


@pytest.mark.parametrize("how", ["escape", "cancel", "outside"])
def test_closing_the_editor_discards_changes(
    page: Page, live_server: dict[str, t.Any], row: Locator, how: str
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
    assert _author(live_server).name == "Jane Austen"


def test_only_one_editor_is_open(page: Page, row: Locator) -> None:
    _cell(row, "name").click()
    expect(page.locator("#editable-popover input[name=name]")).to_be_visible()
    _cell(row, "nickname").click()
    expect(page.locator("#editable-popover input[name=nickname]")).to_be_visible()
    expect(page.locator(".editable-popover")).to_have_count(1)
