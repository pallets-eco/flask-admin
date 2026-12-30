"""End-to-end tests for the Tabler theme chrome (theme switcher)."""

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.helpers import LiveServer


def test_theme_switcher_toggles_theme(page: Page, live_server: LiveServer) -> None:
    url = f"{live_server.url}/admin/author/?search=Jane"
    page.goto(url)
    page.get_by_role("button", name="Enable dark mode").click()
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
    # The page is not reloaded, so the search and unsaved input are kept
    expect(page).to_have_url(url)

    page.goto(f"{live_server.url}/admin/")
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "dark")
    page.get_by_role("button", name="Enable light mode").click()
    expect(page.locator("html")).to_have_attribute("data-bs-theme", "light")


@pytest.mark.parametrize("width", [375, 800, 1280])
def test_header_is_reachable_on_every_screen(
    page: Page, live_server: LiveServer, width: int
) -> None:
    page.set_viewport_size({"width": width, "height": 800})
    page.goto(f"{live_server.url}/admin/")
    expect(page.get_by_role("button", name="Enable dark mode")).to_be_visible()
