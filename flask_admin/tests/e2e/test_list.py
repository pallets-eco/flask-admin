"""End-to-end tests for list view features: filters, export and page size."""

import csv
import datetime
import io
import re
import typing as t

from playwright.sync_api import expect
from playwright.sync_api import Locator
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import Author
from flask_admin.tests.e2e.app_factory import Book
from flask_admin.tests.e2e.app_factory import db

BOOK_LIST = "/admin/book/"


def _add_books(live_server: dict[str, t.Any]) -> None:
    """Add three books on top of the seeded "Pride and Prejudice" (279 pages)."""
    with live_server["app"].app_context():
        jane = Author.query.filter_by(name="Jane Austen").one()
        dickens = Author.query.filter_by(name="Charles Dickens").one()
        db.session.add_all(
            [
                Book(
                    title="Short Tale",
                    pages=50,
                    published=datetime.date(2001, 5, 1),
                    author=jane,
                ),
                Book(
                    title="Long Novel",
                    pages=500,
                    published=datetime.date(2010, 6, 15),
                    author=dickens,
                ),
                Book(
                    title="Mid Story", pages=150, published=datetime.date(2020, 1, 10)
                ),
            ]
        )
        db.session.commit()


def _titles(page: Page) -> list[str]:
    return [
        title.strip()
        for title in page.locator("table.model-list td.col-title").all_inner_texts()
    ]


def _add_filter(page: Page, name: str) -> Locator:
    """Add a filter row for ``name`` and return the new row."""
    page.get_by_role("link", name="Add Filter").click()
    page.locator("a.filter", has_text=re.compile(rf"^{re.escape(name)}$")).click()
    return page.locator("table.filters tr").last


def _choose_option(page: Page, select2: Locator, label: str) -> None:
    """Pick ``label`` in a select2 dropdown (filter operation or value)."""
    select2.locator(".select2-choice").click()
    page.locator(
        ".select2-drop:visible .select2-result-label",
        has_text=re.compile(rf"^{re.escape(label)}$"),
    ).click()


def _apply_filters(page: Page) -> None:
    with page.expect_navigation():
        page.get_by_role("button", name="Apply", exact=True).click()


# -- filters ------------------------------------------------------------------


def test_integer_filter_greater_than(page: Page, live_server: dict[str, t.Any]) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    assert len(_titles(page)) == 4
    row = _add_filter(page, "Pages")
    _choose_option(page, row.locator(".select2-container.filter-op"), "greater than")
    row.locator("input.filter-val").fill("100")
    _apply_filters(page)
    assert sorted(_titles(page)) == [
        "Long Novel",
        "Mid Story",
        "Pride and Prejudice",
    ]
    # The active filter is restored from the URL with its value.
    expect(page.locator("table.filters input.filter-val")).to_have_value("100")


