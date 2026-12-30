"""End-to-end tests for form widgets: select2, date pickers, save buttons."""

import datetime
import re

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import author_id
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import book_author_name
from flask_admin.tests.e2e.helpers import book_count
from flask_admin.tests.e2e.helpers import book_created_at
from flask_admin.tests.e2e.helpers import book_id
from flask_admin.tests.e2e.helpers import book_published
from flask_admin.tests.e2e.helpers import get_author
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import url_path
from flask_admin.tests.e2e.helpers import url_query


def _open_picker(page: Page, field_id: str) -> Locator:
    """Open the daterangepicker bound to ``#field_id`` and return its widget."""
    page.locator(f"#{field_id}").click()
    picker = page.locator(".daterangepicker:visible")
    expect(picker).to_be_visible()
    return picker


def _select2_open(page: Page, field_id: str) -> Locator:
    page.locator(f"#s2id_{field_id} .select2-choice").click()
    drop = page.locator(".select2-drop:visible")
    expect(drop).to_be_visible()
    return drop


# -- select2 (plain relation field) -------------------------------------------


def test_select2_relation_field_saves_author(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Hard Times")
    drop = _select2_open(page, "author")
    drop.locator(".select2-result-label", has_text="Charles Dickens").click()
    expect(page.locator("#s2id_author .select2-chosen")).to_have_text("Charles Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator("table.model-list")).to_contain_text("Hard Times")
    assert book_author_name(live_server, "Hard Times") == "Charles Dickens"


def test_select2_search_filters_options(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    drop = _select2_open(page, "author")
    drop.locator("input.select2-input").fill("Aust")
    results = drop.locator(".select2-result-label")
    expect(results).to_have_count(1)
    expect(results).to_have_text("Jane Austen")


def test_select2_edit_prefills_current_author(
    page: Page, live_server: LiveServer
) -> None:
    record_id = book_id(live_server, "Pride and Prejudice")
    page.goto(f"{live_server.url}/admin/book/edit/?id={record_id}")
    expect(page.locator("#s2id_author .select2-chosen")).to_have_text("Jane Austen")
    drop = _select2_open(page, "author")
    drop.locator(".select2-result-label", has_text="Charles Dickens").click()
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_author_name(live_server, "Pride and Prejudice") == "Charles Dickens"


# -- select2 with AJAX lookup (form_ajax_refs) --------------------------------


def test_ajax_select2_searches_and_saves_author(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/bookajax/new/")
    page.locator("#title").fill("Bleak House")
    drop = _select2_open(page, "author")
    with page.expect_response("**/admin/bookajax/ajax/lookup/**") as response_info:
        drop.locator("input.select2-input").fill("Dick")
    assert response_info.value.ok
    results = drop.locator(".select2-result-label")
    expect(results).to_have_count(1)
    results.click()
    expect(page.locator("#s2id_author .select2-chosen")).to_have_text("Charles Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_author_name(live_server, "Bleak House") == "Charles Dickens"


def test_ajax_select2_edit_prefills_current_author(
    page: Page, live_server: LiveServer
) -> None:
    record_id = book_id(live_server, "Pride and Prejudice")
    page.goto(f"{live_server.url}/admin/bookajax/edit/?id={record_id}")
    expect(page.locator("#s2id_author .select2-chosen")).to_have_text("Jane Austen")


# -- date and datetime pickers ------------------------------------------------


def test_datepicker_pick_a_day_saves_date(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Picked Date")
    picker = _open_picker(page, "published")
    calendar = picker.locator(".calendar.first")
    # The picker opens on the current month, so read it back instead of
    # assuming a date.
    month = int(calendar.locator("select.monthselect").input_value()) + 1
    year = int(calendar.locator("select.yearselect").input_value())
    calendar.locator("td.available:not(.off)", has_text=re.compile(r"^15$")).click()
    expected = datetime.date(year, month, 15)
    expect(page.locator("#published")).to_have_value(expected.isoformat())
    expect(page.locator(".daterangepicker:visible")).to_have_count(0)
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_published(live_server, "Picked Date") == expected


def test_datepicker_typed_value_saves_date(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Typed Date")
    # The picker re-parses the input on keyup and writes its own state back
    # when it closes, so fire that event after filling (like a pasted value).
    page.locator("#published").fill("2020-02-29")
    page.locator("#published").dispatch_event("keyup")
    # Clicking elsewhere closes the picker so it can't cover the Save button.
    page.locator("#title").click()
    expect(page.locator(".daterangepicker:visible")).to_have_count(0)
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_published(live_server, "Typed Date") == datetime.date(2020, 2, 29)


def test_datetimepicker_pick_day_and_time_saves_datetime(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Picked DateTime")
    picker = _open_picker(page, "created_at")
    calendar = picker.locator(".calendar.first")
    month = int(calendar.locator("select.monthselect").input_value()) + 1
    year = int(calendar.locator("select.yearselect").input_value())
    calendar.locator("td.available:not(.off)", has_text=re.compile(r"^15$")).click()
    calendar.locator("select.hourselect").select_option("10")
    calendar.locator("select.minuteselect").select_option("30")
    # With a time picker the value is only written once "Apply" is pressed.
    picker.get_by_role("button", name="Apply").click()
    expected = datetime.datetime(year, month, 15, 10, 30)
    expect(page.locator("#created_at")).to_have_value(str(expected))
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_created_at(live_server, "Picked DateTime") == expected


def test_datetimepicker_typed_value_saves_datetime(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Typed DateTime")
    page.locator("#created_at").fill("2021-03-04 05:06:07")
    page.locator("#created_at").dispatch_event("keyup")
    page.locator("#title").click()
    expect(page.locator(".daterangepicker:visible")).to_have_count(0)
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert book_created_at(live_server, "Typed DateTime") == datetime.datetime(
        2021, 3, 4, 5, 6, 7
    )


def test_edit_shows_existing_date_in_picker_input(
    page: Page, live_server: LiveServer
) -> None:
    record_id = book_id(live_server, "Pride and Prejudice")
    page.goto(f"{live_server.url}/admin/book/edit/?id={record_id}")
    expect(page.locator("#published")).to_have_value("1813-01-28")


# -- Save and Add Another / Save and Continue Editing -------------------------


def test_save_and_add_another_returns_to_empty_create_form(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Anne Bronte")
    with page.expect_navigation():
        page.get_by_role("button", name="Save and Add Another").click()
    assert url_path(page) == "/admin/author/new/"
    expect(page.get_by_label("Name *")).to_have_value("")
    expect(page.get_by_text("Record was successfully created.")).to_be_visible()
    assert author_names(live_server) == [
        "Anne Bronte",
        "Charles Dickens",
        "Jane Austen",
    ]


def test_save_and_continue_editing_stays_on_edit_form(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Anne Bronte")
    with page.expect_navigation():
        page.get_by_role("button", name="Save and Continue Editing").click()
    new_id = author_id(live_server, "Anne Bronte")
    assert url_path(page) == "/admin/author/edit/"
    assert url_query(page)["id"] == [str(new_id)]
    expect(page.get_by_label("Name *")).to_have_value("Anne Bronte")
    page.get_by_label("Name *").fill("Anne Bronte (Acton Bell)")
    with page.expect_navigation():
        page.get_by_role("button", name="Save and Continue Editing").click()
    assert url_path(page) == "/admin/author/edit/"
    assert url_query(page)["id"] == [str(new_id)]
    expect(page.get_by_label("Name *")).to_have_value("Anne Bronte (Acton Bell)")
    author = get_author(live_server, new_id)
    assert author is not None
    assert author.name == "Anne Bronte (Acton Bell)"


def test_plain_save_returns_to_list(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/book/new/")
    page.locator("#title").fill("Plain Save")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert url_path(page) == "/admin/book/"
    assert book_count(live_server) == 2
