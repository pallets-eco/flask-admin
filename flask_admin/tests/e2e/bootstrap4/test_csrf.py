"""End-to-end tests with CSRF protection enabled (Flask-Admin ``SecureForm``)."""

import re
import typing as t

from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Author
from flask_admin.tests.e2e.app_factory import Book


def _author_names(server: dict[str, t.Any]) -> list[str]:
    with server["app"].app_context():
        return sorted(author.name for author in Author.query.all())


def _row(page: Page, name: str) -> t.Any:
    return page.locator("table.model-list tbody tr").filter(has_text=name)


def test_csrf_token_is_rendered_in_forms(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/new/")
    expect(page.locator('form.admin-form input[name="csrf_token"]')).to_have_count(1)
    page.goto(f"{csrf_server['url']}/admin/author/")
    expect(page.locator('form#action_form input[name="csrf_token"]')).to_have_count(1)
    expect(page.locator('form.icon input[name="csrf_token"]')).to_have_count(2)


def test_create_succeeds_with_token(page: Page, csrf_server: dict[str, t.Any]) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/new/")
    page.get_by_label("Name *").fill("Emily Bronte")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(_row(page, "Emily Bronte")).to_be_visible()
    assert _author_names(csrf_server) == [
        "Charles Dickens",
        "Emily Bronte",
        "Jane Austen",
    ]


def test_create_without_token_is_rejected(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/new/")
    page.get_by_label("Name *").fill("Forged Author")
    page.eval_on_selector('input[name="csrf_token"]', "el => el.remove()")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_text("Forged Author")).to_have_count(0)
    assert "Forged Author" not in _author_names(csrf_server)
    assert page.url.endswith("/admin/author/new/")


def test_row_delete_succeeds_with_token(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    expect(page.get_by_text("Charles Dickens")).to_have_count(0)
    assert _author_names(csrf_server) == ["Jane Austen"]


def test_row_delete_without_token_is_rejected(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/")
    page.eval_on_selector_all(
        'form.icon input[name="csrf_token"]', "els => els.forEach(el => el.remove())"
    )
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        _row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    assert _author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_bulk_action_succeeds_with_token(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/")
    _row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="With selected").click()
    with page.expect_navigation():
        page.locator(".dropdown-menu .dropdown-item", has_text="Delete").click()
    expect(page.get_by_text("Charles Dickens")).to_have_count(0)
    assert _author_names(csrf_server) == ["Jane Austen"]


def test_bulk_action_without_token_is_rejected(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/")
    page.eval_on_selector(
        'form#action_form input[name="csrf_token"]', "el => el.remove()"
    )
    _row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="With selected").click()
    with page.expect_navigation():
        page.locator(".dropdown-menu .dropdown-item", has_text="Delete").click()
    assert _author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_inline_edit_succeeds_with_token(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{csrf_server['url']}/admin/author/")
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
    assert _author_names(csrf_server) == ["Charles Dickens", "Jane Austen-Leigh"]


def test_inline_edit_without_token_is_rejected(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    page.goto(f"{csrf_server['url']}/admin/author/")
    # The token travels in a data attribute that x-editable posts back.
    page.eval_on_selector_all(
        'a[data-role="x-editable"]',
        "els => els.forEach(el => el.removeAttribute('data-csrf'))",
    )
    page.locator('a[data-role="x-editable"]', has_text="Jane Austen").click()
    editor = page.locator(".editable-input input")
    editor.fill("Jane Forged")
    with page.expect_response("**/admin/author/ajax/update/") as response_info:
        editor.press("Enter")
    assert not response_info.value.ok
    assert _author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_form_with_inline_books_saves_with_token(
    page: Page, csrf_server: dict[str, t.Any]
) -> None:
    with csrf_server["app"].app_context():
        author_id = Author.query.filter_by(name="Jane Austen").one().id
    page.goto(f"{csrf_server['url']}/admin/author/edit/?id={author_id}")
    page.get_by_role("button", name="Add Books").click()
    card = page.locator(".inline-field-list .inline-field", has_text="New Books")
    # Cloned inline rows keep the template's `<label for>` ids on master, so the
    # input cannot be found by label; select it by type within the new card.
    card.locator('input[type="text"]').fill("Emma")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert re.search(r"/admin/author/(\?.*)?$", page.url)
    with csrf_server["app"].app_context():
        titles = sorted(
            book.title
            for book in Author.query.filter_by(name="Jane Austen").one().books
        )
        assert titles == ["Emma", "Pride and Prejudice"]
        assert Book.query.count() == 2
