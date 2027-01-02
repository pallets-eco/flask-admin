"""End-to-end tests for model views."""

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import add_authors
from flask_admin.tests.e2e.helpers import author_book_titles
from flask_admin.tests.e2e.helpers import author_id
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import book_count
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import url_path


def _inline_card(page: Page, heading: str) -> Locator:
    return page.locator(".inline-field-list .inline-field", has_text=heading)


def test_admin_home_renders(page: Page, live_server: LiveServer) -> None:
    response = page.goto(f"{live_server.url}/admin/")
    assert response is not None and response.ok
    expect(page.get_by_role("link", name="Author", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Files", exact=True)).to_be_visible()


def test_model_list_renders_rows(page: Page, live_server: LiveServer) -> None:
    response = page.goto(f"{live_server.url}/admin/author/")
    assert response is not None and response.ok
    expect(page.get_by_text("Jane Austen")).to_be_visible()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_role("link", name="Create", exact=True)).to_be_visible()


def test_model_list_search_filters_rows(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.locator('input[name="search"]').fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_text("Jane Austen")).not_to_be_visible()


def test_model_details_renders(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    response = page.goto(f"{live_server.url}/admin/author/details/?id={record_id}")
    assert response is not None and response.ok
    name_row = page.locator("table.searchable tr").filter(
        has=page.get_by_text("Name", exact=True)
    )
    expect(name_row).to_contain_text("Jane Austen")


def test_create_author_with_inline_book(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Virginia Woolf")
    page.get_by_role("button", name="Add Books").click()
    new_card = _inline_card(page, "New Books")
    expect(new_card).to_be_visible()
    new_card.get_by_label("Title *").fill("Mrs Dalloway")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Virginia Woolf")).to_be_visible()
    assert author_book_titles(live_server, "Virginia Woolf") == ["Mrs Dalloway"]
    assert author_book_titles(live_server, "Jane Austen") == ["Pride and Prejudice"]


def test_added_inline_row_labels_focus_their_own_field(
    page: Page, live_server: LiveServer
) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    add_books = page.get_by_role("button", name="Add Books")
    add_books.click()
    add_books.click()
    cards = _inline_card(page, "New Books")
    expect(cards).to_have_count(2)
    # Adding a row focuses its first field, so start with the other row.
    for card in (cards.first, cards.last):
        card.locator("label", has_text="Title").click()
        expect(card.locator('input[type="text"]')).to_be_focused()


def test_create_requires_name(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/new/")
    # Bypass browser-native validation to exercise the server-side path.
    # The POST reloads the page; the proof of a server-side failure is the
    # error text below and the unchanged author count.
    page.eval_on_selector("#name", "el => el.removeAttribute('required')")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("This field is required.")).to_be_visible()
    assert url_path(page) == "/admin/author/new/"
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_shows_existing_inline_entry(page: Page, live_server: LiveServer) -> None:
    record_id = author_id(live_server, "Jane Austen")
    response = page.goto(f"{live_server.url}/admin/author/edit/?id={record_id}")
    assert response is not None and response.ok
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
    expect(new_card.locator("a.inline-remove-field")).to_have_count(1)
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
    assert book_count(live_server) == 0
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen"]


def test_model_list_sorting_toggles_order(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    rows = page.locator("table.model-list tbody tr")
    name_header_link = page.locator("th.column-header", has_text="Name").locator("a")
    # The first click sorts ascending, the second one descending.
    with page.expect_navigation():
        name_header_link.click()
    expect(rows.nth(0)).to_contain_text("Charles Dickens")
    with page.expect_navigation():
        name_header_link.click()
    expect(rows.nth(0)).to_contain_text("Jane Austen")


def test_model_list_pagination(page: Page, live_server: LiveServer) -> None:
    add_authors(live_server, *(f"Bulk Author {index:02d}" for index in range(25)))
    page.goto(f"{live_server.url}/admin/author/")
    rows = page.locator("table.model-list tbody tr")
    names = page.locator("table.model-list td.col-name")
    expect(rows).to_have_count(20)
    page_one = names.all_inner_texts()
    with page.expect_navigation():
        page.locator("ul.pagination").get_by_role("link", name="2", exact=True).click()
    expect(rows).to_have_count(7)
    page_two = names.all_inner_texts()
    assert not set(page_one) & set(page_two)
    assert len(set(page_one) | set(page_two)) == 27


def test_model_list_filter_narrows_results(page: Page, live_server: LiveServer) -> None:
    page.goto(f"{live_server.url}/admin/author/")
    page.get_by_role("link", name="Add Filter").click()
    page.locator("a.filter", has_text="Name").click()
    page.locator("input.filter-val").fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Apply", exact=True).click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_text("Jane Austen")).not_to_be_visible()


def test_model_list_inline_edit_saves(page: Page, live_server: LiveServer) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{live_server.url}/admin/author/")
    page.locator('a[data-role="x-editable"]', has_text="Jane Austen").click()
    editor = page.locator(".editable-input input")
    expect(editor).to_be_visible()
    editor.fill("Jane Austen-Leigh")
    with page.expect_response("**/admin/author/ajax/update/") as response_info:
        editor.press("Enter")
    assert response_info.value.ok
    expect(
        page.locator('a[data-role="x-editable"]', has_text="Jane Austen-Leigh")
    ).to_be_visible()
    assert errors == []
    assert author_names(live_server) == ["Charles Dickens", "Jane Austen-Leigh"]
