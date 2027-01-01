"""End-to-end tests with CSRF protection enabled (Flask-Admin ``SecureForm``)."""

from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import author_book_titles
from flask_admin.tests.e2e.helpers import author_id
from flask_admin.tests.e2e.helpers import author_names
from flask_admin.tests.e2e.helpers import book_count
from flask_admin.tests.e2e.helpers import LiveServer
from flask_admin.tests.e2e.helpers import row
from flask_admin.tests.e2e.helpers import url_path


def test_csrf_token_is_rendered_in_forms(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/new/")
    expect(page.locator('form.admin-form input[name="csrf_token"]')).to_have_count(1)
    page.goto(f"{csrf_server.url}/admin/author/")
    expect(page.locator('form#action_form input[name="csrf_token"]')).to_have_count(1)
    expect(page.locator('form.icon input[name="csrf_token"]')).to_have_count(2)


def test_create_succeeds_with_token(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Emily Bronte")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(row(page, "Emily Bronte")).to_be_visible()
    assert author_names(csrf_server) == [
        "Charles Dickens",
        "Emily Bronte",
        "Jane Austen",
    ]


def test_create_without_token_is_rejected(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/new/")
    page.get_by_label("Name *").fill("Forged Author")
    page.eval_on_selector('input[name="csrf_token"]', "el => el.remove()")
    page.get_by_role("button", name="Save", exact=True).click()
    expect(page.locator(".alert-danger")).to_contain_text("Failed to create record.")
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]
    assert url_path(page) == "/admin/author/new/"

    # The page doesn't say why it failed. It comes back with a new token, so saving
    # the same form now shows that only the token was missing.
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert "Forged Author" in author_names(csrf_server)


def test_row_delete_succeeds_with_token(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    expect(page.get_by_text("Charles Dickens")).to_have_count(0)
    assert author_names(csrf_server) == ["Jane Austen"]


def test_row_delete_without_token_is_rejected(
    page: Page, csrf_server: LiveServer
) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    page.eval_on_selector_all(
        'form.icon input[name="csrf_token"]', "els => els.forEach(el => el.remove())"
    )
    page.once("dialog", lambda dialog: dialog.accept())
    with page.expect_navigation():
        row(page, "Charles Dickens").locator('button[title="Delete Record"]').click()
    expect(page.locator(".alert-danger")).to_contain_text("CSRF token missing.")
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_bulk_action_succeeds_with_token(page: Page, csrf_server: LiveServer) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="With selected").click()
    with page.expect_navigation():
        page.locator(".dropdown-menu .dropdown-item", has_text="Delete").click()
    expect(page.get_by_text("Charles Dickens")).to_have_count(0)
    assert author_names(csrf_server) == ["Jane Austen"]


def test_bulk_action_without_token_is_rejected(
    page: Page, csrf_server: LiveServer
) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
    page.eval_on_selector(
        'form#action_form input[name="csrf_token"]', "el => el.remove()"
    )
    row(page, "Charles Dickens").locator("input.action-checkbox").check()
    page.once("dialog", lambda dialog: dialog.accept())
    page.get_by_role("button", name="With selected").click()
    with page.expect_navigation():
        page.locator(".dropdown-menu .dropdown-item", has_text="Delete").click()
    expect(page.locator(".alert-danger")).to_contain_text("CSRF token missing.")
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_inline_edit_succeeds_with_token(page: Page, csrf_server: LiveServer) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(f"{csrf_server.url}/admin/author/")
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
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen-Leigh"]


def test_inline_edit_without_token_is_rejected(
    page: Page, csrf_server: LiveServer
) -> None:
    page.goto(f"{csrf_server.url}/admin/author/")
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
    assert "CSRF token missing." in response_info.value.text()
    assert author_names(csrf_server) == ["Charles Dickens", "Jane Austen"]


def test_edit_form_with_inline_books_saves_with_token(
    page: Page, csrf_server: LiveServer
) -> None:
    jane_id = author_id(csrf_server, "Jane Austen")
    page.goto(f"{csrf_server.url}/admin/author/edit/?id={jane_id}")
    page.get_by_role("button", name="Add Books").click()
    card = page.locator(".inline-field-list .inline-field", has_text="New Books")
    # Cloned inline rows keep the template's `<label for>` ids on master, so the
    # input cannot be found by label; select it by type within the new card.
    card.locator('input[type="text"]').fill("Emma")
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    assert url_path(page) == "/admin/author/"
    assert author_book_titles(csrf_server, "Jane Austen") == [
        "Emma",
        "Pride and Prejudice",
    ]
    assert book_count(csrf_server) == 2
