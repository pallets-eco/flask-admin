"""End-to-end tests for sorting, paging, searching and filtering with htmx."""

import typing as t

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Book
from flask_admin.tests.e2e.helpers import add_authors
from flask_admin.tests.e2e.helpers import add_books
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row
from flask_admin.tests.e2e.helpers import url_query


@pytest.fixture()
def books(page: Page, live_server: LiveServer) -> t.Generator[Page, None, None]:
    """Book list with three pages. The test must not reload the page."""
    add_books(live_server, *(Book(title=f"Book {i:02}", pages=i) for i in range(45)))
    page.goto(f"{live_server.url}/admin/book/")
    page.evaluate("window.notReloaded = true")
    yield page
    assert page.evaluate("window.notReloaded") is True


def test_sort_page_and_search_replace_only_the_list(books: Page) -> None:
    first_row = books.locator("table.model-list tbody tr").first

    books.get_by_role("link", name="Title").click()
    expect(first_row).to_contain_text("Book 00")
    books.get_by_role("link", name="Title").click()
    expect(first_row).to_contain_text("Pride and Prejudice")

    books.locator(".pagination").get_by_text("2", exact=True).click()
    expect(first_row).to_contain_text("Book 25")
    assert url_query(books) == {
        "sort": ["0"],
        "desc": ["1"],
        "page": ["1"],
        "page_size": ["20"],
    }

    search = books.locator("#fa_search")
    search.fill("Book 07")
    search.press("Enter")
    expect(books.locator("table.model-list tbody tr")).to_have_count(1)
    expect(row(books, "Book 07")).to_be_visible()


def test_page_size(books: Page) -> None:
    books.locator("a.dropdown-toggle", has_text="items").click()
    books.get_by_role("link", name="10 items").click()
    expect(books.locator("table.model-list tbody tr")).to_have_count(10)


def test_filters_work_after_the_list_is_replaced(books: Page) -> None:
    books.get_by_role("link", name="Title").click()
    expect(books.locator("table.model-list tbody tr").first).to_contain_text("Book 00")
    books.get_by_text("Add Filter").click()
    books.locator("a.filter", has_text="Author Dropdown").click()
    # The option filter is a select2 dropdown, which has to be created again
    books.locator("#filter_form .select2-container.filter-val").click()
    books.locator(".select2-drop li", has_text="Jane Austen").click()
    books.locator("#filter_form button[type=submit]").click()
    expect(books.locator("table.model-list tbody tr")).to_have_count(1)
    expect(row(books, "Pride and Prejudice")).to_be_visible()


def test_back_restores_the_list(page: Page, live_server: LiveServer) -> None:
    url = f"{live_server.url}/admin/author/"
    page.goto(url)
    page.get_by_role("link", name="Name", exact=True).click()
    expect(page).to_have_url(f"{url}?sort=0&page_size=20")
    page.go_back()
    expect(page).to_have_url(url)
    expect(page.locator("table.model-list tbody tr").first).to_contain_text(
        "Jane Austen"
    )
    # Records must not stay behind in the browser's storage
    assert page.evaluate("sessionStorage.getItem('htmx-history-cache')") is None


def test_inline_editor_and_checkboxes_work_after_sorting(
    page: Page, live_server: LiveServer
) -> None:
    add_authors(live_server, "Aesop")
    page.goto(f"{live_server.url}/admin/author/")
    page.get_by_role("link", name="Name", exact=True).click()
    expect(page.locator("table.model-list tbody tr").first).to_contain_text("Aesop")

    page.locator(".action-rowtoggle").check()
    expect(page.locator("input.action-checkbox:checked")).to_have_count(3)

    row(page, "Aesop").locator("td.col-name button.editable-cell").click()
    editor = page.locator("#editable-popover input[name=name]")
    editor.fill("Homer")
    editor.press("Enter")
    expect(row(page, "Homer")).to_be_visible()


def test_expired_session_leaves_the_list(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.route(
        "**/admin/author/?sort=0*",
        lambda route: route.fulfill(
            content_type="text/html", body="<title>Login</title><h1>Log in</h1>"
        ),
    )
    page.get_by_role("link", name="Name", exact=True).click()
    expect(page.get_by_role("heading", name="Log in")).to_be_visible()
