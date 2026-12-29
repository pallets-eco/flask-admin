"""End-to-end tests for model views."""

import typing as t

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Author
from flask_admin.tests.e2e.app_factory import Book
from flask_admin.tests.e2e.app_factory import db


def _base_url(live_server: dict[str, t.Any]) -> str:
    return live_server["url"]


def _author_id(live_server: dict[str, t.Any], name: str) -> int:
    with live_server["app"].app_context():
        return Author.query.filter_by(name=name).first().id


def _author_book_titles(live_server: dict[str, t.Any], author_name: str) -> list[str]:
    with live_server["app"].app_context():
        author = Author.query.filter_by(name=author_name).one()
        return sorted(book.title for book in author.books)


def _inline_card(page: Page, heading: str) -> Locator:
    return page.locator(".inline-field-list .inline-field", has_text=heading)


def test_admin_home_renders(page: Page, live_server: dict[str, t.Any]) -> None:
    response = page.goto(f"{_base_url(live_server)}/admin/")
    assert response is not None and response.ok
    expect(page.get_by_role("link", name="Author", exact=True)).to_be_visible()
    expect(page.get_by_role("link", name="Files", exact=True)).to_be_visible()


def test_model_list_renders_rows(page: Page, live_server: dict[str, t.Any]) -> None:
    response = page.goto(f"{_base_url(live_server)}/admin/author/")
    assert response is not None and response.ok
    expect(page.get_by_text("Jane Austen")).to_be_visible()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_role("link", name="Create", exact=True)).to_be_visible()


def test_model_list_search_filters_rows(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{_base_url(live_server)}/admin/author/")
    page.locator('input[name="search"]').fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Search", exact=True).click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_text("Jane Austen")).not_to_be_visible()


def test_model_details_renders(page: Page, live_server: dict[str, t.Any]) -> None:
    author_id = _author_id(live_server, "Jane Austen")
    response = page.goto(
        f"{_base_url(live_server)}/admin/author/details/?id={author_id}"
    )
    assert response is not None and response.ok
    name_row = page.locator("table.searchable tr").filter(
        has=page.get_by_text("Name", exact=True)
    )
    expect(name_row).to_contain_text("Jane Austen")


def test_create_author_with_inline_book(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{_base_url(live_server)}/admin/author/new/")
    page.get_by_label("Name *").fill("Virginia Woolf")
    page.get_by_role("button", name="Add Books").click()
    new_card = _inline_card(page, "New Books")
    expect(new_card).to_be_visible()
    # Cloned inline rows keep the template's `<label for>` ids, so the input
    # cannot be found by label; select it by type within the new card instead.
    new_card.locator('input[type="text"]').fill("Mrs Dalloway")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Virginia Woolf")).to_be_visible()
    assert _author_book_titles(live_server, "Virginia Woolf") == ["Mrs Dalloway"]
    assert _author_book_titles(live_server, "Jane Austen") == ["Pride and Prejudice"]


def test_create_requires_name(page: Page, live_server: dict[str, t.Any]) -> None:
    page.goto(f"{_base_url(live_server)}/admin/author/new/")
    # Bypass browser-native validation to exercise the server-side path.
    # The POST reloads the page; the proof of a server-side failure is the
    # error text below and the unchanged author count.
    page.eval_on_selector("#name", "el => el.removeAttribute('required')")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("This field is required.")).to_be_visible()
    assert page.url.endswith("/admin/author/new/")
    with live_server["app"].app_context():
        assert Author.query.count() == 2


def test_edit_shows_existing_inline_entry(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    author_id = _author_id(live_server, "Jane Austen")
    response = page.goto(f"{_base_url(live_server)}/admin/author/edit/?id={author_id}")
    assert response is not None and response.ok
    card = _inline_card(page, "Books #1")
    expect(card).to_be_visible()
    # Inline inputs are located by type: cloned inline rows keep the template's
    # `<label for>` ids on master, so labels can't identify them.
    expect(card.locator('input[type="text"]')).to_have_value("Pride and Prejudice")
    expect(page.get_by_label("Delete?")).to_be_visible()


def test_edit_can_add_inline_entry(page: Page, live_server: dict[str, t.Any]) -> None:
    author_id = _author_id(live_server, "Jane Austen")
    page.goto(f"{_base_url(live_server)}/admin/author/edit/?id={author_id}")
    page.get_by_role("button", name="Add Books").click()
    new_card = _inline_card(page, "New Books")
    expect(new_card).to_be_visible()
    expect(new_card.locator("a.inline-remove-field")).to_have_count(1)
    # Cloned inline rows keep the template's `<label for>` ids, so the input
    # cannot be found by label; select it by type within the new card instead.
    new_card.locator('input[type="text"]').fill("Emma")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert _author_book_titles(live_server, "Jane Austen") == [
        "Emma",
        "Pride and Prejudice",
    ]


def test_edit_can_delete_inline_entry(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    author_id = _author_id(live_server, "Jane Austen")
    page.goto(f"{_base_url(live_server)}/admin/author/edit/?id={author_id}")
    page.get_by_label("Delete?").check()
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert _author_book_titles(live_server, "Jane Austen") == []
    with live_server["app"].app_context():
        assert Book.query.count() == 0
    with live_server["app"].app_context():
        assert Author.query.filter_by(name="Jane Austen").count() == 1


def test_model_list_sorting_toggles_order(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{_base_url(live_server)}/admin/author/")
    rows = page.locator("table.model-list tbody tr")
    name_header_link = page.locator("th.column-header", has_text="Name").locator("a")
    # The first click sorts ascending, the second one descending.
    with page.expect_navigation():
        name_header_link.click()
    expect(rows.nth(0)).to_contain_text("Charles Dickens")
    with page.expect_navigation():
        name_header_link.click()
    expect(rows.nth(0)).to_contain_text("Jane Austen")


def test_model_list_pagination(page: Page, live_server: dict[str, t.Any]) -> None:
    with live_server["app"].app_context():
        for index in range(25):
            db.session.add(Author(name=f"Bulk Author {index:02d}"))
        db.session.commit()
    page.goto(f"{_base_url(live_server)}/admin/author/")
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


def test_model_list_filter_narrows_results(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{_base_url(live_server)}/admin/author/")
    page.get_by_role("link", name="Add Filter").click()
    page.locator("a.filter", has_text="Name").click()
    page.locator("input.filter-val").fill("Dickens")
    with page.expect_navigation():
        page.get_by_role("button", name="Apply", exact=True).click()
    expect(page.get_by_text("Charles Dickens")).to_be_visible()
    expect(page.get_by_text("Jane Austen")).not_to_be_visible()


def test_model_list_inline_edit_saves(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{_base_url(live_server)}/admin/author/")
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
    with live_server["app"].app_context():
        assert Author.query.filter_by(name="Jane Austen-Leigh").count() == 1
