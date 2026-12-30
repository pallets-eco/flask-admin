"""End-to-end tests for FileAdmin rendered with the Tabler theme."""

from pathlib import Path

import pytest
from playwright.sync_api import expect
from playwright.sync_api import Page

from flask_admin.tests.e2e.app_factory import E2EFileAdmin
from flask_admin.tests.e2e.helpers import LiveServer


def test_file_list_renders(page: Page, live_server: LiveServer) -> None:
    # Regression test: the Tabler file list template used a missing
    # ``admin_static.get_url`` macro and returned HTTP 500.
    response = page.goto(f"{live_server.url}/admin/fileadmin/")
    assert response is not None
    assert response.status == 200
    expect(page.get_by_role("link", name="hello.txt")).to_be_visible()


def test_file_upload(page: Page, live_server: LiveServer, tmp_path: Path) -> None:
    upload_file = tmp_path / "upload.txt"
    upload_file.write_text("uploaded via e2e")
    page.goto(f"{live_server.url}/admin/fileadmin/upload/")
    page.locator('input[name="upload"]').set_input_files(str(upload_file))
    with page.expect_navigation():
        page.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("link", name="upload.txt")).to_be_visible()
    assert (live_server.files_dir / "upload.txt").read_text() == "uploaded via e2e"


def test_upload_in_modal(
    page: Page,
    live_server: LiveServer,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(E2EFileAdmin, "upload_modal", True)
    upload_file = tmp_path / "upload.txt"
    upload_file.write_text("uploaded via e2e")
    page.goto(f"{live_server.url}/admin/fileadmin/")
    page.get_by_role("link", name="Upload File").click()
    modal = page.locator("#fa_modal_window")
    modal.locator('input[name="upload"]').set_input_files(str(upload_file))
    with page.expect_navigation():
        modal.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("link", name="upload.txt")).to_be_visible()
    assert (live_server.files_dir / "upload.txt").read_text() == "uploaded via e2e"


def test_invalid_directory_name_stays_in_the_modal(
    page: Page, live_server: LiveServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(E2EFileAdmin, "mkdir_modal", True)
    page.goto(f"{live_server.url}/admin/fileadmin/")
    page.get_by_role("link", name="Create Directory").click()
    modal = page.locator("#fa_modal_window")
    modal.locator("#name").fill("bad/name")
    modal.get_by_role("button", name="Save", exact=True).click()
    expect(modal).to_contain_text("Invalid")

    modal.locator("#name").fill("docs")
    with page.expect_navigation():
        modal.get_by_role("button", name="Save", exact=True).click()
    expect(page.get_by_role("link", name="docs")).to_be_visible()
    assert (live_server.files_dir / "docs").is_dir()
