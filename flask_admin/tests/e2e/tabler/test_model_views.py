"""End-to-end tests for model views rendered with the Tabler theme."""

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import add_authors
from flask_admin.tests.e2e.helpers import author_book_titles
from flask_admin.tests.e2e.helpers import author_id
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import url_path

AUTHOR_LIST = "/admin/author/"


def _inline_card(page: Page, heading: str) -> Locator:
    return page.locator(".inline-field-list .inline-field", has_text=heading)


def test_admin_home_renders(page: Page, live_server: LiveServer) -> None:
    response = page.goto(f"{live_server.url}/admin/")
    assert response is not None
    assert response.status == 200
    expect(page.get_by_role("link", name="Author", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Files", exact=True)).to_be_visible()


def test_model_list_renders_rows(page: Page, live_server: LiveServer) -> None:
    # Regression test: the Tabler list template used a missing
    # ``admin_static.get_url`` macro and returned HTTP 500.
    response = page.goto(f"{live_server.url}{AUTHOR_LIST}")
    assert response is not None
    assert response.status == 200
    expect(page.get_by_text("Jane Austen")).to_be_visible()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    # NOTE: located by CSS because the tab-bar "Create" link and the header
    # "Create" button share an accessible name (icon fonts render as text).
    expect(page.locator('a.btn[title="Create New Record"]')).to_be_visible()


def test_model_list_search_filters_rows(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{AUTHOR_LIST}")
    page.locator('input[name="search"]').fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_text("Jane Austen")).not_to_be_visible()


def test_model_details_renders(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    response = page.goto(f"{live_server.url}/admin/author/details/?id={record_id}")
    assert response is not None
    assert response.status == 200
    expect(page.get_by_text("Jane Austen")).to_be_visible()


def test_create_author_with_inline_book(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Virginia Woolf")
    page.get_by_role("button", name="Add Books").click()
    new_card = _inline_card(page, "New Books")
    expect(new_card).to_be_visible()
    # Found by label: the add-row JavaScript must rewrite ``<label for>``
    # to match the cloned input's id.
    new_card.get_by_label("Title *").fill("Mrs Dalloway")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Virginia Woolf")).to_be_visible()
    assert author_book_titles(live_server, "Virginia Woolf") == ["Mrs Dalloway"]


def test_form_row_puts_its_fields_side_by_side(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/bookajax/new/")
    columns = page.locator(".form-row > .col")
    expect(columns).to_have_count(2)
    title = columns.filter(has_text="Title").bounding_box()
    author = columns.filter(has_text="Author").bounding_box()
    assert title is not None and author is not None
    assert title["y"] == author["y"]
    assert title["x"] + title["width"] < author["x"]
    assert title["width"] == pytest.approx(author["width"], abs=1)


def test_create_requires_name(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    # Bypass browser-native validation to exercise the server-side path.
    # A validation failure re-renders the form, so no navigation happens.
    page.eval_on_selector("#name", "el => el.removeAttribute('required')")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("This field is required.")).to_be_visible()
    assert url_path(page) == "/admin/author/new/"
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_shows_existing_inline_entry(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    response = page.goto(f"{live_server.url}/admin/author/edit/?id={record_id}")
    assert response is not None
    assert response.status == 200
    card = _inline_card(page, "Books #1")
    expect(card).to_be_visible()
    expect(card.get_by_label("Title *")).to_have_value("Pride and Prejudice")
    expect(page.get_by_label("Delete?")).to_be_visible()


def test_edit_can_add_inline_entry(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    page.goto(f"{live_server.url}/admin/author/edit/?id={record_id}")
    page.get_by_role("button", name="Add Books").click()
    new_card = _inline_card(page, "New Books")
    expect(new_card).to_be_visible()
    # The remove control is icon-only, so it must expose an accessible name.
    # Asserted by attribute: without icon fonts loaded the link has no
    # rendered size, so a visibility assertion would be environment-bound.
    expect(new_card.locator("a.inline-remove-field")).to_have_attribute(
        "aria-label", "Remove"
    )
    new_card.get_by_label("Title *").fill("Emma")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert author_book_titles(live_server, "Jane Austen") == [
        "Emma",
        "Pride and Prejudice",
    ]


def test_edit_can_delete_inline_entry(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    page.goto(f"{live_server.url}/admin/author/edit/?id={record_id}")
    page.get_by_label("Delete?").check()
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert author_book_titles(live_server, "Jane Austen") == []
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_model_list_sorting_toggles_order(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{AUTHOR_LIST}")
    names = page.locator("table.model-list tbody td.col-name")
    name_header_link = page.locator("th.col-name a")
    name_header_link.click()
    expect(names).to_have_text(["Charles Dickens", "Jane Austen"])
    name_header_link.click()
    expect(names).to_have_text(["Jane Austen", "Charles Dickens"])


def test_model_list_pagination(page: Page, live_server: LiveServer) -> None:
    add_authors(live_server, *(f"Bulk Author {index:02d}" for index in range(25)))
    page.goto(f"{live_server.url}{AUTHOR_LIST}")
    rows = page.locator("table.model-list tbody tr")
    expect(rows).to_have_count(20)
    with page.expect_navigation():
        page.locator("ul.pagination").get_by_role("link", name="2", exact=True).click()
    expect(rows).to_have_count(7)


def test_model_list_filter_narrows_results(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}{AUTHOR_LIST}")
    page.get_by_role("button", name="Add Filter").click()
    page.locator("a.filter", has_text="Name").click()
    page.locator("input.filter-val").fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Apply", exact=True).click()
    expect(page.locator("table.model-list tbody td.col-name")).to_have_text(
        ["Charles Dickens"]
    )