def test_dropdown_filter_selects_option(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Author Dropdown")
    _choose_option(
        page, row.locator(".select2-container.filter-val"), "Charles Dickens"
    )
    _apply_filters(page)
    assert _titles(page) == ["Long Novel"]


def test_relation_filter_contains_author_name(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Author / Name")
    row.locator("input.filter-val").fill("Austen")
    _apply_filters(page)
    assert sorted(_titles(page)) == ["Pride and Prejudice", "Short Tale"]


def test_date_between_filter(page: Page, live_server: dict[str, t.Any]) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Published")
    _choose_option(page, row.locator(".select2-container.filter-op"), "between")
    date_range = row.locator("input.filter-val")
    # The range picker re-parses its input on keyup; focusing the input also
    # opens it, so click outside afterwards to keep it from covering "Apply".
    date_range.fill("2000-01-01 to 2015-12-31")
    date_range.dispatch_event("keyup")
    page.mouse.click(1, 1)
    expect(page.locator(".daterangepicker:visible")).to_have_count(0)
    _apply_filters(page)
    assert sorted(_titles(page)) == ["Long Novel", "Short Tale"]
    assert "2000-01-01" in page.url


def test_remove_one_of_two_filters_and_reapply(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    pages_row = _add_filter(page, "Pages")
    _choose_option(
        page, pages_row.locator(".select2-container.filter-op"), "greater than"
    )
    pages_row.locator("input.filter-val").fill("100")
    title_row = _add_filter(page, "Title")
    title_row.locator("input.filter-val").fill("Novel")
    _apply_filters(page)
    assert _titles(page) == ["Long Novel"]
    expect(page.locator("table.filters tr")).to_have_count(2)

    # Remove the Title filter via its "x" control, then re-apply.
    page.locator("a.remove-filter", has_text="Title").click()
    expect(page.locator("table.filters tr")).to_have_count(1)
    _apply_filters(page)
    assert sorted(_titles(page)) == ["Long Novel", "Mid Story", "Pride and Prejudice"]


def test_reset_filters_clears_active_filter(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Title")
    row.locator("input.filter-val").fill("Novel")
    _apply_filters(page)
    assert _titles(page) == ["Long Novel"]
    with page.expect_navigation():
        page.get_by_role("link", name="Reset Filters").click()
    assert len(_titles(page)) == 4
    assert "flt" not in page.url
    expect(page.locator("table.filters tr")).to_have_count(0)


def test_removing_the_only_filter_hides_apply_button(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Title")
    row.locator("input.filter-val").fill("Novel")
    apply_button = page.get_by_role("button", name="Apply", exact=True)
    expect(apply_button).to_be_visible()
    row.locator("a.remove-filter").click()
    expect(page.locator("table.filters tr")).to_have_count(0)
    expect(apply_button).to_be_hidden()


# -- export -------------------------------------------------------------------


def _download_csv(page: Page) -> list[dict[str, str]]:
    with page.expect_download() as download_info:
        page.get_by_role("link", name="Export", exact=True).click()
    download = download_info.value
    assert download.suggested_filename.endswith(".csv")
    path = download.path()
    return list(csv.DictReader(io.StringIO(path.read_text(encoding="utf-8"))))


def test_export_all_rows(page: Page, live_server: dict[str, t.Any]) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    rows = _download_csv(page)
    assert sorted(row["Title"] for row in rows) == [
        "Long Novel",
        "Mid Story",
        "Pride and Prejudice",
        "Short Tale",
    ]


def test_export_respects_active_filter(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    row = _add_filter(page, "Pages")
    _choose_option(page, row.locator(".select2-container.filter-op"), "smaller than")
    row.locator("input.filter-val").fill("200")
    _apply_filters(page)
    assert sorted(_titles(page)) == ["Mid Story", "Short Tale"]
    rows = _download_csv(page)
    assert sorted(r["Title"] for r in rows) == ["Mid Story", "Short Tale"]
    assert {r["Pages"] for r in rows} == {"50", "150"}


def test_export_respects_search(page: Page, live_server: dict[str, t.Any]) -> None:
    _add_books(live_server)
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    page.locator('input[name="search"]').fill("Novel")
    with page.expect_navigation():
        page.get_by_role("button", name="Search", exact=True).click()
    assert _titles(page) == ["Long Novel"]
    rows = _download_csv(page)
    assert [r["Title"] for r in rows] == ["Long Novel"]
    assert rows[0]["Author"] == "Charles Dickens"


# -- page size ----------------------------------------------------------------


def test_page_size_dropdown_changes_row_count(
    page: Page, live_server: dict[str, t.Any]
) -> None:
    with live_server["app"].app_context():
        for index in range(11):
            db.session.add(Book(title=f"Filler {index:02d}"))
        db.session.commit()
    page.goto(f"{live_server['url']}{BOOK_LIST}")
    rows = page.locator("table.model-list tbody tr")
    expect(rows).to_have_count(12)
    page.locator("a.dropdown-toggle", has_text="20 items").click()
    with page.expect_navigation():
        page.locator(".dropdown-menu .dropdown-item", has_text="10 items").click()
    assert "page_size=10" in page.url
    expect(rows).to_have_count(10)
    expect(page.locator("a.dropdown-toggle", has_text="10 items")).to_be_visible()
    # The remaining two rows are on page 2, and the size is kept when paging.
    with page.expect_navigation():
        page.locator("ul.pagination").get_by_role("link", name="2", exact=True).click()
    assert "page_size=10" in page.url
    expect(rows).to_have_count(2)
